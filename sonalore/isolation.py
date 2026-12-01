"""Experimental two-source separation for one short mixed-audio interval.

Pinned official SpeechBrain SepFormer checkpoint; no identity assignment, no
whole-meeting channel stitching, no change to the source or transcript.
The optional environment is isolated from SonaLore's existing dependencies.
"""
import argparse
import math
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

from .core import load,save
from .progress import stage
from .media_clock import interval_pcm

MODEL='speechbrain/sepformer-whamr16k'
REVISION='21a5b500c6f52fddc387c5d9e5fb13ffd6f039c5'
FILES=('hyperparams.yaml','encoder.ckpt','decoder.ckpt','masknet.ckpt')
RATE=16000
MAX_SECONDS=12
PACKAGE='speechbrain==1.0.3'
TORCH='2.8.0'
METHODS=('raw','consistent_power')


def environment(home):
    root=home/'separation-env'
    return root/('Scripts/python.exe' if os.name=='nt' else 'bin/python')


def model_dir(home):
    return home/'separation-models'/REVISION


def ready(home):
    try: data=load(home/'separation-ready.json')
    except (OSError,ValueError): return False
    return (data==dict(revision=REVISION,package=PACKAGE,torch=TORCH) and environment(home).is_file()
            and all((model_dir(home)/name).is_file() for name in FILES))


def child(args,*,env=None):
    subprocess.run(args,check=True,env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))


def prepare(home):
    home.mkdir(parents=True,exist_ok=True)
    if ready(home):
        stage('Deneysel izolasyon zaten hazır; tekrar kurulmuyor')
        return
    if shutil.disk_usage(home).free < 4 * 1024**3:
        raise ValueError('Deneysel izolasyon için en az 4 GiB boş disk alanı gerekli.')
    python=environment(home)
    (home/'separation-ready.json').unlink(missing_ok=True)
    if not python.is_file():
        stage('Ayrı ses izolasyonu ortamı hazırlanıyor')
        child([sys.executable,'-m','venv',str(home/'separation-env')])
    stage('İzolasyonun bağımsız CPU paketleri hazırlanıyor')
    child([str(python),'-m','pip','--disable-pip-version-check','--no-cache-dir','install','--index-url',
           'https://download.pytorch.org/whl/cpu','torch=='+TORCH,'torchaudio=='+TORCH])
    child([str(python),'-m','pip','--disable-pip-version-check','--no-cache-dir','install',PACKAGE,'huggingface_hub<1'])
    stage('Resmi iki ses modeli hazırlanıyor')
    env=dict(os.environ,HF_HUB_DISABLE_TELEMETRY='1',HF_HUB_DISABLE_IMPLICIT_TOKEN='1')
    env.pop('HF_HUB_OFFLINE',None); env.pop('HF_TOKEN',None)
    child([str(python),'-m','sonalore.isolation','prepare-model',str(home)],env=env)


def load_model(home):
    from speechbrain.inference.separation import SepformerSeparation
    from speechbrain.utils.fetching import LocalStrategy
    path=model_dir(home)
    if not all((path/name).is_file() for name in FILES):
        raise ValueError('İzolasyon modeli eksik.')
    return SepformerSeparation.from_hparams(source=str(path),savedir=str(path),
                  local_strategy=LocalStrategy.COPY,run_opts={'device':'cpu'})


def model_output(model,pcm):
    import torch
    import numpy as np
    torch.set_num_threads(min(4,os.cpu_count() or 1))
    signal=np.frombuffer(pcm,dtype='<i2').astype(np.float32)/32768
    with torch.inference_mode():
        value=model.separate_batch(torch.from_numpy(signal).unsqueeze(0))
    value=value.detach().cpu().numpy()
    if value.shape!=(1,len(signal),2) or not np.isfinite(value).all():
        raise ValueError('İzolasyon modeli geçersiz örnek sayısı veya kanal üretti.')
    pair=value[0]
    peak=float(np.max(np.abs(pair)))
    gain=min(1.,.99/peak) if peak else 1.
    return [np.clip(np.rint(pair[:,i]*gain*32767),-32768,32767).astype('<i2').tobytes()
            for i in range(2)]


def consistency_candidates(mixture,estimates):
    """Reference-free postprocessing, shared by the benchmark and optional Studio mode."""
    import numpy as np
    mix=np.asarray(mixture,dtype=np.float64)
    pair=np.array(estimates,dtype=np.float64)
    total=pair.sum(axis=0)
    energy=float(total@total)
    scale=float(total@mix)/energy if energy>1e-12 else 1.
    # Preserve raw baseline; align only the global common scale for candidates.
    aligned=pair*scale
    residual=mix-aligned.sum(axis=0)
    equal=aligned+residual/2
    weight=aligned**2+1e-12
    weight/=weight.sum(axis=0)
    weighted=aligned+weight*residual
    return {'raw':pair,'consistent_equal':equal,'consistent_power':weighted}



def postprocess_pair(pcm,pair,method):
    """Apply an explicitly selected experimental method without changing duration.

    One common peak gain avoids independent channel normalization. Preserve raw
    byte output for the original method. Do not fabricate a split from silent
    estimates when the input contains sound.
    """
    pair=validate_pair(pair,len(pcm))
    if method=='raw':
        return pair
    if method not in METHODS:
        raise ValueError('Geçersiz izolasyon yöntemi.')
    import numpy as np
    if not pcm or len(pcm)%2:
        raise ValueError('Geçersiz PCM kaynak.')
    mix=np.frombuffer(pcm,dtype='<i2').astype(np.float64)/32768
    estimates=[np.frombuffer(x,dtype='<i2').astype(np.float64)/32768 for x in pair]
    if np.max(np.abs(mix))>1e-4 and any(np.max(np.abs(x))<1e-8 for x in estimates):
        raise ValueError('Model boş kanal üretti; ham sonuçla kaynağı karşılaştırın.')
    candidate=consistency_candidates(mix,estimates)[method]
    peak=float(np.max(np.abs(candidate)))
    gain=min(1.,.99/peak) if peak else 1.
    result=[np.clip(np.rint(x*gain*32768),-32768,32767).astype('<i2').tobytes() for x in candidate]
    return validate_pair(result,len(pcm))


def prepare_model(home):
    from huggingface_hub import snapshot_download
    path=model_dir(home); path.mkdir(parents=True,exist_ok=True)
    snapshot_download(repo_id=MODEL,revision=REVISION,local_dir=str(path),
                      allow_patterns=list(FILES),token=False)
    stage('İzolasyon modeli gerçek yerel çıkarımla sınanıyor')
    model=load_model(home)
    result=model_output(model,b'\0\0'*RATE)
    validate_pair(result,RATE*2)
    save(home/'separation-ready.json',dict(revision=REVISION,package=PACKAGE,torch=TORCH))


def interval(start,end):
    start,end=float(start),float(end)
    if not math.isfinite(start) or not math.isfinite(end) or start<0 or not 1<=end-start<=MAX_SECONDS:
        raise ValueError('İzolasyon için 1–12 saniyelik tek aralık seçin.')
    return start,end


def clip(source,start,end,*,audio_index=0):
    source=Path(source).resolve(strict=True)
    if not source.is_file(): raise ValueError('Orijinal kayıt bulunamadı.')
    start,end=interval(start,end)
    data=interval_pcm(source,start,end,audio_index=audio_index,rate=RATE,timeout=30)
    if not RATE*2<=len(data)<=MAX_SECONDS*RATE*2 or len(data)%2:
        raise ValueError('Seçilen kaynak ses aralığı geçersiz veya eksik.')
    return data


def validate_pair(pair,size):
    if not isinstance(pair,(list,tuple)) or len(pair)!=2 or any(not isinstance(x,bytes) or len(x)!=size for x in pair):
        raise ValueError('İzolasyon iki eşit zaman tabanlı kanal üretmedi.')
    return pair


def separate(source,start,end,output,home,runner=None,*,audio_index=0,method='raw'):
    if method not in METHODS: raise ValueError('Geçersiz izolasyon yöntemi.')
    start,end=interval(start,end)
    if output.exists(): raise ValueError('İzolasyon çıktı klasörü zaten mevcut.')
    stage('Kısa kaynak bölümü hazırlanıyor')
    pcm=clip(source,start,end,audio_index=audio_index)
    stage('İki ses birbirinden ayrılıyor')
    if runner is None:
        model=load_model(home)
        runner=lambda data:model_output(model,data)
    pair=postprocess_pair(pcm,runner(pcm),method)
    stage('Deneysel ayrı sesler kaydediliyor')
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.isolation-',dir=output.parent) as tmp:
        work=Path(tmp)/'result'; work.mkdir()
        for i,data in enumerate(pair,1):
            with wave.open(str(work/f'kanal-{i}.wav'),'wb') as wav:
                wav.setparams((1,2,RATE,0,'NONE','not compressed')); wav.writeframes(data)
        save(work/'source.json',dict(model=MODEL,revision=REVISION,source=str(source),
             start=start,end=start+len(pcm)/(2*RATE),requested_end=end,audio_index=audio_index,anonymous=True,experimental=True,method=method))
        work.rename(output)
    return output


def main():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest='action',required=True)
    for name in ('prepare','prepare-model'):
        p=sub.add_parser(name); p.add_argument('home',type=Path)
    p=sub.add_parser('run'); p.add_argument('home',type=Path); p.add_argument('source',type=Path)
    p.add_argument('start',type=float); p.add_argument('end',type=float); p.add_argument('output',type=Path); p.add_argument('--audio-index',type=int,default=0); p.add_argument('--method',choices=METHODS,default='raw')
    args=parser.parse_args()
    try:
        if args.action=='prepare': prepare(args.home)
        elif args.action=='prepare-model': prepare_model(args.home)
        else:
            os.environ['HF_HUB_OFFLINE']='1'
            os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
            if not ready(args.home): raise ValueError('Önce deneysel izolasyon modelini hazırlayın.')
            separate(args.source,args.start,args.end,args.output,args.home,audio_index=args.audio_index,method=args.method)
        return 0
    except KeyboardInterrupt: return 130
    except Exception as exc:
        print(f'HATA: Ses izolasyonu tamamlanamadı ({type(exc).__name__}). Orijinal ses korundu.',file=sys.stderr)
        return 1


if __name__=='__main__':
    sys.exit(main())

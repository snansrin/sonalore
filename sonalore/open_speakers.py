"""Account-free local anonymous speaker diarization, with checksum-verified public models."""
import hashlib
import math
import os
import subprocess
import sys
import tarfile
import tempfile
from importlib.metadata import version,PackageNotFoundError
from pathlib import Path
from urllib.request import Request,urlopen
from .privacy import data_home
from .progress import stage

MODEL='sherpa-local'
PACKAGE='sherpa-onnx==1.13.8'
RELEASE='https://github.com/k2-fsa/sherpa-onnx/releases/download/'
ARCHIVE='sherpa-onnx-pyannote-segmentation-3-0.tar.bz2'
EMBED='3dspeaker_speech_eres2net_base_sv_zh-cn_3dspeaker_16k.onnx'
ARCHIVE_SHA='24615ee884c897d9d2ba09bb4d30da6bb1b15e685065962db5b02e76e4996488'
SEG_SHA='220ad67ca923bef2fa91f2390c786097bf305bceb5e261d4af67b38e938e1079'
EMBED_SHA='f1ee61be04000b50392a63442e5dd9feaea7e81dddd494d3647cf1c3d88a1498'


def folder(home=None):
    return (home if home is not None else data_home())/'speaker-onnx-v1'


def package_ready():
    try: return version('sherpa-onnx')==PACKAGE.split('==')[1] and bool(version('numpy'))
    except PackageNotFoundError: return False


def ready(home=None):
    p=folder(home)
    try:
        return (package_ready() and (p/'ready').read_text()=='v1' and
                (p/'segmentation.onnx').stat().st_size==5992913 and (p/'embedding.onnx').stat().st_size==39593762)
    except OSError: return False


def signature(home=None):
    p=folder(home)
    return ['sherpa-v3-threshold080',PACKAGE,SEG_SHA,EMBED_SHA,
            [(x.name,x.stat().st_mtime_ns) for x in (p/'segmentation.onnx',p/'embedding.onnx') if x.is_file()]]


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()


def fetch(url,path,expected,max_size):
    h=hashlib.sha256(); size=0
    with urlopen(Request(url,headers={'User-Agent':'SonaLore'}),timeout=45) as response, path.open('wb') as out:
        if not response.geturl().startswith('https://'): raise ValueError('Güvensiz model bağlantısı.')
        while True:
            block=response.read(1024*1024)
            if not block: break
            size+=len(block)
            if size>max_size: raise ValueError('Model boyutu beklenenden büyük.')
            h.update(block); out.write(block)
    if h.hexdigest()!=expected: raise ValueError(f'Model doğrulama toplamı uyuşmadı. SHA256={h.hexdigest()} · bytes={size}')


def build(home=None,num_speakers=None,threshold=.8):
    import sherpa_onnx as so
    p=folder(home)
    cfg=so.OfflineSpeakerDiarizationConfig(
        segmentation=so.OfflineSpeakerSegmentationModelConfig(
            pyannote=so.OfflineSpeakerSegmentationPyannoteModelConfig(model=str(p/'segmentation.onnx'))),
        embedding=so.SpeakerEmbeddingExtractorConfig(model=str(p/'embedding.onnx')),
        clustering=so.FastClusteringConfig(num_clusters=num_speakers or -1,threshold=threshold),
        min_duration_on=.3,min_duration_off=.5)
    if not cfg.validate(): raise ValueError('Konuşmacı modeli yapılandırılamadı.')
    model=so.OfflineSpeakerDiarization(cfg)
    if model.sample_rate!=16000: raise ValueError('Konuşmacı modelinin örnekleme hızı uyuşmuyor.')
    return model


def voice_review(wav,turns,home=None):
    """Use the already installed embedding model for optional review only."""
    import sherpa_onnx as so
    from .voice_review import review_recording
    if not ready(home):
        raise ValueError('Yerel ses karşılaştırma modeli hazır değil.')
    config=so.SpeakerEmbeddingExtractorConfig(model=str(folder(home)/'embedding.onnx'),num_threads=1,provider='cpu')
    if not config.validate():
        raise ValueError('Ses karşılaştırma modeli yapılandırılamadı.')
    return review_recording(wav,turns,so.SpeakerEmbeddingExtractor(config))


def prepare(home=None):
    p=folder(home); p.mkdir(parents=True,exist_ok=True)
    (p/'ready').unlink(missing_ok=True)
    if not package_ready():
        stage('Yerel konuşmacı motoru kuruluyor')
        subprocess.run([sys.executable,'-m','pip','--disable-pip-version-check','--no-cache-dir','install',PACKAGE,'numpy>=1.26,<3'],check=True,
                       creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    with tempfile.TemporaryDirectory(dir=p) as d:
        tmp=Path(d)
        seg=p/'segmentation.onnx'; emb=p/'embedding.onnx'
        if not seg.is_file() or sha(seg)!=SEG_SHA:
            stage('Konuşma bölümleme modeli indiriliyor')
            archive=tmp/ARCHIVE
            fetch(RELEASE+'speaker-segmentation-models/'+ARCHIVE,archive,ARCHIVE_SHA,10_000_000)
            with tarfile.open(archive,'r:bz2') as tar:
                member=tar.getmember('sherpa-onnx-pyannote-segmentation-3-0/model.onnx')
                if not member.isfile() or member.size!=5992913: raise ValueError('Model arşivi geçersiz.')
                with tar.extractfile(member) as inp, (tmp/'seg.onnx').open('wb') as out: out.write(inp.read(5992914))
            if sha(tmp/'seg.onnx')!=SEG_SHA: raise ValueError('Model doğrulanamadı.')
            (tmp/'seg.onnx').replace(seg)
        if not emb.is_file() or sha(emb)!=EMBED_SHA:
            stage('Ses benzerliği modeli indiriliyor')
            fetch(RELEASE+'speaker-recongition-models/'+EMBED,tmp/'emb.onnx',EMBED_SHA,42_000_000)
            (tmp/'emb.onnx').replace(emb)
    stage('Yerel konuşmacı modeli sınanıyor')
    # Use a fresh interpreter after pip, not a module cached before installation.
    subprocess.run([sys.executable,'-m','sonalore.open_speakers','verify',str(p.parent)],check=True,
                   creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))


def verify(home):
    import numpy as np
    model=build(home)
    model.process(np.zeros(16000*5,dtype=np.float32))
    (folder(home)/'ready').write_text('v1')


def turns(model,samples):
    duration=len(samples)/16000
    result=model.process(samples).sort_by_start_time()
    labels={}; out=[]
    for item in result:
        first,last=float(item.start),float(item.end)
        if not math.isfinite(first) or not math.isfinite(last): continue
        first=max(0.,first); last=min(duration,last)
        if last<=first: continue
        if item.speaker not in labels: labels[item.speaker]=f'SPEAKER_{len(labels):02d}'
        out.append(dict(start=first,end=last,speaker=labels[item.speaker]))
    return out


if __name__=='__main__':
    try:
        home=Path(sys.argv[2]) if len(sys.argv)>2 else data_home()
        if sys.argv[1]=='verify': verify(home)
        else: prepare(home)
        print('Hesap gerektirmeyen yerel konuşmacı motoru hazır.',flush=True)
    except Exception as exc:
        print(f'HATA: Yerel konuşmacı kurulumu tamamlanamadı ({type(exc).__name__}: {exc})',file=sys.stderr)
        sys.exit(1)

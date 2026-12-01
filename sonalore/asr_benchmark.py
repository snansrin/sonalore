"""User-triggered local Whisper benchmark. No model download or transcript persistence."""
import argparse
import io
import math
import os
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path
from types import SimpleNamespace
from .core import Engine,load,save
from .hardware import MODELS,CPU_RAM_MB,RAM_RESERVE_MB,VRAM_MB,available_ram_mb,inspect_local
from .quality import compare,tokens
from .progress import check_cancel

MAX_BYTES=1024*1024
MAX_SECONDS=30
MAX_REFERENCE=32768
LANGUAGES=('tr','en','auto')
DEVICES={'cpu':'int8','cuda':'float16'}


def bounded_read(path,limit):
    with Path(path).open('rb') as stream:
        data=stream.read(limit+1)
    if len(data)>limit:
        raise ValueError('Test dosyası boyut sınırını aşıyor.')
    return data


def wav_seconds(data):
    if len(data)>MAX_BYTES:
        raise ValueError('WAV dosyası fazla büyük.')
    try:
        with wave.open(io.BytesIO(data),'rb') as stream:
            count=stream.getnframes()
            if ((stream.getnchannels(),stream.getsampwidth(),stream.getframerate())!=(1,2,16000)
                    or not 16000<=count<=MAX_SECONDS*16000 or len(stream.readframes(count))!=count*2):
                raise ValueError('1–30 sn, 16 kHz, mono, PCM16 WAV gerekli.')
    except (wave.Error,EOFError) as error:
        raise ValueError('Geçerli PCM WAV gerekli.') from error
    return count/16000


def reference_text(data):
    if len(data)>MAX_REFERENCE:
        raise ValueError('Referans metin en fazla 32 KiB olabilir.')
    text=data.decode('utf-8-sig')
    if not tokens(text):
        raise ValueError('Referans metinde kelime bulunamadı.')
    return text


def run_device(audio,model,device,language,reference=None,*,engine_factory=Engine,clock=time.perf_counter):
    if model not in MODELS or device not in DEVICES or language not in LANGUAGES:
        raise ValueError('Benchmark modeli, cihazı veya dili geçersiz.')
    duration=wav_seconds(bounded_read(audio,MAX_BYTES))
    ram=available_ram_mb()
    if ram is not None and ram<RAM_RESERVE_MB+CPU_RAM_MB[model]:
        raise ValueError('Tahmini boş RAM sınırı yetersiz.')
    if device=='cuda':
        state=inspect_local()
        if not state['cuda'] or state['vram']<VRAM_MB[model]:
            raise ValueError('CUDA veya tahmini boş VRAM yetersiz.')
    engine=engine_factory(SimpleNamespace(model=model,device=device,compute_type=DEVICES[device],
                         offline=True,no_model_download=True,language=language,vocabulary='',quality='standard'))
    runs=[]
    for _ in range(2):
        check_cancel()
        start=clock()
        data=engine.transcribe(audio,progress=False)
        elapsed=clock()-start
        if not math.isfinite(elapsed) or elapsed<=0:
            raise ValueError('Geçersiz ölçüm süresi.')
        transcript=' '.join(row['text'] for row in data['rows'])
        score=None if reference is None else compare(reference,transcript,turkish=language=='tr' or (language=='auto' and data.get('language')=='tr'))
        runs.append(dict(seconds=elapsed,wer=None if score is None else score['wer'],
                         cer=None if score is None else score['cer'],words=len(tokens(transcript,language=='tr'))))
    return dict(model=model,device=device,compute=DEVICES[device],audio_seconds=duration,runs=runs)


def checked_result(value,model,device,duration,with_reference):
    if not isinstance(value,dict) or (value.get('model'),value.get('device'),value.get('compute'))!=(model,device,DEVICES[device]) or value.get('audio_seconds')!=duration:
        raise ValueError('Benchmark sonucu eşleşmiyor.')
    rows=value.get('runs')
    if not isinstance(rows,list) or len(rows)!=2:
        raise ValueError('İki ölçüm turu gerekli.')
    for row in rows:
        if not isinstance(row,dict) or type(row.get('seconds')) not in (float,int) or not 0<row['seconds']<=240 or type(row.get('words')) is not int or not 0<=row['words']<=100000:
            raise ValueError('Geçersiz ölçüm.')
        for key in ('wer','cer'):
            score=row.get(key)
            if with_reference:
                if type(score) not in (int,float) or not math.isfinite(score) or not 0<=score<=100000:
                    raise ValueError('Geçersiz doğruluk ölçümü.')
            elif score is not None:
                raise ValueError('Referans olmadan doğruluk ölçülmez.')
    return dict(model=model,device=device,compute=DEVICES[device],audio_seconds=duration,
                runs=[{key:row[key] for key in ('seconds','wer','cer','words')} for row in rows])


def worker(audio,reference,model,devices,language,cancel,events,home=None):
    try:
        if cancel.is_set():
            return
        if model not in MODELS or language not in LANGUAGES or not devices or len(devices)>2 or len(set(devices))!=len(devices) or any(d not in DEVICES for d in devices):
            raise ValueError('Geçersiz benchmark ayarı.')
        raw=bounded_read(audio,MAX_BYTES)
        duration=wav_seconds(raw)
        ref=reference_text(bounded_read(reference,MAX_REFERENCE)) if reference else None
        completed=[]
        with tempfile.TemporaryDirectory(prefix='sonalore-asr-benchmark-') as tmp:
            folder=Path(tmp); clip=folder/'clip.wav'; clip.write_bytes(raw)
            ref_path=folder/'reference.txt'
            if ref is not None:
                ref_path.write_text(ref,encoding='utf-8')
            for device in devices:
                if cancel.is_set():
                    return
                events.put(('status',f'{device.upper()} / {DEVICES[device]} · iki tur çalışıyor…'))
                output=folder/'result.json'; output.unlink(missing_ok=True)
                stop=folder/'cancel'
                args=[sys.executable,'-m','sonalore.asr_benchmark',str(clip),model,device,language,str(output)]
                if ref is not None:
                    args+=['--reference',str(ref_path)]
                env=dict(os.environ,HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',
                         HF_HUB_DISABLE_TELEMETRY='1',SONALORE_CANCEL_FILE=str(stop),SONALORE_PROGRESS='0')
                with subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=env,
                                      creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as process:
                    deadline=time.monotonic()+240
                    while process.poll() is None:
                        if cancel.wait(.1) or time.monotonic()>deadline:
                            stop.touch()
                            try:
                                process.wait(timeout=3)
                            except subprocess.TimeoutExpired:
                                process.kill(); process.wait(timeout=3)
                            if cancel.is_set():
                                return
                            events.put(('error',device.upper()+': zaman aşımı.'))
                            break
                    else:
                        if process.returncode==0 and not cancel.is_set():
                            result=checked_result(load(output),model,device,duration,ref is not None)
                            completed.append(result)
                            events.put(('result',result))
                        elif not cancel.is_set():
                            events.put(('error',device.upper()+': ölçüm başarısız; yerel model, RAM ve CUDA ortamını kontrol edin.'))
                    stop.unlink(missing_ok=True)
        if home is not None and completed and not cancel.is_set():
            from .asr_benchmark_history import store_session
            try:
                store_session(home,dict(version=1,model=model,language=language,audio_seconds=duration,
                                      with_reference=ref is not None,requested=list(devices),results=completed))
                events.put(('history','Tamamlanan cihaz ölçümleri yerel geçmişe kaydedildi.'))
            except (OSError,ValueError,TypeError) as error:
                events.put(('history','Geçmişe kaydedilemedi: '+str(error)))
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as error:
        if not cancel.is_set():
            events.put(('error',str(error)))
    finally:
        events.put(('done',None))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('audio',type=Path)
    parser.add_argument('model',choices=MODELS)
    parser.add_argument('device',choices=tuple(DEVICES))
    parser.add_argument('language',choices=LANGUAGES)
    parser.add_argument('output',type=Path)
    parser.add_argument('--reference',type=Path)
    args=parser.parse_args()
    os.environ['HF_HUB_OFFLINE']='1'
    os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
    os.environ['TRANSFORMERS_OFFLINE']='1'
    reference=reference_text(bounded_read(args.reference,MAX_REFERENCE)) if args.reference else None
    save(args.output,run_device(args.audio,args.model,args.device,args.language,reference))

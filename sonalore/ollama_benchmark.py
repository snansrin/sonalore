"""Explicit two-pass, synthetic-only local text generation benchmark."""
import os
import subprocess
import sys
import tempfile
import time
import re
from pathlib import Path
from .core import load,save
from .model_setup import api
from .privacy import local_model_name,local_model_digest,check_model_info
from .performance import generation_measurement,counter
from .progress import check_cancel,wait_for_response
from .benchmark_history import hardware_snapshot,store_measurement,validate_measurement

VERSION=1
CONTEXT=2048
PREDICT=128
PROMPT=('Tamamen kurgusal bir kütüphane projesi düşün. '
        'Kitapları sınıflandırmak, rafları düzenlemek ve okuyucu kayıtlarını tutmak için '
        'bir çalışma planı yaz. Her maddeyi açıklayan en az on beş numaralı Türkçe madde oluştur. '
        'Başka bir kaynağa veya kişisel bilgiye ihtiyaç yok.')


def benchmark(model,request=api,*,release_after=False):
    if type(release_after) is not bool:
        raise ValueError('Bellek boşaltma tercihi geçersiz.')
    if not isinstance(model,str) or len(model)>120 or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._/:\-]*',model):
        raise ValueError('Yerel model adı geçersiz.')
    local_model_name(model)
    def call(endpoint,data=None,timeout=5):
        return wait_for_response(lambda:request(endpoint,data,timeout=timeout))
    digest=local_model_digest(call('/api/tags'),model)
    check_model_info(call('/api/show',{'model':model},15))
    hardware=hardware_snapshot()
    runs=[]
    for turn in range(2):
        check_cancel()
        start=time.perf_counter()
        payload=dict(model=model,prompt=PROMPT,stream=False,
                     options=dict(temperature=0,seed=42,num_ctx=CONTEXT,num_predict=PREDICT))
        if release_after and turn==1:
            payload['keep_alive']=0
        result=call('/api/generate',payload,120)
        elapsed=time.perf_counter()-start
        if not isinstance(result,dict) or result.get('done') is not True or result.get('error'):
            raise ValueError('Model benchmark yanıtı tamamlanmadı.')
        tokens,ns=generation_measurement(result)
        if not tokens or not ns:
            raise ValueError('Model geçerli üretim süresi bildirmedi.')
        runs.append(dict(tokens=tokens,generation_ns=ns,prompt_tokens=counter(result.get('prompt_eval_count')),
                         load_ns=counter(result.get('load_duration')),wall_seconds=elapsed))
    if local_model_digest(call('/api/tags'),model)!=digest:
        raise ValueError('Model sürümü test sırasında değişti.')
    return validate_measurement(dict(version=VERSION,model=model,digest=digest,context=CONTEXT,predict=PREDICT,runs=runs,hardware=hardware))


def token_rate(run):
    return run['tokens']*1e9/run['generation_ns']


def benchmark_worker(model,cancel,events,home=None,*,release_after=False):
    try:
        if cancel.is_set():
            return
        with tempfile.TemporaryDirectory(prefix='sonalore-benchmark-') as folder:
            root=Path(folder)
            output=root/'result.json'
            stop=root/'cancel'
            env=dict(os.environ,SONALORE_CANCEL_FILE=str(stop),SONALORE_PROGRESS='0')
            command=[sys.executable,'-m','sonalore.ollama_benchmark',model,str(output)]
            if release_after:
                command.append('--release-after')
            with subprocess.Popen(command,
                                  stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=env,
                                  creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as process:
                deadline=time.monotonic()+280
                while process.poll() is None:
                    if cancel.wait(.1) or time.monotonic()>deadline:
                        stop.touch()
                        try:
                            process.wait(timeout=3)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait(timeout=3)
                        if not cancel.is_set():
                            raise ValueError('Benchmark zaman aşımına uğradı.')
                        return
                if process.returncode!=0:
                    raise ValueError('Benchmark tamamlanamadı. Ollama, yüklü model ve sistem kaynaklarını kontrol edin.')
            if not cancel.is_set():
                result=validate_measurement(load(output))
                if result['model']!=model:
                    raise ValueError('Benchmark sonucu geçersiz.')
                if cancel.is_set():
                    return
                if home is not None:
                    try:
                        store_measurement(home,result)
                        result['history_status']='Yerel geçmişe kaydedildi.'
                    except (OSError,ValueError,TypeError) as error:
                        result['history_status']='Geçmişe yazılamadı: '+str(error)
                events.put(('result',result))
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as error:
        if not cancel.is_set():
            events.put(('error',str(error)))
    finally:
        events.put(('done',None))


if __name__=='__main__':
    save(Path(sys.argv[2]),benchmark(sys.argv[1],release_after=sys.argv[3:]==['--release-after']))

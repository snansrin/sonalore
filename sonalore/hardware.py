"""Conservative automatic ASR selection. Probe native libraries in a short-lived child."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

MODELS = ('tiny','base','small','medium','large-v3-turbo','large-v3')
VRAM_MB = {'tiny':1600,'base':2000,'small':3000,'medium':5000,'large-v3-turbo':7000,'large-v3':10000}


CPU_RAM_MB = {'tiny':700,'base':1000,'small':2000,'medium':4000,'large-v3-turbo':5500,'large-v3':7500}
RAM_RESERVE_MB = 1024


def available_ram_mb():
    """Available system RAM, not total installed memory. None means unknown."""
    try:
        if os.name=='nt':
            import ctypes
            class Memory(ctypes.Structure):
                _fields_=[('length',ctypes.c_uint32),('load',ctypes.c_uint32)]+[(name,ctypes.c_uint64) for name in ('total','available','page_total','page_available','virtual_total','virtual_available','extended')]
            status=Memory(); status.length=ctypes.sizeof(status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return status.available//(1024**2)
        elif sys.platform.startswith('linux'):
            for line in Path('/proc/meminfo').read_text().splitlines():
                if line.startswith('MemAvailable:'):
                    return int(line.split()[1])//1024
    except (OSError,AttributeError,ValueError,IndexError):
        pass
    return None


def free_vram_mb():
    """Conservative minimum free NVIDIA VRAM; None if not measured."""
    exe=shutil.which('nvidia-smi')
    if not exe:
        return None
    try:
        result=subprocess.run([exe,'--query-gpu=memory.free','--format=csv,noheader,nounits'],
            capture_output=True,text=True,check=True,timeout=4,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        values=[int(line.strip()) for line in result.stdout.splitlines() if line.strip()]
        if values and min(values)>=0:
            return min(values)
    except (OSError,ValueError,subprocess.SubprocessError):
        pass
    return None


def check_load_memory(model,device,compute):
    """Check only known model/compute combinations before loading, not cache hits."""
    if model not in MODELS:
        return
    if device=='cpu' and compute=='int8':
        available=available_ram_mb()
        required=CPU_RAM_MB[model]+RAM_RESERVE_MB
        label='RAM'
    elif device=='cuda' and compute=='float16':
        available=free_vram_mb()
        required=VRAM_MB[model]
        label='VRAM'
    else:
        return
    if available is not None and available<required:
        message=(f'{model}: boş {label} {available} MiB; tahmini güvenlik sınırı {required} MiB. '
                 'Diğer uygulamaları kapatın veya daha küçük bir model seçin.')
        if device=='cuda':
            from .runtime import CUDAUnavailable
            raise CUDAUnavailable(message)
        raise ValueError(message)


def choose(cached, cuda=False, vram=0, quality='standard', offline=False, ram_available=None):
    cached = set(cached) & set(MODELS)
    order = ('large-v3','large-v3-turbo','medium','small','base','tiny') if quality=='precision' else (
        ('small','base','tiny','large-v3-turbo','medium','large-v3') if quality=='fast' else
        ('large-v3-turbo','large-v3','medium','small','base','tiny'))
    if cuda:
        for model in order:
            if model in cached and vram >= VRAM_MB[model]:
                return dict(model=model,device='cuda',compute='float16',cached=True)
    cpu_order = ('base','tiny','small','medium','large-v3-turbo','large-v3') if quality=='fast' else (
        ('medium','small','base','tiny','large-v3','large-v3-turbo') if quality=='precision' else
        ('small','base','tiny','medium','large-v3-turbo','large-v3'))
    budget=None if ram_available is None else max(0,ram_available-RAM_RESERVE_MB)
    for model in cpu_order:
        if model in cached and (budget is None or CPU_RAM_MB[model]<=budget):
            return dict(model=model,device='cpu',compute='int8',cached=True)
    if offline and cached and budget is not None:
        raise ValueError('Boş RAM, yerel CPU modelleri için ayrılan tahmini güvenlik sınırının altında. Diğer uygulamaları kapatıp yeniden deneyin.')
    if offline:
        raise ValueError('Otomatik seçim için indirilmiş bir Whisper modeli bulunamadı. İlk model indirmesine izin verin veya yerel modeli seçin.')
    for model in ('small','base','tiny'):
        if budget is None or CPU_RAM_MB[model]<=budget:
            return dict(model=model,device='cpu',compute='int8',cached=False)
    raise ValueError('Boş RAM otomatik CPU model seçimi için yetersiz. Diğer uygulamaları kapatıp yeniden deneyin.')


def inspect_local():
    cached=[]
    try:
        from faster_whisper.utils import download_model
        for name in MODELS:
            try:
                path=Path(download_model(name,local_files_only=True))
                if all((path/f).is_file() and (path/f).stat().st_size>0 for f in ('model.bin','config.json','tokenizer.json')):
                    cached.append(name)
            except Exception:
                continue
    except (ImportError,OSError):
        pass
    vram=0; cuda=False
    exe=shutil.which('nvidia-smi')
    if exe:
        try:
            result=subprocess.run([exe,'--query-gpu=memory.free','--format=csv,noheader,nounits'],
                capture_output=True,text=True,check=True,timeout=4,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            values=[int(line.strip()) for line in result.stdout.splitlines() if line.strip()]
            vram=min(values,default=0)
            if vram:
                from .runtime import check_cuda
                check_cuda('float16')
                cuda=True
        except Exception:
            cuda=False
    return dict(cached=cached,cuda=cuda,vram=vram,ram_available=available_ram_mb())


def probe():
    try:
        result=subprocess.run([sys.executable,'-m','sonalore.hardware'],capture_output=True,text=True,
            encoding='utf-8',errors='replace',timeout=18,check=True,
            env=dict(os.environ,HF_HUB_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',PYTHONIOENCODING='utf-8'),
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        data=json.loads(result.stdout.strip().splitlines()[-1])
        if not isinstance(data,dict) or not isinstance(data.get('cached'),list):
            raise ValueError('invalid hardware result')
        result=dict(cached=[m for m in data['cached'] if isinstance(m,str) and m in MODELS],
                    cuda=data.get('cuda') is True,vram=max(0,int(data.get('vram',0))))
        ram=data.get('ram_available')
        if type(ram) is int and ram>=0:
            result['ram_available']=ram
        return result
    except (OSError,ValueError,TypeError,IndexError,subprocess.SubprocessError):
        return dict(cached=[],cuda=False,vram=0)


def resolved_command(args, data):
    result=list(args)
    if not isinstance(data,dict): return result
    model,device,compute=data.get('model'),data.get('device'),data.get('compute')
    if model not in MODELS or (device,compute) not in (('cpu','int8'),('cuda','float16')):
        return result
    try:
        position=result.index('--model')+1
        if result[position]!='auto': return result
        result[position]=model
        result[result.index('--device')+1]=device
        result[result.index('--compute-type')+1]=compute
    except (ValueError,IndexError):
        return list(args)
    return result


if __name__=='__main__':
    print(json.dumps(inspect_local()))

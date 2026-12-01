"""Bounded local history of successful synthetic benchmark measurements."""
import math
import os
import platform
import re
from datetime import datetime,timezone
from pathlib import Path
from uuid import uuid4
from .core import load,save
from .storage import is_link,memory_status
from .privacy import local_model_name

MAX_HISTORY=200
MAX_BYTES=8192
FILENAME=re.compile(r'[0-9a-f]{32}\.json\Z')
DIRECTORY='benchmark-history'


def hardware_snapshot():
    ram=memory_status()
    return dict(system=platform.system()[:40],architecture=platform.machine()[:80],
                logical_cpus=os.cpu_count(),ram_total=ram.get('total'),
                ram_available=ram.get('available'))


def validate_measurement(result):
    if not isinstance(result,dict) or result.get('version')!=1 or result.get('context')!=2048 or result.get('predict')!=128:
        raise ValueError('Bilinmeyen benchmark biçimi.')
    model,digest=result.get('model'),result.get('digest')
    if not isinstance(model,str) or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._/:\-]{0,119}',model):
        raise ValueError('Model adı geçersiz.')
    local_model_name(model)
    if not isinstance(digest,str) or not 1<=len(digest)<=160 or not digest.isprintable():
        raise ValueError('Model sürümü geçersiz.')
    runs=result.get('runs')
    if not isinstance(runs,list) or len(runs)!=2:
        raise ValueError('İki tamamlanmış ölçüm gerekli.')
    checked=[]
    for run in runs:
        if not isinstance(run,dict):
            raise ValueError('Ölçüm geçersiz.')
        clean={}
        for field in ('tokens','generation_ns','prompt_tokens','load_ns'):
            value=run.get(field)
            if type(value) is not int or not 0<=value<=10**18:
                raise ValueError('Ölçüm sayacı geçersiz.')
            clean[field]=value
        wall=run.get('wall_seconds')
        if (not clean['tokens'] or not clean['generation_ns'] or type(wall) not in (int,float)
                or not math.isfinite(wall) or not 0<wall<=360):
            raise ValueError('Ölçüm süresi geçersiz.')
        clean['wall_seconds']=wall
        checked.append(clean)
    hardware=result.get('hardware')
    if not isinstance(hardware,dict):
        raise ValueError('Donanım bilgisi eksik.')
    clean_hw={}
    for field in ('system','architecture'):
        value=hardware.get(field)
        if not isinstance(value,str) or len(value)>80 or (value and not value.isprintable()):
            raise ValueError('Donanım bilgisi geçersiz.')
        clean_hw[field]=value
    for field in ('logical_cpus','ram_total','ram_available'):
        value=hardware.get(field)
        if value is not None and (type(value) is not int or not 0<=value<=10**18):
            raise ValueError('Donanım sayacı geçersiz.')
        clean_hw[field]=value
    return dict(version=1,model=model,digest=digest,context=2048,predict=128,runs=checked,hardware=clean_hw)


def history_files(home):
    folder=Path(home)/DIRECTORY
    if not folder.exists() and not folder.is_symlink():
        return []
    if is_link(folder) or not folder.is_dir():
        raise ValueError('Benchmark geçmişi klasörü geçersiz.')
    paths=[]
    for path in folder.iterdir():
        if FILENAME.fullmatch(path.name):
            paths.append(path)
            if len(paths)>MAX_HISTORY:
                raise ValueError('Benchmark geçmişi sınırı aşıldı.')
    return paths


def store_measurement(home,result):
    measurement=validate_measurement(result)
    if len(history_files(home))>=MAX_HISTORY:
        raise ValueError('Benchmark geçmişi dolu (200 ölçüm çifti).')
    folder=Path(home)/DIRECTORY
    folder.mkdir(parents=True,exist_ok=True)
    if is_link(folder):
        raise ValueError('Benchmark geçmişi klasörü geçersiz.')
    entry=dict(measurement,recorded_at=datetime.now(timezone.utc).isoformat(timespec='seconds'))
    path=folder/(uuid4().hex+'.json')
    save(path,entry)
    return entry


def read_history(home):
    entries=[]
    invalid=0
    for path in history_files(home):
        try:
            if is_link(path) or not path.is_file() or path.stat().st_size>MAX_BYTES:
                raise ValueError('Geçersiz dosya.')
            raw=load(path)
            entry=validate_measurement(raw)
            timestamp=datetime.fromisoformat(raw['recorded_at'])
            if timestamp.utcoffset() is None:
                raise ValueError('Saat dilimi eksik.')
            entries.append(dict(entry,recorded_at=timestamp.astimezone(timezone.utc).isoformat()))
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            invalid+=1
    return sorted(entries,key=lambda e:e['recorded_at'],reverse=True),invalid

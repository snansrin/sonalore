"""Private review helpers: playback, task state, evidence retrieval and hardware advice."""
import re
import shutil
import subprocess
import os
from pathlib import Path
from .core import load, save, key


def playback_command(path, start=0, duration=None):
    path = Path(path).resolve(strict=True)
    if not path.is_file():
        raise ValueError('Ses dosyası bulunamadı.')
    executable = shutil.which('ffplay')
    if not executable:
        raise ValueError('FFplay bulunamadı. FFmpeg paketinin PATH ayarını kontrol edin.')
    cmd = [executable, '-hide_banner', '-loglevel', 'error', '-autoexit', '-nodisp', '-protocol_whitelist', 'file,pipe,crypto', '-ss', str(max(0,float(start)))]
    if duration is not None:
        cmd += ['-t', str(max(.1, float(duration)))]
    return cmd + [str(path)]


def evidence_search(rows, question, limit=12):
    terms = set(re.findall(r'\w+', question.casefold())) - {'ve','bu','ne','bir','ile','mi','mı','da','de','nasıl','hangi','hakkında','the','what','is','a','to'}
    scored = [(len(terms & set(re.findall(r'\w+', (r['speaker']+' '+r['text']).casefold()))), i, r) for i,r in enumerate(rows)]
    hits = sorted((x for x in scored if x[0]), key=lambda x:(-x[0],x[1]))[:limit]
    return [r for _,_,r in sorted(hits,key=lambda x:x[1])]


def task_id(note):
    return key([note.get('refs',[]), note['text']])[:20]


def task_states(directory):
    try: return load(directory/'task-status.json')
    except (OSError, ValueError): return {}


def set_task(directory, note, state):
    if state not in ('Açık','Devam ediyor','Tamamlandı'):
        raise ValueError('Geçersiz görev durumu.')
    states = task_states(directory); states[task_id(note)] = state
    save(directory/'task-status.json', states)


def recommended_model():
    # Conservative advice based on available VRAM only; no CUDA inference test.
    exe = shutil.which('nvidia-smi')
    if exe:
        try:
            r = subprocess.run([exe,'--query-gpu=memory.free','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=4,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            mb = int(r.stdout.splitlines()[0].strip())
            if mb >= 10000: return 'large-v3','cuda','Yüksek doğruluk için öneri; CUDA uyumu ayrıca doğrulanmalı.'
            if mb >= 6500: return 'large-v3-turbo','cuda','GPU önerisi; CUDA uyumu ayrıca doğrulanmalı.'
        except (OSError, ValueError, IndexError, subprocess.SubprocessError): pass
    return 'small','cpu','Güvenli CPU başlangıcı; daha yüksek kalite için medium veya large-v3 seçilebilir.'

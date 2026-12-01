"""Private review helpers: playback, task state, evidence retrieval and hardware advice."""
import csv
import io
import re
import math
import shutil
import subprocess
import os
from pathlib import Path
from .core import load, save, key
from .media_clock import audio_selector, track_index


def verify_playback_source(path, signature):
    """Reject files replaced since analysis when a stored signature is available."""
    if signature is None:
        return
    current = Path(path).stat()
    if signature != [current.st_size, current.st_mtime_ns, current.st_ino]:
        raise ValueError('Kaynak dosya analizden sonra değişti. Doğru sesi dinlemek için kaydı yeniden analiz edin.')


def playback_start(value, duration=None):
    """Parse an explicit source time, not an estimated running clock."""
    if not isinstance(value, str) or len(value) > 16:
        raise ValueError('Başlangıç zamanı geçersiz.')
    parts = value.strip().split(':')
    if len(parts) not in (2, 3) or any(not re.fullmatch(r'[0-9]{1,6}', p) for p in parts):
        raise ValueError('Başlangıç zamanını dk:sn veya sa:dk:sn olarak yazın.')
    numbers = [int(p) for p in parts]
    if numbers[-1] >= 60 or (len(numbers) == 3 and numbers[-2] >= 60):
        raise ValueError('Dakika ve saniye alanlarını kontrol edin.')
    seconds = sum(n * 60 ** i for i, n in enumerate(reversed(numbers)))
    if isinstance(duration, (int, float)) and math.isfinite(duration) and duration > 0 and seconds >= duration:
        raise ValueError('Başlangıç zamanı kayıt süresinin dışında.')
    return seconds


def recording_playback_source(data):
    """Resolve a single report's exact media and audio ordinal before play."""
    if not isinstance(data, dict) or not isinstance(data.get('source'), str) or not data['source'].strip():
        raise ValueError('Orijinal ses dosyası bulunamadı; kaynağı yeniden bağlayın.')
    source = Path(data['source'])
    if not source.is_file():
        raise ValueError('Orijinal ses dosyası bulunamadı; kaynağı yeniden bağlayın.')
    verify_playback_source(source, data.get('source_signature'))
    return source, track_index(data)


def playback_command(path, start=0, duration=None, *, speed=1.0, volume=80, audio_index=0):
    speed, volume = float(speed), float(volume)
    if not math.isfinite(speed) or not .75 <= speed <= 2 or not math.isfinite(volume) or not 0 <= volume <= 100:
        raise ValueError('Oynatma hızı veya ses düzeyi geçersiz.')
    if not math.isfinite(float(start)) or (duration is not None and not math.isfinite(float(duration))):
        raise ValueError('Oynatma zaman aralığı geçersiz.')
    path = Path(path).resolve(strict=True)
    if not path.is_file():
        raise ValueError('Ses dosyası bulunamadı.')
    executable = shutil.which('ffplay')
    if not executable:
        raise ValueError('FFplay bulunamadı. FFmpeg paketinin PATH ayarını kontrol edin.')
    cmd = [executable, '-hide_banner', '-loglevel', 'error', '-autoexit', '-nodisp', '-protocol_whitelist', 'file,pipe,crypto', '-ss', str(max(0,float(start)))]
    if duration is not None:
        cmd += ['-t', str(max(.1, float(duration)))]
    cmd += ['-volume', str(round(volume)), '-vn', '-ast', audio_selector(audio_index)]
    if speed != 1.0: cmd += ['-af', f'atempo={speed:g}']
    return cmd + [str(path)]


def citation_sources(data):
    """Map each evidence ID to its original row and media file."""
    originals = {item['prefix']: item['source'] for item in data.get('sources', [])}
    return {row['id']: (row, data.get('source') or originals.get(row['id'].partition('-')[0] + '-'))
            for row in data['rows']}


def filter_citation_ids(citations, query='', speaker=None):
    """Filter all evidence IDs, preserving their report order and exact identity."""
    def fold(value):
        return str(value or '').casefold().replace('\u0307','').replace('ı','i')
    terms=fold(query).split()
    result=[]
    for ident,(row,_) in citations.items():
        label=str(row.get('speaker') or 'UNKNOWN')
        if speaker is not None and label!=speaker:
            continue
        haystack=fold(ident)+' '+fold(label)+' '+fold(row.get('text'))
        if all(term in haystack for term in terms):
            result.append(ident)
    return tuple(result)


def bookmarks(directory):
    try:
        stored = load(directory/'bookmarks.json')
    except FileNotFoundError:
        return {}
    if not isinstance(stored, dict):
        raise ValueError('İşaretler dosyası okunamadı.')
    return stored


def bookmark_key(row):
    return key([row['id'], float(row['start']), float(row['end'])])


def bookmark_for(stored, row):
    marker = stored.get(bookmark_key(row))
    return marker.get('note') if isinstance(marker, dict) else None


def set_bookmark(directory, row, note):
    stored = bookmarks(directory)
    identity = bookmark_key(row)
    if note is None:
        stored.pop(identity, None)
    else:
        text = note.strip()
        if not text or len(text) > 160 or not text.isprintable():
            raise ValueError('İşaret notu tek satırda 1–160 karakter olmalı.')
        stored[identity] = dict(id=row['id'], start=row['start'], end=row['end'], note=text)
    save(directory/'bookmarks.json', stored)
    return stored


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


def tasks_csv(directory):
    sections = load(directory/'notes.json')['sections']
    from .accepted_tasks import task_sections
    try:
        sections = task_sections(directory,load(directory/'transcript.json')['rows'],sections)
    except (OSError,ValueError,KeyError,TypeError):
        pass
    states = task_states(directory)
    output = io.StringIO(newline='')
    writer = csv.writer(output)
    writer.writerow(('Tür', 'Metin', 'Sorumlu', 'Tarih', 'Durum', 'Kaynak bölümleri'))

    def cell(value):
        text = str(value) if value is not None else ''
        if text.startswith(('\t', '\r', '\n')) or text.lstrip().startswith(('=', '+', '-', '@', '＝', '＋', '－', '＠')):
            return "'" + text
        return text

    for category, label in (('actions', 'Görev'), ('projects', 'Proje')):
        for note in sections.get(category, []):
            refs = ', '.join(note.get('refs', ()))
            row = (label, note['text'], note.get('owner'), note.get('due'),
                   states.get(task_id(note), 'Açık'), refs)
            writer.writerow(map(cell, row))
    return '\ufeff' + output.getvalue()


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

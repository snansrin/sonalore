"""Local, source- and audio-track-specific waveform time markers."""
import math
from pathlib import Path

from .core import key, load, save
from .review import verify_playback_source

MAX_MARKS = 500


def marker_file(home, source, signature, audio_index):
    verify_playback_source(source, signature)
    return Path(home)/'waveform-marks'/(key([str(Path(source).resolve()), signature, audio_index])+'.json')


def read_markers(path):
    try:
        if path.stat().st_size > 256000:
            raise ValueError('İşaret dosyası çok büyük.')
        rows = load(path)
    except FileNotFoundError:
        return []
    if not isinstance(rows, list) or len(rows) > MAX_MARKS:
        raise ValueError('İşaret dosyası geçersiz.')
    seen = set()
    for row in rows:
        if (not isinstance(row, dict) or type(row.get('ms')) is not int
                or row['ms'] < 0 or row['ms'] in seen
                or not isinstance(row.get('note'), str) or not row['note'].isprintable()
                or not 1 <= len(row['note']) <= 160):
            raise ValueError('İşaret dosyası geçersiz.')
        seen.add(row['ms'])
    return sorted(rows, key=lambda row: row['ms'])


def set_marker(path, seconds, note):
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError('Geçersiz işaret zamanı.')
    ms = round(seconds*1000)
    rows = read_markers(path)
    rows = [row for row in rows if row['ms'] != ms]
    if note is not None:
        note = note.strip()
        if not 1 <= len(note) <= 160 or not note.isprintable():
            raise ValueError('Not tek satırda 1–160 karakter olmalı.')
        if len(rows) >= MAX_MARKS:
            raise ValueError('En fazla 500 işaret saklanabilir.')
        rows.append(dict(ms=ms, note=note))
    rows.sort(key=lambda row: row['ms'])
    save(path, rows)
    return rows

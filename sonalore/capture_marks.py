"""Capture-time bookmarks saved separately until the audio is finalized."""
from pathlib import Path
from .waveform_marks import read_markers,set_marker,marker_file
from .core import save


def capture_mark_path(source):
    return Path(source).parent/'capture-marks.json'


def add_capture_mark(source,seconds,note):
    return set_marker(capture_mark_path(source),seconds,note)


def publish_capture_marks(home,source):
    """Merge into the normal source/track marker store without replacing edited notes."""
    source=Path(source)
    rows=read_markers(capture_mark_path(source))
    if not rows:
        return 0
    stat=source.stat()
    target=marker_file(home,source,[stat.st_size,stat.st_mtime_ns,stat.st_ino],0)
    existing=read_markers(target)
    from .waveform_marks import MAX_MARKS
    merged={row['ms']:row for row in rows}
    merged.update({row['ms']:row for row in existing})
    if len(merged)>MAX_MARKS:
        raise ValueError('İşaret sınırı aşıldı; kayıt işaretleri ayrı dosyada korundu.')
    save(target,sorted(merged.values(),key=lambda row:row['ms']))
    return len(rows)


def visible_capture_marks(rows,seconds,width,window=6):
    return [(width*(1-(seconds-row['ms']/1000)/window),row)
            for row in rows if max(0,seconds-window)<=row['ms']/1000<=seconds]

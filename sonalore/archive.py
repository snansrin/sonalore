"""Local archive metadata and reversible moves of generated reports."""
import re
import sys
import tempfile
from contextlib import suppress
from pathlib import Path

from .core import load, save

TRASH = '.trash'
TITLE = 'archive-title.json'


def report_roots(home):
    roots = [home/'reports']
    if sys.platform == 'win32':
        roots.append(home.with_name('SonaLore')/'reports')
    return roots


def report_folder(path):
    # A symlink or junction is not an archive-owned report folder.
    return path.is_dir() and path.resolve() == path.parent.resolve()/path.name and (path/'report.html').is_file()


def report_index(home, *, trashed=False):
    pattern = f'{TRASH}/report-*/*' if trashed else '*'
    reports = {p for root in report_roots(home) for p in root.glob(pattern)
               if p.name != TRASH and report_folder(p) and p.resolve() == root.resolve()/p.relative_to(root)}
    return sorted(reports, key=lambda p: (p.parent if trashed else p/'report.html').stat().st_mtime, reverse=True)


def archive_title(directory):
    try:
        title = load(directory/TITLE)
        if isinstance(title, str) and title.strip() and title.isprintable():
            return title.strip()
    except (OSError, ValueError):
        pass
    return re.sub(r'-[0-9a-f]{12}-[0-9a-f]{8}$', '', directory.name)


def check_report(home, directory):
    if directory.name == TRASH or directory.parent not in report_roots(home) or not report_folder(directory):
        raise ValueError('Arşivdeki rapor bulunamadı.')


def set_title(home, directory, value):
    check_report(home, directory)
    title = value.strip()
    if not title or len(title) > 120 or not title.isprintable():
        raise ValueError('Başlık tek satırda 1–120 karakter olmalı.')
    save(directory/TITLE, title)


def move_to_trash(home, directory):
    check_report(home, directory)
    trash = directory.parent/TRASH
    if trash.resolve() != directory.parent.resolve()/TRASH:
        raise ValueError('Çöp kutusu arşivin dışında.')
    trash.mkdir(exist_ok=True)
    slot = Path(tempfile.mkdtemp(prefix='report-', dir=trash))
    try:
        target=directory.rename(slot/directory.name)
        # The semantic cache is disposable; remove it as soon as a source is trashed.
        with suppress(OSError): (home/'memory-vectors.json').unlink(missing_ok=True)
        return target
    except OSError:
        with suppress(OSError):
            slot.rmdir()
        raise


def restore(home, directory):
    slot = directory.parent
    trash = slot.parent
    root = trash.parent
    expected = root.resolve()/TRASH/slot.name/directory.name
    if (root not in report_roots(home) or trash.name != TRASH or not slot.name.startswith('report-')
            or directory.resolve() != expected or not report_folder(directory)):
        raise ValueError('Çöp kutusundaki rapor bulunamadı.')
    target = root/directory.name
    if target.exists() or target.is_symlink():
        raise FileExistsError('Arşivde bu raporun başka bir kopyası var. Geri yüklemek için önce arşivdeki kopyayı çöp kutusuna taşıyın.')
    directory.rename(target)
    with suppress(OSError):
        slot.rmdir()
    return target

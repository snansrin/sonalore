"""Storage accounting and bounded disposable analysis cache.

No models, recordings, reports, revisions or shared caches are deleted.
Sizes are logical bytes; filesystem compression/deduplication may differ.
"""
import os
import re
import stat
import shutil
import subprocess
import sys
from pathlib import Path

from .privacy import data_home

CACHE_LIMIT = 2 * 1024**3
NAMESPACES = ('asr', 'diarization', 'notes', 'translation', 'targeted-review')
HASH_FILE = re.compile(r'[0-9a-f]{64}\.json\Z')


def is_link(path):
    if path.is_symlink():
        return True
    try:
        info = path.lstat()
        return bool(getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400))
    except OSError:
        return True


def size_tree(root):
    root = Path(root)
    if not root.exists() or is_link(root):
        return 0
    total = 0
    seen = set()
    pending = [root]
    while pending:
        item = pending.pop()
        try:
            info = item.lstat()
            if is_link(item):
                continue
            if stat.S_ISDIR(info.st_mode):
                pending.extend(item.iterdir())
            elif stat.S_ISREG(info.st_mode):
                identity = (info.st_dev, info.st_ino)
                if not info.st_ino or identity not in seen:
                    total += info.st_size
                    if info.st_ino:
                        seen.add(identity)
        except OSError:
            continue
    return total


def memory_status():
    """Physical RAM in bytes, where the OS exposes it without another dependency."""
    if os.name == 'nt':
        import ctypes
        class Memory(ctypes.Structure):
            _fields_ = [('length', ctypes.c_uint32), ('load', ctypes.c_uint32)] + [
                (name, ctypes.c_uint64) for name in ('total', 'available', 'page_total', 'page_available',
                                                     'virtual_total', 'virtual_available', 'extended')]
        result = Memory()
        result.length = ctypes.sizeof(result)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(result)):
            return {'total': result.total, 'available': result.available}
    else:
        try:
            values = {}
            for line in Path('/proc/meminfo').read_text(encoding='ascii').splitlines():
                if line.startswith(('MemTotal:', 'MemAvailable:')):
                    name, value = line.split(':', 1)
                    values[name] = int(value.split()[0]) * 1024
            return {'total': values.get('MemTotal'), 'available': values.get('MemAvailable')}
        except (OSError, ValueError):
            pass
    return {'total': None, 'available': None}


def pip_cache_path():
    """Report the real shared pip cache without modifying it."""
    def pip(*args):
        return subprocess.run([sys.executable, '-m', 'pip', '--disable-pip-version-check', *args],
                              capture_output=True, text=True, timeout=8,
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    try:
        result = pip('cache', 'dir')
        if result.returncode == 0:
            path = Path(result.stdout.strip())
            return path if path.is_absolute() else None
        if 'cache is disabled' not in result.stderr:
            return None
        # Disabling future writes leaves existing wheels on disk. Respect
        # explicit pip paths before looking for the platform's existing cache.
        location = os.environ.get('PIP_CACHE_DIR')
        for key in ('cache.cache-dir', 'global.cache-dir'):
            if location:
                break
            setting = pip('config', 'get', key)
            if setting.returncode == 0:
                location = setting.stdout.strip()
        if location:
            path = Path(location).expanduser()
        elif os.name == 'nt':
            path = Path(os.environ.get('LOCALAPPDATA') or Path.home()/'AppData'/'Local')/'pip'/'Cache'
        elif sys.platform == 'darwin':
            path = Path.home()/'Library'/'Caches'/'pip'
        else:
            path = Path(os.environ.get('XDG_CACHE_HOME') or Path.home()/'.cache')/'pip'
        if not path.is_dir():
            return None
        return path if path.is_absolute() else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def inventory(home=None):
    home = Path(home or data_home())
    hf = Path(os.environ.get('HF_HUB_CACHE') or os.environ.get('HUGGINGFACE_HUB_CACHE') or
              Path(os.environ.get('HF_HOME') or Path(os.environ.get('XDG_CACHE_HOME') or Path.home()/'.cache')/'huggingface')/'hub')
    ollama = Path(os.environ.get('OLLAMA_MODELS') or Path.home()/'.ollama'/'models')
    app_root = home.with_name('SonaLoreApp' if os.name == 'nt' else 'sonalore-app')
    roots = {
        'installed_runtime': app_root,
        'reports': home/'reports', 'recordings': home/'recordings',
        'cache': home/'cache', 'memory_index': home/'memory-vectors.json',
        'speaker_models': home/'speaker-onnx-v1', 'isolation_models': home/'separation-models',
        'isolation_runtime': home/'separation-env', 'logs': home/'logs',
        'shared_huggingface': hf, 'shared_ollama': ollama,
    }
    legacy = home.with_name('SonaLore') if os.name == 'nt' else None
    if legacy is not None and (legacy/'.git').exists():
        roots['legacy_checkout'] = legacy/'.git'
        roots['legacy_runtime'] = legacy/'.venv'
    runtime = Path(sys.prefix)
    if runtime != Path(sys.base_prefix) and runtime != app_root/'runtime' and runtime != (legacy/'.venv' if legacy else None):
        roots['active_runtime'] = runtime
    pip_cache = pip_cache_path()
    if pip_cache is not None:
        roots['shared_pip_cache'] = pip_cache
    nearest = home
    while not nearest.exists() and nearest != nearest.parent:
        nearest = nearest.parent
    disk = shutil.disk_usage(nearest)
    return {'data_home': str(home), 'disk_free': disk.free, 'disk_total': disk.total,
            'cache_limit': CACHE_LIMIT, 'data_bytes': size_tree(home), 'ram': memory_status(),
            'categories': {k: {'path': str(p), 'bytes': size_tree(p)} for k,p in roots.items()}}


def cache_entries(home):
    home = Path(home)
    root = home/'cache'
    if is_link(home) or is_link(root) or not root.is_dir():
        return []
    entries = []
    for namespace in NAMESPACES:
        folder = root/namespace
        if not folder.is_dir() or is_link(folder):
            continue
        for path in folder.iterdir():
            if not HASH_FILE.fullmatch(path.name) or is_link(path):
                continue
            try:
                info = path.lstat()
                if stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                    entries.append((path, info))
            except OSError:
                continue
    return entries


def prune_cache(home, limit=CACHE_LIMIT, *, dry_run=True, preserve=None):
    """Remove only recognized cache entries, least recently accessed first.

    A hit refreshes mtime. Concurrent readers can recompute missing entries.
    If a file changed after the scan, skip it.
    """
    entries = cache_entries(home)
    total = sum(info.st_size for _,info in entries)
    remaining = total
    removed = 0
    count = 0
    for path, info in sorted(entries, key=lambda entry: (entry[1].st_mtime_ns, str(entry[0]))):
        if remaining <= max(0, limit):
            break
        if preserve is not None and path == Path(preserve):
            continue
        try:
            if is_link(path.parent) or is_link(path.parent.parent) or is_link(path):
                continue
            current = path.lstat()
            if (current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns, current.st_nlink) != (
                    info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_nlink):
                continue
            if not dry_run:
                path.unlink()
        except OSError:
            continue
        remaining -= info.st_size
        removed += info.st_size
        count += 1
    return dict(dry_run=dry_run, before_bytes=total, after_bytes=remaining, reclaimable_bytes=removed, files=count)


def clear_memory_index(home, *, dry_run=True):
    home = Path(home)
    path = home/'memory-vectors.json'
    if is_link(home) or is_link(path):
        return 0
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            return 0
        if not dry_run:
            path.unlink()
        return info.st_size
    except OSError:
        return 0


def maintain_default_cache(root, path=None):
    if Path(root) != data_home()/'cache':
        return
    try:
        prune_cache(data_home(), dry_run=False)
    except OSError:
        pass

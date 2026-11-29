"""One-install launcher: safe fast-forward updates, then reuse the environment."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from contextlib import contextmanager

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = 'https://github.com/snansrin/sonalore.git'


def hidden_flags():
    return getattr(subprocess, 'CREATE_NO_WINDOW', 0) if os.environ.get('SONALORE_WINDOWED') == '1' else 0


def git(root, *args, timeout=15):
    return subprocess.run(['git', '-C', str(root), *args], text=True,
                          capture_output=True, timeout=timeout, creationflags=hidden_flags(),
                          env={**os.environ, 'GIT_TERMINAL_PROMPT': '0', 'GCM_INTERACTIVE': 'Never'})


def update(root, origin=ORIGIN):
    """Only update a clean main checkout of the official remote."""
    try:
        def read(*args):
            result = git(root, *args)
            result.check_returncode()
            return result.stdout.strip()
        if read('remote', 'get-url', 'origin') != origin or read('branch', '--show-current') != 'main':
            return 'Güncelleme atlandı: resmi main checkout değil.'
        if read('status', '--porcelain', '--untracked-files=no'):
            return 'Güncelleme atlandı: yerel değişiklikler var.'
        before = read('rev-parse', 'HEAD')
        read('fetch', '--no-tags', 'origin', 'refs/heads/main')
        target = read('rev-parse', 'FETCH_HEAD')
        if before == target:
            return 'Sürüm güncel.'
        if git(root, 'merge-base', '--is-ancestor', before, target).returncode:
            return 'Güncelleme atlandı: yerel commit geçmişi farklı.'
        read('merge', '--ff-only', '--no-overwrite-ignore', target)
        return f'Güncellendi: {before[:7]} -> {target[:7]}'
    except (OSError, subprocess.SubprocessError):
        return 'Güncelleme alınamadı; mevcut sürüm korunuyor. Git durumunu kontrol edin.'


@contextmanager
def exclusive(root):
    # Held for the whole CLI process: two launcher instances cannot update mid-job.
    with (root / '.git' / 'sonalore-launch.lock').open('a+b') as lock:
        lock.seek(0, 2)
        if not lock.tell():
            lock.write(b'0'); lock.flush()
        lock.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def fingerprint(root, profile):
    # Source-only changes need no pip operation. Packaging metadata changes do.
    h = hashlib.sha256(profile.encode())
    for name in ('pyproject.toml', 'setup.py', 'setup.cfg', 'requirements.txt', 'requirements.lock'):
        p = root / name
        if p.is_file():
            h.update(name.encode()); h.update(p.read_bytes())
    return h.hexdigest()


def sync(root, speakers=False):
    env = root / '.venv'
    python = env / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    marker = env / '.sonalore-install.json'
    try:
        old = json.loads(marker.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        old = {}
    profile = 'asr,speakers' if speakers or old.get('profile') == 'asr,speakers' else 'asr'
    signature = fingerprint(root, profile)
    if not python.is_file():
        subprocess.run([sys.executable, '-m', 'venv', str(env)], check=True, creationflags=hidden_flags())
        old = {}
    if old.get('fingerprint') != signature:
        subprocess.run([str(python), '-m', 'pip', '--disable-pip-version-check', '--no-cache-dir', 'install', '-e', f'.[{profile}]'], cwd=root, check=True, creationflags=hidden_flags())
        temporary = marker.with_suffix('.tmp')
        temporary.write_text(json.dumps({'profile': profile, 'fingerprint': signature}), encoding='utf-8')
        temporary.replace(marker)
    return python


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    no_update = os.environ.get('SONALORE_AUTO_UPDATE') == '0'
    update_only = speakers = False
    while args and args[0] in ('--no-update', '--update-only', '--with-speakers', '--'):
        flag = args.pop(0)
        if flag == '--':
            break
        no_update |= flag == '--no-update'
        update_only |= flag == '--update-only'
        speakers |= flag == '--with-speakers'
    if sys.version_info < (3, 10):
        print('Python 3.10 veya üstü gerekli.', file=sys.stderr)
        return 1
    try:
        with exclusive(ROOT):
            if update_only and not no_update:
                print(update(ROOT), flush=True)
            print("@startup Hazırlık ve bağımlılıklar kontrol ediliyor", flush=True)
            python = sync(ROOT, speakers)
            if update_only:
                return 0
            return subprocess.call([str(python), '-m', 'sonalore', *(args or ['desktop'])], cwd=Path.cwd(), creationflags=hidden_flags())
    except (OSError, subprocess.SubprocessError) as exc:
        print(f'Başlatma başarısız: {exc}. Başka bir SonaLore işlemi açık olabilir; kurulum hatalarını kontrol edin.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())

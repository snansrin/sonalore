"""Install a verified SonaLore wheel without cloning a repository.

Uses the current user's stable runtime location, not the extracted download.
No user data or model caches are removed during upgrades.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from contextlib import contextmanager

BUNDLE = Path(__file__).resolve().parent


def install_home():
    if os.name == 'nt':
        return Path(os.environ.get('LOCALAPPDATA') or Path.home()/'AppData'/'Local')/'SonaLoreApp'
    return Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local'/'share')/'sonalore-app'


def verified_wheel(bundle):
    data = json.loads((bundle/'bundle.json').read_text(encoding='utf-8'))
    name = data.get('filename', '')
    if not isinstance(name, str) or not re.fullmatch(r'sonalore-[A-Za-z0-9_.+-]+-py3-none-any\.whl', name):
        raise ValueError('Paket adı geçersiz.')
    wheel = bundle/name
    if wheel.is_symlink() or not wheel.is_file():
        raise ValueError('Kurulum paketi bulunamadı.')
    digest = hashlib.sha256()
    with wheel.open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            digest.update(block)
    if digest.hexdigest() != data.get('sha256') or wheel.stat().st_size != data.get('bytes'):
        raise ValueError('Kurulum paketi doğrulanamadı; resmi paketi yeniden indirin.')
    return wheel, digest.hexdigest()


@contextmanager
def exclusive(root):
    with (root/'install.lock').open('a+b') as handle:
        handle.seek(0, 2)
        if handle.tell() == 0:
            handle.write(b'0')
            handle.flush()
        handle.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def write(path, content):
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as tmp:
        name = Path(tmp.name)
        try:
            tmp.write(content)
            tmp.close()
            name.replace(path)
        finally:
            name.unlink(missing_ok=True)


def long_path(path):
    path = os.path.abspath(path)
    if os.name != 'nt' or path.startswith('\\\\?\\'):
        return path
    if path.startswith('\\\\'):
        return '\\\\?\\UNC\\' + path[2:]
    return '\\\\?\\' + path


def run(args):
    command = [str(x) for x in args]
    if command[1:3] == ['-m', 'pip']:
        # Python derives its site-packages path from the executable.
        command[0] = long_path(command[0])
    subprocess.run(command, check=True)


def create_launcher(root, python):
    # Installed launcher retains the lock for the Studio session. Direct CLI calls
    # remain developer operations and should not be run during an upgrade.
    import shutil
    source = Path(__file__).resolve()
    destination = root/'launch_studio.py'
    if source != destination:
        shutil.copyfile(source, destination)
    if os.name == 'nt':
        launcher = root/'SonaLore.cmd'
        write(launcher, '@echo off\nstart "" "%~dp0runtime\\Scripts\\pythonw.exe" "%~dp0launch_studio.py" --studio\n')
        icon = BUNDLE/'SonaLore-quill-v5.ico'
        if icon.is_file():
            import shutil
            shutil.copyfile(icon, root/'SonaLore.ico')
        if os.environ.get('SONALORE_NO_SHORTCUT') == '1':
            return launcher
        # Use an argument-free script with environment data rather than interpolating paths.
        command = r"""
$ErrorActionPreference='Stop'
$root=$env:SONALORE_INSTALL_HOME
$shell=New-Object -ComObject WScript.Shell
$desktop=$shell.SpecialFolders.Item('Desktop')
$link=$shell.CreateShortcut((Join-Path $desktop 'SonaLore Studio.lnk'))
$link.TargetPath=Join-Path $root 'runtime\Scripts\pythonw.exe'
$link.Arguments='"'+(Join-Path $root 'launch_studio.py')+'" --studio'
$link.WorkingDirectory=$root
$icon=Join-Path $root 'SonaLore.ico'
if(Test-Path -LiteralPath $icon){$link.IconLocation=$icon+',0'}
$link.Save()
"""
        try:
            subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',command],
                           env=dict(os.environ,SONALORE_INSTALL_HOME=str(root)),check=True,timeout=20)
        except (OSError,subprocess.SubprocessError):
            print('Masaüstü kısayolu oluşturulamadı; SonaLore.cmd kullanılabilir.')
    else:
        launcher = root/'SonaLore.sh'
        write(launcher, '#!/bin/sh\nset -eu\nbase=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)\nexec "$base/runtime/bin/python" "$base/launch_studio.py" --studio "$@"\n')
        launcher.chmod(0o700)
    return launcher


def install(bundle, root):
    wheel, signature = verified_wheel(bundle)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.is_symlink():
        raise ValueError('Kurulum klasörü bağlantı olamaz.')
    with exclusive(root):
        runtime = root/'runtime'
        python = runtime/('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
        marker = root/'installed.json'
        try:
            previous = json.loads(marker.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            previous = {}
        if runtime.is_symlink():
            raise ValueError('Çalışma ortamı bağlantı olamaz.')
        if not python.is_file():
            run([sys.executable, '-m', 'venv', runtime])
            previous = {}
        if previous.get('sha256') != signature:
            marker.unlink(missing_ok=True)
            run([python, '-m', 'pip', '--disable-pip-version-check', 'install', '--no-cache-dir', str(wheel)+'[asr]'])
            run([python, '-m', 'pip', '--disable-pip-version-check', 'install', '--no-cache-dir', '--no-deps', '--force-reinstall', wheel])
            run([python, '-m', 'pip', 'check'])
            run([python, '-m', 'sonalore', '--help'])
            write(marker, json.dumps({'sha256': signature, 'wheel': wheel.name}))
        return create_launcher(root, python), python


def configure_console():
    """Console encoding must not turn a successful install into a failure.

    pythonw has no standard streams. Redirected Windows output may use an
    ANSI code page that cannot encode Turkish text or a user's path.
    """
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, 'reconfigure'):
            try:
                stream.reconfigure(errors='backslashreplace')
            except (OSError, ValueError):
                pass


def main(argv=None):
    configure_console()
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--yes', action='store_true')
    p.add_argument('--studio', action='store_true', help=argparse.SUPPRESS)
    p.add_argument('--no-launch', action='store_true')
    args = p.parse_args(argv)
    if sys.version_info < (3,10) or sys.version_info >= (3,13):
        p.exit(1, 'Python 3.10–3.12 gerekli (3.12 önerilir).\n')
    root = install_home()
    if not args.studio:
        try:
            import tkinter
            import venv
        except ImportError:
            p.exit(1, 'Python Tk ve venv desteği gerekli. Linux: python3-tk ve python3-venv.\n')
    if args.studio:
        try:
            with exclusive(BUNDLE):
                if not (BUNDLE/'installed.json').is_file():
                    raise ValueError('Kurulum tamamlanmamış. Kurulum paketini yeniden çalıştırın.')
                if os.name == 'nt':
                    python = Path(sys.executable).with_name('python.exe')
                    return subprocess.call([str(python), '-m', 'sonalore', 'desktop'],
                                           cwd=BUNDLE, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                from sonalore.desktop import main as desktop
                return desktop()
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            if os.name == 'nt':
                import ctypes
                ctypes.windll.user32.MessageBoxW(None, str(exc), 'SonaLore', 0x10)
            else:
                print(str(exc), file=sys.stderr)
            return 1
    try:
        verified_wheel(BUNDLE)
        if not args.yes:
            print('Kurulum hedefi:', root)
            print('Eksik Python bağımlılıkları internetten kurulabilir. Kayıtlar ve ortak modeller silinmez.')
            if input('Kurulum başlasın mı? [e/H] ').strip().casefold() not in ('e','evet','y','yes'):
                return 0
        launcher, python = install(BUNDLE, root)
        print('Kurulum tamamlandı. Başlatıcı:', launcher)
        print('İndirilen ZIP ve açılan geçici kurulum klasörü artık silinebilir.')
        if not args.no_launch:
            executable = python.with_name('pythonw.exe') if os.name=='nt' else python
            subprocess.Popen([str(executable),str(root/'launch_studio.py'),'--studio'],cwd=root,
                             start_new_session=os.name!='nt')
        return 0
    except (OSError, ValueError, subprocess.SubprocessError, EOFError) as exc:
        p.exit(1, f'Kurulum tamamlanamadı: {exc}\n')


if __name__=='__main__':
    raise SystemExit(main())

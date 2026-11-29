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
from email import message_from_bytes
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.parse import urlsplit
from zipfile import ZipFile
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


REPO = 'snansrin/sonalore'
MAX_WHEEL = 16 * 1024**2
WHEEL_PATTERN = r'sonalore-(\d+\.\d+\.\d+)-py3-none-any\.whl'


def version_tuple(value):
    if not isinstance(value,str) or not re.fullmatch(r'\d{1,5}\.\d{1,5}\.\d{1,5}',value):
        raise ValueError('Güncelleme sürümü geçersiz.')
    return tuple(map(int,value.split('.')))


def wheel_version(name):
    match = re.fullmatch(WHEEL_PATTERN, name) if isinstance(name,str) else None
    if not match:
        raise ValueError('Güncelleme paket adı geçersiz.')
    version_tuple(match[1])
    return match[1]


def read_json(path):
    value = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(value,dict):
        raise ValueError('Güncelleme kaydı geçersiz.')
    return value


def update_directory(root):
    path = root/'update-wheels'
    path.mkdir(exist_ok=True)
    if path.is_symlink() or path.resolve().parent != root.resolve():
        raise ValueError('Güncelleme klasörü bağlantı olamaz.')
    return path


def checked_cached_wheel(root, marker):
    name = marker.get('wheel')
    wheel_version(name)
    path = update_directory(root)/name
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_WHEEL:
        raise ValueError('Önceki doğrulanmış paket bulunamadı.')
    if hashlib.sha256(path.read_bytes()).hexdigest() != marker.get('sha256'):
        raise ValueError('Önceki paket doğrulanamadı.')
    return path


def cache_wheel(root, wheel, signature):
    wheel_version(wheel.name)
    folder = update_directory(root)
    if wheel.stat().st_size > MAX_WHEEL:
        raise ValueError('Güncelleme paketi çok büyük.')
    destination = folder/wheel.name
    if destination.is_symlink():
        raise ValueError('Güncelleme paketi bağlantı olamaz.')
    payload = wheel.read_bytes()
    if hashlib.sha256(payload).hexdigest() != signature:
        raise ValueError('Güncelleme paketi değişti.')
    with tempfile.NamedTemporaryFile(dir=folder,delete=False) as tmp:
        name = Path(tmp.name)
        try:
            tmp.write(payload)
            tmp.close()
            name.replace(destination)
        finally:
            name.unlink(missing_ok=True)
    return destination


def trim_wheels(root, keep):
    for path in update_directory(root).iterdir():
        if re.fullmatch(WHEEL_PATTERN,path.name) and path.name not in keep and not path.is_symlink():
            try: path.unlink()
            except OSError: pass


def allowed_update_url(url):
    target = urlsplit(url)
    return (target.scheme=='https' and target.username is None and target.password is None
            and target.port in (None,443) and target.hostname in (
                'api.github.com','github.com','release-assets.githubusercontent.com',
                'objects.githubusercontent.com','github-releases.githubusercontent.com'))


class UpdateRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed_update_url(newurl):
            raise ValueError('Güncelleme yönlendirmesi güvenli değil.')
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def public_bytes(url, limit, timeout=5):
    if not allowed_update_url(url):
        raise ValueError('Güncelleme bağlantısı güvenli değil.')
    request = Request(url,headers={'User-Agent':'SonaLore-Updater','Accept':'application/json' if 'api.github.com' in url else 'application/octet-stream'})
    with build_opener(UpdateRedirect()).open(request,timeout=timeout) as response:
        if not allowed_update_url(response.geturl()):
            raise ValueError('Güncelleme bağlantısı güvenli değil.')
        if response.status != 200:
            raise ValueError('Güncelleme sunucusu yanıt vermedi.')
        payload = response.read(limit+1)
    if len(payload)>limit:
        raise ValueError('Güncelleme boyutu sınırı aşıldı.')
    return payload


def release_candidate(current):
    releases = json.loads(public_bytes(f'https://api.github.com/repos/{REPO}/releases?per_page=20', 2*1024**2))
    if not isinstance(releases,list):
        raise ValueError('Sürüm listesi geçersiz.')
    choices = []
    for release in releases:
        if not isinstance(release,dict) or release.get('draft') is not False:
            continue
        tag = release.get('tag_name')
        if not isinstance(tag,str) or not tag.startswith('v'):
            continue
        try: v = version_tuple(tag[1:])
        except ValueError: continue
        if v > version_tuple(current):
            choices.append((v,tag,release))
    if not choices:
        return None
    _,tag,release = max(choices,key=lambda item:item[0])
    version = tag[1:]
    name = f'sonalore-{version}-py3-none-any.whl'
    base = f'https://github.com/{REPO}/releases/download/{tag}/'
    assets = {a.get('name'):a for a in release.get('assets',[]) if isinstance(a,dict) and a.get('state')=='uploaded'}
    def get_asset(filename,limit):
        asset = assets.get(filename,{})
        size = asset.get('size')
        if type(size) is not int or not 0<size<=limit or asset.get('browser_download_url')!=base+filename:
            raise ValueError('Yayın varlığı geçersiz.')
        payload=public_bytes(base+filename,limit)
        if len(payload)!=size:
            raise ValueError('Yayın varlığı eksik.')
        return payload
    manifest=json.loads(get_asset('release-manifest.json',65536))
    commit=manifest.get('commit')
    if (manifest.get('schema_version')!=1 or manifest.get('project')!='sonalore' or
            manifest.get('version')!=version or manifest.get('tag')!=tag or
            not isinstance(commit,str) or not re.fullmatch(r'[0-9a-f]{40}',commit) or
            commit!=release.get('target_commitish')):
        raise ValueError('Yayın manifesti eşleşmiyor.')
    entries=manifest.get('artifacts')
    if not isinstance(entries,list) or len(entries)!=1 or not isinstance(entries[0],dict):
        raise ValueError('Yayın paketi listesi geçersiz.')
    entry=entries[0]
    if entry.get('filename')!=name or not isinstance(entry.get('sha256'),str) or not re.fullmatch(r'[0-9a-f]{64}',entry['sha256']):
        raise ValueError('Yayın paketi doğrulanamadı.')
    payload=get_asset(name,MAX_WHEEL)
    if len(payload)!=entry.get('bytes') or hashlib.sha256(payload).hexdigest()!=entry['sha256']:
        raise ValueError('Yayın paketi SHA-256 doğrulaması başarısız.')
    return name,payload,entry['sha256']


def dependency_signature(wheel):
    with ZipFile(wheel) as archive:
        name=wheel.name.split('-py3-none-any.whl')[0]+'.dist-info/METADATA'
        metadata=message_from_bytes(archive.read(name))
    if metadata['Name']!='sonalore' or metadata['Version']!=wheel_version(wheel.name):
        raise ValueError('Wheel üst verisi geçersiz.')
    return metadata['Requires-Python'],sorted(metadata.get_all('Requires-Dist',[]))


def installed_health(python, version):
    # Fresh isolated interpreter: check actual installed version, imports and resources.
    code = ("import sys; from importlib.metadata import version; "
            "from importlib.resources import files; import sonalore, sonalore.desktop, faster_whisper; "
            "assert version('sonalore') == sonalore.__version__ == sys.argv[1]; "
            "assert files('sonalore').joinpath('logo.png').is_file()")
    run([python,'-I','-c',code,version])


def install_app_only(python, wheel):
    run([python,'-m','pip','--disable-pip-version-check','install','--no-cache-dir','--no-deps','--force-reinstall',wheel])
    run([python,'-m','pip','check'])
    installed_health(python,wheel_version(wheel.name))


def recover_update(root, python):
    journal=root/'update-pending.json'
    if not journal.exists():
        return False
    previous=read_json(journal)
    old=checked_cached_wheel(root,previous)
    install_app_only(python,old)
    write(root/'installed.json',json.dumps(previous))
    journal.unlink()
    trim_wheels(root,{old.name})
    return True


def automatic_updates_enabled(root):
    if os.environ.get('SONALORE_AUTO_UPDATE')=='0' or os.environ.get('HF_HUB_OFFLINE')=='1':
        return False
    data = (Path(os.environ.get('LOCALAPPDATA') or Path.home()/'AppData'/'Local')/'SonaLoreData'
            if os.name=='nt' else Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local'/'share')/'sonalore')
    for name in ('workspace.json','workspace.previous.json'):
        try:
            settings=read_json(data/name).get('settings',{})
            if isinstance(settings,dict) and settings.get('offline') is True:
                return False
            break
        except (OSError,ValueError):
            continue
    return True


def auto_update(root, python):
    """Called with install lock held, before Studio starts. Never fetch Git main."""
    recovered=recover_update(root,python)
    if recovered:
        return 'Yarım kalan güncelleme geri alındı; önceki sürüm açıldı.'
    if not automatic_updates_enabled(root):
        return None
    marker_path=root/'installed.json'
    previous=read_json(marker_path)
    old=checked_cached_wheel(root,previous)
    candidate=release_candidate(wheel_version(old.name))
    if candidate is None:
        return
    name,payload,digest=candidate
    with tempfile.TemporaryDirectory(dir=update_directory(root)) as temp:
        wheel=Path(temp)/name
        wheel.write_bytes(payload)
        if dependency_signature(wheel)!=dependency_signature(old):
            raise ValueError('Yeni sürüm bağımlılık değiştiriyor; resmi ZIP kurulumu gerekli.')
        new=cache_wheel(root,wheel,digest)
    journal=root/'update-pending.json'
    write(journal,json.dumps(previous))
    try:
        install_app_only(python,new)
        write(marker_path,json.dumps({'wheel':name,'sha256':digest}))
        journal.unlink()
    except (OSError,ValueError,subprocess.SubprocessError):
        # If rollback itself fails, leave journal and refuse to launch mixed code.
        recover_update(root,python)
        raise
    trim_wheels(root,{new.name})
    return f'SonaLore v{wheel_version(new.name)} otomatik güncellendi.'


def check_for_update(root,python):
    try:
        return auto_update(root,python)
    except Exception as exc:
        if (root/'update-pending.json').exists():
            raise ValueError('Güncelleme geri alınamadı. Resmi kurulum paketini yeniden çalıştırın.') from exc
        # Network failure or incompatible release must not stop offline work.
        notice='Otomatik güncelleme tamamlanamadı; mevcut sürüm açıldı.'
        try: write(root/'update-status.txt',notice+'\n'+str(exc))
        except OSError: pass
        return notice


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
        if (root/'update-pending.json').exists():
            recover_update(root,python)
            previous=read_json(marker)
        if previous.get('sha256') != signature:
            marker.unlink(missing_ok=True)
            run([python, '-m', 'pip', '--disable-pip-version-check', 'install', '--no-cache-dir', str(wheel)+'[asr]'])
            run([python, '-m', 'pip', '--disable-pip-version-check', 'install', '--no-cache-dir', '--no-deps', '--force-reinstall', wheel])
            run([python, '-m', 'pip', 'check'])
            run([python, '-m', 'sonalore', '--help'])
            write(marker, json.dumps({'sha256': signature, 'wheel': wheel.name}))
        # Keep one small verified wheel, not a second Python environment.
        try:
            checked_cached_wheel(root,{'wheel':wheel.name,'sha256':signature})
        except (OSError,ValueError):
            cache_wheel(root,wheel,signature)
        trim_wheels(root,{wheel.name})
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
                python = Path(sys.executable).with_name('python.exe') if os.name=='nt' else Path(sys.executable)
                notice=check_for_update(BUNDLE,python)
                child_env=dict(os.environ)
                child_env.pop('SONALORE_UPDATE_NOTICE',None)
                if notice: child_env['SONALORE_UPDATE_NOTICE']=notice
                return subprocess.call([str(python), '-I', '-m', 'sonalore', 'desktop'],
                                       cwd=BUNDLE, env=child_env, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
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

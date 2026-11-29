"""Consent-gated preparation of local models for Studio. No media is sent."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

from .privacy import configure, local_model_name, local_model_digest, check_model_info
from .progress import stage

DEFAULT_LLM = 'qwen2.5:3b'
MODEL_GB = {'qwen2.5:1.5b': 1.0, DEFAULT_LLM: 1.9, 'qwen2.5:7b': 4.7}
WHISPER_GB = {'tiny': 0.1, 'base': 0.2, 'small': 0.5, 'medium': 1.6,
              'large-v3-turbo': 1.7, 'large-v3': 3.2, 'auto': 3.2}
BASE = 'http://127.0.0.1:11434'


def ram_gib():
    try:
        if os.name == 'nt':
            class Memory(ctypes.Structure):
                _fields_ = [('length', ctypes.c_uint32), ('load', ctypes.c_uint32)] + [
                    (name, ctypes.c_uint64) for name in
                    ('total', 'available', 'page_total', 'page_available', 'virtual_total', 'virtual_available', 'extended')]
            status = Memory()
            status.length = ctypes.sizeof(status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return status.total / 2**30
        else:
            return os.sysconf('SC_PHYS_PAGES') * os.sysconf('SC_PAGE_SIZE') / 2**30
    except (OSError, AttributeError, ValueError):
        pass
    return 0


def recommended_llm(ram=None):
    ram = ram_gib() if ram is None else ram
    if ram >= 15:
        return 'qwen2.5:7b'
    if ram and ram < 7:
        return 'qwen2.5:1.5b'
    return DEFAULT_LLM


def whisper_path(name):
    """Read the existing Hugging Face cache without network access."""
    path = Path(name).expanduser()
    if not path.is_dir():
        try:
            from faster_whisper.utils import download_model
            path = Path(download_model(name, local_files_only=True))
        except Exception:
            return None
    try:
        weights = path / 'model.bin'
        if not weights.is_file() or weights.stat().st_size == 0:
            return None
        for name in ('config.json', 'tokenizer.json'):
            with (path / name).open(encoding='utf-8') as file:
                if not isinstance(json.load(file), dict):
                    return None
        return path
    except (OSError, ValueError):
        pass
    return None


def require_space(path, gb):
    path = Path(path).expanduser().resolve()
    while not path.exists() and path != path.parent:
        path = path.parent
    if shutil.disk_usage(path).free < gb * 10**9:
        raise RuntimeError(f'Yetersiz disk alanı: {path}. En az {gb:g} GB boş alan gerekli.')


def prepare_whisper(name, offline=False):
    path = whisper_path(name)
    if path is not None:
        return path
    if offline:
        raise ValueError('Whisper modeli yerelde bulunamadı. Ayarlar → Yerel modelleri hazırla ile indirmeyi onaylayın.')
    from huggingface_hub.constants import HF_HUB_CACHE
    require_space(HF_HUB_CACHE, WHISPER_GB.get(name, 3.2) + 1)
    stage('Whisper modeli eksik · indiriliyor: ' + name)
    from faster_whisper.utils import download_model
    path = Path(download_model(name))
    verified = whisper_path(str(path))
    if verified is None:
        raise ValueError('Whisper model dosyaları eksik veya bozuk: ' + name)
    return verified


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def api(endpoint, data=None, timeout=3):
    body = None if data is None else json.dumps(data).encode('utf-8')
    request = Request(BASE + endpoint, data=body, headers={'Content-Type': 'application/json'})
    with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=timeout) as response:
        return json.load(response)


def server_ready():
    try:
        return isinstance(api('/api/tags').get('models'), list)
    except (OSError, ValueError, AttributeError):
        return False


def model_ready(model):
    local_model_name(model)
    try:
        local_model_digest(api('/api/tags'), model)
        check_model_info(api('/api/show', {'model': model}, timeout=15))
        return True
    except (OSError, ValueError, AttributeError):
        return False


def ollama_executable():
    found = shutil.which('ollama')
    if found:
        return found
    if os.name == 'nt':
        for path in (
            Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData' / 'Local'))) / 'Programs' / 'Ollama' / 'ollama.exe',
            Path(os.environ.get('ProgramFiles', 'C:/Program Files')) / 'Ollama' / 'ollama.exe',
        ):
            if path.is_file():
                return str(path)
    return None


def env():
    return dict(os.environ, OLLAMA_HOST='127.0.0.1:11434', OLLAMA_NO_CLOUD='1')


def refresh_windows_path():
    """Read Windows' installed PATH without requiring an application restart."""
    if os.name != 'nt':
        return
    import winreg
    paths = []
    for hive, key in ((winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Control\Session Manager\Environment'),
                      (winreg.HKEY_CURRENT_USER, 'Environment')):
        try:
            with winreg.OpenKey(hive, key) as handle:
                value, _ = winreg.QueryValueEx(handle, 'Path')
                paths.extend(os.path.expandvars(value).split(os.pathsep))
        except OSError:
            continue
    local = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData' / 'Local')))
    paths.append(str(local / 'Microsoft' / 'WinGet' / 'Links'))
    old = os.environ.get('PATH', '').split(os.pathsep)
    os.environ['PATH'] = os.pathsep.join(dict.fromkeys(old + [
        p for p in paths if Path(p.strip('"')).is_absolute()
    ]))


def install_winget(package):
    if os.name != 'nt' or not shutil.which('winget'):
        raise RuntimeError(f'{package} otomatik kurulamadı: Windows WinGet bulunamadı. Microsoft App Installer gerekli.')
    subprocess.run(['winget', 'install', '--id', package, '--exact',
                    '--source', 'winget', '--silent', '--accept-package-agreements',
                    '--accept-source-agreements', '--disable-interactivity'],
                   check=True, timeout=1800, env=env())
    refresh_windows_path()


def ensure_ffmpeg():
    refresh_windows_path()
    programs = ('ffmpeg', 'ffprobe', 'ffplay')
    if not all(shutil.which(p) for p in programs):
        stage('FFmpeg araçları eksik · resmi WinGet paketi kuruluyor')
        install_winget('Gyan.FFmpeg')
    for program in programs:
        executable = shutil.which(program)
        if not executable:
            raise RuntimeError(f'{program} kurulumu doğrulanamadı.')
        subprocess.run([executable, '-version'], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=15, check=True)


def ensure_ollama(allow_install=True):
    exe = ollama_executable()
    if exe is None:
        if not allow_install:
            raise RuntimeError('Ollama bulunamadı. Ayarlar → Yerel modelleri hazırla ile kurun.')
        stage('Ollama eksik · resmi WinGet paketi kuruluyor')
        install_winget('Ollama.Ollama')
        exe = ollama_executable()
        if exe is None:
            raise RuntimeError('Ollama kuruldu ancak çalıştırılabilir dosya bulunamadı. Kurulum yeniden denenebilir.')
    if not server_ready():
        stage('Yerel Ollama sunucusu başlatılıyor')
        flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
        subprocess.Popen([exe, 'serve'], env=env(), stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=flags, start_new_session=os.name != 'nt')
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline and not server_ready():
            time.sleep(1)
        if not server_ready():
            raise RuntimeError('Yerel Ollama sunucusu yanıt vermiyor (127.0.0.1:11434).')
    return exe


def prepare_llm(model):
    local_model_name(model)
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._/:\-]*', model):
        raise ValueError('Geçersiz Ollama model adı.')
    if not model_ready(model):
        exe = ensure_ollama()
        if not model_ready(model):
            require_space(os.environ.get('OLLAMA_MODELS') or Path.home() / '.ollama' / 'models', MODEL_GB.get(model, 5) + 1)
            stage('Yerel dil modeli eksik · indiriliyor: ' + model)
            subprocess.run([exe, 'pull', model], check=True, timeout=7200, env=env())
    if not model_ready(model):
        raise RuntimeError('Yerel model doğrulanamadı: ' + model)
    stage('Yerel dil modeli test ediliyor')
    result = api('/api/generate', {'model': model, 'prompt': 'Merhaba', 'stream': False,
                                  'options': {'num_predict': 1, 'num_ctx': 2048}, 'keep_alive': 0}, timeout=180)
    if result.get('done') is not True or result.get('error'):
        raise RuntimeError('Yerel dil modeli çıkarım testi başarısız.')
    stage('Yerel dil modeli hazır: ' + model, 100)


def prepare_embedding():
    from .semantic_memory import MODEL, unit
    if not model_ready(MODEL):
        exe = ensure_ollama()
        if not model_ready(MODEL):
            require_space(os.environ.get('OLLAMA_MODELS') or Path.home() / '.ollama' / 'models', 1.7)
            stage('Yerel hafıza modeli indiriliyor: ' + MODEL)
            subprocess.run([exe, 'pull', MODEL], check=True, timeout=7200, env=env())
    if not model_ready(MODEL):
        raise RuntimeError('Yerel hafıza modeli doğrulanamadı.')
    result = api('/api/embed', {'model': MODEL, 'input': ['Türkçe hafıza testi']}, timeout=180)
    vectors = result.get('embeddings')
    if not isinstance(vectors, list) or len(vectors) != 1:
        raise RuntimeError('Yerel hafıza modeli geçersiz çıktı üretti.')
    unit(vectors[0])
    stage('Yerel hafıza modeli hazır')


def prepare_speakers():
    from . import open_speakers
    if not open_speakers.ready():
        stage('Yerel konuşmacı motoru hazırlanıyor')
        open_speakers.prepare()
    if not open_speakers.ready():
        raise RuntimeError('Yerel konuşmacı modeli doğrulanamadı.')
    stage('Yerel konuşmacı motoru hazır')


COMPONENTS = (('ffmpeg','FFmpeg'), ('whisper','Whisper'), ('llm','Yerel dil modeli'),
              ('embedding','Hafıza modeli'), ('speakers','Konuşmacı modeli'))
COMPONENT_STATES = {'unchecked':'Henüz kontrol edilmedi','checking':'Kontrol yarıda kalmış olabilir',
                    'ready':'Son hazırlık başarılı','failed':'Son hazırlık başarısız',
                    'cancelled':'İptal edildi'}


def preparation_summary(path):
    """Historical preparation results, not a live readiness assertion."""
    try:
        from .core import load
        state = load(Path(path))
        if not isinstance(state, dict) or state.get('version') != 1 or not isinstance(state.get('components'),dict):
            raise ValueError('invalid state')
        components = state['components']
        header = ['Son hazırlık kaydı (güncel durum yeniden kontrol edilir):']
        for key, label in COMPONENTS:
            status = components.get(key)
            name = state.get(key)
            if key in ('whisper','llm') and isinstance(name,str) and name.isprintable():
                label += ' (' + name[:100] + ')'
            description = COMPONENT_STATES.get(status,'Bilinmiyor') if isinstance(status,str) else 'Bilinmiyor'
            header.append(label + ': ' + description)
        return '\n'.join(header)
    except (OSError,ValueError,TypeError):
        return 'Henüz bileşen bazında hazırlık kaydı yok. Mevcut modeller yeniden kullanılabilir.'


def prepare_components(whisper, model, state_file=None):
    from .core import save
    state = {'version':1, 'whisper':whisper, 'llm':model,
             'components':{key:'unchecked' for key,_ in COMPONENTS}}
    def update(key=None,status=None):
        if key is not None:
            state['components'][key] = status
        if state_file is not None:
            save(Path(state_file),state)
    update()
    steps = (('ffmpeg',ensure_ffmpeg), ('whisper',lambda:prepare_whisper(whisper)),
             ('llm',lambda:prepare_llm(model)), ('embedding',prepare_embedding),
             ('speakers',prepare_speakers))
    for key, prepare in steps:
        update(key,'checking')
        try:
            prepare()
        except KeyboardInterrupt:
            update(key,'cancelled')
            raise
        except (OSError,ValueError,RuntimeError,ImportError,subprocess.SubprocessError):
            update(key,'failed')
            raise
        update(key,'ready')


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--whisper', default='auto')
    parser.add_argument('--llm', required=True)
    parser.add_argument('--consent', action='store_true')
    parser.add_argument('--state-file', type=Path)
    args = parser.parse_args(argv)
    if not args.consent:
        parser.error('Model kurulumu için kullanıcı onayı gerekir.')
    configure()
    try:
        if args.whisper == 'auto':
            from .hardware import choose, probe
            args.whisper = choose(**probe())['model']
        local_model_name(args.llm)
        if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._/:\-]*', args.llm):
            raise ValueError('Geçersiz Ollama model adı.')
        prepare_components(args.whisper,args.llm,args.state_file)
        stage('Ses, konuşmacı, yapay zekâ ve hafıza modelleri hazır', 100)
        return 0
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, RuntimeError, ImportError, subprocess.SubprocessError) as exc:
        print('Model hazırlığı başarısız: ' + str(exc), file=sys.stderr, flush=True)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())

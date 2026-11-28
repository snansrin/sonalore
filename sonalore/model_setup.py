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
        if all((path / f).is_file() and (path / f).stat().st_size > 0
               for f in ('model.bin', 'config.json', 'tokenizer.json')):
            return path
    except OSError:
        pass
    return None


def prepare_whisper(name, offline=False):
    path = whisper_path(name)
    if path is not None:
        return path
    if offline:
        raise ValueError('Whisper modeli yerelde bulunamadı. Ayarlar → Yerel modelleri hazırla ile indirmeyi onaylayın.')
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


def ensure_ollama(allow_install=True):
    exe = ollama_executable()
    if exe is None:
        if not allow_install:
            raise RuntimeError('Ollama bulunamadı. Ayarlar → Yerel modelleri hazırla ile kurun.')
        if os.name != 'nt' or not shutil.which('winget'):
            raise RuntimeError('Ollama otomatik kurulamadı: Windows WinGet bulunamadı. Microsoft App Installer ve Ollama kurulumunu kontrol edin.')
        stage('Ollama eksik · resmi WinGet paketi kuruluyor')
        subprocess.run(['winget', 'install', '--id', 'Ollama.Ollama', '--exact',
                        '--source', 'winget', '--silent', '--accept-package-agreements',
                        '--accept-source-agreements', '--disable-interactivity'],
                       check=True, timeout=1800, env=env())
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


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--whisper', default='auto')
    parser.add_argument('--llm', required=True)
    parser.add_argument('--consent', action='store_true')
    args = parser.parse_args(argv)
    if not args.consent:
        parser.error('Model kurulumu için kullanıcı onayı gerekir.')
    configure()
    try:
        if args.whisper == 'auto':
            from .hardware import choose, probe
            args.whisper = choose(**probe())['model']
        prepare_whisper(args.whisper)
        prepare_llm(args.llm)
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print('Model hazırlığı başarısız: ' + str(exc), file=sys.stderr, flush=True)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())

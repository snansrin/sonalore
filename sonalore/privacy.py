"""Per-user local storage and fail-closed checks for the Ollama endpoint."""
import os
import sys
from pathlib import Path


def data_home():
    home = Path.home()
    if sys.platform == 'win32':
        return Path(os.environ.get('LOCALAPPDATA') or home / 'AppData' / 'Local') / 'SonaLoreData'
    if sys.platform == 'darwin':
        return home / 'Library' / 'Application Support' / 'SonaLore'
    return Path(os.environ.get('XDG_DATA_HOME') or home / '.local' / 'share') / 'sonalore'


def configure():
    for name, value in {'HF_HUB_DISABLE_TELEMETRY': '1', 'DO_NOT_TRACK': '1', 'PYANNOTE_METRICS_ENABLED': '0'}.items():
        os.environ[name] = value


def private_home():
    root = data_home()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name == 'posix' and root.stat().st_mode & 0o077:
        raise ValueError(f'Veri klasörü özel değil; yalnızca kendi hesabınıza izin verin: {root}')
    if sys.platform == "win32":
        legacy = root.with_name("SonaLore")
        # The old Windows path could be the checkout. Move only known data folders.
        for name in ("reports", "cache"):
            old, new = legacy / name, root / name
            if old.is_dir() and not old.is_symlink() and not new.exists():
                try:
                    old.rename(new)
                except OSError:
                    pass  # Preserve the original; the desktop can still read legacy reports.
    return root


def local_model_name(name):
    if any(x in name.casefold() for x in ('-cloud', ':cloud', '://', '@')):
        raise ValueError('Bulut veya uzak model kullanılamaz. Yerel Ollama modeli seçin.')


def local_model_digest(tags, model):
    name = model if ':' in model else model + ':latest'
    models = tags.get('models', []) if isinstance(tags, dict) else []
    if isinstance(models, list):
        for entry in models:
            if isinstance(entry, dict) and entry.get('name') == name:
                digest = entry.get('digest')
                if isinstance(digest, str) and digest:
                    return digest
    raise ValueError('Yerel model sürümü doğrulanamadı. Modeli Ollama’da hazırlayın.')


def check_model_info(info):
    if not isinstance(info, dict) or info.get('remote_host') or info.get('remote_model') or not isinstance(info.get('model_info'), dict) or not info['model_info'].get('general.architecture'):
        raise ValueError('Modelin yerel ağırlıkları doğrulanamadı. Ollama bulut desteğini kapatın ve yerel model indirin.')

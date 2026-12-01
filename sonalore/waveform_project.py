"""Local, non-destructive audio edit projects bound to a verified source."""
from pathlib import Path

from .core import key, load, save
from .media_clock import audio_selector
from .review import verify_playback_source
from .waveform_clip import validate_intervals

MAX_PROJECT_BYTES = 16384


def project_identity(source, signature, audio_index):
    if (not isinstance(signature, (tuple,list)) or len(signature) != 3
            or any(type(n) is not int for n in signature)):
        raise ValueError('Kaynak kimliği geçersiz.')
    audio_selector(audio_index)
    source = Path(source).resolve(strict=True)
    verify_playback_source(source,list(signature))
    return [str(source),list(signature),audio_index]


def project_path(home, identity):
    return Path(home)/'waveform-projects'/(key(identity)+'.json')


def save_project(home, source, signature, audio_index, parts):
    identity = project_identity(source,signature,audio_index)
    parts = validate_intervals(parts)
    path = project_path(home,identity)
    save(path,dict(version=1,identity=identity,parts=parts))
    return path


def load_project(home, source, signature, audio_index):
    identity = project_identity(source,signature,audio_index)
    path = project_path(home,identity)
    if path.stat().st_size > MAX_PROJECT_BYTES:
        raise ValueError('Ses projesi dosyası çok büyük.')
    data = load(path)
    if (not isinstance(data,dict) or type(data.get('version')) is not int
            or data['version'] != 1 or data.get('identity') != identity):
        raise ValueError('Ses projesi bu kaynak ve ses izine ait değil.')
    return validate_intervals(data.get('parts'))

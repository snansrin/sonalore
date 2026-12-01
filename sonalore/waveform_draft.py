"""Source-bound local recovery drafts, separate from manually saved projects."""
from pathlib import Path
from .core import key, load, save
from .waveform_project import project_identity, MAX_PROJECT_BYTES
from .waveform_clip import validate_intervals
from .sequence_preview import sequence_options


def draft_path(home,identity):
    return Path(home)/'waveform-drafts'/(key(identity)+'.json')


def draft_state(parts,effects=None,crossfade=0):
    if not isinstance(parts,(tuple,list)):
        raise ValueError('Geçersiz taslak bölümleri.')
    parts=validate_intervals(parts) if parts else []
    checked,fade=sequence_options(effects,crossfade)
    if effects is None and fade:
        raise ValueError('Geçiş ayarı için efekt yapılandırması gerekli.')
    return dict(parts=parts,effects=checked if effects is not None else None,crossfade=fade)


def save_draft(home,source,signature,ordinal,parts,effects=None,crossfade=0):
    identity=project_identity(source,signature,ordinal)
    state=draft_state(parts,effects,crossfade)
    path=draft_path(home,identity)
    save(path,dict(version=1,identity=identity,**state))
    return path


def load_draft(home,source,signature,ordinal):
    identity=project_identity(source,signature,ordinal)
    path=draft_path(home,identity)
    if path.stat().st_size>MAX_PROJECT_BYTES:
        raise ValueError('Ses taslağı çok büyük.')
    value=load(path)
    if (not isinstance(value,dict) or type(value.get('version')) is not int
            or value['version']!=1 or value.get('identity')!=identity
            or set(value)!={'version','identity','parts','effects','crossfade'}):
        raise ValueError('Ses taslağı bu kaynakla uyuşmuyor.')
    return draft_state(value['parts'],value['effects'],value['crossfade'])

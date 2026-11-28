"""Small private workspace state; no credentials or media contents."""
from pathlib import Path
from .core import load, save
from .help_guide import LANGUAGES, QUALITIES
from .privacy import local_model_name

ENUMS = {
    'model': ('auto','tiny','base','small','medium','large-v3-turbo','large-v3'),
    'language': tuple(LANGUAGES),
    'device': ('cpu','cuda'),
    'quality': tuple(QUALITIES),
}
FLAGS = ('diarize','tracks','offline','cleanup','motion')
TEXT = ('vocabulary','llm')
SETTING_NAMES = (*ENUMS,*FLAGS,*TEXT)


def read_vocabulary_profiles(home):
    path = Path(home)/'vocabulary-profiles.json'
    try:
        profiles = load(path)
    except FileNotFoundError:
        return {}
    if not isinstance(profiles, dict) or any(not isinstance(value, str) for value in profiles.values()):
        raise ValueError('Terim profilleri okunamadı.')
    return profiles


def save_vocabulary_profile(home, name, terms):
    name = name.strip()
    if not name or len(name)>60 or not name.isprintable():
        raise ValueError('Profil adı tek satırda 1–60 karakter olmalı.')
    terms = ', '.join(dict.fromkeys(term.strip() for term in terms.replace('\r', '\n').replace('\n', ',').split(',')
                                    if term.strip()))
    if not terms or len(terms)>4000 or not terms.isprintable():
        raise ValueError('Terimleri virgül veya satır sonuyla ayırın. En fazla 4000 karakter girin.')
    profiles = read_vocabulary_profiles(home)
    profiles[name] = terms
    save(Path(home)/'vocabulary-profiles.json', profiles)
    return profiles


def valid_settings(data):
    if not isinstance(data,dict): return {}
    result = {}
    for name, choices in ENUMS.items():
        if isinstance(data.get(name),str) and data[name] in choices:
            result[name] = data[name]
    for name in FLAGS:
        if isinstance(data.get(name),bool): result[name] = data[name]
    for name in TEXT:
        value = data.get(name)
        if not isinstance(value,str) or len(value)>4000 or '\0' in value: continue
        if name=='llm':
            try: local_model_name(value)
            except ValueError: continue
        result[name] = value
    return result


def valid_paths(items):
    if not isinstance(items,list): return []
    result = []
    seen = set()
    for item in items[:10000]:
        if not isinstance(item,str) or not item or '\0' in item: continue
        path = Path(item)
        if not path.is_absolute() or path in seen: continue
        seen.add(path); result.append(path)
    return result


def valid_audio_tracks(data,paths):
    if not isinstance(data,dict): return {}
    result={}
    for path in paths:
        value=data.get(str(path))
        if not isinstance(value,dict): continue
        index=value.get('index'); signature=value.get('signature')
        if (type(index) is int and 0<index<=1024 and isinstance(signature,list) and
                len(signature)==3 and all(type(x) is int for x in signature)):
            result[path]=dict(index=index,signature=signature)
    return result


def read_workspace(home):
    data = read_workspace_file(home, 'workspace.json')
    if data is None:
        data = read_workspace_file(home, 'workspace.previous.json') or {}
    paths = valid_paths(data.get('paths'))
    return dict(paths=paths, settings=valid_settings(data.get('settings')), dark=data.get('dark') is True,
                failed=set(valid_paths(data.get('failed'))) & set(paths),
                audio_tracks=valid_audio_tracks(data.get('audio_tracks'),paths))


def read_workspace_file(home, name):
    try:
        data = load(Path(home)/name)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def write_workspace(home,paths,settings,dark=False,*,failed=(),audio_tracks=None):
    # Do not serialize token, search inputs, report contents or unrelated fields.
    items = valid_paths([str(p) for p in paths])
    previous = read_workspace_file(home, 'workspace.json')
    if previous is not None:
        save(Path(home)/'workspace.previous.json', previous)
    save(Path(home)/'workspace.json',dict(version=2,paths=[str(p) for p in items],
         settings=valid_settings(settings),dark=bool(dark),failed=[str(p) for p in items if p in failed],
         audio_tracks={str(p):v for p,v in valid_audio_tracks({str(p):v for p,v in (audio_tracks or {}).items()},items).items()}))

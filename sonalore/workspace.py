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


def read_workspace(home):
    try:
        data = load(Path(home)/'workspace.json')
        if not isinstance(data,dict): data = {}
    except (OSError,ValueError): data = {}
    paths = valid_paths(data.get('paths'))
    return dict(paths=paths, settings=valid_settings(data.get('settings')), dark=data.get('dark') is True,
                failed=set(valid_paths(data.get('failed'))) & set(paths))


def write_workspace(home,paths,settings,dark=False,*,failed=()):
    # Do not serialize token, search inputs, report contents or unrelated fields.
    items = valid_paths([str(p) for p in paths])
    save(Path(home)/'workspace.json',dict(version=2,paths=[str(p) for p in items],
         settings=valid_settings(settings),dark=bool(dark),failed=[str(p) for p in items if p in failed]))

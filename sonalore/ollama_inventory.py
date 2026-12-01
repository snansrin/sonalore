"""Read-only local Ollama inventory and conservative CPU memory estimate."""
import re
from .privacy import local_model_name

MIB=1024**2
RESERVE_MIB=2048
PREFERRED=('qwen2.5:7b','qwen2.5:3b','qwen2.5:1.5b')


def inventory(tags,ram_available):
    if not isinstance(tags,dict) or not isinstance(tags.get('models'),list):
        raise ValueError('Yerel model listesi geçersiz.')
    if len(tags['models'])>200:
        raise ValueError('Yerel model listesi 200 kayıt sınırını aşıyor.')
    sizes={}
    duplicates=set()
    for item in tags['models']:
        if not isinstance(item,dict):
            continue
        name=item.get('name')
        digest=item.get('digest')
        if not isinstance(name,str) or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._/:\-]{0,119}',name) or not isinstance(digest,str) or not digest:
            continue
        try:
            local_model_name(name)
        except ValueError:
            continue
        if name in sizes:
            duplicates.add(name)
            continue
        size=item.get('size')
        sizes[name]=size if type(size) is int and 0<size<=10**15 else None
    for name in duplicates:
        sizes.pop(name,None)
    recommended=None
    if type(ram_available) is int and ram_available>=0:
        for name in PREFERRED:
            size=sizes.get(name)
            # 1.5x disk weights plus 2 GiB reserve; not a measured runtime requirement.
            if size is not None and 3*size<=2*max(0,ram_available-RESERVE_MIB)*MIB:
                recommended=name
                break
    return dict(names=sorted(sizes,key=str.casefold),recommended=recommended)


def read_inventory():
    from .model_setup import api
    from .hardware import available_ram_mb
    ram=available_ram_mb()
    result=inventory(api('/api/tags',timeout=5),ram)
    return dict(result,ram_available=ram)

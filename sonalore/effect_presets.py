"""Local named effect presets; store settings only, never media or source paths."""
from pathlib import Path
from .core import load,save
from .storage import is_link
from .clip_effects import validate_effects

FILENAME='effect-presets.json'
MAX_PRESETS=80
MAX_BYTES=65536


def clean_name(name):
    if not isinstance(name,str) or not 1<=len(name.strip())<=60 or not name.strip().isprintable():
        raise ValueError('Profil adı 1–60 yazdırılabilir karakter olmalı.')
    return name.strip()


def read_presets(home):
    path=Path(home)/FILENAME
    if not path.exists() and not path.is_symlink():
        return {}
    if is_link(path) or not path.is_file() or path.stat().st_size>MAX_BYTES:
        raise ValueError('Efekt profili dosyası geçersiz.')
    data=load(path)
    if not isinstance(data,dict) or data.get('version')!=1 or not isinstance(data.get('presets'),dict):
        raise ValueError('Efekt profili biçimi geçersiz.')
    rows=data['presets']
    if len(rows)>MAX_PRESETS:
        raise ValueError('Efekt profili sınırı aşıldı.')
    result={}
    seen=set()
    for name,options in rows.items():
        if clean_name(name)!=name or name.casefold() in seen or not isinstance(options,dict):
            raise ValueError('Efekt profili adı veya ayarları geçersiz.')
        seen.add(name.casefold())
        result[name]=validate_effects(options)
    return result


def add_preset(home,name,options):
    name=clean_name(name)
    options=validate_effects(options)
    rows=read_presets(home)
    if any(old.casefold()==name.casefold() for old in rows):
        raise ValueError('Bu isimde profil zaten var. Farklı bir isim seçin.')
    if len(rows)>=MAX_PRESETS:
        raise ValueError('En fazla 80 kişisel profil kaydedilebilir.')
    rows[name]=options
    save(Path(home)/FILENAME,dict(version=1,presets=rows))
    return rows


def remove_preset(home,name,expected):
    rows=read_presets(home)
    if name not in rows or rows[name]!=expected:
        raise ValueError('Profil değişti veya bulunamadı. Listeyi yenileyin.')
    del rows[name]
    save(Path(home)/FILENAME,dict(version=1,presets=rows))
    return rows


def chain_labels(options):
    options=validate_effects(options)
    return [
        ('Gürültü azaltma',options['cleanup']),
        ('5 bant EQ',any(options['eq'])),
        ('Kompresör',options['dynamics']!='Kapalı'),
        ('Tepe normalizasyonu' if options['peak'] else 'Kazanç / tepe koruması',
         options['peak'] or bool(options['gain']) or any(options['eq']) or options['dynamics']!='Kapalı'),
        ('Fade in / out',bool(options['fade_in'] or options['fade_out'])),
        ('Limiter',options['limiter']),
    ]

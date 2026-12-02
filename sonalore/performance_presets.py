"""Explicit desktop ASR presets; no probing, downloads or changes to other preferences."""
PRESETS={
    'Ekonomik': ('base','cpu','Hızlı','Base + CPU; Base önceden indirilmiş olmalı. Düşük kaynak hedefi.'),
    'Dengeli': ('auto','cpu','Standart','Kurulu modeller ve donanıma göre otomatik seçim.'),
    'Performans': ('auto','cpu','Hızlı','Hızlı çözümleme; otomatik seçim uygun CUDA kullanabilir.'),
    'Maksimum kalite': ('auto','cpu','Hassas','Hassas çözümleme; daha uzun sürebilir. Büyük model veya doğruluk garantisi değildir.'),
}


def preset_settings(name):
    if name not in PRESETS:
        raise ValueError('Bilinmeyen performans profili.')
    model,device,quality,_=PRESETS[name]
    return dict(model=model,device=device,quality=quality)


def recommend_profile(data):
    """Suggest a preset using the existing offline selector, without applying it."""
    from .hardware import choose,CPU_RAM_MB,RAM_RESERVE_MB
    ram=data.get('ram_available')
    known_ram=type(ram) is int and ram>=0
    try:
        fast=choose(**data,quality='fast',offline=True)
        standard=choose(**data,quality='standard',offline=True)
    except ValueError:
        return None,'Uygun hazır model bulunamadı veya boş bellek yetersiz.'
    if fast['device']=='cuda' and fast['model'] in ('tiny','base','small'):
        name,result='Performans',fast
    elif standard['device']=='cuda':
        name,result='Dengeli',standard
    elif not known_ram:
        return None,'Boş RAM doğrulanamadı; otomatik profil önerilemiyor.'
    elif (standard['model']=='base' and 'base' in data['cached']
          and ram>=CPU_RAM_MB['base']+RAM_RESERVE_MB):
        name,result='Ekonomik',dict(model='base',device='cpu')
    else:
        name,result='Dengeli',standard
    return name,f"{name}: {result['model']} / {result['device'].upper()} · anlık tahmin; analizde yeniden kontrol edilir."

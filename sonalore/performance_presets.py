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

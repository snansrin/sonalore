"""Report view presets; change emphasis, never manufacture additional facts."""
PROFILES = {
    'meeting': {
        'label':'Toplantı', 'intro':'Kararlar, takip edilecek işler ve açık konular',
        'order':('decisions','actions','risks','projects','topics','questions','details'),
        'focus':('decisions','actions','topics'),
        'metrics':('decisions','actions','risks','questions'),
    },
    'interview': {
        'label':'Görüşme', 'intro':'Konuşulan başlıklar, ayrıntılar ve açık sorular',
        'order':('topics','questions','details','decisions','actions','projects','risks'),
        'focus':('topics','questions','details'),
        'metrics':('topics','questions','decisions','actions'),
    },
    'lecture': {
        'label':'Ders', 'intro':'Ana kavramlar, ayrıntılı notlar ve takip konuları',
        'order':('topics','details','questions','projects','actions','decisions','risks'),
        'focus':('topics','details','questions'),
        'metrics':('topics','details','questions','actions'),
    },
}

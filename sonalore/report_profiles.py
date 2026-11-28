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


# Instructions are fixed application text, never supplied by transcript content.
PROFILE_INSTRUCTIONS = {
    'meeting': 'Analyze as a meeting. Prioritize explicitly accepted decisions, concrete follow-up tasks, stated owners and deadlines, blockers, and unresolved issues. Distinguish proposals from commitments.',
    'interview': 'Analyze as an interview or conversation. Prioritize stated viewpoints, questions and explicitly given answers, important examples and disagreements. Attribute claims to the supplied speaker labels; do not infer personal characteristics or identities.',
    'lecture': 'Analyze as a lesson. Prioritize concepts, definitions, worked examples, stated explanations, important relationships, and open questions. Do not invent examples, definitions, or study exercises beyond the supplied evidence.',
}

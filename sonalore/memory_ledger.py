"""Derived memory ledger: notes are proposals, never an independent fact store."""
import math

KINDS = {
    'decisions': 'Karar adayı',
    'actions': 'Görev adayı',
    'projects': 'Proje notu',
    'risks': 'Risk / sorun adayı',
    'questions': 'Açık soru',
    'topics': 'Konu',
}


def ledger_entries(rows, notes):
    if not isinstance(rows, list) or not isinstance(notes, dict):
        return []
    source = {r['id']: r for r in rows if isinstance(r, dict) and isinstance(r.get('id'), str)}
    result = []
    for category, label in KINDS.items():
        items = notes.get(category, [])
        if not isinstance(items, list):
            continue
        for note in items:
            if not isinstance(note, dict) or not isinstance(note.get('text'), str) or not note['text'].strip():
                continue
            raw = note.get('refs')
            if not isinstance(raw, list) or not raw or any(not isinstance(i, str) or i not in source for i in raw):
                continue
            refs = []
            for ident in dict.fromkeys(raw):
                row = source[ident]
                t = row.get('start')
                if not isinstance(t, (int, float)) or not math.isfinite(t) or t < 0:
                    refs = []
                    break
                refs.append(ident)
            if not refs:
                continue
            refs.sort(key=lambda ident: (source[ident]['start'], ident))
            first = source[refs[0]]
            result.append(dict(category=category, kind=label, title=str(note.get('title') or label),
                               text=note['text'], refs=refs, ident=refs[0], start=float(first['start']),
                               speaker=first.get('speaker', 'UNKNOWN'),
                               evidence=str(first.get('text', '')),
                               owner=note.get('owner') if isinstance(note.get('owner'), str) else None,
                               due=note.get('due') if isinstance(note.get('due'), str) else None))
    return sorted(result, key=lambda r: (r['start'], r['category'], r['ident']))

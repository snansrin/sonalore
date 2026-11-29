"""Local transcript corrections: keep evidence IDs, timecodes and raw ASR text."""
from pathlib import Path
from .core import key, load
from .report import write_bundle


def validate_text(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 8000:
        raise ValueError('Konuşma metni boş olamaz ve 8000 karakteri aşamaz.')
    if any(ord(c) < 32 for c in value):
        raise ValueError('Konuşma metni tek satır olmalıdır.')
    return value.strip()


def corrected(data, changes):
    rows = data['rows']
    ids = {r['id'] for r in rows}
    if len(ids) != len(rows) or not isinstance(changes, dict) or not changes.keys() <= ids:
        raise ValueError('Geçersiz veya eski konuşma kimliği.')
    result = []
    for r in rows:
        row = dict(r)
        if r['id'] in changes:
            value = validate_text(changes[r['id']])
            original = r.get('original_text', r['text'])
            row.update(text=value, original_text=original, edited=value != original)
        result.append(row)
    return dict(data, rows=result)


def preserve_corrections(directory, data):
    """Do not lose reviewed text if an identical analysis is repeated."""
    path = directory/'transcript.json'
    if not path.exists():
        return data
    previous = load(path)
    edits = {r['id']: r for r in previous['rows'] if r.get('edited')}
    if not edits:
        return data
    current = {r['id']: r for r in data['rows']}
    for ident, old in edits.items():
        row = current.get(ident)
        if (row is None or row['text'] != old.get('original_text')
                or (row['start'], row['end'], row.get('speaker_id', row['speaker']))
                != (old['start'], old['end'], old.get('speaker_id', old['speaker']))):
            raise ValueError('Önceki metin düzeltmeleri yeni bölümlerle eşleşmiyor; mevcut rapor korundu.')
    return corrected(data, {i:r['text'] for i,r in edits.items()})


def revise(directory, changes, analyst):
    directory = Path(directory)
    previous = load(directory/'transcript.json')
    if isinstance(changes, dict) and changes.get('version') == 1:
        if changes.get('base_revision') != key(previous):
            raise ValueError('Rapor taslak açıldıktan sonra değişti. Taslak diskte korundu.')
        changes = changes.get('changes')
    if not analyst.a.llm and (directory/'notes.json').exists() and load(directory/'notes.json').get('mode') in ('ollama','mixed'):
        raise ValueError('Önceki AI raporu için yerel Ollama modeli seçilmelidir.')
    data = corrected(previous, changes)
    data['llm'] = analyst.a.llm
    data['report_language'] = analyst.a.report_language
    rows = data['rows']
    notes, mode = analyst.summarize(rows)
    name = Path(data.get('source') or directory.name).name
    write_bundle(directory, name, data, notes, mode, analyst.overview(notes,rows,mode), expected_revision=key(previous))
    return data

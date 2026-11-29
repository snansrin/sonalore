"""Local transcript corrections: keep evidence IDs, timecodes and raw ASR text."""
from pathlib import Path
import re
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


SPEAKER_FIELDS=('speaker','speaker_id','speaker_status','speaker_candidates','speaker_overlap')
MANUAL_LABEL=re.compile(r'SPEAKER_MANUAL_[0-9]{2,3}\Z')


def speaker_label(row):
    return row.get('speaker_id',row['speaker'])


def speaker_corrected(data,changes):
    """Human assignment of an existing row, not acoustic separation.

    Store the original attribution exactly; never rewrite raw diarization turns.
    """
    rows=data['rows']
    ids={r['id'] for r in rows}
    labels={speaker_label(r) for r in rows}
    labels.update(speaker_label(r['speaker_original']) for r in rows if isinstance(r.get('speaker_original'),dict))
    if len(ids)!=len(rows) or not isinstance(changes,dict) or not changes.keys()<=ids:
        raise ValueError('Geçersiz konuşmacı düzeltme kimliği.')
    if any(not isinstance(label,str) or (label not in labels and not MANUAL_LABEL.fullmatch(label)) for label in changes.values()):
        raise ValueError('Geçersiz konuşmacı etiketi.')
    if len(set(changes.values())-labels)>100:
        raise ValueError('Çok fazla yeni konuşmacı etiketi.')
    names=data.get('speaker_names',{})
    result=[]
    for row in rows:
        r=dict(row)
        if r['id'] in changes:
            label=changes[r['id']]
            if label==speaker_label(r):
                result.append(r)
                continue
            original=r.get('speaker_original') or {k:r[k] for k in SPEAKER_FIELDS if k in r}
            if label==speaker_label(original):
                for k in SPEAKER_FIELDS: r.pop(k,None)
                r.update(original)
                r.pop('speaker_original',None)
                if label in names: r.update(speaker_id=label,speaker=names[label])
                elif 'speaker_id' in r: r['speaker']=label
            else:
                r.update(speaker_original=original,speaker_id=label,speaker=names.get(label) or label,
                         speaker_status='reviewed' if label!='UNKNOWN' else 'unassigned',
                         speaker_candidates=[label] if label!='UNKNOWN' else [])
        result.append(r)
    return dict(data,rows=result)


def preserve_corrections(directory, data):
    """Keep reviewed text and speaker assignments on a matching rerun."""
    path=directory/'transcript.json'
    if not path.exists():
        return data
    previous=load(path)
    edits={r['id']:r for r in previous['rows'] if r.get('edited') or r.get('speaker_original')}
    if not edits:
        return data
    current={r['id']:r for r in data['rows']}
    for ident,old in edits.items():
        row=current.get(ident)
        original=old.get('speaker_original') or old
        if (row is None or row['text']!=old.get('original_text',old['text'])
                or (row['start'],row['end'],speaker_label(row))
                !=(old['start'],old['end'],speaker_label(original))):
            raise ValueError('Önceki düzeltmeler yeni bölümlerle eşleşmiyor; mevcut rapor korundu.')
    data=corrected(data,{i:r['text'] for i,r in edits.items() if r.get('edited')})
    data=speaker_corrected(data,{i:speaker_label(r) for i,r in edits.items() if r.get('speaker_original')})
    if previous.get('speaker_names'):
        from .speakers import labeled
        labels={speaker_label(r) for r in data['rows']}
        data=labeled(data,{k:v for k,v in previous['speaker_names'].items() if k in labels})
    return data


def revise(directory, changes, analyst):
    directory = Path(directory)
    previous = load(directory/'transcript.json')
    speaker_changes={}
    if isinstance(changes, dict) and changes.get('version') in (1,2):
        if changes.get('base_revision') != key(previous):
            raise ValueError('Rapor taslak açıldıktan sonra değişti. Taslak diskte korundu.')
        if changes['version']==2:
            speaker_changes=changes.get('speaker_changes',{})
        changes = changes.get('changes')
    if not analyst.a.llm and (directory/'notes.json').exists() and load(directory/'notes.json').get('mode') in ('ollama','mixed'):
        raise ValueError('Önceki AI raporu için yerel Ollama modeli seçilmelidir.')
    data = speaker_corrected(corrected(previous, changes),speaker_changes)
    data['llm'] = analyst.a.llm
    data['report_language'] = analyst.a.report_language
    rows = data['rows']
    notes, mode = analyst.summarize(rows)
    name = Path(data.get('source') or directory.name).name
    write_bundle(directory, name, data, notes, mode, analyst.overview(notes,rows,mode), expected_revision=key(previous))
    return data

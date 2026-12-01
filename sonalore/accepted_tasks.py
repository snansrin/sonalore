"""Explicitly accepted marked-analysis tasks, separate from generated notes."""
from .core import load, save, key
from .summary import valid_notes
from .review import task_id

MAX_ACCEPTED=200
MAX_BYTES=1024*1024


def checked_actions(actions,rows):
    if not isinstance(actions,list) or len(actions)>MAX_ACCEPTED:
        raise ValueError('Görev listesi geçersiz veya çok büyük.')
    source={r['id']:r for r in rows}
    # Do not silently reinterpret tasks with missing citations.
    for item in actions:
        if not isinstance(item,dict) or not isinstance(item.get('refs'),list) or not item['refs'] or any(
                not isinstance(ref,str) or ref not in source for ref in item['refs']):
            raise ValueError('Görev kaynağı artık mevcut değil.')
    result=valid_notes({'actions':actions},set(source),source=source)['actions']
    # valid_notes bounds each model response to 30 items; validate larger local lists in batches.
    if len(actions)>30:
        result=[]
        for i in range(0,len(actions),30):
            result.extend(valid_notes({'actions':actions[i:i+30]},set(source),source=source)['actions'])
    if len(result)!=len(actions):
        raise ValueError('Görev metni geçersiz.')
    return result


def accepted_path(directory):
    return directory/'accepted-marked-tasks.json'


def load_accepted(directory,rows):
    path=accepted_path(directory)
    try:
        if path.stat().st_size>MAX_BYTES:
            raise ValueError('Onaylı görev dosyası çok büyük.')
        value=load(path)
    except FileNotFoundError:
        return []
    if not isinstance(value,dict) or value.get('version')!=1 or value.get('revision')!=key(rows):
        raise ValueError('Onaylı görevler başka transkript sürümüne ait.')
    return checked_actions(value.get('actions'),rows)


def merge_actions(original,accepted):
    result=list(original)
    seen={task_id(n) for n in original if isinstance(n,dict) and 'text' in n}
    for note in accepted:
        ident=task_id(note)
        if ident not in seen:
            result.append(note)
            seen.add(ident)
    return result


def accept_tasks(directory,expected_revision,actions):
    data=load(directory/'transcript.json')
    rows=data['rows']
    if key(rows)!=expected_revision:
        raise ValueError('Transkript değişti. Analizi yeniden açın.')
    existing=load_accepted(directory,rows)
    incoming=checked_actions(actions,rows)
    combined=merge_actions(existing,incoming)
    if len(combined)>MAX_ACCEPTED:
        raise ValueError('En fazla 200 onaylı görev saklanabilir.')
    import json
    value=dict(version=1,revision=key(rows),actions=combined)
    if len(json.dumps(value,ensure_ascii=False,indent=2).encode('utf-8'))>MAX_BYTES:
        raise ValueError('Onaylı görev dosyası boyut sınırı aşıldı.')
    save(accepted_path(directory),value)
    return len(combined)-len(existing)


def task_sections(directory,rows,sections):
    """Preserve generated report notes and include only current verified approvals."""
    try:
        accepted=load_accepted(directory,rows)
    except (OSError,ValueError,KeyError,TypeError):
        accepted=[]
    return dict(sections,actions=merge_actions(sections.get('actions',[]),accepted))

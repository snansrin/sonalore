"""Conservative conflict detection for identical AI action candidates."""
from collections import defaultdict


def task_key(text):
    """Normalize cosmetic differences only; preserve numbers and negation."""
    return ' '.join(text.casefold().split()).rstrip('.').rstrip()


def is_ai_action(action):
    return not action.get('title','').startswith(('Kaynak alıntısı ·','İncelenecek aday'))


def deduplicate_actions(notes):
    """Merge cosmetic duplicates only when owner and deadline match exactly."""
    seen={}
    result=[]
    for action in notes['actions']:
        if not is_ai_action(action) or not task_key(action['text']):
            result.append(action)
            continue
        key=(task_key(action['text']),action.get('owner'),action.get('due'))
        previous=seen.get(key)
        if previous is None:
            seen[key]=action
            result.append(action)
        elif set(action)-{'title','text','owner','due','refs'} or set(previous)-{'title','text','owner','due','refs'}:
            # Do not discard extension fields or user metadata.
            result.append(action)
        else:
            previous['refs']=list(dict.fromkeys(previous['refs']+action['refs']))
    count=len(notes['actions'])-len(result)
    notes['actions']=result
    return count


def flag_action_conflicts(notes):
    """Keep source IDs; clear only conflicting owner/due fields.

    Task text with cosmetic normalization is the only grouping key.
    Source quotations are excluded. Missing values are not contradictions.
    """
    groups=defaultdict(list)
    for action in notes['actions']:
        if not is_ai_action(action):
            continue
        key=task_key(action['text'])
        if key:
            groups[key].append(action)
    conflicts=0
    for actions in groups.values():
        fields=[]
        for field,label in (('owner','sorumlu'),('due','teslim tarihi')):
            values={' '.join(a[field].casefold().split()) for a in actions
                    if isinstance(a.get(field),str) and a[field].strip()}
            if len(values)>1:
                fields.append((field,label))
        if not fields:
            continue
        refs=list(dict.fromkeys(ref for a in actions for ref in a['refs']))
        if not refs:
            continue
        for a in actions:
            for field,_ in fields:
                a[field]=None
        labels=' ve '.join(label for _,label in fields)
        notes['questions'].append(dict(title='Görev bilgisi çelişkisi · inceleyin',
            text=f"{actions[0]['text']} — AI notlarında {labels} için farklı değerler var. Kaynakları dinleyerek doğrulayın.",
            refs=refs))
        conflicts+=1
    return conflicts

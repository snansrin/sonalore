"""Conservative conflict detection for identical AI action candidates."""
from collections import defaultdict


def flag_action_conflicts(notes):
    """Keep source IDs; clear only conflicting owner/due fields.

    Exact task text (case and whitespace normalized) is the only grouping key.
    Source quotations are excluded. Missing values are not contradictions.
    """
    groups=defaultdict(list)
    for action in notes['actions']:
        if action.get('title','').startswith(('Kaynak alıntısı ·','İncelenecek aday')):
            continue
        key=' '.join(action['text'].casefold().split())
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

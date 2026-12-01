"""User-reviewed decision relationships, stored as source references, not copied speech."""
import math
import re
from datetime import datetime,timezone
from pathlib import Path
from .core import key,load,save
from .meeting_compare import pair_evidence
from .archive import archive_title,report_index
from .report import stamp

RELATIONS={'consistent':'Uyumlu',
           'b_revises_a':'B, A kararını güncelliyor',
           'a_revises_b':'A, B kararını güncelliyor',
           'conflict':'Çelişkili',
           'uncertain':'Belirsiz'}
MAX_EVENTS=500
MAX_BYTES=2*1024*1024


def history_path(home):
    return Path(home)/'decision-history.json'


def load_history(home):
    path=history_path(home)
    try:
        if path.stat().st_size>MAX_BYTES:
            raise ValueError('Karar geçmişi çok büyük.')
        data=load(path)
    except FileNotFoundError:
        return []
    if not isinstance(data,dict) or data.get('version')!=1 or not isinstance(data.get('events'),list):
        raise ValueError('Karar geçmişi geçersiz.')
    events=data['events']
    if len(events)>MAX_EVENTS:
        raise ValueError('Karar geçmişi sınırı aşıldı.')
    for event in events:
        if not isinstance(event,dict) or set(event)!={'reviewed_at','relation','sources'} or event['relation'] not in RELATIONS:
            raise ValueError('Karar geçmişi geçersiz.')
        try:
            reviewed=datetime.fromisoformat(event['reviewed_at'])
            if reviewed.utcoffset() is None:
                raise ValueError()
        except (ValueError,TypeError):
            raise ValueError('Geçersiz inceleme tarihi.')
        sources=event['sources']
        if not isinstance(sources,list) or len(sources)!=2:
            raise ValueError('Geçersiz kaynak bağlantıları.')
        for source in sources:
            if (not isinstance(source,dict) or set(source)!={'directory','ident','fingerprint'}
                    or not isinstance(source['directory'],str) or len(source['directory'])>4096
                    or not Path(source['directory']).is_absolute()
                    or not isinstance(source['ident'],str) or not 1<=len(source['ident'])<=256
                    or not isinstance(source['fingerprint'],str)
                    or not re.fullmatch(r'[0-9a-f]{64}',source['fingerprint'])):
                raise ValueError('Geçersiz kaynak bağlantısı.')
    return events


def record_review(home,left,right,relation,*,expected_evidence=None):
    if relation not in RELATIONS:
        raise ValueError('İlişkiyi kullanıcı seçmelidir.')
    evidence=pair_evidence(home,left,right)
    if expected_evidence is not None and evidence!=expected_evidence:
        raise ValueError('Kaynak değişti. Yeniden inceleyin.')
    sources=[dict(directory=str(item['directory'].resolve()),ident=row['ident'],fingerprint=key(row))
             for item,row in zip((left,right),evidence)]
    events=load_history(home)
    previous=next((e for e in reversed(events) if e['sources']==sources),None)
    if previous and previous['relation']==relation:
        return False
    if len(events)>=MAX_EVENTS:
        raise ValueError('En fazla 500 inceleme kaydı saklanabilir.')
    events.append(dict(reviewed_at=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                       relation=relation,sources=sources))
    import json
    value=dict(version=1,events=events)
    if len(json.dumps(value,ensure_ascii=False,indent=2).encode('utf-8'))>MAX_BYTES:
        raise ValueError('Karar geçmişi boyut sınırı aşıldı.')
    save(history_path(home),value)
    return True


def resolve_review(home,event):
    # Resolve stored paths against the current archive's own Path objects. On Windows
    # resolve() may expand an alias or short-name spelling of the data directory.
    available={p.resolve():p for p in report_index(home)}
    items=[]
    for source in event['sources']:
        directory=available.get(Path(source['directory']).resolve())
        if directory is None:
            raise ValueError('Kayıt artık arşivde değil.')
        items.append(dict(directory=directory,ident=source['ident']))
    evidence=pair_evidence(home,*items)
    if any(key(row)!=ref['fingerprint'] for row,ref in zip(evidence,event['sources'])):
        raise ValueError('Kaynak satırı değişti; geçmiş inceleme güncel kabul edilemez.')
    return [dict(item,title=archive_title(item['directory']),time=stamp(row['start']),text=row['text'])
            for item,row in zip(items,evidence)]

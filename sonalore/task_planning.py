"""User-confirmed task planning data; never reinterpret transcript deadlines."""
from datetime import date
import re
from .core import load,save
from .review import task_id

PRIORITIES=('Düşük','Normal','Yüksek','Acil')
MAX_TASKS=5000


def validate_plan(priority='Normal',deadline=None):
    if priority not in PRIORITIES:
        raise ValueError('Geçersiz öncelik.')
    if deadline is not None:
        if not isinstance(deadline,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',deadline):
            raise ValueError('Teslim tarihi YYYY-AA-GG biçiminde olmalı.')
        try:
            date.fromisoformat(deadline)
        except ValueError as error:
            raise ValueError('Geçersiz takvim tarihi.') from error
    return dict(priority=priority,deadline=deadline)


def load_plans(directory):
    path=directory/'task-plans.json'
    try:
        if path.stat().st_size>1024*1024:
            raise ValueError('Görev planı dosyası çok büyük.')
        data=load(path)
    except FileNotFoundError:
        return {}
    if not isinstance(data,dict) or len(data)>MAX_TASKS:
        raise ValueError('Görev planı geçersiz.')
    result={}
    for ident,plan in data.items():
        if not re.fullmatch(r'[a-f0-9]{20}',ident) or not isinstance(plan,dict) or set(plan)!={'priority','deadline'}:
            raise ValueError('Görev planı geçersiz.')
        result[ident]=validate_plan(**plan)
    return result


def set_plan(directory,note,priority,deadline):
    plans=load_plans(directory)
    plan=validate_plan(priority,deadline)
    plans[task_id(note)]=plan
    if len(plans)>MAX_TASKS:
        raise ValueError('Görev planı sınırı aşıldı.')
    save(directory/'task-plans.json',plans)
    return plan


def timing(plan,status,today=None):
    today=today or date.today()
    if status=='Tamamlandı':
        return 'Tamamlandı'
    deadline=plan.get('deadline')
    if not deadline:
        return 'Tarihsiz'
    target=date.fromisoformat(deadline)
    if target<today:
        return 'Gecikmiş'
    if target==today:
        return 'Bugün'
    return 'Yaklaşan'


def schedule_key(row):
    return (row.get('status')=='Tamamlandı',row.get('deadline') is None,
            row.get('deadline') or '',-PRIORITIES.index(row.get('priority','Normal')))

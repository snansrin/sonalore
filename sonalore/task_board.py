"""Read-only task projections and checked status changes for the board."""
import calendar
from datetime import date
from .archive import report_index
from .core import load
from .review import task_id,task_states,set_task
from .accepted_tasks import task_sections
from .task_planning import schedule_key

STATES=('Açık','Devam ediyor','Tamamlandı')


def board_groups(rows):
    return {state:sorted((r for r in rows if r.get('status')==state),key=schedule_key)
            for state in STATES}


def calendar_groups(rows,year,month):
    weeks=calendar.Calendar(firstweekday=0).monthdayscalendar(year,month)
    groups={}
    for row in rows:
        if not row.get('deadline'):
            continue
        day=date.fromisoformat(row['deadline'])
        if (day.year,day.month)==(year,month):
            groups.setdefault(day.day,[]).append(row)
    return weeks,{day:sorted(items,key=schedule_key) for day,items in groups.items()}


def change_board_status(home,row,state):
    if state not in STATES:
        raise ValueError('Geçersiz görev durumu.')
    directory=row['directory']
    if directory not in report_index(home):
        raise ValueError('Kayıt artık arşivde değil.')
    rows=load(directory/'transcript.json')['rows']
    try:
        notes=load(directory/'notes.json')['sections']
    except FileNotFoundError:
        notes={}
    notes=task_sections(directory,rows,notes)
    note=next((n for n in notes.get('actions',[]) if isinstance(n,dict)
               and 'text' in n and task_id(n)==row.get('task_key')),None)
    if note is None or not note.get('refs') or not set(note['refs'])<={r['id'] for r in rows}:
        raise ValueError('Görev veya kaynak artık mevcut değil.')
    states=task_states(directory)
    if not isinstance(states,dict) or states.get(task_id(note),'Açık')!=row['status']:
        raise ValueError('Görev durumu değişti. Listeyi yenileyin.')
    set_task(directory,note,state)

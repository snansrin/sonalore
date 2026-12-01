"""Bounded, read-only projections of the authoritative report archive."""
from collections import Counter
from datetime import date
from heapq import nlargest,nsmallest
from .archive import report_index, archive_title
from .core import load
from .memory_ledger import ledger_entries
from .memory import terms
from .report import stamp
from .review import task_id, task_states
from .accepted_tasks import task_sections
from .task_planning import load_plans,timing,schedule_key
from .decision_history import load_history
from .transcript_marks import source_marks,match_marks

VIEWS = ('home', 'records', 'memory', 'graph', 'tasks', 'people', 'projects')
SUFFIXES=('ı','i','u','ü','sı','si','su','sü')


def action_index(sections):
    """First matching note wins, preserving the existing task identity rule."""
    index={}
    actions=sections.get('actions',[])
    if not isinstance(actions,list):
        return index
    for note in actions:
        if not isinstance(note,dict) or not isinstance(note.get('text'),str):
            continue
        refs=note.get('refs')
        if not isinstance(refs,list) or not all(isinstance(r,str) for r in refs):
            continue
        lookup=(note['text'],frozenset(refs))
        if lookup not in index:
            index[lookup]=task_id(note)
    return index


def snapshot(home, view='home', query='', limit=120, cancel=None, task_status=None):
    if view not in VIEWS:
        raise ValueError('Bilinmeyen çalışma alanı.')
    if task_status is not None and (view != 'tasks' or task_status not in ('Açık','Devam ediyor','Tamamlandı','Gecikmiş','Bugün','Yaklaşan','Tarihsiz')):
        raise ValueError('Geçersiz görev filtresi.')
    limit = min(200, max(1, int(limit)))
    q = terms(query[:400])
    alternatives=[{word}|({word+s for s in SUFFIXES} if len(word)>=3 and word.isalpha() else set()) for word in q]
    today=date.today()
    def stopped():
        if cancel is not None and cancel.is_set():
            raise InterruptedError('Arama iptal edildi.')
    counts = Counter()
    matches = 0
    agenda=[]
    marked=[]
    recent_decisions=[]
    dashboard_warnings=0

    def results():
        nonlocal matches,dashboard_warnings
        for directory in report_index(home):
            stopped()
            try:
                data = load(directory/'transcript.json')
                rows = data['rows']
                if not isinstance(rows, list): continue
                title = archive_title(directory)
                rowmap = {r['id']:r for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str)}
                try: notes = load(directory/'notes.json')
                except (OSError,ValueError): notes = {}
                sections = notes.get('sections',{}) if isinstance(notes,dict) else {}
                sections = task_sections(directory,rows,sections)
                ledger = ledger_entries(rows,sections)
                indexed=action_index(sections) if view in ('home','memory','graph','tasks') else {}
                try: states = task_states(directory)
                except (OSError,ValueError): states = {}
                try: plans=load_plans(directory)
                except (OSError,ValueError): plans={}
                names = data.get('speaker_names',{})
                if not isinstance(names,dict): names={}
            except (OSError,ValueError,KeyError,TypeError,AttributeError):
                continue
            counts['records'] += 1
            counts['segments'] += len(rowmap)
            counts['tasks'] += sum(e['category']=='actions' for e in ledger)
            counts['decisions'] += sum(e['category']=='decisions' for e in ledger)
            counts['projects'] += sum(e['category']=='projects' for e in ledger)
            # Named speakers remain recording-local; no identity matching across files.
            people = {}
            for row in rowmap.values():
                label = row.get('speaker_id',row.get('speaker'))
                if isinstance(label,str) and label != 'UNKNOWN' and label not in people:
                    people[label] = row
            counts['people'] += len(people)
            def hit(row,kind,text,**extra):
                try:
                    t=float(row['start'])
                    return dict(directory=directory,ident=row['id'],title=title,
                                time=stamp(t)[:8],kind=kind,text=str(text)[:2400],
                                speaker=str(row.get('speaker','UNKNOWN')),**extra)
                except (KeyError,ValueError,TypeError,OverflowError): return None
            def candidates():
                nonlocal dashboard_warnings
                if view == 'home':
                    first=next(iter(rowmap.values()),None)
                    if first: yield hit(first,'Kayıt',first.get('text',''))
                    for entry in ledger:
                        stopped()
                        if entry['category']=='actions':
                            ident=indexed.get((entry['text'],frozenset(entry['refs'])))
                            if ident is None: continue
                            state=states.get(ident,'Açık') if isinstance(states,dict) else 'Açık'
                            plan=plans.get(ident,{'priority':'Normal','deadline':None})
                            due=timing(plan,state,today)
                            counts['tasks_completed' if state=='Tamamlandı' else 'tasks_pending']+=1
                            if due=='Gecikmiş': counts['tasks_overdue']+=1
                            if due=='Bugün': counts['tasks_today']+=1
                            if state!='Tamamlandı':
                                item=hit(rowmap[entry['ident']],entry['kind'],entry['text'],status=state,timing=due,**plan)
                                if item: agenda.append(item)
                                if len(agenda)>20: agenda[:]=nsmallest(10,agenda,key=schedule_key)
                        elif entry['category']=='decisions' and len(recent_decisions)<10:
                            item=hit(rowmap[entry['ident']],entry['kind'],entry['text'])
                            if item: recent_decisions.append(item)
                    try:
                        marks=source_marks(home,data)
                        counts['marks']+=len(marks)
                        for ident,items in match_marks(rowmap,marks).items():
                            if len(marked)>=10: break
                            item=hit(rowmap[ident],'İşaretli konuşma',rowmap[ident].get('text',''),evidence=' · '.join(m['note'] for m in items)[:2400])
                            if item: marked.append(item)
                    except (OSError,ValueError,KeyError,TypeError,AttributeError):
                        dashboard_warnings+=1
                elif view == 'people':
                    for label,row in people.items():
                        name=names.get(label) or label
                        yield hit(row,'Kayıt içi konuşmacı',name,
                                              evidence=str(row.get('text','')),person_label=label)
                elif view in ('memory','graph','tasks','projects'):
                    for entry in ledger:
                        stopped()
                        category=entry['category']
                        if view=='tasks' and category!='actions': continue
                        if view=='projects' and category!='projects': continue
                        row=rowmap[entry['ident']]
                        extra=dict(evidence=entry['evidence'],refs=entry['refs'],owner=entry['owner'],due=entry['due'])
                        if category=='actions':
                            ident=indexed.get((entry['text'],frozenset(entry['refs'])))
                            if ident is not None:
                                extra['task_key']=ident
                                extra['status']=states.get(extra['task_key'],'Açık') if isinstance(states,dict) else 'Açık'
                                plan=plans.get(ident,{'priority':'Normal','deadline':None})
                                extra.update(plan,timing=timing(plan,extra['status'],today))
                        yield hit(row,entry['kind'],entry['text'],**extra)
                    if view in ('memory','graph'):
                        for row in rowmap.values():
                            stopped()
                            yield hit(row,'Transkript',row.get('text',''))
            for candidate in candidates():
                stopped()
                if not candidate: continue
                if task_status is not None and task_status not in (candidate.get('status'),candidate.get('timing')): continue
                matched=0
                if alternatives:
                    words=terms(' '.join(str(candidate.get(k) or '') for k in ('title','kind','text','speaker','owner','due','evidence','priority','deadline','timing')))
                    matched=sum(bool(options & words) for options in alternatives)
                if q and not matched: continue
                matches += 1
                yield dict(candidate,score=matched/max(1,len(q)))

    hits = (nsmallest(limit,results(),key=lambda h:(-h['score'],*schedule_key(h)))
            if view=='tasks' else nlargest(limit,results(),key=lambda h:h['score']))
    result=dict(counts=dict(counts),hits=hits,total=matches)
    if view=='home':
        try: counts['decision_reviews']=len(load_history(home))
        except (OSError,ValueError,TypeError):
            dashboard_warnings+=1
        result.update(counts=dict(counts),dashboard=dict(agenda=nsmallest(10,agenda,key=schedule_key),
                      decisions=recent_decisions,marked=marked,warnings=dashboard_warnings))
    return result

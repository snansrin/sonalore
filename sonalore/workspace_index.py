"""Bounded, read-only projections of the authoritative report archive."""
from collections import Counter
from heapq import nlargest,nsmallest
from .archive import report_index, archive_title
from .core import load
from .memory_ledger import ledger_entries
from .memory import terms
from .report import stamp
from .review import task_id, task_states
from .accepted_tasks import task_sections
from .task_planning import load_plans,timing,schedule_key

VIEWS = ('home', 'records', 'memory', 'graph', 'tasks', 'people', 'projects')


def snapshot(home, view='home', query='', limit=120, cancel=None, task_status=None):
    if view not in VIEWS:
        raise ValueError('Bilinmeyen çalışma alanı.')
    if task_status is not None and (view != 'tasks' or task_status not in ('Açık','Devam ediyor','Tamamlandı','Gecikmiş','Bugün','Yaklaşan','Tarihsiz')):
        raise ValueError('Geçersiz görev filtresi.')
    limit = min(200, max(1, int(limit)))
    q = terms(query[:400])
    counts = Counter()
    matches = 0

    def results():
        nonlocal matches
        for directory in report_index(home):
            if cancel is not None and cancel.is_set():
                raise InterruptedError('Arama iptal edildi.')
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
            candidates = []
            if view == 'home':
                first=next(iter(rowmap.values()),None)
                if first: candidates.append(hit(first,'Kayıt',first.get('text','')))
            elif view == 'people':
                for label,row in people.items():
                    name=names.get(label) or label
                    candidates.append(hit(row,'Kayıt içi konuşmacı',name,
                                          evidence=str(row.get('text','')),person_label=label))
            elif view in ('memory','graph','tasks','projects'):
                for entry in ledger:
                    category=entry['category']
                    if view=='tasks' and category!='actions': continue
                    if view=='projects' and category!='projects': continue
                    row=rowmap[entry['ident']]
                    extra=dict(evidence=entry['evidence'],refs=entry['refs'],owner=entry['owner'],due=entry['due'])
                    if category=='actions':
                        note=next((n for n in sections.get('actions',[]) if isinstance(n,dict) and n.get('text')==entry['text'] and set(n.get('refs',[]))==set(entry['refs'])),None)
                        if note is not None:
                            extra['task_key']=task_id(note)
                            extra['status']=states.get(extra['task_key'],'Açık') if isinstance(states,dict) else 'Açık'
                            plan=plans.get(task_id(note),{'priority':'Normal','deadline':None})
                            extra.update(plan,timing=timing(plan,extra['status']))
                    candidates.append(hit(row,entry['kind'],entry['text'],**extra))
                if view in ('memory','graph'):
                    for row in rowmap.values():
                        candidates.append(hit(row,'Transkript',row.get('text','')))
            for candidate in candidates:
                if not candidate: continue
                if task_status is not None and task_status not in (candidate.get('status'),candidate.get('timing')): continue
                words = terms(' '.join(str(candidate.get(k) or '') for k in ('title','kind','text','speaker','owner','due','evidence','priority','deadline','timing')))
                # Match Turkish possessive forms such as bütçe / bütçesi in source text.
                matched = sum(word in words or (
                    len(word) >= 3 and word.isalpha() and
                    any(word + suffix in words for suffix in ('ı', 'i', 'u', 'ü', 'sı', 'si', 'su', 'sü'))
                ) for word in q)
                if q and not matched: continue
                matches += 1
                yield dict(candidate,score=matched/max(1,len(q)))

    hits = (nsmallest(limit,results(),key=lambda h:(-h['score'],*schedule_key(h)))
            if view=='tasks' else nlargest(limit,results(),key=lambda h:h['score']))
    return dict(counts=dict(counts),hits=hits,total=matches)

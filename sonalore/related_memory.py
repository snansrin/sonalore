"""Explainable related-record search; lexical overlap is not a decision conflict."""
from heapq import nlargest
from .archive import report_index,archive_title
from .core import load
from .memory import terms
from .memory_ledger import ledger_entries
from .report import stamp

STOP={'bir','bu','şu','ve','ile','için','olarak','olan','oldu','daha','çok',
      'the','and','for','with','that','this','from','was','are','will'}
MAX_RESULTS=40


def keywords(value):
    return {word for word in terms(value[:2400]) if len(word)>=3 and word.isalpha() and word not in STOP}


def anchor_source(home,anchor):
    directories=report_index(home)
    if anchor['directory'] not in directories:
        raise ValueError('Seçilen kayıt artık arşivde değil.')
    original=load(anchor['directory']/'transcript.json')
    if anchor['ident'] not in {r['id'] for r in original['rows']}:
        raise ValueError('Seçilen kaynak artık mevcut değil.')
    return directories,original.get('source')


def related_records(home,anchor,cancel=None,*,limit=MAX_RESULTS):
    query=keywords(anchor['text'])
    if not query:
        return []
    directories,source=anchor_source(home,anchor)
    def hits():
        for directory in directories:
            if cancel is not None and cancel.is_set():
                raise InterruptedError('Arama iptal edildi.')
            if directory==anchor['directory']:
                continue
            try:
                data=load(directory/'transcript.json')
                rows=data['rows']
                if not isinstance(rows,list) or (source and data.get('source')==source):
                    continue
                title=archive_title(directory)
                try:
                    sections=load(directory/'notes.json')['sections']
                except (OSError,ValueError,KeyError,TypeError):
                    sections={}
                entries=ledger_entries(rows,sections)
            except (OSError,ValueError,KeyError,TypeError,AttributeError):
                continue
            def candidate(ident,kind,body,evidence,start):
                if not isinstance(body,str):
                    return None
                words=keywords(body)
                shared=query&words
                if len(shared)<min(2,len(query)):
                    return None
                return dict(directory=directory,ident=ident,title=title,kind=kind,
                            text=body[:2400],evidence=str(evidence)[:2400],time=stamp(float(start)),
                            shared=sorted(shared),score=len(shared)/len(query|words))
            candidates=[]
            for entry in entries:
                if entry['category'] in ('decisions','actions','projects'):
                    hit=candidate(entry['ident'],entry['kind'],entry['text'],entry['evidence'],entry['start'])
                    if hit:
                        candidates.append(hit)
            for row in rows:
                if cancel is not None and cancel.is_set():
                    raise InterruptedError('Arama iptal edildi.')
                try:
                    hit=candidate(row['id'],'Transkript',row['text'],row['text'],row['start'])
                    if hit:
                        candidates.append(hit)
                except (KeyError,TypeError,ValueError,OverflowError):
                    continue
            # Avoid flooding the comparison with repeated segments from one recording.
            yield from nlargest(5,candidates,key=lambda r:(r['score'],r['kind']!='Transkript'))
    return nlargest(max(1,min(MAX_RESULTS,int(limit))),hits(),
                    key=lambda r:(r['score'],r['kind']!='Transkript'))


def related_semantic(home,anchor,cancel=None,*,embedder=None,progress=None):
    """Reuse installed embeddings, but don't replace the global archive cache."""
    from .semantic_memory import search_semantic
    _,source=anchor_source(home,anchor)
    hits,info=search_semantic(home,anchor['text'],limit=MAX_RESULTS,embedder=embedder,
                              cancel=cancel,progress=progress,exclude_directory=anchor['directory'],
                              exclude_source=source,per_directory=5)
    query=keywords(anchor['text'])
    result=[]
    for hit in hits:
        # Resolve full evidence from the same local report rather than compare previews.
        if cancel is not None and cancel.is_set():
            raise InterruptedError('Arama iptal edildi.')
        try:
            data=load(hit['directory']/'transcript.json')
            if source and data.get('source')==source:
                continue
            row=next((r for r in data['rows'] if r['id']==hit['ident']),None)
            if row is None or row['text'].strip()[:400]!=hit['text']:
                continue
            text=row['text'][:2400]
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            continue
        result.append(dict(hit,text=text,evidence=text,kind='Anlamsal transkript',
                           shared=sorted(query&keywords(text))))
    return result,info

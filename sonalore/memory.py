"""Search the durable local archive without a duplicate database or network calls."""
from heapq import nlargest
from .archive import report_index, archive_title
from .core import load
from .quality import tokens
from .report import stamp


def terms(value):
    return set(tokens(value))


def search_memory(home, query, limit=60):
    q=terms(query[:400])
    if not q: return []
    def hits():
        for directory in report_index(home):
            try:
                data=load(directory/'transcript.json')
                rows=data['rows']
                title=archive_title(directory)
                title_words=terms(title)
                if not isinstance(rows,list): continue
            except (OSError,ValueError,KeyError,TypeError):
                continue
            for row in rows:
                try:
                    text=row['text']
                    match=q & (terms(text) | terms(row.get('speaker','')))
                    if not match: continue
                    score=4*len(match)/len(q)+len(q & title_words)/len(q)
                    yield dict(score=score,directory=directory,ident=row['id'],title=title,
                               time=stamp(float(row['start']))[:8],text=text[:400],speaker=row.get('speaker','UNKNOWN'))
                except (KeyError,TypeError,ValueError,OverflowError):
                    continue
    return nlargest(min(100,max(1,int(limit))),hits(),key=lambda x:x['score'])

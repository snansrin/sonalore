"""Bounded, local multilingual semantic archive retrieval.

The archive is authoritative; vectors are a disposable cache keyed by source
content and installed model digest. No query text or transcript text is stored
in the vector cache. Scores are retrieval heuristics, not factual confidence.
"""
import json
import math
from heapq import nlargest
from urllib.request import Request,build_opener,ProxyHandler,HTTPRedirectHandler
from .archive import report_index,archive_title
from .core import load,write,key
from .privacy import check_model_info
from .memory import terms
from .report import stamp

MODEL='qwen3-embedding:0.6b'
CACHE='memory-vectors.json'
MAX_ROWS=600
BATCH=16
VERSION='semantic-v1'
MAX_CACHE_BYTES=32*1024**2


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None


def unit(values):
    if not isinstance(values,list) or not 16<=len(values)<=4096:
        raise ValueError('Anlamsal model geçersiz vektör döndürdü.')
    if any(not isinstance(x,(float,int)) or not math.isfinite(x) for x in values):
        raise ValueError('Anlamsal model geçersiz vektör döndürdü.')
    norm=math.sqrt(sum(x*x for x in values))
    if not norm or not math.isfinite(norm): raise ValueError('Boş anlamsal vektör.')
    return [round(x/norm,7) for x in values]


class LocalEmbedder:
    def __init__(self):
        self.opener=build_opener(ProxyHandler({}),NoRedirect())
        tags=self.request('tags',None,10)
        digest=next((x.get('digest') for x in tags.get('models',[]) if x.get('name')==MODEL),None)
        if not isinstance(digest,str) or not digest:
            raise ValueError('Anlamsal model hazır değil.')
        check_model_info(self.request('show',{'model':MODEL},15))
        self.signature=digest

    def request(self,endpoint,body,timeout):
        req=Request('http://127.0.0.1:11434/api/'+endpoint,
                    None if body is None else json.dumps(body).encode(),
                    {'Content-Type':'application/json'})
        with self.opener.open(req,timeout=timeout) as response:
            return json.load(response)

    def encode(self,texts):
        result=self.request('embed',{'model':MODEL,'input':texts,'truncate':False},120)
        vectors=result.get('embeddings')
        if not isinstance(vectors,list) or len(vectors)!=len(texts):
            raise ValueError('Anlamsal model sonuç sayısı uyuşmuyor.')
        return [unit(x) for x in vectors]


def source_rows(home,*,exclude_directory=None,exclude_source=None):
    for directory in report_index(home):
        if directory==exclude_directory:
            continue
        try:
            data=load(directory/'transcript.json')
            if exclude_source and data.get('source')==exclude_source:
                continue
            rows=data['rows']
            title=archive_title(directory)
            if not isinstance(rows,list): continue
        except (OSError,ValueError,KeyError,TypeError):
            continue
        for row in rows:
            try:
                text=row['text'].strip()
                if not text: continue
                speaker=row.get('speaker','UNKNOWN')
                hit=dict(directory=directory,ident=row['id'],title=title,
                         time=stamp(float(row['start']))[:8],text=text[:400],speaker=speaker)
                payload=text[:2400]
                ident=key([str(directory.resolve()),row['id'],title,speaker,payload])
                yield ident,payload,hit
            except (KeyError,TypeError,ValueError,AttributeError,OverflowError):
                continue


def search_semantic(home,query,*,limit=60,embedder=None,cancel=None,progress=None,
                    exclude_directory=None,exclude_source=None,per_directory=None):
    query=query.strip()[:400]
    if not query: return [],dict(scanned=0,truncated=False)
    def stopped():
        if cancel is not None and cancel.is_set(): raise InterruptedError('Arama iptal edildi.')
    stopped()
    embedder=embedder or LocalEmbedder()
    cachefile=home/CACHE
    try:
        if cachefile.stat().st_size > MAX_CACHE_BYTES: raise ValueError('Büyük indeks önbelleği')
        data=load(cachefile)
        old=data['vectors'] if data.get('signature')==[VERSION,embedder.signature] else {}
        if not isinstance(old,dict): old={}
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        old={}
    from itertools import islice
    restricted=exclude_directory is not None or bool(exclude_source)
    selected=list(islice(source_rows(home,exclude_directory=exclude_directory,exclude_source=exclude_source),MAX_ROWS+1))
    truncated=len(selected)>MAX_ROWS
    selected=selected[:MAX_ROWS]
    if not selected:
        stopped()
        if not restricted:
            cachefile.unlink(missing_ok=True)
        return [],dict(scanned=0,truncated=False)
    q=embedder.encode(['Instruct: Given a search query, retrieve relevant meeting or conversation excerpts.\nQuery: '+query])[0]
    vectors={}
    missing=[]
    for ident,payload,hit in selected:
        if ident in old:
            try:
                vector=unit(old[ident])
                if len(vector)==len(q): vectors[ident]=vector; continue
            except ValueError: pass
        missing.append((ident,payload))
    for i in range(0,len(missing),BATCH):
        stopped()
        batch=missing[i:i+BATCH]
        if progress: progress(min(i+len(batch),len(missing)),len(missing))
        result=embedder.encode([payload for _,payload in batch])
        if len(result)!=len(batch) or any(len(v)!=len(q) for v in result):
            raise ValueError('Anlamsal model boyutu değişti.')
        for (ident,_),v in zip(batch,result): vectors[ident]=v
    stopped()
    # Remove old/trashed/edited vectors rather than retaining an archive shadow.
    if not restricted:
        payload=json.dumps(dict(signature=[VERSION,embedder.signature],vectors=vectors), separators=(',', ':'))
        if len(payload.encode('utf-8')) <= MAX_CACHE_BYTES:
            write(cachefile,payload)
        else:
            cachefile.unlink(missing_ok=True)
    qwords=terms(query)
    hits=[]
    for ident,payload,hit in selected:
        cosine=sum(x*y for x,y in zip(q,vectors[ident]))
        lexical=len(qwords & (terms(payload)|terms(hit['title'])|terms(hit['speaker'])))/max(1,len(qwords))
        if cosine<.35 and lexical==0: continue
        hits.append(dict(hit,score=.8*cosine+.2*lexical,cosine=cosine))
    if per_directory is not None:
        from collections import Counter
        counts=Counter()
        bounded=[]
        for hit in sorted(hits,key=lambda h:h['score'],reverse=True):
            if counts[hit['directory']]<max(1,int(per_directory)):
                counts[hit['directory']]+=1
                bounded.append(hit)
        hits=bounded
    return nlargest(min(100,max(1,int(limit))),hits,key=lambda h:h['score']),dict(scanned=len(selected),truncated=truncated)

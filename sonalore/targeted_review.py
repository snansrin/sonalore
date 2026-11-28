"""Bounded second-pass suggestions; never automatically rewrite evidence."""
import math
import wave
from .quality import tokens
from .progress import stage

VERSION = 'targeted-review-v1'


def confidence(row):
    value=row.get('confidence')
    return float(value) if isinstance(value,(float,int)) and math.isfinite(value) and 0<=value<=1 else None


def candidates(rows, duration, limit=8, budget=60):
    """At most eight short suspect intervals, at most 60 seconds; short recordings get a 3-second minimum budget."""
    remaining=min(budget,max(3,duration*.1))
    ranked=[]
    for i,row in enumerate(rows):
        score=confidence(row)
        if score is None or score>=.65: continue
        start,end=row['start'],row['end']
        if not (0<=start<end<=duration+.1 and .4<=end-start<=15): continue
        ranked.append((score,i,row))
    chosen=[]
    for _,i,row in sorted(ranked,key=lambda x:(x[0],x[1])):
        length=row['end']-row['start']
        if length>remaining: continue
        chosen.append(i); remaining-=length
        if len(chosen)>=limit: break
    return chosen


def clip_pcm(source,target,start,end):
    with wave.open(str(source),'rb') as src:
        rate=src.getframerate()
        first=max(0,round(start*rate)); last=min(src.getnframes(),round(end*rate))
        if last<=first: raise ValueError('Boş konuşma aralığı.')
        src.setpos(first)
        with wave.open(str(target),'wb') as out:
            out.setparams(src.getparams())
            out.writeframes(src.readframes(last-first))


def suggest(rows, audio, clip, engine, language, duration):
    result=[]
    selected=candidates(rows,duration)
    for index in selected:
        row=rows[index]
        stage('Düşük güvenli bölüm ikinci kez inceleniyor')
        clip_pcm(audio,clip,row['start'],row['end'])
        retry=engine.transcribe(clip, quality='precision', language=language, progress=False)
        segments=retry['rows']
        text=' '.join(' '.join(r['text'].split()) for r in segments).strip()
        scores=[confidence(r) for r in segments]
        if not scores or any(x is None for x in scores): continue
        score=sum(scores)/len(scores)
        before=confidence(row)
        if score<.75 or score-before<.12 or len(text)>8000: continue
        if not tokens(text,language=='tr') or tokens(text,language=='tr')==tokens(row['text'],language=='tr'): continue
        # Reject very short partial results and implausibly expanded alternatives.
        a,b=len(tokens(row['text'],language=='tr')),len(tokens(text,language=='tr'))
        if not .6<=b/max(1,a)<=1.7: continue
        result.append(dict(index=index,text=text,confidence=round(score,4),original_confidence=before))
    return dict(attempted=len(selected),suggestions=result)


def attach(rows,result):
    updated=[dict(row) for row in rows]
    for item in result['suggestions']:
        updated[item['index']]['retry_suggestion']={k:v for k,v in item.items() if k!='index'}
    return updated


def uncertain_words(data, threshold=.55):
    """Map low-confidence timed words to their original single-recording rows.

    Do not pretend a low probability means a proven spelling error. Do not
    align original ASR words with manually edited text.
    """
    if data.get('sources') or not data.get('words'): return {}
    rows=sorted((r for r in data.get('rows',[]) if not r.get('edited') and 'start' in r and 'end' in r),
                key=lambda r:r['start'])
    result={}
    cursor=0
    for w in sorted(data.get('words',[]),key=lambda w:w['start']):
        p=w.get('probability')
        if not isinstance(p,(int,float)) or not math.isfinite(p) or not 0<=p<threshold: continue
        start,end=w['start'],w['end']
        if end<start: continue
        mid=(start+end)/2
        while cursor<len(rows) and rows[cursor]['end']<mid: cursor+=1
        if cursor==len(rows): break
        r=rows[cursor]
        if r['start']<=mid<=r['end'] and 'id' in r:
            text=w.get('text','').strip()
            if text:
                items=result.setdefault(r['id'],[])
                if len(items)<20: items.append(text)
    return result

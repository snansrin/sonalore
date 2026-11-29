"""Permutation-invariant speaker error measurement on annotated local turns.

No collar; overlap included. Exact optimal label mapping for <=14 speakers.
This is an explicit evaluation protocol, not a claim of real-world accuracy.
"""
import math
from functools import lru_cache
from .speaker_evidence import activity_spans


def score_turns(reference, hypothesis):
    def validate(turns):
        if not isinstance(turns,list):
            raise ValueError('Konuşmacı aralık listesi gerekli.')
        for turn in turns:
            if not isinstance(turn,dict):
                raise ValueError('Geçersiz konuşmacı aralığı.')
            start,end,label=turn.get('start'),turn.get('end'),turn.get('speaker')
            if not isinstance(start,(int,float)) or not isinstance(end,(int,float)) or not (math.isfinite(start) and math.isfinite(end) and 0<=start<end) or not isinstance(label,str) or not label.strip() or label=='UNKNOWN':
                raise ValueError('Referans ve tahmin için geçerli anonim konuşmacı aralıkları gerekli.')
        return sorted({t['speaker'] for t in turns})
    ref, hyp=validate(reference),validate(hypothesis)
    if not ref or max(len(ref),len(hyp))>14:
        raise ValueError('En az bir referans, en fazla 14 konuşmacı etiketi gerekli.')
    # Use distinct active sets, not raw sum of overlapping duplicate turns.
    spans=[list(activity_spans(reference)),list(activity_spans(hypothesis))]
    boundaries=sorted({p for side in spans for a,b,_ in side for p in (a,b)})
    weights=[[0.0 for _ in hyp] for _ in ref]
    ri={label:i for i,label in enumerate(ref)}
    hi={label:i for i,label in enumerate(hyp)}
    cursors=[0,0]
    total=miss=false_alarm=possible=0.0
    for start,end in zip(boundaries,boundaries[1:]):
        duration=end-start
        active=[]
        for i,side in enumerate(spans):
            while cursors[i]<len(side) and side[cursors[i]][1]<=start:
                cursors[i]+=1
            active.append(side[cursors[i]][2] if cursors[i]<len(side) and side[cursors[i]][0]<=start<side[cursors[i]][1] else ())
        a,b=active
        total+=duration*len(a)
        miss+=duration*max(0,len(a)-len(b))
        false_alarm+=duration*max(0,len(b)-len(a))
        possible+=duration*min(len(a),len(b))
        for x in a:
            for y in b:
                weights[ri[x]][hi[y]]+=duration
    @lru_cache(None)
    def best(i,mask):
        if i==len(ref):
            return 0.0
        result=best(i+1,mask)
        for j in range(len(hyp)):
            if not mask&(1<<j):
                result=max(result,weights[i][j]+best(i+1,mask|(1<<j)))
        return result
    confusion=max(0.0,possible-best(0,0))
    return dict(reference_speaker_seconds=total,miss_seconds=miss,false_alarm_seconds=false_alarm,
                confusion_seconds=confusion,der=(miss+false_alarm+confusion)/total,
                reference_speakers=len(ref),hypothesis_speakers=len(hyp),collar_seconds=0,overlap_included=True)

"""Recording-local voice comparison: no biometric identity or stored embeddings."""
import math
from statistics import median
from .speaker_evidence import clean_turns


def sample_spans(turns, max_speakers=12, clips=3):
    groups={}
    for turn in clean_turns(turns):
        if turn['end']-turn['start']>=2:
            groups.setdefault(turn['speaker'],[]).append(turn)
    ranked=sorted(groups,key=lambda k:(-sum(t['end']-t['start'] for t in groups[k]),k))[:max_speakers]
    result={}
    for label in ranked:
        ordered=sorted(groups[label],key=lambda t:(-(t['end']-t['start']),t['start']))
        chosen=[]
        # Prefer independent turns, then non-overlapping samples within a long turn.
        for t in ordered[:clips]:
            first=t['start']
            last=min(t['end'],first+6)
            chosen.append((first,last))
        for t in ordered[:clips]:
            first=min(t['end'],t['start']+6)
            while t['end']-first>=2 and len(chosen)<clips:
                last=min(t['end'],first+6)
                chosen.append((first,last))
                first=last
        result[label]=chosen
    return result


def unit(vector):
    try:
        values=tuple(float(x) for x in vector)
        if not values or not all(math.isfinite(x) for x in values):
            return None
        norm=math.sqrt(sum(x*x for x in values))
        return tuple(x/norm for x in values) if norm>1e-10 else None
    except (TypeError,ValueError,OverflowError):
        return None


def similarity(a,b):
    if len(a)!=len(b):
        raise ValueError('Ses vektörü boyutları uyuşmuyor.')
    return min(1.,max(-1.,sum(x*y for x,y in zip(a,b))))


def compare_groups(groups):
    """Compare distinct labels against their within-label consistency.

    Scores are cosine similarities, not identity probabilities. Review hints
    are deliberately uncalibrated; no automatic merge or reassignment.
    """
    valid={}
    for label,vectors in groups.items():
        normalized=[v for x in vectors if (v:=unit(x)) is not None]
        if len(normalized)>=2:
            valid[label]=normalized
    within={label:median(similarity(a,b) for i,a in enumerate(vectors) for b in vectors[i+1:])
            for label,vectors in valid.items()}
    pairs=[]
    labels=sorted(valid)
    for i,a in enumerate(labels):
        for b in labels[i+1:]:
            cross=median(similarity(x,y) for x in valid[a] for y in valid[b])
            gap=min(within[a],within[b])-cross
            pairs.append(dict(first=a,second=b,similarity=round(cross,4),
                              within_first=round(within[a],4),within_second=round(within[b],4),
                              review=gap<=.05))
    pairs.sort(key=lambda p:(not p['review'],-p['similarity'],p['first'],p['second']))
    return dict(compared_speakers=len(valid),pairs=pairs[:5],method='local-cosine-review-v1',
                calibrated=False)


def review_recording(wav,turns,extractor):
    import wave
    import numpy as np
    from .progress import stage
    groups={}
    with wave.open(str(wav),'rb') as source:
        if (source.getframerate(),source.getnchannels(),source.getsampwidth())!=(16000,1,2):
            raise ValueError('Ses karşılaştırması 16 kHz mono PCM16 gerektirir.')
        for label,spans in sample_spans(turns).items():
            vectors=[]
            for start,end in spans:
                stage('Konuşmacı ses örnekleri karşılaştırılıyor')
                first=max(0,min(source.getnframes(),round(start*16000)))
                last=max(first,min(source.getnframes(),round(end*16000)))
                if last-first<32000:
                    continue
                source.setpos(first)
                samples=np.frombuffer(source.readframes(last-first),dtype='<i2').astype(np.float32)/32768
                stream=extractor.create_stream()
                stream.accept_waveform(16000,samples)
                stream.input_finished()
                if extractor.is_ready(stream):
                    vectors.append(extractor.compute(stream))
            groups[label]=vectors
    return compare_groups(groups)

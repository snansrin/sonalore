"""Approximate per-label levels from fully attributable source waveform bins."""
import math
from collections import Counter, defaultdict

from .signal_meter import dbfs


def exclusive_spans(turns, start, end):
    """Merge adjacent single-label intervals; unknown/overlap remains excluded."""
    events = defaultdict(Counter)
    for label,a,b in turns:
        a,b = float(a),float(b)
        if not (math.isfinite(a) and math.isfinite(b)):
            continue
        a,b = max(start,a),min(end,b)
        if a<b:
            events[a][label] += 1
            events[b][label] -= 1
    active = Counter()
    spans = []
    previous = start
    for point,changes in sorted(events.items()):
        if len(active)==1 and previous<point:
            label = next(iter(active))
            if label and label!='UNKNOWN':
                if spans and spans[-1][0]==label and spans[-1][2]==previous:
                    spans[-1]=(label,spans[-1][1],point)
                else:
                    spans.append((label,previous,point))
        active.update(changes)
        active = +active
        previous = point
    return spans


def speaker_levels(data,turns):
    """Conservative bin attribution; discard bins that cross an uncertain boundary."""
    if not data:
        return []
    peaks,rms = data.get('peaks',()),data.get('rms',())
    start,end = data['start'],data['end']
    if not peaks or len(peaks)!=len(rms) or not end>start:
        return []
    spans = exclusive_spans(turns,start,end)
    width = (end-start)/len(peaks)
    measurements = {}
    j = 0
    for i,(peak,average) in enumerate(zip(peaks,rms)):
        a,b = start+i*width,start+(i+1)*width
        while j<len(spans) and spans[j][2]<=a+1e-9:
            j+=1
        if j==len(spans):
            break
        label,lo,hi=spans[j]
        if a<lo-1e-9 or b>hi+1e-9:
            continue
        if not (math.isfinite(peak) and math.isfinite(average) and 0<=average<=peak<=1):
            continue
        acc = measurements.setdefault(label,[0.,0.,0.])
        acc[0]+=width
        acc[1]+=average*average*width
        acc[2]=max(acc[2],peak)
    rows=[]
    for label,(duration,energy,peak) in sorted(measurements.items()):
        rms_db = dbfs(math.sqrt(energy/duration))
        peak_db = dbfs(peak)
        # Suggestions are bounded, with no amplification of near-silence.
        gain = None if rms_db < -50 or duration < 1 else max(-12,min(12,-20-rms_db,-1.5-peak_db))
        rows.append(dict(label=label,seconds=duration,rms_dbfs=rms_db,
                         peak_dbfs=peak_db,suggested_gain_db=gain))
    return rows

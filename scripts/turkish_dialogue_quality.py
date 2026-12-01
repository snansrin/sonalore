"""Natural Turkish conversations with isolated reference channels.

Only public audio and its published activity labels are downloaded. Outputs
contain metrics, not audio, transcripts, face data, or speaker identities.
"""
import argparse
import csv
import json
import math
import os
import tempfile
import wave
from pathlib import Path
from sonalore.core import normalize,pcm_input
from sonalore.voice_benchmark import separation_scores,sweep_turns
from sonalore.speaker_evidence import activity_spans
from scripts.turkish_mix_quality import write_wav,RATE,THRESHOLDS

DATASET='tugrulbayrak/Real-TurnTurk'
REVISION='cfe5a85098654fffe01d5a18f58ffa15bd29913a'
# Speaker-disjoint calibration and validation: published channel codes.
CASES=(('rec01','p06','p03','calibration'),('rec05','p05','p06','calibration'),
       ('rec04','p01','p02','validation'),('rec06','p04','p01','validation'))
SECONDS=120
HOP=.0625
WINDOW=8


def read_activity(path,left,right,duration=SECONDS):
    frames={left:set(),right:set()}
    with Path(path).open(encoding='utf-8-sig',newline='') as stream:
        for row in csv.DictReader(stream):
            person=row['person']
            if person not in frames or row['speaking'] not in ('0','1'):
                raise ValueError('Unexpected published activity labels.')
            t=float(row['t_sec'])
            frame=int(row['frame'])
            if abs(t-frame*HOP)>.002:
                raise ValueError('Unexpected reference time grid.')
            if 0<=t<duration and row['speaking']=='1':
                frames[person].add(frame)
    result=[]
    for label,person in zip(('SOURCE_A','SOURCE_B'),(left,right)):
        start=last=None
        for frame in sorted(frames[person]):
            if last is not None and frame!=last+1:
                result.append(dict(start=start*HOP,end=min(duration,(last+1)*HOP),speaker=label))
                start=None
            if start is None: start=frame
            last=frame
        if last is not None:
            result.append(dict(start=start*HOP,end=min(duration,(last+1)*HOP),speaker=label))
    if len({t['speaker'] for t in result})!=2:
        raise ValueError('Both reference channels must contain activity.')
    return result


def select_windows(turns,duration=SECONDS,limit=2):
    candidates=[]
    for start in range(0,duration-WINDOW+1,4):
        counts=[0.,0.]; overlap=0.
        for a,b,labels in activity_spans(turns,start,start+WINDOW):
            for i,label in enumerate(('SOURCE_A','SOURCE_B')):
                if label in labels: counts[i]+=b-a
            if len(labels)==2: overlap+=b-a
        if min(counts)>=1 and overlap>=.25:
            candidates.append((overlap,min(counts),start))
    result=[]
    for _,_,start in sorted(candidates,key=lambda x:(-x[0],-x[1],x[2])):
        if all(abs(start-other)>=WINDOW for other in result):
            result.append(start)
        if len(result)==limit: break
    if not result:
        raise ValueError('No eligible overlap window in fixed prefix.')
    return sorted(result)


def choose_dialogue_block(turns,duration,seconds=SECONDS):
    """First full non-overlapping block with eligible overlap, reference only."""
    for offset in range(0,duration-seconds+1,seconds):
        clipped=[dict(start=max(t['start'],offset)-offset,end=min(t['end'],offset+seconds)-offset,speaker=t['speaker'])
                 for t in turns if t['end']>offset and t['start']<offset+seconds]
        try:
            windows=select_windows(clipped,seconds)
        except ValueError:
            continue
        return offset,clipped,windows
    raise ValueError('No eligible overlap block in published dialogue.')


def prepare(folder):
    import numpy as np
    from huggingface_hub import hf_hub_download
    folder.mkdir(parents=True,exist_ok=False)
    for index,(record,left,right,split) in enumerate(CASES):
        def public(suffix):
            return Path(hf_hub_download(DATASET,f'{record}/{record}__{suffix}',repo_type='dataset',revision=REVISION,token=False))
        case=folder/str(index); case.mkdir()
        activity=public('speech_activity.csv')
        channels=[]
        with tempfile.TemporaryDirectory() as tmp:
            for suffix in (f'L_{left}.webm',f'R_{right}.webm'):
                wav=Path(tmp)/'normalized.wav'
                normalize(public(suffix),wav)
                samples=pcm_input(wav)
                if len(samples)<SECONDS*RATE: raise ValueError('Incomplete fixed audio prefix.')
                channels.append(samples)
        duration=min(len(x) for x in channels)//RATE
        turns=read_activity(activity,left,right,duration)
        offset,turns,windows=choose_dialogue_block(turns,duration)
        channels=[x[offset*RATE:(offset+SECONDS)*RATE].copy() for x in channels]
        gain=.85/max(float(np.max(np.abs(channels[0]+channels[1]))),.85)
        a,b=[x*gain for x in channels]
        for name,signal in [('mixture',a+b),('source-a',a),('source-b',b)]:
            write_wav(case/(name+'.wav'),signal)
        (case/'reference.json').write_text(json.dumps(dict(turns=turns,split=split,windows=windows,offset_seconds=offset)),encoding='utf-8')


from sonalore.isolation import consistency_candidates,postprocess_pair


def speakers(folder,home):
    from sonalore import open_speakers as sp
    cases=[]
    for case in sorted(folder.iterdir()):
        meta=json.loads((case/'reference.json').read_text())
        pcm=pcm_input(case/'mixture.wav')
        predictions=[]
        for threshold in THRESHOLDS:
            model=sp.build(home,threshold=threshold)
            predictions.append((threshold,sp.turns(model,pcm)))
            del model
        from sonalore.speaker_score import score_turns
        # Known two participants is supplied by the dataset design, not inferred
        # from the predictions or used to choose a threshold on held-out data.
        model=sp.build(home,num_speakers=2)
        known=score_turns(meta['turns'],sp.turns(model,pcm))
        del model
        cases.append(dict(case=int(case.name),split=meta['split'],offset_seconds=meta['offset_seconds'],results=sweep_turns(meta['turns'],predictions),known_two=known))
    def pooled(split,threshold):
        rows=[next(x for x in c['results'] if x['threshold']==threshold) for c in cases if c['split']==split]
        return sum(x['miss_seconds']+x['false_alarm_seconds']+x['confusion_seconds'] for x in rows)/sum(x['reference_speaker_seconds'] for x in rows)
    best=min(THRESHOLDS,key=lambda t:(pooled('calibration',t),abs(t-.8)))
    known=[c['known_two'] for c in cases if c['split']=='validation']
    known_der=sum(x['miss_seconds']+x['false_alarm_seconds']+x['confusion_seconds'] for x in known)/sum(x['reference_speaker_seconds'] for x in known)
    return dict(metric='DER vs published isolated-channel VAD',cases=cases,calibration_candidate=best,held_out_known_two_der=known_der,
                held_out_candidate_der=pooled('validation',best),held_out_default_der=pooled('validation',.8),
                default_changed=False,reference='published Silero VAD, not independent human boundary annotation')


def isolation(folder,home):
    import numpy as np
    from sonalore.isolation import load_model,model_output,validate_pair,ready
    if not ready(home): raise ValueError('Isolation model not ready.')
    os.environ['HF_HUB_OFFLINE']='1'
    model=load_model(home)
    cases=[]
    for case in sorted(folder.iterdir()):
        meta=json.loads((case/'reference.json').read_text())
        mix=pcm_input(case/'mixture.wav')
        refs=[pcm_input(case/'source-a.wav'),pcm_input(case/'source-b.wav')]
        for start in meta['windows']:
            interval=slice(start*RATE,(start+WINDOW)*RATE)
            signal=mix[interval]
            pcm=np.clip(np.rint(signal*32768),-32768,32767).astype('<i2').tobytes()
            raw=validate_pair(model_output(model,pcm),len(pcm))
            estimates=[np.frombuffer(x,dtype='<i2').astype(np.float32)/32768 for x in raw]
            candidates=consistency_candidates(signal,estimates)
            exported=postprocess_pair(pcm,raw,'consistent_power')
            candidates['exported_power']=[np.frombuffer(x,dtype='<i2').astype(np.float64)/32768 for x in exported]
            scores={name:separation_scores(signal,[r[interval] for r in refs],pair)
                    for name,pair in candidates.items()}
            cases.append(dict(case=int(case.name),split=meta['split'],offset_seconds=meta['offset_seconds']+start,window_seconds=WINDOW,scores=scores))
    def mean(split,method):
        values=[x['scores'][method]['si_sdri_db'] for x in cases if x['split']==split]
        return sum(values)/len(values)
    methods=('raw','consistent_equal','consistent_power')
    candidate=max(methods,key=lambda m:mean('calibration',m))
    return dict(metric='SI-SDRi',cases=cases,calibration_candidate=candidate,
                held_out_raw_db=mean('validation','raw'),held_out_candidate_db=mean('validation',candidate),held_out_exported_power_db=mean('validation','exported_power'),
                default_changed=False,limitations=['small natural-dialogue sample, summed separately recorded channels',
                'candidate selection on disjoint calibration speakers only'])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage',choices=('prepare','speakers','isolation'))
    p.add_argument('fixture',type=Path)
    p.add_argument('--home',type=Path)
    p.add_argument('--output',type=Path)
    a=p.parse_args()
    if a.stage=='prepare': prepare(a.fixture); return
    if a.home is None or a.output is None: p.error('home and output required')
    result=(speakers if a.stage=='speakers' else isolation)(a.fixture,a.home)
    result.update(dataset=DATASET,revision=REVISION,license='Apache-2.0',seconds_per_dialogue=SECONDS,
                  citation='Bayrak et al., 2026, arXiv:2608.22071',speaker_disjoint_split=True)
    a.output.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))
if __name__=='__main__': main()

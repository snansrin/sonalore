"""Controlled mixtures of real public Turkish clips; not natural-meeting DER."""
import argparse
import json
import os
import tempfile
import wave
from pathlib import Path
from scripts.turkish_asr_quality import DATASET,REVISION,BASE,choose_rows,extract_selected
from sonalore.core import normalize,pcm_input
from sonalore.voice_benchmark import separation_scores,sweep_turns

RATE=16000
THRESHOLDS=(.7,.75,.8,.85,.9)


def mix_pair(a,b):
    import numpy as np
    # Exactly 5 seconds per source; a starts at 0 and b at 2 sec.
    # Preserve two aligned clean source arrays, 3 seconds overlap.
    n=5*RATE
    if min(len(a),len(b))<n: raise ValueError('Short public source.')
    def scaled(x):
        x=np.asarray(x[:n],dtype=np.float32)
        rms=float(np.sqrt(np.mean(x*x)))
        if rms<1e-5: raise ValueError('Silent public source.')
        return x/rms
    x,y=scaled(a),scaled(b)
    first=np.zeros(7*RATE,dtype=np.float32)
    second=first.copy()
    first[:n]=x
    second[2*RATE:]=y
    gain=.85/max(float(np.max(np.abs(first+second))),1.)
    first*=gain
    second*=gain
    return first+second,first,second


def energy_turns(channels):
    """Proxy reference: per-channel energy activity, not human speech annotation."""
    import numpy as np
    turns=[]
    hop=RATE//50
    for label,signal in zip(('SOURCE_A','SOURCE_B'),channels):
        frames=signal.reshape(-1,hop)
        rms=np.sqrt(np.mean(frames*frames,axis=1))
        cutoff=max(1e-5,float(np.max(rms))*.04)
        start=None
        for i,on in enumerate([*list(rms>=cutoff),False]):
            if on and start is None: start=i
            if not on and start is not None:
                turns.append(dict(start=start/50,end=i/50,speaker=label))
                start=None
    return turns


def write_wav(path,signal):
    import numpy as np
    pcm=np.clip(np.rint(signal*32768),-32768,32767).astype('<i2')
    with wave.open(str(path),'wb') as out:
        out.setparams((1,2,RATE,0,'NONE','not compressed'))
        out.writeframes(pcm.tobytes())


def prepare(folder):
    from huggingface_hub import hf_hub_download
    def public(name):
        return Path(hf_hub_download(DATASET,BASE+name,repo_type='dataset',revision=REVISION,token=False))
    selected=choose_rows(public('test.tsv'),24)
    folder.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp)
        files=extract_selected(public('audio/test.tar.gz'),selected,work)
        samples=[]
        for name in selected:
            wav=work/'normalized.wav'
            normalize(files[name],wav)
            signal=pcm_input(wav)
            if len(signal)>=5*RATE:
                samples.append(signal[:5*RATE].copy())
            if len(samples)==8: break
        if len(samples)!=8: raise ValueError('Need eight sufficiently long source clips.')
        for i in range(4):
            case=folder/str(i)
            case.mkdir()
            mix,a,b=mix_pair(samples[i*2],samples[i*2+1])
            for name,signal in [('mixture',mix),('source-a',a),('source-b',b)]:
                write_wav(case/(name+'.wav'),signal)
            (case/'reference.json').write_text(json.dumps(energy_turns([a,b])),encoding='utf-8')


def isolation(folder,home):
    import numpy as np
    from sonalore.isolation import load_model,model_output,validate_pair,ready
    if not ready(home): raise ValueError('Isolation model not ready.')
    os.environ['HF_HUB_OFFLINE']='1'
    model=load_model(home)
    cases=[]
    for case in sorted(folder.iterdir()):
        with wave.open(str(case/'mixture.wav'),'rb') as src:
            pcm=src.readframes(src.getnframes())
        estimate=validate_pair(model_output(model,pcm),len(pcm))
        signals=[np.frombuffer(x,dtype='<i2').astype(np.float32)/32768 for x in estimate]
        result=separation_scores(pcm_input(case/'mixture.wav'),
             [pcm_input(case/'source-a.wav'),pcm_input(case/'source-b.wav')],signals)
        cases.append(dict(case=int(case.name),**result))
    return dict(metric='SI-SDRi',cases=cases,mean_si_sdri_db=sum(x['si_sdri_db'] for x in cases)/len(cases),
                limitations=['controlled mixes, not real meeting acoustics','source files are not verified distinct identities'])


def speakers(folder,home):
    from sonalore import open_speakers as sp
    cases=[]
    for case in sorted(folder.iterdir()):
        samples=pcm_input(case/'mixture.wav')
        ref=json.loads((case/'reference.json').read_text())
        predictions=[]
        for threshold in THRESHOLDS:
            model=sp.build(home,threshold=threshold)
            predictions.append((threshold,sp.turns(model,samples)))
            del model
        cases.append(dict(case=int(case.name),results=sweep_turns(ref,predictions)))
    def mean(cases,threshold):
        return sum(next(r['der'] for r in c['results'] if r['threshold']==threshold) for c in cases)/len(cases)
    calibration=cases[:2]; validation=cases[2:]
    best=min(THRESHOLDS,key=lambda x:(mean(calibration,x),abs(x-.8)))
    return dict(metric='source-activity DER proxy',cases=cases,calibration_candidate=best,
                held_out_candidate_der=mean(validation,best),held_out_default_der=mean(validation,.8),
                default_changed=False,limitations=['energy-based source activity proxy, not human annotation',
                 'four controlled mixtures, not natural meetings','distinct source files, no verified speaker identities'])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage',choices=('prepare','isolation','speakers'))
    p.add_argument('fixture',type=Path)
    p.add_argument('--home',type=Path)
    p.add_argument('--output',type=Path)
    args=p.parse_args()
    if args.stage=='prepare':
        prepare(args.fixture)
        return
    if args.home is None or args.output is None: p.error('home and output required')
    result=(isolation if args.stage=='isolation' else speakers)(args.fixture,args.home)
    result.update(dataset=DATASET,dataset_revision=REVISION,license='CC-BY-4.0')
    args.output.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))
if __name__=='__main__': main()

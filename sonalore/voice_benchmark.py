"""Local, opt-in quality measurements. Never upload media or transcript text."""
import math
from .speaker_score import score_turns


def sweep_turns(reference, candidates):
    """Rank thresholds on the supplied labeled calibration recording only."""
    if not candidates:
        raise ValueError('En az bir eşik adayı gerekli.')
    results=[]
    for threshold,turns in candidates:
        if not isinstance(threshold,(int,float)) or not math.isfinite(threshold) or not 0<threshold<1:
            raise ValueError('Kümeleme eşiği 0 ile 1 arasında olmalı.')
        results.append(dict(threshold=threshold,**score_turns(reference,turns)))
    results.sort(key=lambda r:(r['der'],abs(r['threshold']-.8),r['threshold']))
    return results


def speaker_sweep(source,reference,home,thresholds,speakers=None):
    from pathlib import Path
    import tempfile
    from time import perf_counter
    from . import open_speakers
    from .core import normalize,pcm_input,digest
    from .progress import stage
    if not open_speakers.ready(home):
        raise ValueError('Mevcut yerel konuşmacı modeli hazır değil.')
    if not 1<=len(thresholds)<=12 or any(not math.isfinite(t) or not 0<t<1 for t in thresholds):
        raise ValueError('1–12 geçerli eşik gerekli.')
    if speakers is not None and not 1<=speakers<=14:
        raise ValueError('Konuşmacı sayısı 1–14 arasında olmalı.')
    durations={}
    predictions=[]
    before=digest(source)
    with tempfile.TemporaryDirectory(prefix='sonalore-calibration-') as tmp:
        wav=Path(tmp)/'source.wav'
        normalize(source,wav)
        samples=pcm_input(wav)
        for threshold in dict.fromkeys(thresholds):
            stage('Yerel konuşmacı eşik ölçümü')
            started=perf_counter()
            model=open_speakers.build(home,num_speakers=speakers,threshold=threshold)
            turns=open_speakers.turns(model,samples)
            durations[threshold]=perf_counter()-started
            predictions.append((threshold,turns))
            del model
    if digest(source)!=before:
        raise ValueError('Kaynak ölçüm sırasında değişti.')
    return dict(protocol='local-calibration-v1',audio_sha256=before,
                model_signature=open_speakers.signature(home),known_speakers=speakers,
                calibration_only=True,results=[dict(r,seconds=durations[r['threshold']])
                    for r in sweep_turns(reference,predictions)])


def separation_scores(mixture,references,estimates):
    """Permutation-invariant SI-SDR and improvement, with finite score floor.

    Arrays must be aligned, mono, finite and identical in length. Mean removal
    follows SI-SDR; clamp perfect scores at 100 dB. No identity assignment.
    """
    import numpy as np
    if len(references)!=2 or len(estimates)!=2:
        raise ValueError('İki referans ve iki anonim tahmin gerekli.')
    arrays=[np.asarray(x,dtype=np.float64) for x in [mixture,*references,*estimates]]
    if any(x.ndim!=1 or x.size<2 or x.shape!=arrays[0].shape or not np.isfinite(x).all() for x in arrays):
        raise ValueError('Ses dizileri aynı uzunlukta, sonlu ve mono olmalı.')
    mix,r1,r2,e1,e2=[x-x.mean() for x in arrays]
    def score(ref,est):
        energy=float(ref@ref)
        if energy<=1e-15:
            raise ValueError('Sessiz referans SI-SDR için geçersiz.')
        projection=ref*float(est@ref)/energy
        good=float(projection@projection)
        bad=float((est-projection)@(est-projection))
        if good<=1e-15:
            return -100.
        return max(-100.,min(100.,10*math.log10(good/max(bad,good*1e-10))))
    options=[(score(r1,e1),score(r2,e2)),(score(r1,e2),score(r2,e1))]
    best=max(options,key=sum)
    baseline=(score(r1,mix)+score(r2,mix))/2
    separated=sum(best)/2
    return dict(mixture_si_sdr_db=baseline,separated_si_sdr_db=separated,
                si_sdri_db=separated-baseline,permutation_invariant=True,
                score_cap_db=100)


def score_wavs(mixture,references,estimates):
    from .core import pcm_input
    return separation_scores(pcm_input(mixture),[pcm_input(p) for p in references],
                             [pcm_input(p) for p in estimates])

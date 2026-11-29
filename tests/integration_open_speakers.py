import os
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.request import urlretrieve
from sonalore import open_speakers as sp
from sonalore.core import normalize,pcm_input

with tempfile.TemporaryDirectory() as d:
    home=Path(d); sp.prepare(home)
    assert sp.ready(home)
    source=home/'example.wav'
    urlretrieve(sp.RELEASE+'speaker-segmentation-models/0-four-speakers-zh.wav',source)
    pcm=home/'normalized.wav'; normalize(source,pcm)
    model=sp.build(home)
    turns=sp.turns(model,pcm_input(pcm))
    labels={t['speaker'] for t in turns}
    assert 2<=len(labels)<=6, f'Expected multiple automatic clusters, got {len(labels)}'
    print(f'Real public speech test: {len(labels)} automatic anonymous clusters, {len(turns)} turns; fixture contains four speakers.')
    exact=sp.turns(sp.build(home,num_speakers=4),pcm_input(pcm))
    assert len({t['speaker'] for t in exact})==4
    print('Known count mode: four anonymous speaker clusters.')

    review=sp.voice_review(pcm,exact,home)
    assert review['method']=='local-cosine-review-v1'
    assert review['compared_speakers']>=2, review
    assert review['pairs'], review
    assert not review['calibrated']
    assert all(-1<=p['similarity']<=1 for p in review['pairs'])
    print(f"Real installed embedding comparison: {review['compared_speakers']} anonymous clusters; {len(review['pairs'])} review pairs.")

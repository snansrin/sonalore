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
    assert len(labels)>=2, f'Expected multiple automatic clusters, got {len(labels)}'
    print(f'Real public speech test: {len(labels)} automatic anonymous clusters, {len(turns)} turns.')

"""Integration smoke with the pinned public SpeechBrain mixture; no user media."""
import os
import sys
import wave
from pathlib import Path

from huggingface_hub import hf_hub_download
from sonalore.isolation import MODEL,REVISION,RATE,ready,load_model,model_output,validate_pair


def main(home):
    assert ready(home), 'Preparation did not complete the model smoke test'
    sample=Path(hf_hub_download(MODEL,'test_mixture16k.wav',revision=REVISION,token=False))
    with wave.open(str(sample),'rb') as stream:
        assert (stream.getframerate(),stream.getsampwidth(),stream.getnchannels())==(RATE,2,1)
        pcm=stream.readframes(RATE*2)
    assert len(pcm)==RATE*4
    os.environ['HF_HUB_OFFLINE']='1'
    model=load_model(home)
    a,b=validate_pair(model_output(model,pcm),len(pcm))
    assert a!=b, 'Channels must be distinct'
    assert any(a) and any(b), 'Both channels must contain samples'
    print('Pinned real model generated two distinct, nonzero, sample-aligned channels.')
    print('Smoke only: no reference sources available for separation-quality measurement.')


if __name__=='__main__':
    main(Path(sys.argv[1]))

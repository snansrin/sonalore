"""Integration smoke with the pinned public SpeechBrain mixture; no user media."""
import os
import sys
import numpy as np
from scipy.io import wavfile
from pathlib import Path

from huggingface_hub import hf_hub_download
from sonalore.isolation import MODEL,REVISION,RATE,ready,load_model,model_output,validate_pair


def main(home):
    assert ready(home), 'Preparation did not complete the model smoke test'
    sample=Path(hf_hub_download(MODEL,'test_mixture16k.wav',revision=REVISION,token=False))
    rate, signal=wavfile.read(str(sample))
    assert rate==RATE and signal.ndim==1 and len(signal)>=RATE*2
    signal=signal[:RATE*2]
    if np.issubdtype(signal.dtype,np.floating):
        assert np.isfinite(signal).all()
        pcm=np.clip(np.rint(signal*32767),-32768,32767).astype('<i2').tobytes()
    else:
        assert signal.dtype==np.int16
        pcm=signal.astype('<i2').tobytes()
    assert len(pcm)==RATE*4
    os.environ['HF_HUB_OFFLINE']='1'
    model=load_model(home)
    a,b=validate_pair(model_output(model,pcm),len(pcm))
    assert a!=b, 'Channels must be distinct'
    assert any(a) and any(b), 'Both channels must contain samples'
    from sonalore.isolation import postprocess_pair
    improved=postprocess_pair(pcm,[a,b],'consistent_power')
    validate_pair(improved,len(pcm))
    assert improved[0]!=improved[1], 'Experimental channels must remain distinct'
    print('Pinned real model generated two distinct, nonzero, sample-aligned channels; optional power correction checked.')
    print('Smoke only: no reference sources available for separation-quality measurement.')


if __name__=='__main__':
    main(Path(sys.argv[1]))

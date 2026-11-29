"""Synthetic capacity benchmark, not recognition accuracy or model RSS."""
import argparse
import json
import resource
import tempfile
import struct
import time
from pathlib import Path
from sonalore.core import pcm_input
from sonalore.archive import report_index


def peak_mib():
    # Linux ru_maxrss is KiB. This script is run on Linux CI only.
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix='sonalore-scale-') as tmp:
        home=Path(tmp)
        wav=home/'two-hours.wav'
        frames=7200*16000
        length=frames*2
        # Sparse RIFF fixture contains exactly two hours of silence.
        header=struct.pack('<4sI4s4sIHHIIHH4sI',b'RIFF',36+length,b'WAVE',b'fmt ',16,1,1,16000,32000,2,16,b'data',length)
        with wav.open('wb') as stream:
            stream.write(header)
            stream.truncate(44+length)
        import numpy as np
        before=peak_mib()
        started=time.perf_counter()
        samples=pcm_input(wav)
        elapsed=time.perf_counter()-started
        assert samples.shape==(frames,) and samples.dtype==np.float32
        assert samples[0]==samples[-1]==0
        pcm=dict(seconds=elapsed,array_bytes=samples.nbytes,peak_process_rss_mib=peak_mib(),
                 prior_peak_process_rss_mib=before,source_seconds=7200)
        del samples
        reports=home/'reports'; reports.mkdir()
        for i in range(10000):
            folder=reports/f'record-{i:05d}';folder.mkdir()
            (folder/'report.html').touch()
        started=time.perf_counter()
        result=report_index(home)
        elapsed=time.perf_counter()-started
        assert len(result)==10000
        payload=dict(fixture='synthetic-capacity-v1',pcm=pcm,archive=dict(count=len(result),index_seconds=elapsed),
                     limitations=['no Whisper or diarization model loaded','archive index only, not rendering or search','Linux CI hardware'])
        a.output.write_text(json.dumps(payload,indent=2),encoding='utf-8')
        print(json.dumps(payload))

if __name__=='__main__':
    main()

"""Bounded local waveform preview of a real source-audio interval."""
import math
import sys
from array import array
from pathlib import Path
from .media_clock import interval_pcm

RATE = 8000
MAX_SECONDS = 30
BINS = 160


def waveform(path, start, end, *, audio_index=0):
    path=Path(path).resolve(strict=True)
    start,end=float(start),float(end)
    if not path.is_file() or not math.isfinite(start) or not math.isfinite(end) or start<0 or end<=start:
        raise ValueError('Geçersiz ses aralığı.')
    seconds=min(end-start,MAX_SECONDS)
    data=array('h',interval_pcm(path,start,start+seconds,audio_index=audio_index,rate=RATE,timeout=20))
    if sys.byteorder!='little': data.byteswap()
    if not data: raise ValueError('Bu aralıkta ses örneği bulunamadı.')
    width=min(BINS,len(data))
    peaks=[max(abs(x) for x in data[i*len(data)//width:(i+1)*len(data)//width])/32768
           for i in range(width)]
    return dict(start=start,end=start+len(data)/RATE,peaks=peaks)

"""Bounded local waveform preview of a real source-audio interval."""
import math
import sys
from array import array
from pathlib import Path
from .media_clock import interval_pcm, probe_media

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

OVERVIEW_RATE = 4000
OVERVIEW_SECONDS = 1800
OVERVIEW_BINS = 240


def amplitude_bins(data, width):
    """Measure peak and RMS on the same sample-weighted time bins."""
    peaks, rms = [], []
    for i in range(width):
        segment = data[i*len(data)//width:(i+1)*len(data)//width]
        peaks.append(max(abs(x) for x in segment)/32768)
        rms.append(math.sqrt(sum(x*x for x in segment)/len(segment))/32768)
    return peaks,rms


def playback_waveform(path, start, duration=None, *, audio_index=0):
    """Real local peaks for at most the first 30 minutes of this playback."""
    start = float(start)
    if not math.isfinite(start) or start < 0:
        raise ValueError('Geçersiz başlangıç.')
    clock = probe_media(path, audio_index)
    total = clock.get('duration')
    end = start + OVERVIEW_SECONDS
    if total is not None and total > 0:
        end = min(end, total)
    if duration is not None:
        duration = float(duration)
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError('Geçersiz süre.')
        end = min(end, start + duration)
    if end <= start:
        raise ValueError('Bu aralıkta ses yok.')
    data = array('h', interval_pcm(path, start, end, audio_index=audio_index,
                                  rate=OVERVIEW_RATE, timeout=30))
    if sys.byteorder != 'little':
        data.byteswap()
    if not data:
        raise ValueError('Bu aralıkta ses örneği bulunamadı.')
    width = min(OVERVIEW_BINS, len(data))
    peaks,rms = amplitude_bins(data,width)
    return dict(start=start, end=min(end, start+len(data)/OVERVIEW_RATE), peaks=peaks, rms=rms,
                source_end=total if total is not None and total > 0 else None)

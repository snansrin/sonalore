"""Bounded local waveform preview of a real source-audio interval."""
import math
import sys
import tempfile
from array import array
from pathlib import Path
from .media_clock import interval_pcm, interval_pcm_to, probe_media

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


PCM_CHUNK=8192


def stream_amplitude_bins(stream,count,width):
    """Exact existing bin boundaries with a fixed maximum PCM read size."""
    if not 1<=width<=count:
        raise ValueError('Geçersiz ses örneği sayısı.')
    peaks,rms=[],[]
    for i in range(width):
        size=(i+1)*count//width-i*count//width
        remaining=size
        peak=energy=0
        while remaining:
            take=min(PCM_CHUNK,remaining)
            raw=stream.read(take*2)
            if len(raw)!=take*2:
                raise ValueError('Eksik PCM örneği.')
            values=array('h',raw)
            if sys.byteorder!='little':
                values.byteswap()
            for sample in values:
                peak=max(peak,abs(sample))
                energy+=sample*sample
            remaining-=take
        peaks.append(peak/32768)
        rms.append(math.sqrt(energy/size)/32768)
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
    with tempfile.TemporaryFile(mode='w+b') as pcm:
        count=interval_pcm_to(path,start,end,pcm,audio_index=audio_index,
                              rate=OVERVIEW_RATE,timeout=30)
        if not count:
            raise ValueError('Bu aralıkta ses örneği bulunamadı.')
        peaks,rms=stream_amplitude_bins(pcm,count,min(OVERVIEW_BINS,count))
    return dict(start=start, end=min(end, start+count/OVERVIEW_RATE), peaks=peaks, rms=rms,
                source_end=total if total is not None and total > 0 else None)

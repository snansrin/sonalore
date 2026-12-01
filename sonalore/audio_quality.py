"""Conservative, bounded speech-noise heuristic for normalized PCM.

Energy percentiles are indicators, not voice detection or a measured SNR.
Always keep the original media and use unfiltered PCM for diarization.
"""
import math
import wave
from array import array
from pathlib import Path
from .core import normalize

ADAPTIVE_VERSION = 'adaptive-speech-v1'
FRAME = 320  # 20 ms at 16 kHz
MAX_WINDOWS = 3000


def level(mean_square):
    return round(10*math.log10(max(1e-12,mean_square/(32768**2))),1)


def inspect_pcm(path):
    energies = []
    clipped = samples = 0
    with wave.open(str(path),'rb') as stream:
        if (stream.getnchannels(),stream.getsampwidth(),stream.getframerate()) != (1,2,16000):
            raise ValueError('Akıllı temizlik için 16 kHz mono PCM16 gerekli.')
        frames = stream.getnframes()
        count = frames//FRAME
        # Evenly spaced windows cover long recordings without loading them into memory.
        stride = max(1,math.ceil(count/MAX_WINDOWS))
        for index in range(0,count,stride):
            stream.setpos(index*FRAME)
            values = array('h',stream.readframes(FRAME))
            import sys
            if sys.byteorder != 'little': values.byteswap()
            if not values: continue
            samples += len(values)
            clipped += sum(abs(v)>=32760 for v in values)
            energies.append(level(sum(v*v for v in values)/len(values)))
    energies.sort()
    if not energies:
        return dict(windows=0,seconds=frames/16000,profile='original',reason='too_short')
    floor = energies[int(.2*(len(energies)-1))]
    upper = energies[int(.8*(len(energies)-1))]
    clipping = clipped/samples
    # A moderately elevated quiet level with a distinct louder range is compatible
    # with background noise. Uniform speech/music, silence and clipping are ambiguous.
    apply = len(energies)>=25 and -48<=floor<=-24 and upper>=-36 and upper-floor>=12 and clipping<.005
    return dict(windows=len(energies),seconds=frames/16000,quiet_dbfs=floor,
                active_dbfs=upper,clipped_fraction=round(clipping,5),
                profile='mild' if apply else 'original',
                reason='background_candidate' if apply else 'uncertain_or_clean')


def same_pcm_length(a,b):
    with wave.open(str(a),'rb') as first, wave.open(str(b),'rb') as second:
        return (first.getnframes(),first.getframerate(),first.getnchannels(),first.getsampwidth()) == (
            second.getnframes(),second.getframerate(),second.getnchannels(),second.getsampwidth())


def adaptive_audio(raw, target):
    stats=inspect_pcm(raw)
    if stats['profile']!='mild':
        return raw,stats
    try:
        normalize(raw,target,True)
        if not same_pcm_length(raw,target):
            raise ValueError('Filtre zaman tabanını değiştirdi.')
        return target,stats
    except (OSError,ValueError,wave.Error):
        pass
    except __import__('subprocess').CalledProcessError:
        pass
    # Never use a partially produced WAV after a failed filter.
    Path(target).unlink(missing_ok=True)
    return raw,dict(stats,profile='original',reason='filter_fallback')

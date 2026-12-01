"""Bounded, local time-frequency overview using the same source clock as playback."""
import math

from .media_clock import interval_pcm
from .review import verify_playback_source
from .signal_meter import FFT_SIZE, RATE, dbfs, pcm_magnitudes

MAX_SECONDS = 30
MAX_COLUMNS = 96
FREQUENCY_BANDS = 32
BAND_HZ = RATE/2/FREQUENCY_BANDS


def spectrum_matrix(pcm):
    samples = len(pcm)//2
    if samples == 0:
        raise ValueError('Seçili aralıkta ses bulunamadı.')
    if samples > RATE*MAX_SECONDS:
        raise ValueError('Spektrogram en fazla 30 saniye olabilir.')
    frames = (samples+FFT_SIZE-1)//FFT_SIZE
    count = min(frames, MAX_COLUMNS)
    columns = [[0.]*FREQUENCY_BANDS for _ in range(count)]
    # Aggregate all consecutive FFT frames, not just isolated sample points.
    for frame in range(frames):
        start = frame*FFT_SIZE*2
        block = pcm[start:min(samples*2,start+FFT_SIZE*2)]
        magnitudes = pcm_magnitudes(block.ljust(FFT_SIZE*2,b'\0'))
        column = columns[min(count-1,frame*count//frames)]
        for index, value in enumerate(magnitudes):
            band = min(FREQUENCY_BANDS-1,index*FREQUENCY_BANDS//(FFT_SIZE//2))
            column[band] = max(column[band], value)
    return tuple(tuple(dbfs(v) for v in column) for column in columns)


def analyze_spectrogram(path, start, end, audio_index, signature):
    start,end = float(start),float(end)
    if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end
            and end-start <= MAX_SECONDS+1e-7):
        raise ValueError('Geçersiz spektrogram aralığı.')
    verify_playback_source(path, signature)
    pcm = interval_pcm(path,start,end,audio_index=audio_index,rate=RATE,timeout=30)
    columns = spectrum_matrix(pcm)
    verify_playback_source(path, signature)
    return dict(start=start,end=min(end,start+len(pcm)//2/RATE),columns=columns)


def intensity_color(db):
    """Fixed dBFS scale: dark blue, violet, orange, pale yellow."""
    stops=((10,16,34),(53,48,120),(172,53,111),(244,133,55),(255,236,162))
    x=max(0.,min(4.,(db+90)/90*4))
    i=min(3,int(x))
    f=x-i
    return '#%02x%02x%02x'%tuple(round(a+(b-a)*f) for a,b in zip(stops[i],stops[i+1]))

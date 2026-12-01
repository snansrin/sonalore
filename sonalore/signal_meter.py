"""Small bounded PCM spectrum, independent of transcription and network."""
import math
import struct

FFT_SIZE = 512
RATE = 16000
BANDS = ((62.5,125),(125,250),(250,500),(500,1000),(1000,2000),
         (2000,4000),(4000,8000.1))
BAND_LABELS = ('63–125','125–250','250–500','0.5–1k','1–2k','2–4k','4–8k')
WINDOW = tuple(.5-.5*math.cos(2*math.pi*i/(FFT_SIZE-1)) for i in range(FFT_SIZE))
WINDOW_SUM = sum(WINDOW)


def dbfs(amplitude):
    return max(-90., min(0., 20*math.log10(max(1e-9, float(amplitude)))))


def pcm_magnitudes(data):
    """One Hann-windowed 512-point FFT; single-sided normalized magnitudes."""
    size = FFT_SIZE
    if len(data) < size*2:
        return ()
    samples = struct.unpack_from('<512h', data, len(data)//2*2-size*2)
    values = [complex(s*window/32768) for s,window in zip(samples,WINDOW)]
    j = 0
    for i in range(1,size):
        bit = size >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            values[i],values[j] = values[j],values[i]
    length = 2
    while length <= size:
        step = complex(math.cos(-2*math.pi/length),math.sin(-2*math.pi/length))
        for offset in range(0,size,length):
            factor = 1+0j
            for k in range(offset,offset+length//2):
                a,b = values[k],values[k+length//2]*factor
                values[k],values[k+length//2] = a+b,a-b
                factor *= step
        length *= 2
    return [abs(v)/WINDOW_SUM*(1 if i in (0,size//2) else 2)
            for i,v in enumerate(values[:size//2+1])]


def pcm_spectrum(data):
    """Peak magnitude per frequency band."""
    magnitudes = pcm_magnitudes(data)
    if not magnitudes:
        return ()
    size = FFT_SIZE
    return tuple(dbfs(max((v for i,v in enumerate(magnitudes) if low <= i*RATE/size < high),
                          default=0.)) for low,high in BANDS)


def signal_status(peak, rms):
    if peak >= .98:
        return 'Tepe sınıra yakın'
    if rms < .001:
        return 'Çok düşük sinyal'
    if rms < .01:
        return 'Düşük sinyal'
    return 'Sinyal mevcut'


class RecordingStats:
    """Constant-memory, sample-weighted statistics of the 16 kHz mono meter."""
    def __init__(self):
        self.samples = 0
        self.energy = 0.
        self.peak = 0.
        self.quiet_samples = 0
        self.near_limit_samples = 0

    def add(self, peak, rms, count):
        if count <= 0:
            return
        self.samples += count
        self.energy += rms*rms*count
        self.peak = max(self.peak, peak)
        # Count time spent in low-RMS / near-full-scale peak windows,
        # not speech activity or the number of individually clipped samples.
        if rms < .001:
            self.quiet_samples += count
        if peak >= .98:
            self.near_limit_samples += count

    def summary(self, complete=False):
        if not self.samples:
            return None
        return dict(version=1, rate=RATE, measured_seconds=self.samples/RATE,
                    meter_complete=bool(complete), rms_dbfs=round(dbfs(math.sqrt(self.energy/self.samples)),2),
                    peak_dbfs=round(dbfs(self.peak),2),
                    low_signal_percent=round(100*self.quiet_samples/self.samples,2),
                    near_limit_percent=round(100*self.near_limit_samples/self.samples,2),
                    low_signal_rms_threshold=.001, near_limit_peak_threshold=.98)

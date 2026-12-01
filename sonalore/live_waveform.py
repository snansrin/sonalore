"""Source-clock geometry for the live recording waveform."""
import math
from .live_preview import METER_HZ,METER_SECONDS


def timeline_ticks(seconds,width):
    """Whole-second ticks on the same fixed source-clock window as PCM bars."""
    if not math.isfinite(seconds) or seconds<0 or width<=0:
        return []
    first=max(0,math.ceil(seconds-METER_SECONDS))
    return [(width*(1-(seconds-second)/METER_SECONDS),second)
            for second in range(first,math.floor(seconds)+1)]


def display_amplitude(value,half,linear=False):
    """Visual scaling only: metering and saved PCM remain unchanged."""
    value=max(0,min(1,value))
    return half*(value if linear else math.sqrt(value))


def plot_bars(width,height,levels,linear=False):
    capacity=METER_HZ*METER_SECONDS
    samples=list(levels)[-capacity:]
    step=width/capacity
    half=max(0,height/2-4)
    return [(width-(len(samples)-i-.5)*step,
             display_amplitude(peak,half,linear),
             display_amplitude(rms,half,linear),peak>=.98)
            for i,(peak,rms) in enumerate(samples)]

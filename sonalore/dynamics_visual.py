"""Static hard-knee teaching curve and measured preview signal statistics.

The compressor curve deliberately excludes the real filter's soft knee, attack,
release, automatic headroom adjustment and the downstream limiter.
"""
import math
import sys
from array import array
from .clip_effects import DYNAMICS_PROFILES
from .signal_meter import dbfs

LIMITER_DB=-1.5


def compressor_point(profile,level):
    if profile not in DYNAMICS_PROFILES or not math.isfinite(level):
        raise ValueError('Geçersiz kompresör ayarı.')
    settings=DYNAMICS_PROFILES[profile]
    if settings is None:
        return level
    threshold,ratio,attack,release,makeup=settings
    return (level if level<=threshold else threshold+(level-threshold)/ratio)+makeup


def pcm_metrics(pcm):
    if not pcm or len(pcm)%2 or len(pcm)>320002:
        raise ValueError('Önizleme PCM ölçümü geçersiz.')
    samples=array('h',pcm)
    if sys.byteorder!='little':
        samples.byteswap()
    peak=max(abs(x) for x in samples)
    rms=math.sqrt(sum(x*x for x in samples)/len(samples))
    return dict(samples=len(samples),peak_dbfs=dbfs(peak/32768),rms_dbfs=dbfs(rms/32768))


def profile_description(profile,limiter):
    settings=DYNAMICS_PROFILES[profile]
    text='Kompresör kapalı.'
    if settings:
        threshold,ratio,attack,release,makeup=settings
        text=f'Eşik {threshold:g} dBFS · Oran {ratio:g}:1 · Attack {attack:g} ms · Release {release:g} ms · Makeup +{makeup:g} dB'
    return text+(' · Limiter hedefi −1,5 dBFS' if limiter else ' · Limiter kapalı')


def draw_dynamics(canvas,profile,limiter):
    width,height=canvas.winfo_width(),canvas.winfo_height()
    canvas.delete('all')
    canvas.configure(bg='#17212b')
    if width<120 or height<60:
        return
    left,right,top,bottom=38,width-10,10,height-23
    low,high=-60,12
    def x(value):
        return left+(right-left)*(value-low)/60
    def y(value):
        return bottom-(bottom-top)*(value-low)/(high-low)
    for level in (-60,-40,-20,0):
        px,py=x(level),y(level)
        canvas.create_line(px,top,px,bottom,fill='#344359',dash=(2,3))
        canvas.create_line(left,py,right,py,fill='#344359')
        canvas.create_text(left-3,py,text=str(level),anchor='e',fill='#cbd5e1',font=('TkDefaultFont',8))
        canvas.create_text(px,height-12,text=str(level),fill='#cbd5e1',font=('TkDefaultFont',8))
    canvas.create_line(x(-60),y(-60),x(0),y(0),fill='#71869d',dash=(4,3))
    points=[]
    for i in range(121):
        level=-60+i*.5
        points.extend((x(level),y(compressor_point(profile,level))))
    canvas.create_line(*points,fill='#85c4f7',width=2)
    settings=DYNAMICS_PROFILES[profile]
    if settings:
        threshold=settings[0]
        canvas.create_oval(x(threshold)-3,y(compressor_point(profile,threshold))-3,
                           x(threshold)+3,y(compressor_point(profile,threshold))+3,
                           fill='#85c4f7',outline='')
    if limiter:
        canvas.create_line(left,y(LIMITER_DB),right,y(LIMITER_DB),fill='#f5c56b',dash=(5,3))
    canvas.create_text(right,top,text='Çıkış dBFS',anchor='ne',fill='#cbd5e1',font=('TkDefaultFont',8))
    canvas.create_text(right,height-1,text='Giriş dBFS',anchor='se',fill='#cbd5e1',font=('TkDefaultFont',8))

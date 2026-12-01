"""Zero-lag stereo similarity and arithmetic mono fold-down measurements."""
import math
from .signal_meter import dbfs


def stereo_phase(samples):
    """Measure normalized cross energy, not a frequency-dependent phase angle."""
    if not samples or len(samples)%2:
        raise ValueError('Tam stereo örnek çiftleri gerekli.')
    n=len(samples)//2
    ll=rr=lr=0
    mono_peak=0.
    for l,r in zip(samples[::2],samples[1::2]):
        ll+=l*l
        rr+=r*r
        lr+=l*r
        mono_peak=max(mono_peak,abs(l+r)/2)
    energy=ll+rr
    mono_energy=max(0,energy+2*lr)/4
    correlation=max(-1,min(1,lr/math.sqrt(ll*rr))) if ll and rr else None
    mono_rms=math.sqrt(mono_energy/n)/32768
    # Reference is average per-channel power, not the louder channel.
    delta=10*math.log10(2*mono_energy/energy) if energy and mono_energy else None
    if not energy:
        status='silent'
    elif not ll or not rr:
        status='single'
    elif not mono_energy or delta < -6:
        status='cancellation'
    elif correlation < -.2:
        status='negative'
    else:
        status='normal'
    return dict(correlation=correlation,mono_rms_dbfs=dbfs(mono_rms),
                mono_peak_dbfs=dbfs(mono_peak/32768),mono_delta_db=delta,status=status,
                mono_cancelled=bool(energy and not mono_energy))


def phase_summary(data):
    correlation=data['correlation']
    value='—' if correlation is None else f'{correlation:+.3f}'
    delta=data['mono_delta_db']
    loss='tam sönüm' if data['mono_cancelled'] else '—' if delta is None else f'{delta:+.1f} dB'
    statuses={'silent':'Sessiz pencere','single':'Yalnız bir kanal etkin',
              'cancellation':'Mono sönüm riski','negative':'Negatif korelasyon',
              'normal':'Belirgin sönüm görülmedi'}
    return f'Korelasyon {value} · Mono RMS {data["mono_rms_dbfs"]:.1f} dBFS · Fark {loss} · {statuses[data["status"]]}'


def draw_phase(canvas,data,dark=True):
    width=max(1,canvas.winfo_width())
    canvas.delete('all')
    bg,ink=('#17212b','#dce3ec') if dark else ('#f4f6f9','#334155')
    canvas.configure(bg=bg)
    if not data:
        return
    left,right=16,max(17,width-16)
    middle=(left+right)/2
    canvas.create_rectangle(left,7,middle,17,fill='#a96359',outline='')
    canvas.create_rectangle(middle,7,right,17,fill='#4b9b7a',outline='')
    for x,text in ((left,'−1'),(middle,'0'),(right,'+1')):
        canvas.create_text(x,26,text=text,fill=ink)
    if data['correlation'] is not None:
        x=left+(data['correlation']+1)*(right-left)/2
        canvas.create_line(x,3,x,21,fill='#f5c56b',width=3)

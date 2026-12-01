"""Sample-weighted signal levels in VAD-labelled regions; not a noise/SNR estimator."""
import math
import sys
from array import array
from .signal_meter import dbfs,RATE
from .report import stamp

MAX_SAMPLES=60*RATE+2


def measure_regions(pcm,start,segments):
    if not pcm or len(pcm)%2 or len(pcm)//2>MAX_SAMPLES or not math.isfinite(start) or start<0:
        raise ValueError('Konuşma ölçümü için geçersiz PCM.')
    values=array('h',pcm)
    if sys.byteorder!='little':
        values.byteswap()
    count=len(values)
    intervals=[]
    for a,b in segments:
        if not (math.isfinite(a) and math.isfinite(b) and a<b):
            continue
        lo=max(0,min(count,round((a-start)*RATE)))
        hi=max(0,min(count,round((b-start)*RATE)))
        if lo<hi:
            intervals.append((lo,hi))
    merged=[]
    for lo,hi in sorted(intervals):
        if merged and lo<=merged[-1][1]:
            merged[-1]=(merged[-1][0],max(hi,merged[-1][1]))
        else:
            merged.append((lo,hi))
    stats=[[0,0,0],[0,0,0]]
    def accumulate(index,lo,hi):
        if hi<=lo:
            return
        chunk=values[lo:hi]
        row=stats[index]
        row[0]+=len(chunk)
        row[1]+=sum(v*v for v in chunk)
        row[2]=max(row[2],max(abs(v) for v in chunk))
    cursor=0
    for lo,hi in merged:
        accumulate(1,cursor,lo)
        accumulate(0,lo,hi)
        cursor=hi
    accumulate(1,cursor,count)
    def summarize(row):
        n,energy,peak=row
        return dict(samples=n,seconds=n/RATE,percent=100*n/count,
                    rms_dbfs=dbfs(math.sqrt(energy/n)/32768) if n else None,
                    peak_dbfs=dbfs(peak/32768) if n else None)
    speech,other=map(summarize,stats)
    gap=(speech['rms_dbfs']-other['rms_dbfs']
         if speech['samples']>=RATE//2 and other['samples']>=RATE//2 else None)
    return dict(speech=speech,other=other,level_gap_db=gap,seconds=count/RATE)


def listening_notes(result):
    speech,other=result['speech'],result['other']
    notes=[]
    if speech['seconds']<.5:
        notes.append('Yeterli konuşma algılanmadı; konuşma içeren başka pencere seçin.')
    elif speech['rms_dbfs']<-30:
        notes.append('Algılanan konuşmanın seviyesi düşük. Normalizasyonu deneyip kaynağı A/B dinleyin.')
    if other['seconds']<.5:
        notes.append('Konuşma algılanmayan yeterli bölüm yok; arka plan hakkında çıkarım yapılamaz.')
    elif result['level_gap_db'] is not None and result['level_gap_db']<12 and other['rms_dbfs']>-45:
        notes.append('İki grubun seviyeleri birbirine yakın. Arka planı dinleyin; gürültü varsa hafif temizleme deneyin.')
    if not notes:
        notes.append('Bu örnekte belirgin seviye uyarısı yok.')
    return notes


def open_region_report(parent,data):
    import tkinter as tk
    from tkinter import ttk
    result=data['region_levels']
    win=tk.Toplevel(parent)
    win.title('SonaLore · Konuşma ve arka plan inceleme')
    win.transient(parent)
    frame=ttk.Frame(win,padding=12); frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Yerel VAD · sinyal ölçümleri',font=('TkDefaultFont',12,'bold')).pack(anchor='w')
    ttk.Label(frame,text=f'{stamp(data["start"])} – {stamp(data["end"])} · 16 kHz mono').pack(anchor='w',pady=4)
    for key,label in (('speech','Olası konuşma'),('other','Konuşma algılanmadı')):
        row=result[key]
        ttk.Label(frame,text=f'{label} · {row["seconds"]:.2f} sn · %{row["percent"]:.1f}').pack(anchor='w')
        ttk.Progressbar(frame,maximum=100,value=row['percent']).pack(fill='x',pady=3)
        rms='—' if row['rms_dbfs'] is None else f'{row["rms_dbfs"]:.1f}'
        peak='—' if row['peak_dbfs'] is None else f'{row["peak_dbfs"]:.1f}'
        ttk.Label(frame,text=f'RMS {rms} · Tepe {peak} dBFS').pack(anchor='w',pady=(0,6))
    gap=result['level_gap_db']
    ttk.Label(frame,text='Grup RMS farkı: '+('yetersiz örnek' if gap is None else f'{gap:+.1f} dB')).pack(anchor='w')
    ttk.Label(frame,text='\n\n'.join(listening_notes(result)),wraplength=430).pack(anchor='w',pady=6)
    ttk.Label(frame,text='VAD tahmindir; ikinci grup sessizlik, müzik, gürültü veya kaçırılan konuşma içerebilir. RMS farkı SNR değildir. Ayarlar otomatik değiştirilmez.',wraplength=430).pack(anchor='w')
    ttk.Button(frame,text='Kapat',command=win.destroy).pack(anchor='e',pady=(8,0))
    win.bind('<Escape>',lambda _:win.destroy())
    return win

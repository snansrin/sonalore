"""Measured, bounded A/B comparison of the same local preview PCM."""
import io
import math
from .waveform import stream_amplitude_bins
from .dynamics_visual import pcm_metrics
from .signal_meter import pcm_magnitudes,BANDS,BAND_LABELS,FFT_SIZE,RATE,dbfs
from .report import stamp
from .preview_quality import analyze_quality,quality_rows,suggestions

MAX_BINS=160
MAX_WINDOWS=32


def spectrum_summary(pcm):
    count=len(pcm)//2
    if count<FFT_SIZE:
        return None
    windows=min(MAX_WINDOWS,count//FFT_SIZE)
    sums=[0.]*len(BANDS)
    for i in range(windows):
        offset=(count-FFT_SIZE)*i//max(1,windows-1)
        mags=pcm_magnitudes(pcm[offset*2:(offset+FFT_SIZE)*2])
        for j,(low,high) in enumerate(BANDS):
            magnitude=max((v for k,v in enumerate(mags) if low<=k*RATE/FFT_SIZE<high),default=0.)
            sums[j]+=magnitude*magnitude
    return [dbfs(math.sqrt(value/windows)) for value in sums]


def compare_pcm(before,after,start):
    a,b=pcm_metrics(before),pcm_metrics(after)
    if a['samples']!=b['samples'] or not math.isfinite(start) or start<0:
        raise ValueError('A/B ölçüm aralıkları eşleşmiyor.')
    count=a['samples']
    width=min(MAX_BINS,count)
    ap,ar=stream_amplitude_bins(io.BytesIO(before),count,width)
    bp,br=stream_amplitude_bins(io.BytesIO(after),count,width)
    return dict(start=start,end=start+count/RATE,
                before=a,after=b,peaks=(ap,bp),rms=(ar,br),
                spectrum=(spectrum_summary(before),spectrum_summary(after)),
                quality=(analyze_quality(before),analyze_quality(after)))


def draw_wave(canvas,data,kind):
    w,h=canvas.winfo_width(),canvas.winfo_height()
    canvas.delete('all')
    canvas.configure(bg='#17212b')
    if w<100 or h<65:
        return
    left,right=12,w-12
    mid=(h-22)/2
    half=max(1,mid-4)
    canvas.create_line(left,mid,right,mid,fill='#52667e')
    for i in range(5):
        x=left+(right-left)*i/4
        canvas.create_line(x,3,x,h-21,fill='#344359',dash=(2,3))
        if i in (0,2,4):
            canvas.create_text(x,h-10,text=stamp(data['start']+(data['end']-data['start'])*i/4),
                               fill='#cbd5e1',anchor='w' if i==0 else 'e' if i==4 else 'center',font=('TkDefaultFont',8))
    for values,color in zip(data[kind],('#85c4f7','#60c4a0')):
        step=(right-left)/len(values)
        for sign in (-1,1):
            points=[v for i,value in enumerate(values) for v in (left+(i+.5)*step,mid+sign*value*half)]
            if len(points)==2:
                canvas.create_line(left,points[1],right,points[1],fill=color,width=2)
            else:
                canvas.create_line(*points,fill=color,width=2)


def draw_spectrum(canvas,data):
    w,h=canvas.winfo_width(),canvas.winfo_height()
    canvas.delete('all')
    canvas.configure(bg='#17212b')
    if w<120 or h<65:
        return
    a,b=data['spectrum']
    if a is None or b is None:
        canvas.create_text(w/2,h/2,text='FFT için yeterli örnek yok.',fill='#cbd5e1')
        return
    left,right,top,bottom=35,w-8,8,h-23
    def y(db):
        return top+(bottom-top)*(-db/90)
    for db in (0,-30,-60,-90):
        py=y(db)
        canvas.create_line(left,py,right,py,fill='#344359')
        canvas.create_text(left-4,py,text=str(db),fill='#cbd5e1',anchor='e',font=('TkDefaultFont',8))
    step=(right-left)/len(BANDS)
    for i,(label,first,last) in enumerate(zip(BAND_LABELS,a,b)):
        center=left+(i+.5)*step
        for value,color,offset in ((first,'#85c4f7',-.2),(last,'#60c4a0',.2)):
            x=center+offset*step
            canvas.create_rectangle(x-step*.15,y(value),x+step*.15,bottom,fill=color,outline='')
        canvas.create_text(center,h-10,text=label,fill='#cbd5e1',font=('TkDefaultFont',8))


def open_comparison(parent,data):
    import tkinter as tk
    from tkinter import ttk
    win=tk.Toplevel(parent)
    win.title('SonaLore · Efekt A/B ölçümü')
    win.transient(parent)
    win.geometry(f'{min(760,int(win.winfo_screenwidth()*.9))}x{min(550,int(win.winfo_screenheight()*.82))}')
    frame=ttk.Frame(win,padding=10); frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Son efektli önizleme · 16 kHz mono',font=('TkDefaultFont',12,'bold')).pack(anchor='w')
    ttk.Label(frame,text=f'{stamp(data["start"])} – {stamp(data["end"])} · mavi kaynak / yeşil efektli',wraplength=520).pack(anchor='w')
    for label,key in (('Kaynak','before'),('Efektli','after')):
        m=data[key]
        ttk.Label(frame,text=f'{label} · RMS {m["rms_dbfs"]:.1f} · Tepe {m["peak_dbfs"]:.1f} dBFS').pack(anchor='w')
    notebook=ttk.Notebook(frame); notebook.pack(fill='both',expand=True,pady=5)
    for label,draw in (('Tepe dalgası',lambda c:draw_wave(c,data,'peaks')),
                       ('RMS dalgası',lambda c:draw_wave(c,data,'rms')),
                       ('Frekans bantları',lambda c:draw_spectrum(c,data))):
        tab=ttk.Frame(notebook); notebook.add(tab,text=label)
        canvas=tk.Canvas(tab,bg='#17212b',highlightthickness=0)
        canvas.pack(fill='both',expand=True)
        canvas.bind('<Configure>',lambda e,render=draw:render(e.widget))
    if 'quality' in data:
        tab=ttk.Frame(notebook,padding=5); notebook.add(tab,text='Sinyal kalitesi')
        first,last=data['quality']
        table=ttk.Treeview(tab,columns=('metric','before','after'),show='headings',height=7)
        for key,label,width in (('metric','Ölçüm',250),('before','Kaynak',85),('after','Efektli',85)):
            table.heading(key,text=label); table.column(key,width=width,minwidth=65,stretch=key=='metric')
        table.pack(fill='x')
        for row in quality_rows(first,last): table.insert('','end',values=row)
        ttk.Label(tab,text='Kaynak için dinleme önerileri',font=('TkDefaultFont',10,'bold')).pack(anchor='w',pady=(5,2))
        note_frame=ttk.Frame(tab); note_frame.pack(fill='both',expand=True)
        notes=tk.Text(note_frame,wrap='word',height=4,relief='flat',padx=5,pady=3)
        scroll=ttk.Scrollbar(note_frame,command=notes.yview); notes.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y'); notes.pack(fill='both',expand=True)
        notes.insert('1.0','\n\n'.join(suggestions(first))+ '\n\n50 ms pencereleri: çok düşük RMS < −60 dBFS, aktif RMS ≥ −40 dBFS, tepe ≥ 0,98. Gürültü ve konuşma ayrımı yapılmaz. Tam ölçek örnekleri tek başına kesin kırpılma kanıtı değildir.')
        notes.configure(state='disabled')
    ttk.Label(frame,text='Ortak genlik ölçeği. FFT: en fazla 32 eşit dağılmış Hann penceresinin bant tepe büyüklüklerinin RMS özeti. Ölçüm yalnız bu örneğe aittir; konuşma doğruluğu ölçümü değildir.',wraplength=520).pack(anchor='w')
    ttk.Button(frame,text='Kapat',command=win.destroy).pack(anchor='e',pady=(4,0))
    win.grab_set()
    win.bind('<Escape>',lambda _:win.destroy())
    return win

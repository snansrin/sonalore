"""Bounded static stereo vectorscope and per-channel frequency summary."""
import struct
import tkinter as tk
from tkinter import ttk
from .signal_meter import FFT_SIZE, BANDS, BAND_LABELS, pcm_spectrum

MAX_POINTS=768
MAX_FRAMES=32


def stereo_visuals(samples):
    if not samples or len(samples)%2:
        raise ValueError('Tam stereo örnek çiftleri gerekli.')
    count=len(samples)//2
    points=[]
    size=min(count,MAX_POINTS)
    for i in range(size):
        j=i*count//size*2
        l,r=samples[j],samples[j+1]
        points.append(((l-r)/65536,(l+r)/65536))
    frames=min(MAX_FRAMES,count//FFT_SIZE)
    bands=[[-90.]*len(BANDS),[-90.]*len(BANDS)]
    for i in range(frames):
        start=i*(count-FFT_SIZE)//max(1,frames-1)
        for channel in range(2):
            values=samples[2*start+channel:2*(start+FFT_SIZE)+channel:2]
            result=pcm_spectrum(struct.pack('<512h',*values))
            bands[channel]=[max(a,b) for a,b in zip(bands[channel],result)]
    return dict(points=points,bands=bands if frames else None,frames=frames)


def draw_scope(canvas,data):
    canvas.delete('all')
    width,height=max(1,canvas.winfo_width()),max(1,canvas.winfo_height())
    cx,cy=width/2,height/2
    radius=max(1,min(width,height)/2-14)
    for fraction in (.33,.66,1):
        r=radius*fraction
        canvas.create_oval(cx-r,cy-r,cx+r,cy+r,outline='#344359')
    canvas.create_line(cx-radius,cy,cx+radius,cy,fill='#64748b')
    canvas.create_line(cx,cy-radius,cx,cy+radius,fill='#64748b')
    canvas.create_text(cx,8,text='MID',fill='#cbd5e1')
    canvas.create_text(width-18,cy-10,text='SIDE',fill='#cbd5e1')
    for x,y in data['points']:
        px,py=cx+x*radius,cy-y*radius
        canvas.create_oval(px-1,py-1,px+1,py+1,fill='#65c7a3',outline='')


def draw_spectrum(canvas,data):
    canvas.delete('all')
    width,height=max(1,canvas.winfo_width()),max(1,canvas.winfo_height())
    if data['bands'] is None:
        canvas.create_text(5,5,text='FFT için örnek yetersiz',fill='#cbd5e1',anchor='nw')
        return
    left,right,top,bottom=34,max(35,width-8),10,max(11,height-30)
    for db in (0,-30,-60,-90):
        y=top+(bottom-top)*(-db)/90
        canvas.create_line(left,y,right,y,fill='#344359')
        canvas.create_text(left-4,y,text=str(db),fill='#cbd5e1',anchor='e')
    step=(right-left)/len(BANDS)
    for i,label in enumerate(BAND_LABELS):
        x=left+i*step
        for j,color in enumerate(('#85c4f7','#60a987')):
            value=data['bands'][j][i]
            y=top+(bottom-top)*(-value)/90
            a=x+step*(.08+j*.44)
            canvas.create_rectangle(a,y,a+step*.36,bottom,fill=color,outline='')
        canvas.create_text(x+step/2,bottom+10,text=label,fill='#cbd5e1',font=('TkDefaultFont',8))
    canvas.create_text(left,height-5,text='L: mavi · R: yeşil',anchor='w',fill='#cbd5e1',
                       font=('TkDefaultFont',8))


def open_visuals(parent,source,processed=None):
    window=tk.Toplevel(parent)
    window.title('SonaLore · Stereo analizör')
    window.transient(parent)
    frame=ttk.Frame(window,padding=10)
    frame.pack(fill='both',expand=True)
    choices=['A · Kaynak']+(['B · Son mikser önizlemesi'] if processed is not None else [])
    choice=ttk.Combobox(frame,values=choices,state='readonly')
    choice.current(0)
    choice.pack(anchor='w')
    scope=tk.Canvas(frame,width=280,height=220,bg='#17212b',highlightthickness=0)
    scope.pack(fill='both',expand=True,pady=4)
    spectrum=tk.Canvas(frame,width=580,height=170,bg='#17212b',highlightthickness=0)
    spectrum.pack(fill='both',expand=True,pady=4)
    status=ttk.Label(frame,wraplength=570)
    status.pack(anchor='w')
    def draw(event=None):
        data=processed if choice.current()==1 else source
        draw_scope(scope,data)
        draw_spectrum(spectrum,data)
        status.configure(text=f'{len(data["points"])} gerçek PCM çifti · {data["frames"]} FFT penceresi · '
                         '16 kHz · bant tepe büyüklüğü (dBFS). Canlı cihaz ölçümü değildir.')
    choice.bind('<<ComboboxSelected>>',draw)
    scope.bind('<Configure>',draw)
    spectrum.bind('<Configure>',draw)
    ttk.Button(frame,text='Kapat',command=window.destroy).pack(anchor='e')
    draw()

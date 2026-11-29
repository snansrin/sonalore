"""Native waveform preview, with main-thread drawing and bounded worker."""
import queue
import threading
import tkinter as tk
from tkinter import ttk
from .waveform import waveform
from .report import stamp
from .review import verify_playback_source


class WaveformPanel:
    def __init__(self,parent,app,source,*,audio_index=0,signature=None):
        self.app,self.source=app,source
        self.audio_index,self.signature=audio_index,signature
        self.frame=ttk.Frame(parent)
        self.frame.pack(fill='x',pady=(6,0))
        bar=ttk.Frame(self.frame); bar.pack(fill='x')
        self.label=tk.StringVar(master=parent,value='Ses dalgası · seçili bölüm')
        ttk.Label(bar,textvariable=self.label).pack(side='left')
        self.button=ttk.Button(bar,text='Dalga formunu göster',command=self.request)
        self.button.pack(side='right')
        self.canvas=tk.Canvas(self.frame,height=52,bg='#17212b' if app.dark else '#f4f6f9',
                              highlightthickness=0)
        self.canvas.pack(fill='x',pady=(4,0))
        self.canvas.bind('<Configure>',lambda _:self.draw())
        self.canvas.bind('<Button-1>',self.seek)
        self.canvas.bind('<Destroy>',self.close,add='+')
        self.interval=None; self.data=None; self.pending=None; self.events=queue.Queue()
        self.generation=0; self.busy=False
        self.draw()

    def select(self,row):
        self.generation+=1
        self.interval=(row['start'],row['end']) if row else None
        self.data=None
        self.label.set('Ses dalgası · seçili bölüm')
        self.button.configure(state='normal' if self.interval and self.source and not self.busy else 'disabled')
        self.draw()

    def request(self):
        if self.busy or not self.interval or not self.source: return
        self.busy=True; self.button.configure(state='disabled')
        self.label.set('Gerçek ses örnekleri okunuyor…')
        generation=self.generation; interval=self.interval; source=self.source
        signature, audio_index, events = self.signature, self.audio_index, self.events
        def worker():
            try:
                verify_playback_source(source,signature)
                value=waveform(source,*interval,audio_index=audio_index)
                verify_playback_source(source,signature)
                events.put((generation,value,None))
            except (OSError,ValueError,RuntimeError) as exc: events.put((generation,None,str(exc)))
            except __import__('subprocess').SubprocessError as exc: events.put((generation,None,str(exc)))
        threading.Thread(target=worker,daemon=True).start()
        self.pending=self.canvas.after(100,self.poll)

    def poll(self):
        self.pending=None
        try: generation,data,error=self.events.get_nowait()
        except queue.Empty:
            self.pending=self.canvas.after(100,self.poll); return
        self.busy=False
        self.button.configure(state='normal' if self.interval and self.source else 'disabled')
        if generation!=self.generation: return
        self.data=data
        self.label.set('Ses dalgası hazırlanamadı' if error else
                       f'{stamp(data["start"])[:8]} – {stamp(data["end"])[:8]} · Dinlemek için tıkla (en çok 30 sn)')
        self.draw()

    def draw(self):
        c=self.canvas; c.delete('all')
        width=max(1,c.winfo_width()); height=max(1,c.winfo_height()); mid=height/2
        c.create_line(0,mid,width,mid,fill='#8493a7')
        if not self.data: return
        peaks=self.data['peaks']; step=width/len(peaks)
        for i,peak in enumerate(peaks):
            x=(i+.5)*step; size=max(.5,peak*(mid-3))
            c.create_line(x,mid-size,x,mid+size,fill='#70a9ff' if self.app.dark else '#2158b4',
                          width=max(1,int(step*.65)))

    def seek(self,event):
        if not self.data: return
        fraction=max(0,min(.999,event.x/max(1,self.canvas.winfo_width())))
        start=self.data['start']+fraction*(self.data['end']-self.data['start'])
        try: verify_playback_source(self.source,self.signature)
        except (OSError,ValueError):
            self.data=None; self.label.set('Kaynak değişti veya bulunamadı'); self.draw(); return
        self.app.play(self.source,start,max(.1,self.data['end']-start),audio_index=self.audio_index)

    def close(self,event):
        if self.pending is not None:
            self.canvas.after_cancel(self.pending); self.pending=None

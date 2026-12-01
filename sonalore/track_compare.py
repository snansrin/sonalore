"""Bounded common-clock overview of independent container audio streams."""
import math
import queue
import subprocess
import threading
import tkinter as tk
from tkinter import ttk

from .media_clock import probe_media
from .review import verify_playback_source
from .waveform import waveform
from .report import stamp

MAX_TRACKS = 6
MAX_SECONDS = 30


def compare_tracks(path,start,end,ordinal,signature,cancel):
    if not (math.isfinite(start) and math.isfinite(end) and 0<=start<end
            and end-start<=MAX_SECONDS):
        raise ValueError('Ses izi karşılaştırması en fazla 30 saniye olabilir.')
    verify_playback_source(path,signature)
    tracks=probe_media(path,ordinal)['tracks']
    selected=tracks[:MAX_TRACKS]
    if ordinal>=MAX_TRACKS:
        selected=selected[:-1]+[tracks[ordinal]]
    result=[]
    for track in selected:
        if cancel.is_set():
            return None
        try:
            data=waveform(path,start,end,audio_index=track['ordinal'])
        except (OSError,ValueError,subprocess.SubprocessError):
            data=None
        result.append((track,data))
    verify_playback_source(path,signature)
    return dict(start=start,end=end,total=len(tracks),tracks=result)


def open_tracks(parent,path,start,end,ordinal,signature,lock,play):
    if not lock.acquire(blocking=False):
        return
    events=queue.Queue(maxsize=1)
    cancel=threading.Event()

    def worker():
        try:
            events.put((compare_tracks(path,start,end,ordinal,signature,cancel),None))
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as error:
            events.put((None,str(error)))
        finally:
            lock.release()

    try:
        window=tk.Toplevel(parent)
        window.title('SonaLore · Ses izlerini karşılaştır')
        window.transient(parent)
        frame=ttk.Frame(window,padding=10)
        frame.pack(fill='both',expand=True)
        status=ttk.Label(frame,text='Yerel ses izleri okunuyor…',wraplength=640)
        status.pack(anchor='w')
        canvas=tk.Canvas(frame,width=650,height=320,bg='#17212b',highlightthickness=0)
        canvas.pack(fill='both',expand=True,pady=5)
        choice=ttk.Combobox(frame,state='readonly',width=36)
        choice.pack(anchor='w')
        state={'result':None,'timer':None,'position':start}
        position=ttk.Label(frame,text=stamp(start))
        position.pack(anchor='w')
        controls=ttk.Frame(frame)
        controls.pack(fill='x')
        listen=ttk.Button(controls,text='Seçilen izi dinle',state='disabled')
        listen.pack(side='left')
        ttk.Button(controls,text='Kapat',command=window.destroy).pack(side='right')

        def draw(event=None):
            data=state['result']
            if data is None:
                return
            canvas.delete('all')
            width=max(1,canvas.winfo_width())
            height=max(1,canvas.winfo_height())
            left,right=112,max(113,width-8)
            row=max(1,(height-20)/len(data['tracks']))
            scale=(right-left)/(end-start)
            for i,(track,wave) in enumerate(data['tracks']):
                y=i*row+row/2
                active=choice.current()==i
                canvas.create_text(6,y,text=f'İz {track["ordinal"]+1}'+(' · ✓' if active else ''),
                                   fill='#e2e8f0',anchor='w')
                canvas.create_line(left,y,right,y,fill='#344359')
                if wave:
                    peaks=wave['peaks']
                    dx=(wave['end']-wave['start'])*scale/len(peaks)
                    for j,peak in enumerate(peaks):
                        x=left+(wave['start']-start)*scale+(j+.5)*dx
                        h=peak*row*.4
                        canvas.create_line(x,y-h,x,y+h,fill='#85c4f7' if active else '#60a987')
                else:
                    canvas.create_text(left+4,y,text='Okunamadı / örnek yok',fill='#cbd5e1',anchor='w')
            x=left+(state['position']-start)*scale
            canvas.create_line(x,0,x,height-20,fill='#f5c56b')
            for fraction in (0,.5,1):
                canvas.create_text(left+fraction*(right-left),height-10,
                                   text=stamp(start+fraction*(end-start)),fill='#cbd5e1',
                                   anchor='w' if fraction==0 else 'e' if fraction==1 else 'center')

        def select(event=None):
            data=state['result']
            if data is not None and choice.current()>=0:
                listen.configure(state='normal' if data['tracks'][choice.current()][1] else 'disabled')
                draw()

        def click(event):
            data=state['result']
            if data is None:
                return
            row=max(1,(canvas.winfo_height()-20)/len(data['tracks']))
            i=int(event.y/row)
            if 0<=i<len(data['tracks']):
                choice.current(i)
                fraction=max(0,min(1,(event.x-112)/max(1,canvas.winfo_width()-120)))
                state['position']=min(end-.1,start+fraction*(end-start))
                state['position']=max(start,state['position'])
                position.configure(text=stamp(state['position']))
                select()

        def audition():
            data=state['result']
            if data is None or choice.current()<0:
                return
            track,wave=data['tracks'][choice.current()]
            if not wave or state['position']>=wave['end']:
                status.configure(text='Bu konumda seçili iz için örnek yok.')
                return
            try:
                verify_playback_source(path,signature)
                play(path,state['position'],min(end,wave['end'])-state['position'],
                     audio_index=track['ordinal'])
            except (OSError,ValueError) as error:
                status.configure(text=str(error))

        def poll():
            state['timer']=None
            try:
                data,error=events.get_nowait()
            except queue.Empty:
                state['timer']=window.after(80,poll)
                return
            if error or data is None:
                status.configure(text=error or 'Analiz iptal edildi.')
                return
            state['result']=data
            choice.configure(values=[f'İz {t["ordinal"]+1} · {t.get("language") or "—"} · '
                                     f'{t.get("channels") or "?"} kanal · {t.get("codec") or "—"}'
                                     for t,w in data['tracks']])
            choice.current(next(i for i,(t,w) in enumerate(data['tracks']) if t['ordinal']==ordinal))
            status.configure(text=f'{stamp(start)} – {stamp(end)} · {len(data["tracks"])}/{data["total"]} iz · '
                                  'Her iz mono önizlenir; ayrı stereo kanalları değildir.')
            select()

        def close(event):
            if event.widget is window:
                cancel.set()
                if state['timer'] is not None:
                    window.after_cancel(state['timer'])
                    state['timer']=None

        listen.configure(command=audition)
        choice.bind('<<ComboboxSelected>>',select)
        canvas.bind('<Configure>',draw)
        canvas.bind('<Button-1>',click)
        window.bind('<Destroy>',close,add='+')
        threading.Thread(target=worker,daemon=True).start()
    except BaseException:
        lock.release()
        raise
    state['timer']=window.after(80,poll)

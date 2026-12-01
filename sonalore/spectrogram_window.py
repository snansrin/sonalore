"""Standalone native spectrogram window; worker has no Tk references."""
import queue
import subprocess
import threading
import tkinter as tk
from tkinter import ttk

from .report import stamp
from .spectrogram import analyze_spectrogram, intensity_color, BAND_HZ, FREQUENCY_BANDS


def open_spectrogram(parent, path, start, end, audio_index, signature, lock):
    if not lock.acquire(blocking=False):
        return
    events = queue.Queue(maxsize=1)

    def worker():
        try:
            events.put((analyze_spectrogram(path,start,end,audio_index,signature),None))
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
            events.put((None,str(exc)))
        finally:
            lock.release()

    try:
        window = tk.Toplevel(parent)
        window.title('SonaLore · Spektrogram')
        window.transient(parent)
        window.geometry('760x350')
        frame = ttk.Frame(window,padding=10)
        frame.pack(fill='both',expand=True)
        caption = ttk.Label(frame,text='Yerel ses örnekleri analiz ediliyor…',wraplength=700)
        caption.pack(anchor='w')
        canvas = tk.Canvas(frame,bg='#0a1022',height=245,highlightthickness=0)
        canvas.pack(fill='both',expand=True,pady=6)
        ttk.Label(frame,text='0–8 kHz · −90…0 dBFS · FFT tepe büyüklüğü (zaman/frekans özeti)').pack(anchor='w')
        ttk.Button(frame,text='Kapat',command=window.destroy).pack(anchor='e')
        state = {'data':None,'timer':None}

        def geometry():
            return 42,8,max(43,canvas.winfo_width()-8),max(9,canvas.winfo_height()-22)

        def draw(event=None):
            data = state['data']
            if not data:
                return
            left,top,right,bottom = geometry()
            canvas.delete('all')
            columns = data['columns']
            dx,dy = (right-left)/len(columns),(bottom-top)/FREQUENCY_BANDS
            for i,column in enumerate(columns):
                for j,value in enumerate(column):
                    x1,y1 = left+i*dx,bottom-(j+1)*dy
                    canvas.create_rectangle(x1,y1,x1+dx,y1+dy,fill=intensity_color(value),outline='')
            for hz in (0,2000,4000,6000,8000):
                y=bottom-(bottom-top)*hz/8000
                canvas.create_text(left-4,y,text=f'{hz/1000:g}k',fill='#e2e8f0',anchor='e')
            for fraction in (0,.25,.5,.75,1):
                x=left+(right-left)*fraction
                seconds=data['start']+(data['end']-data['start'])*fraction
                canvas.create_text(x,bottom+10,text=stamp(seconds)[:8],fill='#e2e8f0',
                                   anchor='w' if fraction==0 else 'e' if fraction==1 else 'center')

        def hover(event):
            data=state['data']
            if not data:
                return
            left,top,right,bottom=geometry()
            if left<=event.x<right and top<=event.y<bottom:
                i=min(len(data['columns'])-1,int((event.x-left)/(right-left)*len(data['columns'])))
                j=min(FREQUENCY_BANDS-1,int((bottom-event.y)/(bottom-top)*FREQUENCY_BANDS))
                seconds=data['start']+(data['end']-data['start'])*(event.x-left)/(right-left)
                caption.configure(text=f'{stamp(seconds)} · {j*BAND_HZ:.0f}–{(j+1)*BAND_HZ:.0f} Hz · {data["columns"][i][j]:.1f} dBFS')

        def poll():
            state['timer']=None
            try:
                data,error=events.get_nowait()
            except queue.Empty:
                state['timer']=window.after(80,poll)
                return
            if error:
                caption.configure(text='Spektrogram hazırlanamadı: '+error)
                return
            state['data']=data
            caption.configure(text=f'{stamp(data["start"])} – {stamp(data["end"])} · {path.name}')
            draw()

        def close(event):
            if event.widget is window and state['timer'] is not None:
                window.after_cancel(state['timer'])
                state['timer']=None

        canvas.bind('<Configure>',draw)
        canvas.bind('<Motion>',hover)
        window.bind('<Destroy>',close,add='+')
        threading.Thread(target=worker,daemon=True).start()
    except BaseException:
        lock.release()
        raise
    state['timer']=window.after(80,poll)

"""Cancellable local AI comparison of an explicitly selected pair."""
import queue
import threading
import tkinter as tk
from tkinter import ttk
from .meeting_compare import compare_worker,LABELS


def open_meeting_compare(parent,home,left,right,model):
    win=tk.Toplevel(parent)
    win.title('SonaLore · Yerel AI karşılaştırması')
    win.transient(parent)
    frame=ttk.Frame(win,padding=12); frame.pack(fill='both',expand=True)
    ttk.Label(frame,text=f'A: {left["title"]} · {left["time"]}\nB: {right["title"]} · {right["time"]}',
              wraplength=650).pack(anchor='w')
    status=ttk.Label(frame,text='Yerel model iki özgün konuşma satırını inceliyor…',wraplength=650)
    status.pack(anchor='w',pady=5)
    text=tk.Text(frame,width=78,height=14,wrap='word',state='disabled')
    text.pack(fill='both',expand=True)
    events=queue.Queue()
    cancel=threading.Event()
    timer=None
    def poll():
        nonlocal timer
        timer=None
        while True:
            try:
                kind,value=events.get_nowait()
            except queue.Empty:
                break
            if kind=='result':
                text.configure(state='normal')
                text.insert('end',LABELS[value['relation']]+'\n\n'+value['explanation']+
                            '\n\nA · Kaynak alıntısı\n'+value['quote_a']+
                            '\n\nB · Kaynak alıntısı\n'+value['quote_b'])
                text.configure(state='disabled')
                status.configure(text='AI önerisi · alıntılar doğrulandı, yorum doğrulanmadı.')
            elif kind=='error':
                status.configure(text=value+' · Önceki kaynak karşılaştırması korunuyor.')
            elif kind=='done':
                if cancel.is_set():
                    status.configure(text='Karşılaştırma iptal edildi.')
                stop.configure(state='disabled')
                return
        timer=win.after(100,poll)
    def close(event):
        if event.widget is win:
            cancel.set()
            if timer is not None:
                win.after_cancel(timer)
    ttk.Label(frame,text='İki alıntı tek başına karar değişikliğini, tarihi veya görev sahibini kanıtlamaz.',
              wraplength=650).pack(anchor='w',pady=5)
    bar=ttk.Frame(frame); bar.pack(fill='x')
    stop=ttk.Button(bar,text='İptal et',command=cancel.set); stop.pack(side='left')
    ttk.Button(bar,text='Kapat',command=win.destroy).pack(side='right')
    win.bind('<Destroy>',close,add='+')
    win.bind('<Escape>',lambda event:win.destroy())
    threading.Thread(target=compare_worker,args=(home,dict(left),dict(right),model,cancel,events),daemon=True).start()
    timer=win.after(100,poll)
    win.grab_set()

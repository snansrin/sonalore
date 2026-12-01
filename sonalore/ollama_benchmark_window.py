"""A user-triggered synthetic benchmark; results stay separate from report history."""
import queue
import threading
import tkinter as tk
from tkinter import ttk,messagebox
from .ollama_benchmark import benchmark_worker,token_rate,CONTEXT,PREDICT
from .benchmark_history_window import open_benchmark_history

MAX_RUNS=8


def open_benchmark(parent,model,busy,*,home=None):
    win=tk.Toplevel(parent)
    win.title('SonaLore · Yerel AI benchmark')
    win.transient(parent)
    frame=ttk.Frame(win,padding=12); frame.pack(fill='both',expand=True)
    ttk.Label(frame,text=f'Sentetik Türkçe metin · 2 tur · bağlam {CONTEXT} · üretim sınırı {PREDICT} token. '
              'Yalnız hız ölçülür, doğruluk ölçülmez.',wraplength=640).pack(anchor='w')
    row=ttk.Frame(frame); row.pack(fill='x',pady=6)
    name=ttk.Entry(row); name.insert(0,model); name.pack(side='left',fill='x',expand=True)
    status=ttk.Label(frame,text='Yüklü bir yerel dil modeli seçin.',wraplength=640); status.pack(anchor='w')
    table=ttk.Treeview(frame,columns=('model','pass','rate','tokens','load','wall'),show='headings',height=10)
    for key,label,width in [('model','Model',190),('pass','Tur',50),('rate','Token/sn',90),('tokens','Token',65),('load','Yükleme (sn)',100),('wall','Toplam (sn)',100)]:
        table.heading(key,text=label); table.column(key,width=width)
    table.pack(fill='both',expand=True,pady=5)
    ttk.Label(frame,text='İlk tur önceden yüklü olabilir; ikinci turda model/prompt önbelleği etkili olabilir. '
              'İptal, yerel istemciyi durdurur; paylaşılan Ollama sunucusunu kapatmaz.',
              wraplength=640).pack(anchor='w')
    events=queue.Queue()
    cancel=None
    timer=None
    count=0
    active=False

    def poll():
        nonlocal timer,count,active
        timer=None
        while True:
            try:
                kind,value=events.get_nowait()
            except queue.Empty:
                break
            if kind=='result':
                count+=1
                for i,run in enumerate(value['runs'],1):
                    table.insert('','end',values=(value['model'],i,f'{token_rate(run):.2f}',run['tokens'],
                                 f"{run['load_ns']/1e9:.2f}",f"{run['wall_seconds']:.2f}"))
                status.configure(text=f'{count} ölçüm çifti tamamlandı · '+value.get('history_status','Sonuçlar bu pencereye özgü.'))
            elif kind=='error':
                status.configure(text=value)
            elif kind=='done':
                active=False
                if cancel.is_set():
                    status.configure(text='Benchmark iptal edildi.')
                start.configure(state='normal' if count<MAX_RUNS else 'disabled')
                name.configure(state='normal')
                stop.configure(state='disabled')
                return
        timer=win.after(100,poll)

    def run():
        nonlocal cancel,timer,active
        model=name.get().strip()
        if active or not model or count>=MAX_RUNS or busy():
            return
        if not messagebox.askyesno('Yerel benchmark','Bu test CPU/GPU ve RAM kullanacaktır. Tamamlanan ölçümler ve temel donanım bilgileri yerel geçmişe kaydedilir. Başka model işlemi olmadığından emin olun. Başlatılsın mı?',parent=win):
            return
        if busy():
            return
        cancel=threading.Event()
        active=True
        start.configure(state='disabled'); name.configure(state='disabled'); stop.configure(state='normal')
        status.configure(text='Yerel model doğrulanıyor ve iki ölçüm turu çalışıyor…')
        threading.Thread(target=benchmark_worker,args=(model,cancel,events,home),daemon=True).start()
        timer=win.after(100,poll)

    def close(event):
        if event.widget is win:
            if cancel is not None: cancel.set()
            if timer is not None: win.after_cancel(timer)
    start=ttk.Button(row,text='Benchmark başlat',command=run); start.pack(side='left',padx=4)
    bar=ttk.Frame(frame); bar.pack(fill='x',pady=5)
    stop=ttk.Button(bar,text='İptal et',command=lambda:cancel.set() if cancel else None,state='disabled')
    stop.pack(side='left')
    if home is not None:
        ttk.Button(bar,text='Benchmark geçmişi',command=lambda:open_benchmark_history(win,home)).pack(side='left',padx=5)
    ttk.Button(bar,text='Kapat',command=win.destroy).pack(side='right')
    win.bind('<Destroy>',close,add='+')
    win.bind('<Escape>',lambda event:win.destroy())
    win.grab_set()

"""A user-triggered synthetic benchmark; results stay separate from report history."""
import queue
import threading
from .benchmark_gate import start_benchmark,benchmark_busy
import tkinter as tk
from tkinter import ttk,messagebox
from .ollama_benchmark import benchmark_worker,token_rate,CONTEXT,PREDICT
from .benchmark_history_window import open_benchmark_history
from .ollama_inventory import read_inventory
from .ollama_running import read_running_summary

MAX_RUNS=8


def inventory_worker(events,cancel):
    try:
        result=read_inventory()
        if not cancel.is_set():
            events.put(('inventory',result))
        if not cancel.is_set():
            try:
                summary=read_running_summary()
            except (OSError,ValueError,TypeError):
                summary='Bellekteki modeller okunamadı; Ollama sürümünü ve bağlantısını kontrol edin.'
            if not cancel.is_set():
                events.put(('running',summary))
    except (OSError,ValueError,TypeError):
        if not cancel.is_set():
            events.put(('inventory_error','Yerel Ollama listesi okunamadı; sunucuyu kontrol edin.'))
    finally:
        events.put(('done',None))


def open_benchmark(parent,model,busy,*,home=None):
    win=tk.Toplevel(parent)
    win.title('SonaLore · Yerel AI benchmark')
    win.transient(parent)
    frame=ttk.Frame(win,padding=12); frame.pack(fill='both',expand=True)
    ttk.Label(frame,text=f'Sentetik Türkçe metin · 2 tur · bağlam {CONTEXT} · üretim sınırı {PREDICT} token. '
              'Yalnız hız ölçülür, doğruluk ölçülmez.',wraplength=640).pack(anchor='w')
    row=ttk.Frame(frame); row.pack(fill='x',pady=6)
    name=ttk.Combobox(row); name.set(model); name.pack(side='left',fill='x',expand=True)
    status=ttk.Label(frame,text='Yüklü bir yerel dil modeli seçin.',wraplength=640); status.pack(anchor='w')
    inventory_status=ttk.Label(frame,text='Kurulu modelleri ve boş RAM tahminini görmek için listeyi yenileyin.',wraplength=640,justify='left')
    inventory_status.pack(anchor='w',pady=(0,4))
    running_status=ttk.Label(frame,text='Bellekteki modeller henüz sorgulanmadı.',wraplength=640,justify='left')
    running_status.pack(anchor='w',pady=(0,4))
    table=ttk.Treeview(frame,columns=('model','pass','rate','tokens','load','wall'),show='headings',height=10)
    for key,label,width in [('model','Model',190),('pass','Tur',50),('rate','Token/sn',90),('tokens','Token',65),('load','Yükleme (sn)',100),('wall','Toplam (sn)',100)]:
        table.heading(key,text=label); table.column(key,width=width)
    table.pack(fill='both',expand=True,pady=5)
    ttk.Label(frame,text='İlk tur önceden yüklü olabilir; ikinci turda model/prompt önbelleği etkili olabilir. '
              'İptal, yerel istemciyi durdurur; paylaşılan Ollama sunucusunu kapatmaz.',
              wraplength=640).pack(anchor='w')
    release_after=tk.BooleanVar(master=win,value=False)
    release_check=ttk.Checkbutton(frame,text='Son benchmark turu bitince modelin bellekte tutulmasını sonlandır',variable=release_after)
    release_check.pack(anchor='w',pady=(5,0))
    ttk.Label(frame,text='İsteğe bağlıdır. Paylaşılan Ollama sunucusunda başka uygulamalar aynı modeli kullanıyorsa seçmeyin. İptal veya hata durumunda bellek boşaltma garanti edilmez.',wraplength=640).pack(anchor='w')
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
            elif kind=='inventory':
                name.configure(values=value['names'])
                ram=value['ram_available']
                ram_text='bilinmiyor' if ram is None else f'{ram} MiB'
                suggestion=value['recommended'] or 'uygun Qwen önerisi yok'
                inventory_status.configure(text=f"Listelenen yerel aday: {len(value['names'])} · Boş RAM: {ram_text}\n"
                                                f"CPU için tahmini öneri: {suggestion}. GPU işlem yükü ve gerçek hız ölçülmedi; benchmark ile doğrulayın.")
            elif kind=='running':
                running_status.configure(text=value)
            elif kind=='inventory_error':
                name.configure(values=())
                inventory_status.configure(text=value)
                running_status.configure(text='Bellek durumu bilinmiyor.')
            elif kind=='error':
                status.configure(text=value)
            elif kind=='done':
                active=False
                if cancel.is_set():
                    status.configure(text='Benchmark iptal edildi.')
                start.configure(state='normal' if count<MAX_RUNS else 'disabled')
                name.configure(state='normal')
                refresh.configure(state='normal')
                release_check.configure(state='normal')
                stop.configure(state='disabled')
                return
        timer=win.after(100,poll)

    def refresh_models():
        nonlocal cancel,timer,active
        if active or busy():
            return
        cancel=threading.Event()
        active=True
        name.configure(state='disabled',values=())
        start.configure(state='disabled')
        refresh.configure(state='disabled')
        inventory_status.configure(text='Yerel model listesi okunuyor…')
        running_status.configure(text='Bellek durumu sorgulanıyor…')
        threading.Thread(target=inventory_worker,args=(events,cancel),daemon=True).start()
        timer=win.after(100,poll)

    def run():
        nonlocal cancel,timer,active
        model=name.get().strip()
        if active or not model or count>=MAX_RUNS:
            return
        if busy() or benchmark_busy():
            status.configure(text='Başka bir analiz veya benchmark devam ediyor; bitince yeniden deneyin.')
            return
        release=release_after.get()
        warning=' Son tur bitince bu model için bellek boşaltma istenecektir; diğer uygulamalar etkilenebilir.' if release else ''
        if not messagebox.askyesno('Yerel benchmark','Bu test CPU/GPU ve RAM kullanacaktır. Tamamlanan ölçümler ve temel donanım bilgileri yerel geçmişe kaydedilir. Başka model işlemi olmadığından emin olun.'+warning+' Başlatılsın mı?',parent=win):
            return
        if busy():
            status.configure(text='Analiz devam ediyor; bitince yeniden deneyin.')
            return
        pending=threading.Event()
        try:
            thread=start_benchmark(benchmark_worker,args=(model,pending,events,home),kwargs={'release_after':release})
        except RuntimeError:
            status.configure(text='Benchmark iş parçacığı başlatılamadı.')
            return
        if thread is None:
            status.configure(text='Başka bir benchmark henüz tamamlanmadı.')
            return
        cancel=pending
        active=True
        start.configure(state='disabled'); name.configure(state='disabled'); stop.configure(state='normal')
        refresh.configure(state='disabled')
        status.configure(text='Yerel model doğrulanıyor ve iki ölçüm turu çalışıyor…')
        release_check.configure(state='disabled')
        running_status.configure(text='Bellek bilgisi eski olabilir; benchmark sonrasında yeniden sorgulayın.')
        timer=win.after(100,poll)

    def close(event):
        if event.widget is win:
            if cancel is not None: cancel.set()
            if timer is not None: win.after_cancel(timer)
    start=ttk.Button(row,text='Benchmark başlat',command=run); start.pack(side='left',padx=4)
    bar=ttk.Frame(frame); bar.pack(fill='x',pady=5)
    refresh=ttk.Button(bar,text='Model ve bellek durumu',command=refresh_models); refresh.pack(side='left',padx=(0,5))
    stop=ttk.Button(bar,text='İptal et',command=lambda:cancel.set() if cancel else None,state='disabled')
    stop.pack(side='left')
    if home is not None:
        ttk.Button(bar,text='Benchmark geçmişi',command=lambda:open_benchmark_history(win,home)).pack(side='left',padx=5)
    ttk.Button(bar,text='Kapat',command=win.destroy).pack(side='right')
    win.bind('<Destroy>',close,add='+')
    win.bind('<Escape>',lambda event:win.destroy())
    win.grab_set()

"""Local Whisper benchmark dialog; explicit sample and optional reference."""
import queue
import threading
from .benchmark_gate import start_benchmark,benchmark_busy
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from .asr_benchmark import worker,MODELS,LANGUAGES
from .asr_benchmark_history_window import open_asr_history


def open_asr_benchmark(parent,busy,*,home=None):
    win=tk.Toplevel(parent)
    win.title('SonaLore · Whisper CPU / GPU benchmark')
    win.transient(parent)
    frame=ttk.Frame(win,padding=10); frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Aynı 1–30 sn konuşma WAV dosyası · 16 kHz mono PCM16 · standart profil. Yalnız önceden indirilmiş model kullanılır.',wraplength=570).pack(anchor='w')
    audio=tk.StringVar(master=win); reference=tk.StringVar(master=win)
    for label,var,types in (('Test WAV',audio,[('PCM WAV','*.wav')]),('Doğru referans (isteğe bağlı)',reference,[('UTF-8 metin','*.txt')])):
        ttk.Label(frame,text=label).pack(anchor='w',pady=(4,0))
        row=ttk.Frame(frame); row.pack(fill='x')
        ttk.Entry(row,textvariable=var).pack(side='left',fill='x',expand=True)
        ttk.Button(row,text='Seç',command=lambda v=var,t=types:v.set(filedialog.askopenfilename(parent=win,filetypes=t) or v.get())).pack(side='right')
    options=ttk.Frame(frame); options.pack(fill='x',pady=5)
    model=ttk.Combobox(options,values=MODELS,state='readonly',width=16); model.set('small'); model.pack(side='left')
    device=ttk.Combobox(options,values=('CPU + GPU','CPU','GPU'),state='readonly',width=13); device.current(0); device.pack(side='left',padx=5)
    language=ttk.Combobox(options,values=LANGUAGES,state='readonly',width=8); language.set('tr'); language.pack(side='left')
    table=ttk.Treeview(frame,columns=('device','pass','time','speed','wer','cer'),show='headings',height=6)
    for key,label,width in (('device','Cihaz',100),('pass','Tur',85),('time','Süre (sn)',90),('speed','Ses / süre',90),('wer','WER %',75),('cer','CER %',75)):
        table.heading(key,text=label); table.column(key,width=width)
    table.pack(fill='both',expand=True,pady=5)
    status=ttk.Label(frame,text='Test dosyası seçin.',wraplength=570); status.pack(anchor='w')
    ttk.Label(frame,text='İlk tur yükleme dahil; ikinci tur aynı bellekteki modelle. Cihazlar ayrı alt süreçlerde sırayla çalışır. WER/CER yalnız doğru referans verilirse hesaplanır; düşük değer daha iyi. Tek kayıt genellenemez.',wraplength=570).pack(anchor='w',pady=4)
    save_history=tk.BooleanVar(master=win,value=False)
    if home is not None:
        ttk.Checkbutton(frame,text='Yalnız ölçüm sayılarını yerel geçmişe kaydet',variable=save_history).pack(anchor='w')
    events=queue.Queue(); cancel=None; timer=None; errors=[]; history=[]
    def poll():
        nonlocal timer,cancel
        timer=None
        while True:
            try: kind,value=events.get_nowait()
            except queue.Empty: break
            if kind=='result':
                for i,row in enumerate(value['runs'],1):
                    fmt=lambda x:'—' if x is None else f'{100*x:.1f}'
                    table.insert('','end',values=(value['device']+' / '+value['compute'],i,f"{row['seconds']:.2f}",
                                 f"{value['audio_seconds']/row['seconds']:.2f}×",fmt(row['wer']),fmt(row['cer'])))
            elif kind=='error':
                errors.append(value); status.configure(text=value)
            elif kind=='history':
                history.append(value)
            elif kind=='status':
                status.configure(text=value)
            elif kind=='done':
                status.configure(text='İptal edildi.' if cancel.is_set() else (' · '.join(errors+history) if errors or history else 'Ölçüm tamamlandı. Sonuçlar yalnız bu pencerede.'))
                cancel=None; start.configure(state='normal'); stop.configure(state='disabled')
                return
        timer=win.after(100,poll)
    def run():
        nonlocal cancel,timer
        if cancel is not None or not audio.get():
            return
        if busy() or benchmark_busy():
            status.configure(text='Başka bir analiz veya benchmark devam ediyor; bitince yeniden deneyin.')
            return
        if not messagebox.askyesno('Whisper benchmark','Seçtiğiniz ses ve varsa doğru metin yalnız yerel geçici alanda işlenecek. Model indirilmeyecek. CPU/GPU ve RAM kullanılacak. Başlatılsın mı?',parent=win):
            return
        if busy():
            status.configure(text='Analiz devam ediyor; bitince yeniden deneyin.')
            return
        devices={'CPU + GPU':('cpu','cuda'),'CPU':('cpu',),'GPU':('cuda',)}[device.get()]
        pending=threading.Event()
        try:
            thread=start_benchmark(worker,args=(audio.get(),reference.get(),model.get(),devices,language.get(),pending,events,home if save_history.get() else None))
        except RuntimeError:
            status.configure(text='Benchmark iş parçacığı başlatılamadı.')
            return
        if thread is None:
            status.configure(text='Başka bir benchmark henüz tamamlanmadı.')
            return
        cancel=pending
        table.delete(*table.get_children()); errors.clear(); history.clear()
        start.configure(state='disabled'); stop.configure(state='normal')
        status.configure(text='Test örneği doğrulanıyor…')
        timer=win.after(100,poll)
    def close(event):
        if event.widget is win:
            if cancel is not None: cancel.set()
            if timer is not None: win.after_cancel(timer)
    bar=ttk.Frame(frame); bar.pack(fill='x',pady=3)
    start=ttk.Button(bar,text='Whisper benchmark başlat',command=run); start.pack(side='left')
    stop=ttk.Button(bar,text='İptal',state='disabled',command=lambda:cancel.set() if cancel else None); stop.pack(side='left',padx=4)
    if home is not None:
        ttk.Button(bar,text='Whisper geçmişi',command=lambda:open_asr_history(win,home) if cancel is None else None).pack(side='left',padx=4)
    ttk.Button(bar,text='Kapat',command=win.destroy).pack(side='right')
    win.bind('<Destroy>',close,add='+')
    win.bind('<Escape>',lambda _:win.destroy())
    win.grab_set()

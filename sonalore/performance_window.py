"""Native local performance history. No synthetic metrics or background monitoring."""
import queue
import threading
import tkinter as tk
from tkinter import ttk
from .performance import performance_history
from .performance_compare_window import open_comparison
from .ollama_benchmark_window import open_benchmark
from .asr_benchmark_window import open_asr_benchmark
from .hardware import choose,probe


def hardware_summary(data):
    """Report the existing automatic selector without changing any settings."""
    ram=data.get('ram_available')
    ram_text='bilinmiyor' if ram is None else f'{ram} MiB'
    gpu_text=f"{data['vram']} MiB boş VRAM" if data['cuda'] else 'CUDA doğrulanmadı'
    cached=', '.join(data['cached']) or 'yok'
    lines=[f'Boş RAM: {ram_text} · {gpu_text}',f'Yerel Whisper modelleri: {cached}']
    for quality,label in (('fast','Hız'),('standard','Standart'),('precision','Hassas')):
        try:
            result=choose(**data,quality=quality,offline=True)
            lines.append(f"{label}: {result['model']} / {result['device'].upper()} / {result['compute']}")
        except ValueError:
            lines.append(f'{label}: uygun hazır model bulunamadı.')
    lines.append('Anlık tahmindir; gerçek hız ve doğruluk için Whisper benchmark kullanın.')
    return '\n'.join(lines)


def hardware_worker(events):
    try:
        events.put(hardware_summary(probe()))
    except (OSError,ValueError,TypeError,KeyError) as error:
        events.put('Donanım bilgisi okunamadı: '+str(error))


def worker(home,cancel,events):
    try:
        result=performance_history(home,cancel)
        if not cancel.is_set():
            events.put(('result',result))
    except InterruptedError:
        pass
    except (OSError,ValueError,TypeError) as error:
        events.put(('error',str(error)))


def open_performance(parent,home,*,model='',busy=lambda:False):
    win=tk.Toplevel(parent)
    win.title('SonaLore · Performans geçmişi')
    win.transient(parent)
    win.geometry(f'{min(1020,int(win.winfo_screenwidth()*.92))}x{min(580,int(win.winfo_screenheight()*.85))}')
    frame=ttk.Frame(win,padding=12); frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Son analizler · en fazla 100 ölçümlü rapor · önbellek süreleri çıkarım hızı değildir.',
              wraplength=780).pack(anchor='w')
    status=ttk.Label(frame,text='Arşiv okunuyor…'); status.pack(anchor='w',pady=4)
    area=ttk.Frame(frame); area.pack(fill='both',expand=True)
    table=ttk.Treeview(area,columns=('title','model','cache','asr','speed','tokens'),show='headings',selectmode='browse')
    for key,label,width in [('title','Kayıt',240),('model','Whisper / cihaz',185),('cache','Önbellek',90),
                            ('asr','ASR süresi',90),('speed','Ses / süre',100),('tokens','AI token/sn',100)]:
        table.heading(key,text=label); table.column(key,width=width)
    scroll=ttk.Scrollbar(area,command=table.yview); scroll.pack(side='right',fill='y')
    table.configure(yscrollcommand=scroll.set); table.pack(fill='both',expand=True)
    detail=tk.Text(frame,height=8,wrap='word',state='disabled'); detail.pack(fill='x',pady=5)
    rows=[]
    def fmt(value,suffix=''):
        return '—' if value is None else f'{value:.2f}{suffix}'
    def select(event=None):
        detail.configure(state='normal'); detail.delete('1.0','end')
        selected=table.selection()
        if selected:
            row=rows[int(selected[0])]
            detail.insert('end',f"{row['title']}\nSes: {fmt(row['duration'],' sn')} · Konuşmacı ayrımı: {fmt(row['diar_seconds'],' sn')}\n"
                          f"AI modeli: {row['llm_model']} · Özet ve genel bakış: {fmt(row['llm_seconds'],' sn')}\n"
                          f"Gerçek AI çağrıları: {fmt(row['calls'])} · Giriş token: {fmt(row['input_tokens'])} · Çıkış token: {fmt(row['output_tokens'])}\n"
                          "Token/sn yalnız süre bilgisi bulunan üretim yanıtlarından hesaplanır. ASR süresi ses hazırlığını da içerebilir.")
        detail.configure(state='disabled')
    table.bind('<<TreeviewSelect>>',select)
    events=queue.Queue(); cancel=threading.Event(); timer=None
    def poll():
        nonlocal timer
        timer=None
        try:
            kind,value=events.get_nowait()
        except queue.Empty:
            timer=win.after(100,poll); return
        if kind=='error':
            status.configure(text='Ölçümler okunamadı: '+value)
            return
        result,missing=value
        rows.extend(result)
        compare.configure(state='normal' if rows else 'disabled')
        for i,row in enumerate(rows):
            cache={True:'Evet',False:'Hayır',None:'—'}[row['cache_hit']]
            table.insert('','end',iid=str(i),values=(row['title'],row['model']+' / '+row['device'],cache,
                         fmt(row['asr_seconds'],' sn'),fmt(row['realtime'],'×'),fmt(row['tokens_per_second'])))
        status.configure(text=f'{len(rows)} ölçümlü rapor · tarananlar içinde {missing} ölçümsüz/okunamayan rapor.')
        if rows:
            table.selection_set('0'); select()
    hardware_row=ttk.Frame(frame); hardware_row.pack(fill='x',pady=(0,5))
    hardware_status=ttk.Label(hardware_row,text='Yerel Whisper için donanım önerilerini görüntüleyin.',wraplength=680,justify='left')
    hardware_status.pack(side='right',fill='x',expand=True,padx=8)
    hardware_events=queue.Queue()
    hardware_timer=None
    def hardware_poll():
        nonlocal hardware_timer
        hardware_timer=None
        try:
            value=hardware_events.get_nowait()
        except queue.Empty:
            hardware_timer=win.after(100,hardware_poll)
            return
        hardware_status.configure(text=value)
        hardware_button.configure(state='normal')
    def inspect_hardware():
        nonlocal hardware_timer
        if busy():
            hardware_status.configure(text='Analiz bitince donanımı yeniden kontrol edin.')
            return
        hardware_button.configure(state='disabled')
        hardware_status.configure(text='Yerel modeller ve boş bellek kontrol ediliyor…')
        threading.Thread(target=hardware_worker,args=(hardware_events,),daemon=True).start()
        hardware_timer=win.after(100,hardware_poll)
    hardware_button=ttk.Button(hardware_row,text='Donanımı kontrol et',command=inspect_hardware)
    hardware_button.pack(side='left',anchor='n')
    def close(event):
        if event.widget is win:
            cancel.set()
            if hardware_timer is not None:
                win.after_cancel(hardware_timer)
            if timer is not None:
                win.after_cancel(timer)
    bar=ttk.Frame(frame); bar.pack(fill='x')
    compare=ttk.Button(bar,text='Model karşılaştırma grafikleri',command=lambda:open_comparison(win,list(rows)),state='disabled')
    compare.pack(side='left')
    ttk.Button(bar,text='Yerel AI benchmark',command=lambda:open_benchmark(win,model,busy,home=home)).pack(side='left',padx=5)
    ttk.Button(bar,text='Whisper benchmark',command=lambda:open_asr_benchmark(win,busy,home=home)).pack(side='left',padx=5)
    ttk.Button(bar,text='Kapat',command=win.destroy).pack(side='right')
    win.bind('<Destroy>',close,add='+')
    win.bind('<Escape>',lambda event:win.destroy())
    threading.Thread(target=worker,args=(home,cancel,events),daemon=True).start()
    timer=win.after(100,poll)

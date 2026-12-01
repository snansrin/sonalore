"""Native view of local benchmark history; no generated text or recording data."""
import tkinter as tk
from tkinter import ttk,messagebox
from datetime import datetime
from .benchmark_history import read_history


def open_benchmark_history(parent,home):
    try:
        entries,invalid=read_history(home)
    except (OSError,ValueError,TypeError) as error:
        messagebox.showwarning('Benchmark geçmişi',str(error),parent=parent)
        return
    win=tk.Toplevel(parent)
    win.title('SonaLore · Benchmark geçmişi')
    win.transient(parent)
    win.geometry(f'{min(980,int(win.winfo_screenwidth()*.92))}x{min(580,int(win.winfo_screenheight()*.85))}')
    frame=ttk.Frame(win,padding=12); frame.pack(fill='both',expand=True)
    ttk.Label(frame,text=f'{len(entries)} tamamlanmış test · {invalid} okunamayan kayıt · yalnız hız ölçümleri.',
              wraplength=740).pack(anchor='w')
    area=ttk.Frame(frame); area.pack(fill='both',expand=True,pady=5)
    table=ttk.Treeview(area,columns=('date','model','first','second','system'),show='headings',selectmode='browse')
    for key,label,width in [('date','Test zamanı',155),('model','Model',210),('first','1. tur token/sn',110),
                            ('second','2. tur token/sn',110),('system','Sistem',160)]:
        table.heading(key,text=label); table.column(key,width=width)
    scroll=ttk.Scrollbar(area,command=table.yview); scroll.pack(side='right',fill='y')
    table.configure(yscrollcommand=scroll.set); table.pack(fill='both',expand=True)
    detail=tk.Text(frame,height=10,width=80,wrap='word',state='disabled'); detail.pack(fill='both',expand=True,pady=4)
    def rate(run):
        return run['tokens']*1e9/run['generation_ns']
    for i,entry in enumerate(entries):
        date=datetime.fromisoformat(entry['recorded_at']).astimezone().strftime('%d.%m.%Y %H:%M')
        hardware=entry['hardware']
        table.insert('','end',iid=str(i),values=(date,entry['model'],f"{rate(entry['runs'][0]):.2f}",
                     f"{rate(entry['runs'][1]):.2f}",hardware['system']+' / '+hardware['architecture']))
    def gib(value):
        return 'Bilinmiyor' if value is None else f'{value/2**30:.2f} GiB'
    def select(event=None):
        detail.configure(state='normal'); detail.delete('1.0','end')
        selected=table.selection()
        if selected:
            entry=entries[int(selected[0])]; hardware=entry['hardware']
            detail.insert('end',f"Model: {entry['model']}\nSürüm: {entry['digest']}\n"
                f"İşletim sistemi / mimari: {hardware['system']} / {hardware['architecture']}\n"
                f"Mantıksal işlemci: {hardware['logical_cpus'] or 'Bilinmiyor'} · RAM: {gib(hardware['ram_total'])}\n"
                f"Test öncesi kullanılabilir RAM: {gib(hardware['ram_available'])}\n"
                f"Bağlam: {entry['context']} · üretim sınırı: {entry['predict']}\n")
            for i,run in enumerate(entry['runs'],1):
                detail.insert('end',f"Tur {i}: {rate(run):.2f} token/sn · {run['tokens']} token · "
                              f"yükleme {run['load_ns']/1e9:.2f} sn · toplam {run['wall_seconds']:.2f} sn\n")
        detail.configure(state='disabled')
    table.bind('<<TreeviewSelect>>',select)
    if entries:
        table.selection_set('0'); select()
    ttk.Label(frame,text='GPU türü ve sistem yükü doğrulanmaz; farklı zamanlardaki testler tam eşdeğer olmayabilir.',
              wraplength=740).pack(anchor='w')
    ttk.Button(frame,text='Kapat',command=win.destroy).pack(anchor='e')
    win.bind('<Escape>',lambda event:win.destroy())

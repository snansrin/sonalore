"""Compare actual completed Whisper measurements within a test session."""
import tkinter as tk
from tkinter import ttk,messagebox
from datetime import datetime
from .asr_benchmark_history import read_sessions,session_summary


def open_asr_history(parent,home):
    try:
        rows,invalid=read_sessions(home)
    except (OSError,ValueError,TypeError) as error:
        messagebox.showwarning('Whisper geçmişi',str(error),parent=parent)
        return
    win=tk.Toplevel(parent)
    win.title('SonaLore · Whisper benchmark geçmişi')
    win.transient(parent)
    win.geometry(f'{min(840,int(win.winfo_screenwidth()*.91))}x{min(600,int(win.winfo_screenheight()*.83))}')
    frame=ttk.Frame(win,padding=10); frame.pack(fill='both',expand=True)
    ttk.Label(frame,text=f'{len(rows)} yerel oturum · {invalid} okunamayan · ses/metin saklanmaz. Farklı kayıtlar veya model sürümleri eşdeğer kabul edilmez.',wraplength=650).pack(anchor='w')
    area=ttk.Frame(frame); area.pack(fill='x',pady=5)
    table=ttk.Treeview(area,columns=('time','model','audio','devices'),show='headings',height=6,selectmode='browse')
    for key,label,width in (('time','Tarih',145),('model','Model / dil',170),('audio','Ses (sn)',80),('devices','Cihazlar',150)):
        table.heading(key,text=label); table.column(key,width=width)
    bar=ttk.Scrollbar(area,command=table.yview); bar.pack(side='right',fill='y')
    table.configure(yscrollcommand=bar.set); table.pack(fill='x',expand=True)
    for i,row in enumerate(rows):
        date=datetime.fromisoformat(row['recorded_at']).astimezone().strftime('%d.%m.%Y %H:%M')
        table.insert('','end',iid=str(i),values=(date,row['model']+' / '+row['language'],
                     f"{row['audio_seconds']:.2f}",f"{len(row['results'])}/{len(row['requested'])} tamamlandı"))
    chart=tk.Canvas(frame,height=110,bg='#17212b',highlightthickness=0)
    chart.pack(fill='both',expand=True)
    detail=ttk.Label(frame,text='Ölçüm seçin.',wraplength=650,justify='left')
    detail.pack(fill='x',pady=4)

    def selected(event=None):
        chart.delete('all')
        if not table.selection():
            return
        row=rows[int(table.selection()[0])]
        w,h=chart.winfo_width(),chart.winfo_height()
        if w<140 or h<50:
            return
        maximum=max(r['runs'][1]['seconds'] for r in row['results'])
        lane=max(1,(h-18)/len(row['results']))
        lines=[]
        for i,result in enumerate(row['results']):
            run=result['runs'][1]
            y=9+i*lane
            chart.create_text(5,y+lane/2,text=result['device'].upper(),fill='#cbd5e1',anchor='w')
            x=68+(w-145)*run['seconds']/maximum
            chart.create_rectangle(68,y+4,x,y+lane-4,fill='#85c4f7' if result['device']=='cpu' else '#60c4a0',outline='')
            chart.create_text(x+5,y+lane/2,text=f"{run['seconds']:.2f} sn",anchor='w',fill='#e2e8f0')
            scores=' / '.join('—' if run[k] is None else f'{100*run[k]:.1f}%' for k in ('wer','cer'))
            lines.append(f"{result['device'].upper()} · ilk tur {result['runs'][0]['seconds']:.2f} sn · ikinci tur WER/CER {scores}")
        detail.configure(text='İkinci tur süreleri (kısa daha iyi)\n'+'\n'.join(lines)+'\n'+session_summary(row))
    table.bind('<<TreeviewSelect>>',selected)
    chart.bind('<Configure>',selected)
    if rows:
        table.selection_set('0'); selected()
    ttk.Button(frame,text='Kapat',command=win.destroy).pack(anchor='e')
    win.bind('<Escape>',lambda _:win.destroy())
    return win

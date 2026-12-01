"""Scrollable native bar charts of observed model performance."""
import tkinter as tk
from tkinter import ttk
from .performance import comparison_groups

MODES={'Ses işleme hızı':'realtime','AI token üretim hızı':'tokens_per_second'}


def open_comparison(parent,rows):
    win=tk.Toplevel(parent)
    win.title('SonaLore · Model performansı karşılaştırması')
    win.transient(parent)
    win.geometry(f'{min(1000,int(win.winfo_screenwidth()*.92))}x{min(620,int(win.winfo_screenheight()*.85))}')
    frame=ttk.Frame(win,padding=12); frame.pack(fill='both',expand=True)
    mode=tk.StringVar(master=win,value=next(iter(MODES)))
    choices=ttk.Combobox(frame,textvariable=mode,values=list(MODES),state='readonly',width=28)
    choices.pack(anchor='w')
    ttk.Label(frame,text='Çubuk: ortanca · ince çizgi: en düşük–en yüksek · n: ölçümlü rapor sayısı. '
              'Aynı donanım ve ses koşulları garanti edilmez; bu bir kontrollü benchmark değildir.',
              wraplength=740).pack(anchor='w',pady=5)
    info=ttk.Label(frame,text=''); info.pack(anchor='w')
    area=ttk.Frame(frame); area.pack(fill='both',expand=True,pady=4)
    style=ttk.Style(win)
    bg=style.lookup('TFrame','background') or win.cget('background')
    fg=style.lookup('TLabel','foreground') or '#20252b'
    canvas=tk.Canvas(area,background=bg,highlightthickness=0)
    scroll=ttk.Scrollbar(area,orient='vertical',command=canvas.yview)
    canvas.configure(yscrollcommand=scroll.set)
    scroll.pack(side='right',fill='y'); canvas.pack(fill='both',expand=True)
    def draw(event=None):
        canvas.delete('all')
        groups=comparison_groups(rows,MODES[mode.get()])
        unit='×' if MODES[mode.get()]=='realtime' else ' token/sn'
        width=max(200,canvas.winfo_width())
        left=14
        right=max(left+10,width-18)
        if not groups:
            info.configure(text='Bu ölçüm için geçerli veri yok.')
            canvas.configure(scrollregion=(0,0,width,80))
            return
        maximum=max(g['maximum'] for g in groups)
        info.configure(text=f'{len(groups)} yapılandırma · {sum(g["count"] for g in groups)} rapor ölçümü')
        for i,g in enumerate(groups):
            y=12+i*78
            canvas.create_text(left,y,anchor='nw',fill=fg,text=g['label'][:100],width=right-left)
            canvas.create_text(left,y+25,anchor='nw',fill=fg,
                    text=f"Ortanca {g['median']:.2f}{unit} · aralık {g['minimum']:.2f}–{g['maximum']:.2f} · n={g['count']}")
            def x(value):
                return left+(right-left)*value/maximum
            canvas.create_rectangle(left,y+49,right,y+63,fill=bg,outline=fg)
            canvas.create_rectangle(left,y+49,x(g['median']),y+63,fill='#3975bb',outline='')
            canvas.create_line(x(g['minimum']),y+56,x(g['maximum']),y+56,fill=fg,width=2)
            for value in (g['minimum'],g['maximum']):
                canvas.create_line(x(value),y+46,x(value),y+66,fill=fg)
        canvas.configure(scrollregion=(0,0,width,16+78*len(groups)))
    canvas.bind('<Configure>',draw)
    choices.bind('<<ComboboxSelected>>',lambda event:(canvas.yview_moveto(0),draw()))
    ttk.Button(frame,text='Kapat',command=win.destroy).pack(anchor='e')
    win.bind('<Escape>',lambda event:win.destroy())
    draw()

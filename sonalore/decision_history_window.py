"""Local decision review history; date means review date, not meeting date."""
import tkinter as tk
from tkinter import ttk,messagebox
from datetime import datetime
from pathlib import Path
from .decision_history import RELATIONS,load_history,resolve_review,record_review
from .meeting_compare import pair_evidence


def review_pair(parent,home,left,right):
    try:
        evidence=pair_evidence(home,left,right)
    except (OSError,ValueError,KeyError,TypeError) as error:
        messagebox.showwarning('Karar geçmişi',str(error),parent=parent)
        return
    win=tk.Toplevel(parent); win.title('Karar ilişkisini doğrula'); win.transient(parent)
    body=ttk.Frame(win,padding=12); body.pack(fill='both',expand=True)
    ttk.Label(body,text='İki özgün alıntıyı okuyun. Revizyon yönünü yalnız doğruladıysanız seçin.',
              wraplength=620).pack(anchor='w')
    text=tk.Text(body,width=76,height=12,wrap='word')
    for label,item,row in zip(('A','B'),(left,right),evidence):
        text.insert('end',f"{label} · {item['title']} · {item['time']}\n{row['text']}\n\n")
    text.configure(state='disabled'); text.pack(fill='both',expand=True,pady=6)
    choice=ttk.Combobox(body,state='readonly',values=list(RELATIONS.values()))
    choice.pack(fill='x')
    status=ttk.Label(body,text='İlişki seçilmeden kayıt yapılmaz.'); status.pack(anchor='w')
    def store():
        relation=next((k for k,v in RELATIONS.items() if v==choice.get()),None)
        if relation is None:
            return
        if not messagebox.askyesno('Karar ilişkisi','Bu kullanıcı incelemesini yerel geçmişe kaydet?',parent=win):
            return
        try:
            added=record_review(home,left,right,relation,expected_evidence=evidence)
        except (OSError,ValueError,KeyError,TypeError) as error:
            status.configure(text=str(error))
            return
        messagebox.showinfo('Karar geçmişi','İnceleme kaydedildi.' if added else 'Aynı ilişki zaten kayıtlı.',parent=win)
        win.destroy()
    ttk.Button(body,text='Doğrula ve kaydet',command=store).pack(anchor='e',pady=6)
    win.bind('<Escape>',lambda event:win.destroy())
    win.grab_set()


def open_decision_history(parent,home,open_source):
    try:
        events=list(reversed(load_history(home)))
    except (OSError,ValueError,TypeError) as error:
        messagebox.showwarning('Karar geçmişi',str(error),parent=parent)
        return
    win=tk.Toplevel(parent); win.title('SonaLore · Karar inceleme geçmişi'); win.transient(parent)
    frame=ttk.Frame(win,padding=12); frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='İnceleme zaman çizelgesi · tarihler kullanıcı onay zamanıdır, toplantı tarihi değildir.',
              wraplength=720).pack(anchor='w')
    table=ttk.Treeview(frame,columns=('date','a','relation','b'),show='headings',height=10,selectmode='browse')
    for key,title,width in [('date','Onay zamanı',155),('a','A kaydı',160),('relation','İlişki',210),('b','B kaydı',160)]:
        table.heading(key,text=title); table.column(key,width=width)
    table.pack(fill='both',expand=True,pady=5)
    for i,event in enumerate(events):
        a,b=event['sources']
        table.insert('','end',iid=str(i),values=(datetime.fromisoformat(event['reviewed_at']).astimezone().strftime('%d.%m.%Y %H:%M'),
                      Path(a['directory']).name,RELATIONS[event['relation']],Path(b['directory']).name))
    text=tk.Text(frame,width=80,height=12,wrap='word',state='disabled')
    text.pack(fill='both',expand=True)
    current=[]
    def selected(event=None):
        current.clear()
        text.configure(state='normal'); text.delete('1.0','end')
        selection=table.selection()
        if selection:
            try:
                current.extend(resolve_review(home,events[int(selection[0])]))
                for name,row in zip(('A','B'),current):
                    text.insert('end',f"{name} · {row['title']} · {row['time']}\n{row['text']}\n\n")
            except (OSError,ValueError,KeyError,TypeError) as error:
                text.insert('end','Geçmiş ilişki korunuyor; kaynak doğrulanamadı: '+str(error))
        text.configure(state='disabled')
        for button in buttons:
            button.configure(state='normal' if current else 'disabled')
    def jump(index):
        if not current:
            return
        try:
            rows=resolve_review(home,events[int(table.selection()[0])])
        except (OSError,ValueError,KeyError,TypeError) as error:
            messagebox.showwarning('Karar geçmişi',str(error),parent=win); return
        win.destroy(); open_source(rows[index])
    bar=ttk.Frame(frame); bar.pack(fill='x',pady=5)
    buttons=[]
    for i,label in enumerate(('A kaynağını aç','B kaynağını aç')):
        button=ttk.Button(bar,text=label,command=lambda i=i:jump(i),state='disabled')
        button.pack(side='left',padx=3); buttons.append(button)
    ttk.Button(bar,text='Kapat',command=win.destroy).pack(side='right')
    table.bind('<<TreeviewSelect>>',selected)
    if events:
        table.selection_set('0'); selected()
    win.bind('<Escape>',lambda event:win.destroy())

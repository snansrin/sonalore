"""Native side-by-side source comparison, with a detached archive search worker."""
import queue
import threading
import tkinter as tk
from tkinter import ttk,messagebox
from .meeting_compare_window import open_meeting_compare
from .decision_history_window import review_pair
from .related_memory import related_records,related_semantic
from .semantic_memory import MODEL


def search_worker(home,anchor,cancel,events,semantic=False):
    try:
        if semantic:
            try:
                rows,info=related_semantic(home,anchor,cancel,progress=lambda a,b:events.put(('progress',(a,b))))
                message=f'{len(rows)} anlamsal sonuç · {info["scanned"]} bölüm tarandı'
                if info['truncated']:
                    message+=' · 600 bölüm sınırı'
            except (OSError,ValueError,RuntimeError,KeyError,TypeError):
                if cancel.is_set():
                    return
                rows=related_records(home,anchor,cancel)
                message=f'Yerel model kullanılamadı · {len(rows)} kelime eşleşmesi'
        else:
            rows=related_records(home,anchor,cancel)
            message=f'{len(rows)} olası ilişki · kayıt başına en fazla 5, toplam 40 sonuç'
        if not cancel.is_set():
            events.put(('result',(rows,message)))
    except InterruptedError:
        pass
    except (OSError,ValueError,KeyError,TypeError) as error:
        events.put(('error',str(error)))


def open_related_memory(parent,home,anchor,open_source,*,model=None):
    win=tk.Toplevel(parent)
    win.title('SonaLore · Kayıtlar arası karşılaştırma')
    win.transient(parent)
    win.geometry(f'{min(980,int(win.winfo_screenwidth()*.92))}x{min(610,int(win.winfo_screenheight()*.85))}')
    frame=ttk.Frame(win,padding=12)
    frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Kelime ve anlamsal benzerlik olası ilişkileri gösterir; karar değişikliği veya çelişki kanıtı değildir.',
              wraplength=720).pack(anchor='w')
    status=ttk.Label(frame,text='Diğer kayıtlar aranıyor…')
    status.pack(anchor='w',pady=4)
    table=ttk.Treeview(frame,columns=('title','time','kind','shared'),show='headings',height=7,selectmode='browse')
    for key,title,width in [('title','Diğer kayıt',220),('time','Zaman',90),
                            ('kind','Tür',140),('shared','Ortak sözcükler / benzerlik',280)]:
        table.heading(key,text=title)
        table.column(key,width=width)
    table.pack(fill='both',expand=True)
    panes=ttk.Panedwindow(frame,orient='horizontal')
    panes.pack(fill='both',expand=True,pady=6)
    texts=[]
    for title in ('Seçilen kayıt','İlgili kayıt'):
        panel=ttk.Frame(panes,padding=4); panes.add(panel,weight=1)
        ttk.Label(panel,text=title,font=('TkDefaultFont',11,'bold')).pack(anchor='w')
        text=tk.Text(panel,height=10,width=34,wrap='word',state='disabled')
        text.pack(fill='both',expand=True)
        texts.append(text)
    def show(text,row):
        text.configure(state='normal')
        text.delete('1.0','end')
        if row:
            text.insert('end',f"{row['title']} · {row['time']}\n{row['text']}\n")
            if row.get('evidence') and row['evidence']!=row['text']:
                text.insert('end','\nKaynak alıntısı:\n'+row['evidence'])
        text.configure(state='disabled')
    show(texts[0],anchor)
    rows=[]
    def current():
        selection=table.selection()
        return rows[int(selection[0])] if selection else None
    def select(event=None):
        row=current()
        show(texts[1],row)
        source.configure(state='normal' if row else 'disabled')
        ai.configure(state='normal' if row else 'disabled')
        review.configure(state='normal' if row else 'disabled')
    def jump(row):
        if row is not None:
            win.destroy()
            open_source(row)
    bar=ttk.Frame(frame); bar.pack(fill='x')
    ttk.Button(bar,text='İlk kaynağı aç',command=lambda:jump(anchor)).pack(side='left')
    source=ttk.Button(bar,text='İlgili kaynağı aç',command=lambda:jump(current()),state='disabled')
    source.pack(side='left',padx=4)
    semantic=ttk.Button(bar,text='Anlamsal karşılaştır (yerel)',command=lambda:run(True),state='disabled')
    semantic.pack(side='left',padx=4)
    lexical=ttk.Button(bar,text='Kelime araması',command=lambda:run(False),state='disabled')
    lexical.pack(side='left',padx=4)
    def compare_selected():
        row=current()
        if not row:
            return
        name=model() if model is not None else ''
        if not name:
            messagebox.showinfo('Yerel AI','Gelişmiş ayarlarda yüklü Ollama modelini seçin.',parent=win)
            return
        if messagebox.askyesno('Yerel AI','İki özgün konuşma satırı yerel modele gönderilsin mi?',parent=win):
            open_meeting_compare(win,home,anchor,row,name)
    ai=ttk.Button(bar,text='AI ile incele',command=compare_selected,state='disabled')
    ai.pack(side='left',padx=4)
    review=ttk.Button(bar,text='İlişkiyi doğrula',command=lambda:review_pair(win,home,anchor,current()) if current() else None,state='disabled')
    review.pack(side='left',padx=4)
    ttk.Button(bar,text='Kapat',command=win.destroy).pack(side='right')
    table.bind('<<TreeviewSelect>>',select)
    table.bind('<Double-1>',lambda event:jump(current()))
    cancel=threading.Event()
    events=queue.Queue()
    timer=None
    def poll():
        nonlocal timer
        timer=None
        try:
            kind,value=events.get_nowait()
        except queue.Empty:
            timer=win.after(100,poll)
            return
        if kind=='progress':
            status.configure(text=f'Yerel vektörler hazırlanıyor · {value[0]}/{value[1]}')
            timer=win.after(100,poll)
            return
        semantic.configure(state='normal')
        lexical.configure(state='normal')
        if kind=='error':
            status.configure(text=value)
            return
        result,message=value
        rows.extend(result)
        for i,row in enumerate(rows):
            label=', '.join(row['shared'])
            if 'cosine' in row:
                label=f'Kos. {row["cosine"]:.2f} · '+(label or 'Ortak sözcük yok')
            table.insert('','end',iid=str(i),values=(row['title'],row['time'],row['kind'],label))
        status.configure(text=message)
        if rows:
            table.selection_set('0')
            select()
    def close(event):
        if event.widget is win:
            cancel.set()
            if timer is not None:
                win.after_cancel(timer)
    win.bind('<Destroy>',close,add='+')
    win.bind('<Escape>',lambda event:win.destroy())
    def run(use_semantic):
        nonlocal timer,cancel
        if timer is not None:
            return
        cancel=threading.Event()
        rows.clear()
        table.delete(*table.get_children())
        select()
        semantic.configure(state='disabled')
        lexical.configure(state='disabled')
        status.configure(text=f'Yerel model {MODEL} ile aranıyor…' if use_semantic else 'Diğer kayıtlar aranıyor…')
        threading.Thread(target=search_worker,args=(home,dict(anchor),cancel,events,use_semantic),daemon=True).start()
        timer=win.after(100,poll)
    run(False)

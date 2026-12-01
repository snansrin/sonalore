"""Read-only, source-linked archive memory window."""
import queue
import shutil
from .semantic_memory import MODEL, search_semantic
from .knowledge_graph import open_graph
import threading
import tkinter as tk
from tkinter import ttk,messagebox
from .memory import search_memory, search_ledger
from .archive import report_index


def open_memory(app):
    w=tk.Toplevel(app.root); w.title('SonaLore · Hafıza'); w.transient(app.root)
    w.geometry(f'{min(830,int(w.winfo_screenwidth()*.9))}x{min(640,int(w.winfo_screenheight()*.85))}')
    frame=ttk.Frame(w,padding=18); frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Bilgi hafızan',font=(app.family,19,'bold')).pack(anchor='w')
    ttk.Label(frame,text='Geçmiş kayıtlarında konu, kişi, karar veya görev ara. Not adayları ile kaynak transkript birbirinden ayrılır.',wraplength=650).pack(anchor='w',pady=(4,12))
    query=tk.StringVar(master=w); status=tk.StringVar(master=w,value='Kayıtlar cihazında kalır. Arama, kelime eşleşmesine dayanır.')
    top=ttk.Frame(frame); top.pack(fill='x')
    semantic=tk.BooleanVar(master=w,value=False)
    notes_enabled=tk.BooleanVar(master=w,value=True)
    mode=ttk.Frame(frame); mode.pack(fill='x',pady=(5,0))
    ttk.Checkbutton(mode,text='Anlamsal arama',variable=semantic).pack(side='left')
    ttk.Checkbutton(mode,text='Karar ve görev notları',variable=notes_enabled).pack(side='left',padx=8)
    entry=ttk.Entry(top,textvariable=query); entry.pack(side='left',fill='x',expand=True)
    table=ttk.Treeview(frame,columns=('title','time','kind','excerpt'),show='headings',selectmode='browse')
    for col,label,width in [('title','Kayıt',150),('time','Zaman',85),('kind','Tür',125),('excerpt','İçerik',350)]:
        table.heading(col,text=label); table.column(col,width=width,stretch=col=='excerpt')
    area=ttk.Frame(frame); area.pack(fill='both',expand=True,pady=10)
    # The Treeview has frame as master; use it directly with an adjacent scrollbar.
    scroll=ttk.Scrollbar(area,command=table.yview); table.configure(yscrollcommand=scroll.set)
    scroll.pack(side='right',fill='y'); table.pack(in_=area,side='left',fill='both',expand=True)
    ttk.Label(frame,textvariable=status,wraplength=650).pack(anchor='w')
    results=[]; results_query=['']; events=queue.Queue(); timer=[None]; cancelled=threading.Event()
    def poll():
        timer[0]=None
        try: kind,value=events.get_nowait()
        except queue.Empty: timer[0]=w.after(100,poll); return
        if kind=='progress':
            status.set(f'Yerel anlamsal indeks hazırlanıyor · {value[0]}/{value[1]}'); timer[0]=w.after(100,poll); return
        search.configure(state='normal'); prepare.configure(state='normal')
        if kind=='error': status.set('Arama tamamlanamadı.'); return
        results[:]=value[0]
        results_query[0]=value[2]
        graph.configure(state='normal' if results else 'disabled')
        for i,r in enumerate(results):
            table.insert('','end',iid=str(i),values=(r['title'],r['time'],r.get('kind','Transkript'),r['text']))
        status.set(f'{len(results)} sonuç · '+value[1])
    def run(event=None):
        if search.instate(['disabled']): return
        text=query.get().strip()
        if not text: return
        table.delete(*table.get_children()); results.clear(); graph.configure(state='disabled')
        search.configure(state='disabled'); prepare.configure(state='disabled'); status.set('Yerel arşiv aranıyor…')
        use_semantic=semantic.get()
        include_notes=notes_enabled.get()
        # The worker must not retain Studio, which owns the Tcl interpreter.
        home=app.home
        def complete(hits, message):
            notes = search_ledger(home,text) if include_notes else []
            if notes:
                message += f' · {len(notes)} not adayı (kaynağı doğrulayın).'
            events.put(('ok',(hits + notes,message,text)))
        def worker():
            try:
                if use_semantic:
                    try:
                        hits,info=search_semantic(home,text,cancel=cancelled,progress=lambda a,b:events.put(('progress',(a,b))))
                        message=f'Anlamsal benzerlik · {info["scanned"]} bölüm tarandı. Benzerlik doğruluk değildir.'
                        if info['truncated']: message+=' Yalnızca son 600 bölüm.'
                        complete(hits,message)
                    except InterruptedError: return
                    except (OSError,ValueError,RuntimeError,KeyError,TypeError):
                        if not cancelled.is_set(): complete(search_memory(home,text),'Anlamsal model hazır değil veya hata verdi; kelime araması kullanıldı.')
                else: complete(search_memory(home,text),'Kelime eşleşmesi · En çok 60 transkript sonucu.')
            except Exception: events.put(('error',None))
        threading.Thread(target=worker,daemon=True).start()
        timer[0]=w.after(100,poll)
    def stop_search(event=None):
        if event is not None and event.widget is not w:
            return
        cancelled.set()
        if timer[0] is not None:
            w.after_cancel(timer[0]); timer[0]=None
    def close(event=None):
        stop_search()
        w.destroy()
    def jump(event=None):
        selected=table.selection()
        if not selected or app.job: return
        r=results[int(selected[0])]
        if r['directory'] not in report_index(app.home):
            messagebox.showinfo('Hafıza','Kayıt artık arşivde değil.',parent=w); return
        close()
        if app.in_trash: app.toggle_trash()
        app.filter.set(''); app.refresh(select=r['directory'])
        app.open_citation(r['ident'])
    def install():
        if app.job: return
        exe=shutil.which('ollama')
        if not exe:
            messagebox.showinfo('Anlamsal model','Önce yerel Ollama kurulmalı.',parent=w); return
        if not messagebox.askyesno('Anlamsal model','Yaklaşık 639 MB yerel model indirilecek. Devam edilsin mi?',parent=w): return
        close(); app.spawn([exe,'pull',MODEL],cwd=app.home,kind='setup')
    prepare=ttk.Button(mode,text='Anlamsal modeli hazırla',command=install); prepare.pack(side='right')
    search=ttk.Button(top,text='Hafızada ara',command=run); search.pack(side='right',padx=(8,0))
    actions=ttk.Frame(frame); actions.pack(fill='x',pady=(8,0))
    def select_result(index):
        table.selection_set(str(index)); table.see(str(index))
    graph=ttk.Button(actions,text='Görsel bilgi ağı',state='disabled',command=lambda:open_graph(w,results,results_query[0],select_result,app.family,app.dark))
    graph.pack(side='left')
    ttk.Button(actions,text='Kaynağı aç ve dinle',command=jump).pack(side='right')
    entry.bind('<Return>',run); table.bind('<Double-1>',jump)
    w.protocol('WM_DELETE_WINDOW',close); w.bind('<Escape>',close); entry.focus_set()
    w.bind('<Destroy>', stop_search, add='+')
    w.grab_set()
    return w

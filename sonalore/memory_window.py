"""Read-only, source-linked archive memory window."""
import queue
import threading
import tkinter as tk
from tkinter import ttk,messagebox
from .memory import search_memory
from .archive import report_index


def open_memory(app):
    w=tk.Toplevel(app.root); w.title('SonaLore · Hafıza'); w.transient(app.root)
    w.geometry(f'{min(830,int(w.winfo_screenwidth()*.9))}x{min(640,int(w.winfo_screenheight()*.85))}')
    frame=ttk.Frame(w,padding=18); frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Bilgi hafızan',font=(app.family,19,'bold')).pack(anchor='w')
    ttk.Label(frame,text='Geçmiş kayıtlarında bir konu, kişi etiketi veya terim ara. Sonuçlar kaynak metne dayanır.',wraplength=650).pack(anchor='w',pady=(4,12))
    query=tk.StringVar(master=w); status=tk.StringVar(master=w,value='Kayıtlar cihazında kalır. Arama, kelime eşleşmesine dayanır.')
    top=ttk.Frame(frame); top.pack(fill='x')
    entry=ttk.Entry(top,textvariable=query); entry.pack(side='left',fill='x',expand=True)
    table=ttk.Treeview(frame,columns=('title','time','excerpt'),show='headings',selectmode='browse')
    for col,label,width in [('title','Kayıt',175),('time','Zaman',90),('excerpt','Kaynak metin',450)]:
        table.heading(col,text=label); table.column(col,width=width,stretch=col=='excerpt')
    area=ttk.Frame(frame); area.pack(fill='both',expand=True,pady=10)
    # The Treeview has frame as master; use it directly with an adjacent scrollbar.
    scroll=ttk.Scrollbar(area,command=table.yview); table.configure(yscrollcommand=scroll.set)
    scroll.pack(side='right',fill='y'); table.pack(in_=area,side='left',fill='both',expand=True)
    ttk.Label(frame,textvariable=status,wraplength=650).pack(anchor='w')
    results=[]; events=queue.Queue(); timer=[None]
    def poll():
        timer[0]=None
        try: kind,value=events.get_nowait()
        except queue.Empty: timer[0]=w.after(100,poll); return
        search.configure(state='normal')
        if kind=='error': status.set('Arama tamamlanamadı.'); return
        results[:]=value
        for i,r in enumerate(results):
            table.insert('','end',iid=str(i),values=(r['title'],r['time'],r['text']))
        status.set(f'{len(results)} kaynak bölüm · En çok 60 sonuç gösterilir.')
    def run(event=None):
        if search.instate(['disabled']): return
        text=query.get().strip()
        if not text: return
        table.delete(*table.get_children()); results.clear()
        search.configure(state='disabled'); status.set('Yerel arşiv aranıyor…')
        def worker():
            try: events.put(('ok',search_memory(app.home,text)))
            except Exception: events.put(('error',None))
        threading.Thread(target=worker,daemon=True).start()
        timer[0]=w.after(100,poll)
    def close(event=None):
        if timer[0] is not None:
            w.after_cancel(timer[0]); timer[0]=None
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
    search=ttk.Button(top,text='Hafızada ara',command=run); search.pack(side='right',padx=(8,0))
    ttk.Button(frame,text='Kaynağı aç ve dinle',command=jump).pack(anchor='e',pady=(8,0))
    entry.bind('<Return>',run); table.bind('<Double-1>',jump)
    w.protocol('WM_DELETE_WINDOW',close); w.bind('<Escape>',close); entry.focus_set()
    w.grab_set()
    return w

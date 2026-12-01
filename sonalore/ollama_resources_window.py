"""Native on-demand local model resource monitor."""
import queue
import threading
import tkinter as tk
from tkinter import ttk,messagebox
from .ollama_resources import inspect_resources,unload_model


def resource_worker(events,selected):
    try:
        result=unload_model(selected['name'],selected['digest']) if selected else inspect_resources()
        events.put(('result',result))
    except (OSError,ValueError,KeyError,TypeError,RuntimeError) as error:
        events.put(('error',str(error)))


def open_resources(parent,busy):
    win=tk.Toplevel(parent)
    win.title('SonaLore · Yerel AI kaynakları')
    win.transient(parent)
    frame=ttk.Frame(win,padding=12); frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Ollama tarafından bildirilen yüklü modeller · anlık görüntü').pack(anchor='w')
    memory=ttk.Label(frame,text='Kullanılabilir sistem RAM: —')
    memory.pack(anchor='w',pady=4)
    table=ttk.Treeview(frame,columns=('name','size','vram','expiry'),show='headings',height=8,selectmode='browse')
    for key,label,width in [('name','Model',220),('size','Model belleği',120),('vram','GPU belleği',120),('expiry','Bırakma zamanı',210)]:
        table.heading(key,text=label); table.column(key,width=width)
    table.pack(fill='both',expand=True)
    ttk.Label(frame,text='Boyutlar Ollama ölçümleridir; sistemin toplam RAM/VRAM tüketimi değildir. Modeli bırakmak disk dosyasını silmez.',
              wraplength=650).pack(anchor='w',pady=5)
    status=ttk.Label(frame,text='',wraplength=650)
    status.pack(anchor='w')
    rows=[]
    events=queue.Queue()
    timer=None
    pending=False

    def selected():
        selection=table.selection()
        return rows[int(selection[0])] if selection else None

    def select(event=None):
        unload.configure(state='normal' if selected() and not pending else 'disabled')

    def poll():
        nonlocal timer,pending
        timer=None
        try:
            kind,value=events.get_nowait()
        except queue.Empty:
            timer=win.after(100,poll)
            return
        pending=False
        refresh.configure(state='normal')
        if kind=='error':
            status.configure(text='Kaynak durumu doğrulanamadı: '+value)
            rows.clear()
            table.delete(*table.get_children())
            memory.configure(text='Kullanılabilir sistem RAM: —')
            select()
            return
        rows[:]=value['models']
        table.delete(*table.get_children())
        for i,row in enumerate(rows):
            table.insert('','end',iid=str(i),values=(row['name'],f"{row['size']/1024**2:.0f} MiB",
                         f"{row['vram']/1024**2:.0f} MiB",row['expires'] or '—'))
        ram=value['available_ram']
        memory.configure(text='Kullanılabilir sistem RAM: '+(f'{ram} MiB' if ram is not None else 'Bilinmiyor'))
        status.configure(text=f'{len(rows)} yüklü model · yenileme tamamlandı.')
        select()

    def run(item=None):
        nonlocal timer,pending
        if pending:
            return
        pending=True
        refresh.configure(state='disabled')
        unload.configure(state='disabled')
        status.configure(text='Yerel kaynaklar okunuyor…' if item is None else 'Seçili model bırakılıyor…')
        threading.Thread(target=resource_worker,args=(events,item),daemon=True).start()
        timer=win.after(100,poll)

    def release():
        item=selected()
        if not item or pending:
            return
        if busy():
            messagebox.showinfo('Yerel AI','Önce mevcut işlemi tamamlayın.',parent=win)
            return
        if messagebox.askyesno('Modeli bellekten çıkar',
                f"{item['name']} bellekten çıkarılsın mı? Ollama başka uygulamalarla paylaşılıyor olabilir. Aktif model işlemi olmadığından emin olun. Model diskten silinmez.",parent=win):
            if not busy():
                run(dict(item))

    bar=ttk.Frame(frame); bar.pack(fill='x',pady=5)
    refresh=ttk.Button(bar,text='Yenile',command=run); refresh.pack(side='left')
    unload=ttk.Button(bar,text='Bellekten çıkar',command=release,state='disabled'); unload.pack(side='left',padx=4)
    ttk.Button(bar,text='Kapat',command=win.destroy).pack(side='right')
    table.bind('<<TreeviewSelect>>',select)
    def close(event):
        if event.widget is win and timer is not None:
            win.after_cancel(timer)
    win.bind('<Destroy>',close,add='+')
    win.bind('<Escape>',lambda event:win.destroy())
    win.grab_set()
    run()

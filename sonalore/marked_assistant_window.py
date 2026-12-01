"""Native, cancellable marked evidence analysis window."""
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from .marked_assistant import run_worker
from .summary import extract
from .report import stamp

TITLES={'topics':'Konular','projects':'Projeler','decisions':'Kararlar',
        'actions':'Görevler','risks':'Riskler','questions':'Açık sorular','details':'Ayrıntılar'}


def open_marked_assistant(parent,rows,model,language,times,*,accept=None):
    win=tk.Toplevel(parent)
    win.title('SonaLore · İşaretli toplantı analizi')
    win.transient(parent)
    frame=ttk.Frame(win,padding=12)
    frame.pack(fill='both',expand=True)
    status=ttk.Label(frame,text=f'Yerel model: {model} · {len(rows)} kaynak satırı analiz ediliyor…',wraplength=650)
    status.pack(anchor='w')
    text=tk.Text(frame,width=76,height=20,wrap='word',state='disabled')
    text.pack(fill='both',expand=True,pady=6)
    events=queue.Queue()
    cancel=threading.Event()
    timer=None
    approved=[]
    def choose_tasks():
        if not approved or accept is None:
            return
        picker=tk.Toplevel(win)
        picker.title('Görevleri doğrula ve ekle')
        picker.transient(win)
        ttk.Label(picker,text='Yalnız doğruladığınız görevleri seçin.').pack(anchor='w',padx=8,pady=6)
        items=tk.Listbox(picker,selectmode='extended',width=85,height=10,exportselection=False)
        items.pack(fill='both',expand=True,padx=8)
        for note in approved:
            items.insert('end',note['text']+' · '+(note.get('owner') or 'Sorumlu belirtilmedi')+' · '+(note.get('due') or 'Tarih belirtilmedi'))
        def store():
            selected=[approved[i] for i in items.curselection()]
            if not selected:
                return
            if not messagebox.askyesno('Görev onayı',f'{len(selected)} görevi yerel takip listesine ekle?',parent=picker):
                return
            try:
                count=accept(selected)
            except (OSError,ValueError,KeyError) as error:
                messagebox.showwarning('Görevler',str(error),parent=picker)
                return
            status.configure(text=f'{count} yeni görev eklendi · Görevler panelinden takip edin.')
            picker.destroy()
        ttk.Button(picker,text='Seçilenleri ekle',command=store).pack(pady=8)
        picker.grab_set()
    def show(notes,mode):
        approved[:]=notes.get('actions',[])
        add.configure(state='normal' if approved and accept is not None else 'disabled')
        text.configure(state='normal')
        text.delete('1.0','end')
        text.insert('end',{'ollama':'Yerel AI önerileri · kaynakları dinleyerek doğrulayın.\n',
                           'mixed':'AI ve kaynak alıntıları · kaynakları doğrulayın.\n',
                           'extractive':'Yalnız kaynak alıntıları ve anahtar kelime adayları.\n'}[mode])
        for field,title in TITLES.items():
            if not notes.get(field):
                continue
            text.insert('end','\n'+title+'\n')
            for item in notes[field]:
                text.insert('end',f'• {item["title"]}: {item["text"]}\n')
                if field=='actions':
                    text.insert('end',f'  Sorumlu: {item.get("owner") or "Belirtilmedi"} · Tarih: {item.get("due") or "Belirtilmedi"}\n')
                refs=', '.join(f'{ident} [{stamp(times[ident])}]' for ident in item['refs'] if ident in times)
                text.insert('end','  Kaynak: '+refs+'\n')
        text.configure(state='disabled')
    def poll():
        nonlocal timer
        timer=None
        while True:
            try:
                kind,value=events.get_nowait()
            except queue.Empty:
                break
            if kind=='result':
                show(value['notes'],value['mode'])
                status.configure(text='Analiz tamamlandı · rapor değiştirilmedi.')
            elif kind=='fallback':
                show(extract(rows),'extractive')
                status.configure(text=value+' · Kaynak alıntıları gösteriliyor.')
            elif kind=='done':
                if cancel.is_set():
                    status.configure(text='Analiz iptal edildi.')
                stop.configure(state='disabled')
                return
        timer=win.after(100,poll)
    def close(event=None):
        nonlocal timer
        if event is not None and event.widget is not win:
            return
        cancel.set()
        if timer is not None:
            win.after_cancel(timer)
            timer=None
    bar=ttk.Frame(frame)
    bar.pack(fill='x')
    stop=ttk.Button(bar,text='Analizi iptal et',command=lambda:cancel.set())
    stop.pack(side='left')
    add=ttk.Button(bar,text='Görevleri onayla',command=choose_tasks,state='disabled')
    add.pack(side='left',padx=6)
    ttk.Button(bar,text='Kapat',command=win.destroy).pack(side='right')
    win.bind('<Destroy>',close,add='+')
    win.bind('<Escape>',lambda event:win.destroy())
    threading.Thread(target=run_worker,args=(rows,model,language,cancel,events),daemon=True).start()
    timer=win.after(100,poll)

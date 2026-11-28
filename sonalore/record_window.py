"""User-started Windows microphone capture; never records in the background."""
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk,messagebox
from .recorder import microphones,Recording
from .help_guide import LANGUAGES


def open_recorder(app):
    if app.job: return
    w=tk.Toplevel(app.root); w.title('SonaLore · Toplantı kaydı'); w.transient(app.root)
    frame=ttk.Frame(w,padding=22); frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Toplantı kaydı',font=(app.family,19,'bold')).pack(anchor='w')
    ttk.Label(frame,text='Mikrofon kaydını başlatmadan önce katılımcıları bilgilendir ve gerekli izni al.',wraplength=460).pack(anchor='w',pady=(6,12))
    status=tk.StringVar(master=w,value='Mikrofonlar aranıyor…')
    elapsed=tk.StringVar(master=w,value='00:00:00')
    ttk.Label(frame,textvariable=elapsed,font=(app.family,29,'bold')).pack(pady=8)
    ttk.Label(frame,textvariable=status,wraplength=460).pack(anchor='w',pady=6)
    choice=ttk.Combobox(frame,state='disabled',width=42); choice.pack(fill='x',pady=8)
    live=tk.BooleanVar(master=w,value=False)
    preview_status=tk.StringVar(master=w,value='Geçici metin · kayıt bittikten sonra tam analiz yapılır.')
    preview_box=ttk.Frame(frame)
    ttk.Label(preview_box,textvariable=preview_status,wraplength=460).pack(anchor='w')
    preview_text=tk.Text(preview_box,width=50,height=7,wrap='word',state='disabled')
    preview_text.pack(fill='both',expand=True,pady=(4,0))
    def show_preview():
        if live.get(): preview_box.pack(fill='both',expand=True,pady=6,before=controls)
        else: preview_box.pack_forget()
    live_button=ttk.Checkbutton(frame,text='Canlı metin önizlemesi (isteğe bağlı)',variable=live,command=show_preview)
    live_button.pack(anchor='w')
    devices=[]; events=queue.Queue(); timer=[None]; session=[None]
    def device_worker():
        try: events.put(('ok',microphones()))
        except Exception as exc: events.put(('error',str(exc)))
    def discover_poll():
        timer[0]=None
        try: kind,value=events.get_nowait()
        except queue.Empty: timer[0]=w.after(100,discover_poll); return
        if kind=='error': status.set(value); return
        devices[:]=value
        choice.configure(state='readonly',values=[f'{i+1}. {d[0]}' for i,d in enumerate(devices)])
        choice.current(0); start.configure(state='normal'); status.set('Hazır · henüz kayıt yapılmıyor')
    def tick():
        timer[0]=None
        r=session[0]
        if r is None: return
        if r.preview is not None:
            for _ in range(30):
                try: event=r.preview.events.get_nowait()
                except queue.Empty: break
                kind=event.get('kind')
                if kind=='ready': preview_status.set('Canlı önizleme hazır · geçici metin')
                elif kind=='gap': preview_status.set('Önizleme yetişemedi; bazı parçalar atlandı. Tam kayıt korunuyor.')
                elif kind=='error': preview_status.set('Önizleme hazır değil veya durdu. Ses kaydı devam ediyor.')
                elif kind=='text':
                    sec=event.get('start',0)
                    preview_text.configure(state='normal'); preview_text.insert('end',f'[{sec//60:02d}:{sec%60:02d}] '+event.get('text','')+'\n')
                    if int(preview_text.index('end-1c').split('.')[0])>150: preview_text.delete('1.0','30.0')
                    preview_text.see('end'); preview_text.configure(state='disabled')
        code=r.poll()
        if code is None:
            sec=int(time.monotonic()-r.started); elapsed.set(f'{sec//3600:02d}:{sec//60%60:02d}:{sec%60:02d}')
            if r.stop_at is None and r.path.exists():
                status.set('● KAYIT AÇIK · mikrofon dosyası oluşturuldu')
            timer[0]=w.after(200,tick); return
        if r.preview is not None: r.preview.close()
        if r.process.stdin: r.process.stdin.close()
        session[0]=None; app.recording_session=None
        stop.configure(state='disabled'); choice.configure(state='readonly'); start.configure(state='normal'); live_button.configure(state='normal')
        if r.usable():
            app.add([r.path]); status.set('Kayıt kaydedildi ve analiz kuyruğuna eklendi.')
            messagebox.showinfo('Kayıt tamamlandı','Kayıt yerelde saklandı. Ana ekrandan Analizi başlat ile işleyebilirsin.',parent=w)
        else:
            status.set('Kayıt tamamlanamadı. Varsa kısmi dosya silinmedi.')
            messagebox.showwarning('Kayıt tamamlanamadı',f'Kayıt klasörü: {r.path.parent}\nGünlük: {r.log.name}',parent=w)
    def begin():
        if session[0] is not None or choice.current()<0: return
        try:
            session[0]=Recording(app.home,devices[choice.current()][1],live=live.get(),language=LANGUAGES.get(app.language.get(),'auto'))
            if live.get():
                preview_text.configure(state='normal'); preview_text.delete('1.0','end'); preview_text.configure(state='disabled')
                preview_status.set('Yerel canlı model hazırlanıyor…')
            app.recording_session=session[0]
        except (OSError,ValueError) as exc:
            messagebox.showerror('Mikrofon',str(exc),parent=w); return
        app.stop_player()
        status.set('Mikrofon açılıyor…'); start.configure(state='disabled'); choice.configure(state='disabled'); live_button.configure(state='disabled'); stop.configure(state='normal')
        timer[0]=w.after(100,tick)
    def end():
        if session[0] is not None:
            stop.configure(state='disabled'); status.set('Kayıt dosyası kapatılıyor…'); session[0].stop()
    def close(event=None):
        if session[0] is not None:
            messagebox.showinfo('Kayıt açık','Önce Kaydı bitir düğmesine bas.',parent=w); return
        if timer[0] is not None: w.after_cancel(timer[0]); timer[0]=None
        w.destroy()
    controls=ttk.Frame(frame); controls.pack(fill='x',pady=(12,0))
    start=ttk.Button(controls,text='Kaydı başlat',command=begin,state='disabled'); start.pack(side='left',fill='x',expand=True)
    stop=ttk.Button(controls,text='Kaydı bitir',command=end,state='disabled'); stop.pack(side='left',fill='x',expand=True,padx=6)
    ttk.Button(controls,text='Kapat',command=close).pack(side='right')
    w.protocol('WM_DELETE_WINDOW',close); w.bind('<Escape>',close); w.grab_set()
    threading.Thread(target=device_worker,daemon=True).start(); timer[0]=w.after(100,discover_poll)
    return w

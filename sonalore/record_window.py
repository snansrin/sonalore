"""User-started Windows microphone capture; never records in the background."""
import queue
import math
import threading
import time
import tkinter as tk
from tkinter import ttk,messagebox
from .recorder import microphones,Recording
from .help_guide import LANGUAGES


def open_recorder(app,parent=None):
    if app.job: return
    embedded=parent is not None
    if embedded:
        if getattr(app,'recorder_panel',None) is not None: return app.recorder_panel
        w=tk.Frame(parent,bg='#101820' if app.dark else '#f5f6f8'); w.place(relwidth=1,relheight=1); w.lift(); app.recorder_panel=w
    else:
        w=tk.Toplevel(app.root); w.title('SonaLore · Toplantı kaydı'); w.transient(app.root)
    frame=ttk.Frame(w,padding=22); frame.pack(fill='both',expand=True)
    dark=getattr(app,'dark',False)
    bg='#17212b' if dark else '#ffffff'
    ink='#eaf0f6' if dark else '#17212b'
    ttk.Label(frame,text='STUDIO / CANLI KAYIT',font=(app.family,10,'bold')).pack(anchor='w')
    ttk.Label(frame,text='Toplantı kaydı',font=(app.family,24,'bold')).pack(anchor='w',pady=(2,0))
    ttk.Label(frame,text='Mikrofon kaydını başlatmadan önce katılımcıları bilgilendir ve gerekli izni al.',wraplength=460).pack(anchor='w',pady=(6,12))
    status=tk.StringVar(master=w,value='Mikrofonlar aranıyor…')
    elapsed=tk.StringVar(master=w,value='00:00:00')
    card=tk.Frame(frame,bg=bg,padx=14,pady=12); card.pack(fill='x',pady=(4,12))
    tk.Label(card,textvariable=elapsed,font=(app.family,32,'bold'),bg=bg,fg=ink).pack(anchor='center')
    meter=tk.Canvas(card,height=108,bg=bg,highlightthickness=0); meter.pack(fill='x',pady=6)
    level_label=tk.StringVar(master=w,value='Mikrofon bekleniyor · gerçek PCM')
    tk.Label(card,textvariable=level_label,bg=bg,fg=ink,font=(app.family,10)).pack(anchor='w')
    ttk.Label(frame,textvariable=status,wraplength=580).pack(anchor='w',pady=6)
    values=[]
    def draw(event=None):
        meter.delete('all'); width=max(1,meter.winfo_width()); height=max(1,meter.winfo_height()); mid=height/2
        for frac in (.25,.5,.75): meter.create_line(0,height*frac,width,height*frac,fill='#344255' if dark else '#e4e9f2')
        step=width/80
        for i,(peak,rms) in enumerate(values[-80:]):
            x=(80-len(values[-80:])+i+.5)*step; h=max(.5,peak*(mid-5))
            color='#e59565' if peak>.98 else '#8676e8' if dark else '#6651bf'
            meter.create_line(x,mid-h,x,mid+h,fill=color,width=max(1,int(step*.65)),tags=('audio',))
        if not values: meter.create_text(width/2,mid-10,text='Ses geldiğinde burada görünecek',fill=ink,font=(app.family,10))
    meter.bind('<Configure>',draw)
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
            values[:]=r.preview.snapshot(); draw()
            if values:
                peak,rms=values[-1]; db=20*math.log10(max(rms,1e-6))
                level_label.set(f'Gerçek mikrofon · {max(-120,db):.0f} dBFS RMS' + (' · Tepe seviyesi yüksek' if peak>.98 else ''))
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
            timer[0]=w.after(80,tick); return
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
            values.clear(); draw(); level_label.set('Mikrofon bekleniyor · gerçek PCM')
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
        if embedded: app.recorder_panel=None
        w.destroy()
    controls=tk.Frame(frame,bg=bg,padx=6,pady=6); controls.pack(fill='x',pady=(12,0))
    def action(text,command,primary=False):
        return app.button(controls,text,command,primary=primary) if hasattr(app,'button') else ttk.Button(controls,text=text,command=command)
    start=action('Kaydı başlat',begin,True); start.configure(state='disabled'); start.pack(side='left',fill='x',expand=True)
    stop=action('Kaydı bitir',end); stop.configure(state='disabled'); stop.pack(side='left',fill='x',expand=True,padx=6)
    action('Kapat',close).pack(side='right')
    if not embedded: w.protocol('WM_DELETE_WINDOW',close)
    w.bind('<Escape>',close); w.grab_set(); w.focus_set()
    threading.Thread(target=device_worker,daemon=True).start(); timer[0]=w.after(100,discover_poll)
    return w

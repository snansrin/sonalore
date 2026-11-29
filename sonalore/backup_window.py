"""Explicit, modal local backup operations; never overwrite a live workspace."""
import queue
import threading
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from zipfile import BadZipFile
from . import backup


def execute(action,home,source,target=None):
    if action=='create': return backup.create(home,source)
    if action=='verify': return backup.verify(source)
    if action=='restore': return backup.restore(source,target)
    raise ValueError('Geçersiz yedek işlemi.')


def open_backup(app):
    if app.job or app.recording_session is not None:
        messagebox.showinfo('Yedekleme','Önce mevcut işlemi tamamlayın.',parent=app.root)
        return None
    window=tk.Toplevel(app.root)
    window.title('SonaLore · Yerel yedekleme')
    window.transient(app.root)
    frame=ttk.Frame(window,padding=20)
    frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Verilerini koru',font=(app.family,17,'bold')).pack(anchor='w')
    ttk.Label(frame,text='Raporlar, revizyonlar, mikrofon kayıtları ve çalışma alanı yerel ZIP dosyasına alınır. Harici ses dosyaları, modeller ve önbellek dahil değildir. ZIP şifreli değildir; güvenli bir konum seçin.',wraplength=500).pack(anchor='w',pady=8)
    ttk.Label(frame,text='Geri yükleme yalnız yeni bir klasöre yapılır. Canlı arşiv değiştirilmez; taşınan sesler yeniden bağlanabilir.',wraplength=500).pack(anchor='w',pady=6)
    status=tk.StringVar(master=window,value='Bir işlem seçin.')
    ttk.Label(frame,textvariable=status,wraplength=500,justify='left').pack(anchor='w',pady=12)
    bar=ttk.Progressbar(frame,mode='indeterminate')
    bar.pack(fill='x')
    actions=ttk.Frame(frame)
    actions.pack(fill='x',pady=12)
    active=[False]
    events=queue.Queue()
    home=Path(app.home)
    def poll():
        try:
            ok,value=events.get_nowait()
        except queue.Empty:
            window.after(100,poll)
            return
        active[0]=False
        bar.stop()
        for button in buttons: button.configure(state='normal')
        if ok:
            status.set(f"Tamamlandı · {value['files']} dosya · {value['bytes']/1024**2:.1f} MiB doğrulandı.")
        else:
            status.set('İşlem tamamlanamadı: '+value)
    def run(action):
        if active[0] or app.job or app.recording_session is not None: return
        target=None
        if action=='create':
            source=filedialog.asksaveasfilename(parent=window,defaultextension='.zip',filetypes=[('SonaLore yedeği','*.zip')])
            if not source: return
            if not app.save_workspace():
                status.set('Çalışma alanı kaydedilemedi; yedek başlatılmadı.')
                return
        else:
            source=filedialog.askopenfilename(parent=window,filetypes=[('SonaLore yedeği','*.zip')])
            if not source: return
            if action=='restore':
                parent=filedialog.askdirectory(parent=window,title='Kurtarma klasörünün üst dizini')
                if not parent: return
                # Never write into the currently active workspace.
                target=Path(parent)/'SonaLore-kurtarilan'
                if target.resolve().is_relative_to(home.resolve()):
                    status.set('Canlı çalışma alanı dışında bir konum seçin.')
                    return
        active[0]=True
        for button in buttons: button.configure(state='disabled')
        status.set('Yerel dosyalar işleniyor ve doğrulanıyor…')
        bar.start(12)
        def worker():
            try:
                events.put((True,execute(action,home,Path(source),target)))
            except (OSError,ValueError,RuntimeError,BadZipFile) as exc:
                events.put((False,str(exc)))
        threading.Thread(target=worker,daemon=True).start()
        window.after(100,poll)
    def close(event=None):
        if active[0]:
            messagebox.showinfo('Yedekleme','Dosya işlemi devam ediyor.',parent=window)
            return
        window.destroy()
    buttons=[]
    for label,action in [('Yedek oluştur','create'),('Yedeği doğrula','verify'),('Yeni klasöre çıkar','restore')]:
        button=ttk.Button(actions,text=label,command=lambda a=action:run(a))
        button.pack(side='left',padx=(0,5))
        buttons.append(button)
    ttk.Button(frame,text='Kapat',command=close).pack(anchor='e')
    window.protocol('WM_DELETE_WINDOW',close)
    window.bind('<Escape>',close)
    window.grab_set()
    return window

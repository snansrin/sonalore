"""Storage controls; only disposable cache can be removed from this view."""
import tkinter as tk
from tkinter import ttk, messagebox
import threading
import queue

from .storage import inventory, prune_cache, clear_memory_index


LABELS = {'installed_runtime':'Kurulu uygulama ve paketler', 'reports':'Raporlar ve revizyonlar', 'recordings':'Mikrofon kayıtları',
          'cache':'Analiz önbelleği', 'memory_index':'Anlamsal hafıza indeksi',
          'speaker_models':'Konuşmacı modelleri', 'isolation_models':'İzolasyon modelleri',
          'isolation_runtime':'İzolasyon çalışma ortamı', 'logs':'Günlükler',
          'shared_huggingface':'Ortak Hugging Face modelleri', 'shared_ollama':'Ortak Ollama modelleri', 'shared_pip_cache':'Ortak pip indirme önbelleği',
          'legacy_checkout':'Eski Git geçmişi', 'legacy_runtime':'Eski Python ortamı', 'active_runtime':'Etkin Python ortamı'}


def fmt(size):
    return f'{size / 1024**3:.2f} GiB' if size >= 1024**3 else f'{size / 1024**2:.1f} MiB'


def open_storage(app):
    if app.job or app.recording_session is not None:
        messagebox.showinfo('Depolama', 'Önce mevcut işlemi tamamlayın.', parent=app.root)
        return
    window = tk.Toplevel(app.root)
    window.title('SonaLore · Depolama ve modeller')
    window.transient(app.root)
    frame = ttk.Frame(window, padding=16)
    frame.pack(fill='both', expand=True)
    ttk.Label(frame, text='Depolama ve modeller', font=(app.family, 17, 'bold')).pack(anchor='w')
    status = tk.StringVar(master=window, value='Disk kullanımı ölçülüyor…')
    ttk.Label(frame, textvariable=status, wraplength=560).pack(anchor='w', pady=(8, 10))
    table = ttk.Treeview(frame, columns=('size',), show='tree headings', height=13)
    table.heading('#0', text='Veri türü')
    table.heading('size', text='Mantıksal boyut')
    table.column('#0', width=300)
    table.column('size', width=140)
    area = ttk.Frame(frame)
    area.pack(fill='both', expand=True)
    scroll = ttk.Scrollbar(area, command=table.yview)
    table.configure(yscrollcommand=scroll.set)
    scroll.pack(side='right', fill='y')
    table.pack(in_=area,side='left',fill='both',expand=True)
    path_text = tk.StringVar(master=window, value='Klasör yolunu görmek için bir satır seçin.')
    ttk.Label(frame, textvariable=path_text, wraplength=600).pack(anchor='w',pady=(5,0))
    paths = {}
    def selected(event=None):
        choice = table.selection()
        path_text.set(paths.get(choice[0], '') if choice else '')
    table.bind('<<TreeviewSelect>>', selected)
    def copy_path():
        choice = table.selection()
        if choice and choice[0] in paths:
            window.clipboard_clear(); window.clipboard_append(paths[choice[0]])
    ttk.Button(frame,text='Seçili klasör yolunu kopyala',command=copy_path).pack(anchor='w',pady=4)
    ttk.Label(frame, text='Analiz önbelleği 2 GiB ile sınırlıdır. Ortak modeller başka uygulamalar tarafından da kullanılabilir; otomatik silinmez. Raporlar, kayıtlar ve düzeltmeler korunur.', wraplength=560).pack(anchor='w', pady=10)
    buttons = ttk.Frame(frame)
    buttons.pack(fill='x')
    events = queue.Queue()
    active = [False]
    timer = [None]

    def worker(action=None):
        try:
            if action == 'cache':
                prune_cache(app.home, limit=0, dry_run=False)
            elif action == 'memory':
                clear_memory_index(app.home, dry_run=False)
            events.put((inventory(app.home), None))
        except (OSError, ValueError) as exc:
            events.put((None, str(exc)))

    def poll():
        timer[0] = None
        try:
            result, error = events.get_nowait()
        except queue.Empty:
            timer[0] = window.after(100, poll)
            return
        active[0] = False
        for button in (refresh, clean, memory):
            button.configure(state='normal')
        if error:
            status.set('Disk kontrolü tamamlanamadı: ' + error)
            return
        table.delete(*table.get_children())
        paths.clear()
        for name, item in sorted(result['categories'].items(),key=lambda pair:pair[1]['bytes'],reverse=True):
            ident = table.insert('', 'end', text=LABELS.get(name,name), values=(fmt(item['bytes']),))
            paths[ident] = item['path']
        path_text.set('Klasör yolunu görmek için bir satır seçin.')
        ram = result['ram']
        memory_text = f" · Boş RAM: {fmt(ram['available'])}/{fmt(ram['total'])}" if ram['total'] is not None and ram['available'] is not None else ''
        status.set(f"Uygulama verileri: {fmt(result['data_bytes'])} · Boş disk: {fmt(result['disk_free'])}" + memory_text)

    def run(action=None):
        if active[0]:
            return
        active[0] = True
        for button in (refresh, clean, memory):
            button.configure(state='disabled')
        status.set('Disk kullanımı ölçülüyor…')
        threading.Thread(target=worker, args=(action,), daemon=True).start()
        timer[0] = window.after(100, poll)

    def confirm(action):
        if app.job or app.recording_session is not None:
            return
        description = ('Yeniden üretilebilir analiz önbelleği' if action == 'cache' else 'Yeniden üretilebilir anlamsal hafıza indeksi')
        if messagebox.askyesno('Temizliği onayla', description + ' temizlensin mi? Sonraki kullanım daha uzun sürebilir. Kayıt, rapor ve modeller silinmez.', parent=window):
            run(action)

    refresh = ttk.Button(buttons, text='Yenile', command=run)
    clean = ttk.Button(buttons, text='Analiz önbelleğini temizle', command=lambda: confirm('cache'))
    memory = ttk.Button(buttons, text='Hafıza indeksini temizle', command=lambda: confirm('memory'))
    for button in (refresh, clean, memory):
        button.pack(side='left', padx=(0, 6))
    def close():
        if timer[0] is not None:
            window.after_cancel(timer[0])
        window.destroy()
    window.protocol('WM_DELETE_WINDOW', close)
    ttk.Button(buttons, text='Kapat', command=close).pack(side='right')
    window.grab_set()
    run()
    return window

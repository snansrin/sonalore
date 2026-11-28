"""SonaLore Studio: native desktop, no browser server or extra GUI packages."""
import os
import json
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
import webbrowser

from .core import MEDIA, package
from .report import stamp
from .ui_theme import INK, PAPER, WHITE, MUTED, ACCENT as TEAL, LINE, SELECT, configure, create_root
from .privacy import private_home, local_model_name

TABS = {'Tek bakışta': 'overview.md', 'Tam özet': 'summary.md', 'Transkript': 'transcript.txt'}


def report_index(home):
    roots = [home / 'reports']
    # Legacy Windows versions stored reports in the case-insensitive checkout.
    if sys.platform == 'win32':
        roots.append(home.with_name('SonaLore') / 'reports')
    return sorted({p.parent for root in roots for p in root.glob('*/report.html')}, key=lambda p: p.stat().st_mtime, reverse=True)


def command(paths, model, language, device, llm='', diarize=False, tracks=False, offline=False):
    args = [sys.executable, '-u', '-m', 'sonalore', 'run', *map(str, paths), '--model', model, '--language', language, '--device', device, '--compute-type', 'float16' if device == 'cuda' else 'int8']
    if llm.strip(): args += ['--llm', llm.strip()]
    if diarize: args += ['--diarize']
    if tracks and diarize: args += ['--speaker-tracks']
    if offline: args += ['--offline']
    return args


class Studio:
    def __init__(self, root, home):
        self.root, self.home = root, home
        self.paths, self.reports, self.events = [], [], queue.Queue()
        self.job = None
        self.model = tk.StringVar(value='small'); self.language = tk.StringVar(value='tr'); self.device = tk.StringVar(value='cpu')
        self.llm = tk.StringVar(); self.diarize = tk.BooleanVar(); self.tracks = tk.BooleanVar(); self.offline = tk.BooleanVar(); self.token = tk.StringVar()
        self.status = tk.StringVar(value='Hazır · kayıt ekleyin'); self.filter = tk.StringVar(); self.find = tk.StringVar()
        self.family = configure(root)
        root.title('SonaLore Studio')
        # Geometry uses device pixels; keep the window within the current display.
        scale = max(1.0, root.winfo_fpixels('1i') / 96)
        width = min(round(1160 * scale), int(root.winfo_screenwidth() * .93))
        height = min(round(780 * scale), int(root.winfo_screenheight() * .85))
        root.geometry(f'{width}x{height}'); root.minsize(min(width, 820), min(height, 580)); root.configure(bg=PAPER)
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.bind('<Control-o>', lambda _: self.add_files())
        root.bind('<Control-f>', lambda _: self.search_entry.focus_set())
        side = tk.Frame(root, bg=WHITE, width=round(278 * scale), highlightbackground=LINE, highlightthickness=1)
        side.pack(side='left', fill='y'); side.pack_propagate(False)
        brand = tk.Frame(side, bg=WHITE); brand.pack(fill='x', padx=20, pady=(22, 18))
        tk.Label(brand, text='S', bg=TEAL, fg=WHITE, font=(self.family, 17, 'bold'), width=2, pady=2).pack(side='left', padx=(0, 9))
        tk.Label(brand, text='SonaLore', bg=WHITE, fg=INK, font=(self.family, 19, 'bold')).pack(side='left')
        tk.Label(side, text='Kayıt çalışma alanı', bg=WHITE, fg=MUTED, font=(self.family, 10)).pack(anchor='w', padx=20, pady=(0, 8))
        self.button(side, '+ Dosya ekle', self.add_files, primary=True).pack(fill='x', padx=20, pady=3)
        self.button(side, '+ Klasör ekle', self.add_folder).pack(fill='x', padx=20, pady=3)
        self.queue_label = tk.StringVar(value='İşlem kuyruğu · 0')
        tk.Label(side, textvariable=self.queue_label, bg=WHITE, fg=INK, font=(self.family, 10, 'bold')).pack(anchor='w', padx=20, pady=(17, 5))
        self.files = tk.Listbox(side, bg=WHITE, fg=INK, selectbackground=SELECT, selectforeground=INK, relief='flat', highlightbackground=LINE, highlightcolor=TEAL, highlightthickness=1, height=4, selectmode='extended', exportselection=False)
        self.files.pack(fill='x', padx=20)
        self.button(side, 'Seçiliyi kaldır', self.remove).pack(fill='x', padx=20, pady=4)
        tk.Frame(side, bg=LINE, height=1).pack(fill='x', padx=20, pady=12)
        tk.Label(side, text='Kayıt arşivi', bg=WHITE, fg=INK, font=(self.family, 12, 'bold')).pack(anchor='w', padx=20, pady=(0, 6))
        ttk.Entry(side, textvariable=self.filter).pack(fill='x', padx=20)
        tk.Label(side, text='YEREL DEPOLAMA', bg=WHITE, fg=MUTED, font=(self.family, 9, 'bold')).pack(side='bottom', anchor='w', padx=20, pady=(4, 14))
        self.button(side, 'Arşivi yenile', self.refresh).pack(side='bottom', fill='x', padx=20, pady=4)
        self.archive = tk.Listbox(side, bg=WHITE, fg=INK, selectbackground=SELECT, selectforeground=INK, relief='flat', highlightthickness=1, highlightbackground=LINE, highlightcolor=TEAL, exportselection=False)
        self.archive.pack(fill='both', expand=True, padx=20, pady=6)
        self.archive.bind('<<ListboxSelect>>', self.show_report); self.filter.trace_add('write', lambda *_: self.refresh())
        body = tk.Frame(root, bg=PAPER, padx=22, pady=18); body.pack(side='left', fill='both', expand=True)
        tk.Label(body, text='Kayıtları analiz et', bg=PAPER, fg=INK, font=(self.family, 23, 'bold')).pack(anchor='w')
        tk.Label(body, text='Ses ve video · yerel transkript ve kaynaklı notlar', bg=PAPER, fg=MUTED).pack(anchor='w', pady=(0, 12))
        opts = tk.Frame(body, bg=PAPER); opts.pack(fill='x')
        for i, (label, var, values) in enumerate([('Transkript modeli', self.model, ('tiny','base','small','medium','large-v3-turbo','large-v3')), ('Kayıt dili', self.language, ('tr','auto','en','de','fr','es')), ('İşlemci', self.device, ('cpu','cuda'))]):
            tk.Label(opts, text=label, bg=PAPER, fg=MUTED).grid(row=0, column=i, sticky='w', padx=(0, 12))
            ttk.Combobox(opts, textvariable=var, values=values, state='readonly', width=15).grid(row=1, column=i, sticky='ew', padx=(0, 12), pady=(2, 8)); opts.columnconfigure(i, weight=1)
        self.advanced = tk.Frame(opts, bg=PAPER)
        for i in range(3): self.advanced.columnconfigure(i, weight=1)
        advanced = self.advanced
        tk.Label(advanced, text='Yerel Ollama modeli (boş = alıntı modu)', bg=PAPER, fg=MUTED).grid(row=0, column=0, columnspan=3, sticky='w')
        ttk.Entry(advanced, textvariable=self.llm).grid(row=1, column=0, columnspan=2, sticky='ew', padx=(0, 12), pady=(2, 8))
        self.button(advanced, 'Özet modeli hazırla', self.prepare_llm, light=True).grid(row=1, column=2, sticky='ew', pady=(2,8))
        for i, (label, var) in enumerate([('Konuşmacılar', self.diarize), ('Ayrı sesler*', self.tracks), ('Çevrimdışı ASR', self.offline)]):
            ttk.Checkbutton(advanced, text=label, variable=var).grid(row=2, column=i, sticky='w')
        tk.Label(advanced, text='* Zaman aralıklarına göre, fiziksel ses izolasyonu değil.', bg=PAPER, fg=MUTED, font=(self.family, 9)).grid(row=3, column=0, columnspan=3, sticky='w')
        self.advanced_visible = False
        self.advanced_button = self.button(opts, 'Gelişmiş ayarlar +', self.toggle_advanced)
        self.advanced_button.grid(row=2, column=0, columnspan=3, sticky='w', pady=(0, 4))
        self.button(advanced, 'Konuşmacı kurulumu', self.setup).grid(row=4, column=0, columnspan=3, sticky='w', pady=(4, 0))
        controls = tk.Frame(body, bg=PAPER); controls.pack(fill='x', pady=8)
        self.start_button = self.button(controls, 'Analizi başlat', self.start, primary=True); self.start_button.pack(side='left')
        self.cancel_button = self.button(controls, 'İptal iste', self.cancel, light=True); self.cancel_button.pack(side='left', padx=8); self.cancel_button.configure(state='disabled')
        tk.Label(body, textvariable=self.status, bg=PAPER, fg=TEAL, anchor='w', wraplength=740).pack(fill='x')
        self.bar = ttk.Progressbar(body, mode='determinate', maximum=100); self.bar.pack(fill='x', pady=(4, 12))
        top = tk.Frame(body, bg=PAPER); top.pack(fill='x')
        self.title = tk.StringVar(value='Kayıt ayrıntıları'); tk.Label(top, textvariable=self.title, bg=PAPER, fg=INK, font=(self.family, 13, 'bold'), anchor='w').pack(side='left', fill='x', expand=True)
        self.button(top, 'HTML raporu', self.open_report, light=True).pack(side='right'); self.button(top, 'Klasör', self.open_folder, light=True).pack(side='right', padx=4)
        search = tk.Frame(body, bg=PAPER); search.pack(fill='x', pady=(6, 8)); self.search_entry = ttk.Entry(search, textvariable=self.find); self.search_entry.pack(side='left', fill='x', expand=True); self.search_entry.bind('<Return>', lambda _: self.search_text()); self.button(search, 'Bul', self.search_text).pack(side='right', padx=(5,0)); self.button(search, 'Metni kopyala', self.copy_text).pack(side='right', padx=(5,0))
        self.tabs = ttk.Notebook(body); self.tabs.pack(fill='both', expand=True)
        self.views = {}
        for name in [*TABS, 'İşlem günlüğü']:
            frame = tk.Frame(self.tabs, bg=WHITE); self.tabs.add(frame, text=name)
            text = tk.Text(frame, bg=WHITE, fg=INK, relief='flat', wrap='word', padx=16, pady=12, font=(self.family, 12), spacing1=2, spacing3=5, selectbackground=SELECT, selectforeground=INK, state='disabled'); scroll = ttk.Scrollbar(frame, command=text.yview); text.configure(yscrollcommand=scroll.set); scroll.pack(side='right', fill='y'); text.pack(fill='both', expand=True)
            text.tag_configure('heading', font=(self.family, 14, 'bold'), foreground=INK, spacing1=12, spacing3=5); text.tag_configure('title', font=(self.family, 19, 'bold'), foreground=INK, spacing3=8); text.tag_configure('bullet', lmargin1=8, lmargin2=24); text.tag_configure('match', background='#ffe39a', foreground=INK); self.views[name] = text
        self.selected = None; self.refresh()
        self.replace('Tek bakışta', '# İlk kaydınızı ekleyin\n\nSol taraftan bir ses veya video dosyası seçin. Birden fazla kaydı aynı anda işleyebilirsiniz.\n\nAnaliz tamamlandığında ana konular, projeler, kararlar, yapılacaklar ve kaynak metin burada görünecek.\n\nKayıtlarınız bu cihazda kalır.')
        self.poll_id = root.after(100, self.poll)
        root.bind("<Destroy>", self.stop_poll, add="+")

    def button(self, parent, text, fn, primary=False, light=False):
        return tk.Button(parent, text=text, command=fn, bg=TEAL if primary else WHITE, fg=WHITE if primary else INK, activebackground='#17478f' if primary else SELECT, activeforeground=WHITE if primary else INK, disabledforeground=MUTED, relief='flat', highlightthickness=1, highlightbackground=TEAL if primary else LINE, highlightcolor=TEAL, padx=12, pady=6, cursor='hand2', font=(self.family, 10, 'bold'))

    def toggle_advanced(self):
        self.advanced_visible = not self.advanced_visible
        if self.advanced_visible:
            self.advanced.grid(row=3, column=0, columnspan=3, sticky='ew')
        else:
            self.advanced.grid_remove()
        self.advanced_button.configure(text='Gelişmiş ayarlar −' if self.advanced_visible else 'Gelişmiş ayarlar +')

    def copy_text(self):
        w = list(self.views.values())[self.tabs.index('current')]
        self.root.clipboard_clear(); self.root.clipboard_append(w.get('1.0', 'end-1c'))
        self.status.set('Metin panoya kopyalandı.')

    def add(self, paths):
        for p in paths:
            p = Path(p).resolve()
            if p not in self.paths: self.paths.append(p); self.files.insert('end', p.name)
        self.queue_label.set(f'İşlem kuyruğu · {len(self.paths)}')
    def add_files(self): self.add(filedialog.askopenfilenames(filetypes=[('Ses ve video', ' '.join('*'+x for x in sorted(MEDIA))), ('Tüm dosyalar','*')]))
    def add_folder(self):
        p = filedialog.askdirectory()
        if p: self.add([p])
    def remove(self):
        for i in reversed(self.files.curselection()): self.files.delete(i); self.paths.pop(i)
        self.queue_label.set(f'İşlem kuyruğu · {len(self.paths)}')
    def refresh(self):
        self.reports = [p for p in report_index(self.home) if self.filter.get().casefold() in p.name.casefold()]; self.archive.delete(0,'end')
        for p in self.reports: self.archive.insert('end', re.sub(r'-[0-9a-f]{12}-[0-9a-f]{8}$', '', p.name))
    def replace(self, name, value):
        w = self.views[name]; w.configure(state='normal'); w.delete('1.0','end')
        for line in value.splitlines(keepends=True):
            if name in ('Tek bakışta', 'Tam özet'):
                if line.startswith('# '): w.insert('end', line[2:].replace('**', ''), 'title')
                elif line.startswith('##'): w.insert('end', line.lstrip('# ').replace('**', ''), 'heading')
                elif line.startswith('- '): w.insert('end', '• ' + line[2:].replace('**', ''), 'bullet')
                else: w.insert('end', line.replace('**', ''))
            else: w.insert('end', line)
        w.configure(state='disabled')
    def show_report(self, _=None):
        selection = self.archive.curselection()
        if not selection: return
        self.selected = self.reports[selection[0]]; self.title.set(re.sub(r'-[0-9a-f]{12}-[0-9a-f]{8}$', '', self.selected.name))
        for name, file in TABS.items():
            p = self.selected/file
            if name == 'Transkript' and not p.exists(): p = self.selected/'batch-transcript.json'
            try:
                value = p.read_text(encoding='utf-8')
                if p.suffix == '.json':
                    value = '\n'.join(f'[{stamp(r["start"])}] {r["speaker"]}: {r["text"]}' for r in json.loads(value)['rows'])
                self.replace(name, value)
            except (OSError, ValueError, KeyError): self.replace(name, 'Bu raporda bu görünüm bulunmuyor.')
        self.tabs.select(0)
    def open_report(self):
        if self.selected: webbrowser.open((self.selected/'report.html').resolve().as_uri())
    def open_folder(self):
        p = self.selected or self.home
        if sys.platform == "win32": os.startfile(p)
        else: webbrowser.open(p.resolve().as_uri())
    def search_text(self):
        w = list(self.views.values())[self.tabs.index('current')]; w.tag_remove('match','1.0','end'); query = self.find.get()
        if not query: return
        pos = '1.0'; first = None
        while (hit := w.search(query, pos, stopindex='end', nocase=True)):
            pos = f'{hit}+{len(query)}c'; w.tag_add('match',hit,pos); first = first or hit
        if first: w.see(first)
    def prepare_llm(self):
        if self.job: return
        exe = shutil.which('ollama')
        if not exe:
            if messagebox.askyesno('Yerel özet modeli', 'Ollama kurulu veya PATH üzerinde değil. Resmi indirme sayfası açılsın mı?'):
                webbrowser.open('https://ollama.com/download')
            return
        model = self.llm.get().strip() or 'qwen2.5:3b'
        try: local_model_name(model)
        except ValueError as exc: messagebox.showerror('Model', str(exc)); return
        if not messagebox.askyesno('Yerel model', f'{model} yerel ağırlıkları indirilecek. Disk alanı ve internet gerekebilir. Ollama bulut desteğini kapalı tutun. Devam?'): return
        self.llm.set(model); self.spawn([exe, 'pull', model], cwd=self.home, kind='setup')

    def setup(self):
        if self.job: return
        if package('pyannote.audio') == 'not-installed':
            if not messagebox.askyesno('Konuşmacı paketi', 'PyTorch ve konuşmacı paketi mevcut ortama kurulacak. Disk alanı gerekebilir. Devam?'): return
            root = Path(__file__).resolve().parents[1]
            self.spawn([sys.executable, '-u', '-c', 'from scripts.launch import sync; from pathlib import Path; sync(Path.cwd(), True)'], cwd=root, kind='setup')
        else:
            messagebox.showinfo('Konuşmacı paketi', 'Paket mevcut. Hugging Face community-1 koşullarını kabul edin; erişim tokenını aşağıdaki pencerede yalnızca bu oturum için girin.')
        if not self.job:
            from tkinter.simpledialog import askstring
            t = askstring('Hugging Face', 'HF_TOKEN (oturumluk, kaydedilmez):', show='*', parent=self.root)
            if t: self.token.set(t)
    def start(self):
        if self.job: return
        if not self.paths: messagebox.showinfo("Kayıt ekle", "Önce ses, video veya klasör ekleyin."); return
        if self.diarize.get() and package('pyannote.audio') == 'not-installed': messagebox.showinfo('Konuşmacılar','Önce Konuşmacı kurulumu düğmesini kullanın.'); return
        if self.tracks.get() and not self.diarize.get(): messagebox.showinfo('Ayrı sesler','Önce Konuşmacılar seçeneğini etkinleştirin.'); return
        if self.offline.get() and self.diarize.get(): messagebox.showinfo('Çevrimdışı','Bu sürümde çevrimdışı konuşmacı modeli için CLI üzerinden yerel model yolu gerekir.'); return
        self.spawn(command(self.paths,self.model.get(),self.language.get(),self.device.get(),self.llm.get(),self.diarize.get(),self.tracks.get(),self.offline.get()), cwd=self.home, kind='analysis')
    def spawn(self, args, cwd, kind):
        self.job = tempfile.TemporaryDirectory(prefix='sonalore-job-'); cancel = str(Path(self.job.name)/'cancel'); self.kind = kind
        self.start_button.configure(state='disabled'); self.cancel_button.configure(state='normal' if kind=='analysis' else 'disabled'); self.replace('İşlem günlüğü',''); self.status.set('Başlatılıyor…'); self.bar.configure(mode='indeterminate'); self.bar.start(12)
        env = dict(os.environ, PYTHONIOENCODING='utf-8', SONALORE_PROGRESS='1', SONALORE_CANCEL_FILE=cancel)
        if self.token.get(): env['HF_TOKEN'] = self.token.get()
        def worker():
            try:
                with subprocess.Popen(args, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
                    for line in proc.stdout: self.events.put(('line',line))
                    code = proc.wait()
            except OSError as exc: self.events.put(('line',str(exc)+'\n')); code = 1
            self.events.put(('done',code))
        threading.Thread(target=worker,daemon=True).start()
    def cancel(self):
        if self.job and self.kind=='analysis':
            (Path(self.job.name)/'cancel').touch(); self.status.set('İptal istendi · güvenli aşama sonunda duracak'); self.cancel_button.configure(state='disabled')
    def poll(self):
        for _ in range(200):
            try: kind, value = self.events.get_nowait()
            except queue.Empty: break
            if kind=='line':
                if value.startswith('@progress '):
                    _, pct, stage = value.strip().split(' ',2); self.status.set(stage)
                    if pct=='?': self.bar.configure(mode='indeterminate'); self.bar.start(12)
                    else: self.bar.stop(); self.bar.configure(mode='determinate',value=float(pct))
                else:
                    w=self.views['İşlem günlüğü']; w.configure(state='normal'); w.insert('end',value); w.see('end'); w.configure(state='disabled')
            else:
                self.bar.stop(); self.bar.configure(mode='determinate',value=100 if value==0 else 0); self.job.cleanup(); self.job=None; self.start_button.configure(state='normal'); self.cancel_button.configure(state='disabled'); self.status.set('Tamamlandı' if value==0 else 'İptal edildi' if value==130 else 'İşlem tamamlanamadı · günlüğü inceleyin'); self.refresh()
                if value==0 and self.kind=='analysis' and self.reports: self.archive.selection_set(0); self.show_report()
                elif value!=0: self.tabs.select(len(self.views)-1)
        self.poll_id = self.root.after(100,self.poll)
    def stop_poll(self, event):
        if event.widget is self.root and self.poll_id:
            self.root.after_cancel(self.poll_id)
            self.poll_id = None
    def close(self):
        if self.job: messagebox.showinfo('İşlem sürüyor','Analiz için iptal isteyin veya kurulumun tamamlanmasını bekleyin.'); return
        self.root.destroy()


def main():
    root = create_root()
    try: Studio(root, private_home())
    except (OSError, ValueError) as exc: messagebox.showerror('SonaLore',str(exc)); root.destroy(); return 1
    root.mainloop(); return 0

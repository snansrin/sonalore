"""Native transcript review with a local draft and source playback."""
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox
from .core import load, save
from .report import stamp
from .corrections import validate_text


class TranscriptEditor:
    def __init__(self, app, data):
        self.app, self.data, self.directory = app, data, app.selected
        self.rows = {r['id']:r for r in data['rows']}
        self.pending = {}
        self.draft_path = self.directory/'transcript-edits.pending.json'
        try:
            saved = load(self.draft_path)
            if isinstance(saved, dict):
                self.pending = {i:validate_text(v) for i,v in saved.items() if i in self.rows and v != self.rows[i]['text']}
        except (OSError, ValueError): pass
        self.current = None
        self.window = w = tk.Toplevel(app.root)
        w.title('Dinle ve düzelt'); w.transient(app.root)
        w.geometry(f'{min(900,int(w.winfo_screenwidth()*.92))}x{min(680,int(w.winfo_screenheight()*.84))}')
        w.protocol('WM_DELETE_WINDOW', self.close)
        frame = ttk.Frame(w, padding=16); frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='Transkript inceleme', font=(app.family,18,'bold')).pack(anchor='w')
        ttk.Label(frame, text='Bölümü dinle, metni düzelt; ardından özetleri yeniden oluştur.').pack(anchor='w', pady=(3,10))
        self.low = tk.BooleanVar(master=w)
        ttk.Checkbutton(frame, text='Yalnızca düşük güvenli bölümler', variable=self.low, command=self.refresh).pack(anchor='w')
        table_frame = ttk.Frame(frame); table_frame.pack(fill='both', expand=True, pady=8)
        self.table = ttk.Treeview(table_frame, columns=('time','speaker','confidence','text'), show='headings', selectmode='browse', height=7)
        for name,title,width in [('time','Zaman',85),('speaker','Konuşmacı',125),('confidence','İnceleme',120),('text','Konuşma',400)]:
            self.table.heading(name,text=title); self.table.column(name,width=width,stretch=name=='text')
        scroll = ttk.Scrollbar(table_frame,command=self.table.yview); self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y'); self.table.pack(fill='both',expand=True)
        self.table.bind('<<TreeviewSelect>>',self.select)
        self.table.bind('<Double-1>',lambda _: self.listen())
        self.detail = tk.StringVar(master=w, value='Bir konuşma bölümü seçin.')
        ttk.Label(frame,textvariable=self.detail).pack(anchor='w')
        self.text = tk.Text(frame,height=4,wrap='word',font=(app.family,12),undo=True,padx=8,pady=6)
        self.text.pack(fill='x',pady=6)
        controls=ttk.Frame(frame); controls.pack(fill='x')
        ttk.Button(controls,text='Tüm kaydı dinle',command=lambda:self.listen(full=True)).pack(side='left')
        ttk.Button(controls,text='Bölümü dinle',command=self.listen).pack(side='left',padx=4)
        ttk.Button(controls,text='Sesi durdur',command=app.stop_player).pack(side='left',padx=4)
        ttk.Button(controls,text='İlk metne dön',command=self.restore).pack(side='right')
        self.state = tk.StringVar(master=w, value=f'{len(self.pending)} değişiklik · henüz rapora yazılmadı')
        bottom=ttk.Frame(frame); bottom.pack(fill='x',pady=(12,0))
        ttk.Label(bottom,textvariable=self.state).pack(side='left')
        ttk.Button(bottom,text='Düzeltmeleri uygula ve raporu yenile',command=self.apply).pack(side='right')
        self.refresh()
        if self.table.get_children():
            self.table.selection_set(self.table.get_children()[0]); self.select()
        w.grab_set()

    def value(self, ident):
        return self.pending.get(ident,self.rows[ident]['text'])

    def label(self,r):
        if r['id'] in self.pending: return 'Taslak'
        if r.get('edited'): return 'Düzeltilmiş'
        confidence=r.get('confidence')
        if isinstance(confidence,(int,float)): return 'Kontrol önerilir' if confidence < .65 else 'Normal'
        return 'Ölçülmedi'

    def capture(self):
        if self.current is None: return True
        raw = self.text.get('1.0','end-1c')
        if raw == self.value(self.current): return True
        try: value=validate_text(' '.join(raw.split()))
        except ValueError as exc:
            messagebox.showwarning('Metni düzelt',str(exc),parent=self.window); return False
        ident=self.current
        if value == self.rows[ident]['text']: self.pending.pop(ident,None)
        else: self.pending[ident]=value
        if self.table.exists(ident):
            self.table.set(ident,'text',value); self.table.set(ident,'confidence',self.label(self.rows[ident]))
        self.state.set(f'{len(self.pending)} değişiklik · henüz rapora yazılmadı')
        return True

    def refresh(self):
        if not self.capture(): self.low.set(not self.low.get()); return
        self.current=None
        self.table.delete(*self.table.get_children())
        for ident,r in self.rows.items():
            confidence=r.get('confidence')
            if self.low.get() and (not isinstance(confidence,(int,float)) or confidence >= .65 or (r.get('edited') and ident not in self.pending)): continue
            self.table.insert('','end',iid=ident,values=(stamp(r['start'])[:8],r['speaker'],self.label(r),self.value(ident)))
        self.text.delete('1.0','end'); self.detail.set('Bir konuşma bölümü seçin.')

    def select(self,_=None):
        selected=self.table.selection()
        if not selected or selected[0]==self.current: return
        if not self.capture():
            if self.current is not None: self.table.selection_set(self.current)
            return
        self.current=selected[0]; r=self.rows[self.current]
        self.detail.set(f'{stamp(r["start"])[:8]} — {r["speaker"]} · {self.current}')
        self.text.delete('1.0','end'); self.text.insert('1.0',self.value(self.current)); self.text.edit_reset()

    def restore(self):
        if self.current is None: return
        r=self.rows[self.current]; self.text.delete('1.0','end'); self.text.insert('1.0',r.get('original_text',r['text']))
        self.capture()

    def listen(self, full=False):
        if not full and self.current is None: return
        source=self.data.get('source')
        if not source or not Path(source).is_file():
            messagebox.showinfo('Ses oynatıcı','Orijinal ses dosyası bulunamıyor; metni yine düzenleyebilirsin.',parent=self.window); return
        if full: self.app.play(source); return
        r=self.rows[self.current]; self.app.play(source,r['start'],max(.1,r['end']-r['start']))

    def close(self):
        if not self.capture(): return
        if self.pending and not messagebox.askyesno('Metni düzelt','Kaydedilmemiş değişikliklerden vazgeçilsin mi?',parent=self.window): return
        if self.pending:
            try: self.draft_path.unlink(missing_ok=True)
            except OSError as exc:
                messagebox.showerror('Metni düzelt',str(exc),parent=self.window); return
        self.app.stop_player(); self.window.destroy()

    def apply(self):
        if self.app.job or not self.capture(): return
        if not self.pending:
            messagebox.showinfo('Metni düzelt','Henüz değişiklik yok.',parent=self.window); return
        data=self.data; directory=self.directory; app=self.app
        model=data.get('llm') or app.llm.get().strip()
        try: old=load(directory/'notes.json')
        except (OSError,ValueError): old={}
        if old.get('mode')=='ollama' and not model:
            messagebox.showinfo('Yerel model','Önce önceki raporun Ollama modelini gelişmiş ayarlara yaz.',parent=self.window); return
        path=self.draft_path
        try: save(path,self.pending)
        except OSError as exc:
            messagebox.showerror('Metni düzelt',str(exc),parent=self.window); return
        import sys
        args=[sys.executable,'-u','-m','sonalore','edit-transcript',str(directory),str(path),'--cache',str(app.home/'cache'),'--out',str(app.home/'reports'),'--report-language',data.get('report_language','Turkish')]
        if model: args+=['--llm',model]
        app.stop_player(); app.review_target=directory; self.window.destroy(); app.spawn(args,cwd=app.home,kind='review')

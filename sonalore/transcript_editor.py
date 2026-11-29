"""Native transcript review with a local draft and source playback."""
import tkinter as tk
import sys
from pathlib import Path
from tkinter import ttk, filedialog, messagebox, simpledialog
from .core import key, load, save
from .report import stamp
from .corrections import validate_text
from .review import bookmark_for, bookmarks, set_bookmark, verify_playback_source
from .waveform_panel import WaveformPanel
from .media_clock import track_index
from .targeted_review import uncertain_words
from .ui_theme import DARK, WHITE, INK, SELECT, LINE


class TranscriptEditor:
    def __init__(self, app, data, *, focus_id=None, base_revision=None):
        self.app, self.data, self.directory = app, data, app.selected
        self.rows = {r['id']:r for r in data['rows']}
        self.uncertain = uncertain_words(data)
        self.pending = {}
        self.draft_dirty = False
        self.autosave_id = None
        self.draft_path = self.directory/'transcript-edits.pending.json'
        self.base_revision = key(data) if base_revision is None else base_revision
        self.stale_draft = False
        try:
            saved = load(self.draft_path)
            if isinstance(saved, dict) and saved.get('version') == 1:
                self.stale_draft = saved.get('base_revision') != self.base_revision
                if self.stale_draft:
                    self.draft_path = self.draft_path.with_name(
                        f'transcript-edits-{self.base_revision[:12]}.pending.json')
                    saved = load(self.draft_path)
                saved = saved.get('changes') if isinstance(saved, dict) and saved.get('base_revision') == self.base_revision else None
            if isinstance(saved, dict):
                self.pending = {i:validate_text(v) for i,v in saved.items() if i in self.rows and v != self.rows[i]['text']}
        except (OSError, ValueError): pass
        self.current = None
        try:
            self.bookmarks = bookmarks(self.directory)
        except (OSError, ValueError):
            self.bookmarks = {}
        self.window = w = tk.Toplevel(app.root)
        w.title('Dinle ve düzelt'); w.transient(app.root)
        w.geometry(f'{min(900,int(w.winfo_screenwidth()*.92))}x{min(680,int(w.winfo_screenheight()*.84))}')
        w.protocol('WM_DELETE_WINDOW', self.close)
        frame = ttk.Frame(w, padding=16); frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='Transkript inceleme', font=(app.family,18,'bold')).pack(anchor='w')
        if self.stale_draft:
            ttk.Label(frame, text='Önceki taslak farklı bir rapor sürümüne ait. Taslak diskte korundu.').pack(anchor='w')
        filters = ttk.Frame(frame)
        filters.pack(fill='x', pady=(10, 0))
        self.low = tk.BooleanVar(master=w)
        self.marked = tk.BooleanVar(master=w)
        self.applied_filters = (False, False)
        ttk.Checkbutton(filters, text='Kontrol önerilenler', variable=self.low, command=self.refresh).pack(side='left')
        ttk.Checkbutton(filters, text='İşaretli bölümler', variable=self.marked, command=self.refresh).pack(side='left', padx=12)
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
        palette = DARK if app.dark else {}
        self.text = tk.Text(frame,height=4,wrap='word',font=(app.family,12),undo=True,padx=12,pady=8,
                            bg=palette.get(WHITE,WHITE),fg=palette.get(INK,INK),
                            insertbackground=palette.get(INK,INK),selectbackground=palette.get(SELECT,SELECT),
                            relief='flat',highlightthickness=1,highlightbackground=palette.get(LINE,LINE))
        self.text.pack(fill='x',pady=6)
        self.word_warning=tk.StringVar(master=w)
        ttk.Label(frame,textvariable=self.word_warning,wraplength=680).pack(anchor='w')
        self.suggestion_text=tk.StringVar(master=w)
        suggestion=ttk.Frame(frame); suggestion.pack(fill='x')
        ttk.Label(suggestion,textvariable=self.suggestion_text,wraplength=530).pack(side='left',fill='x',expand=True)
        self.suggestion_button=ttk.Button(suggestion,text='Öneriyi metne al',command=self.apply_suggestion,state='disabled')
        self.suggestion_button.pack(side='right')
        controls=ttk.Frame(frame); controls.pack(fill='x')
        ttk.Button(controls,text='Tüm kaydı dinle',command=lambda:self.listen(full=True)).pack(side='left')
        ttk.Button(controls,text='Bölümü dinle',command=self.listen).pack(side='left',padx=4)
        ttk.Button(controls,text='Sesi durdur',command=app.stop_player).pack(side='left',padx=4)
        ttk.Button(controls,text='Klip aktar',command=self.export_clip).pack(side='left',padx=4)
        ttk.Button(controls,text='İlk metne dön',command=self.restore).pack(side='right')
        audio=ttk.Frame(frame); audio.pack(fill='x',pady=(8,0))
        ttk.Button(audio,text='‹ Önceki',command=lambda:self.step(-1)).pack(side='left')
        ttk.Button(audio,text='Sonraki ›',command=lambda:self.step(1)).pack(side='left',padx=(4,12))
        ttk.Label(audio,text='Hız').pack(side='left')
        self.speed_box=ttk.Combobox(audio,textvariable=app.play_speed,values=('0.75','1.0','1.25','1.5','2.0'),state='readonly',width=5)
        self.speed_box.pack(side='left',padx=4)
        ttk.Label(audio,text='Ses').pack(side='left',padx=(10,0))
        ttk.Scale(audio,from_=0,to=100,variable=app.play_volume,length=90).pack(side='left',padx=4)
        ttk.Label(audio,textvariable=app.playback_state).pack(side='right')
        ttk.Label(frame,text='Hız ve ses ayarı bir sonraki oynatmada uygulanır.',font=(app.family,9)).pack(anchor='w',pady=(4,0))
        self.waveform = WaveformPanel(frame,app,data.get('source'),audio_index=track_index(data),signature=data.get('source_signature'))
        marks = ttk.Frame(frame)
        marks.pack(fill='x', pady=(10, 0))
        self.bookmark_text = tk.StringVar(master=w)
        self.mark_button = ttk.Button(marks, text='İşaretle', command=self.edit_bookmark)
        self.mark_button.pack(side='left')
        self.unmark_button = ttk.Button(marks, text='İşareti kaldır', command=self.remove_bookmark)
        self.unmark_button.pack(side='left', padx=4)
        ttk.Label(marks, textvariable=self.bookmark_text, wraplength=440).pack(side='left', padx=8)
        self.state = tk.StringVar(master=w, value=f'{len(self.pending)} değişiklik · henüz rapora yazılmadı')
        bottom=ttk.Frame(frame); bottom.pack(fill='x',pady=(12,0))
        ttk.Label(bottom,textvariable=self.state).pack(side='left')
        ttk.Button(bottom,text='Düzeltmeleri uygula ve raporu yenile',command=self.apply,
                   style='WorkspacePrimary.TButton').pack(side='right')
        self.refresh(focus_id)
        self.text.edit_modified(False)
        self.text.bind('<<Modified>>', self.schedule_autosave)
        w.bind('<Destroy>', self.cancel_autosave, add='+')
        w.grab_set()

    def value(self, ident):
        return self.pending.get(ident,self.rows[ident]['text'])

    def label(self,r):
        confidence = r.get('confidence')
        if r['id'] in self.pending:
            text = 'Taslak'
        elif r.get('edited'):
            text = 'Düzeltilmiş'
        elif r['id'] in self.uncertain:
            text = 'Kelime kontrolü'
        elif isinstance(confidence, (int, float)):
            text = 'Kontrol önerilir' if confidence < .65 else 'Normal'
        else:
            text = 'Ölçülmedi'
        return '★ ' + text if bookmark_for(self.bookmarks, r) is not None else text

    def cancel_autosave(self, event=None):
        if event is not None and event.widget is not self.window:
            return
        if self.autosave_id is not None:
            self.window.after_cancel(self.autosave_id)
            self.autosave_id = None

    def schedule_autosave(self, event=None):
        if not self.text.edit_modified():
            return
        self.text.edit_modified(False)
        self.cancel_autosave()
        self.autosave_id = self.window.after(650, self.autosave)

    def autosave(self):
        self.autosave_id = None
        self.capture(quiet=True)

    def persist_draft(self, quiet=False):
        if not self.draft_dirty:
            return True
        try:
            save(self.draft_path, dict(version=1, base_revision=self.base_revision,
                                       changes=self.pending))
        except OSError as exc:
            self.state.set('Taslak kaydedilemedi · rapor değişmedi')
            if not quiet:
                messagebox.showerror('Taslağı kaydet',str(exc),parent=self.window)
            return False
        self.draft_dirty = False
        self.state.set(f'{len(self.pending)} değişiklik · yerel taslak kaydedildi')
        return True

    def capture(self, quiet=False):
        if self.current is None:
            return self.persist_draft(quiet)
        raw = self.text.get('1.0','end-1c')
        if raw == self.value(self.current):
            return self.persist_draft(quiet)
        try:
            value=validate_text(' '.join(raw.split()))
        except ValueError as exc:
            self.state.set('Metin geçersiz · son geçerli taslak korundu')
            if not quiet:
                messagebox.showwarning('Metni düzelt',str(exc),parent=self.window)
            return False
        ident=self.current
        if value == self.rows[ident]['text']:
            self.pending.pop(ident,None)
        else:
            self.pending[ident]=value
        self.draft_dirty = True
        if self.table.exists(ident):
            self.table.set(ident,'text',value); self.table.set(ident,'confidence',self.label(self.rows[ident]))
        return self.persist_draft(quiet)

    def refresh(self, focus_id=None):
        if not self.capture():
            self.low.set(self.applied_filters[0])
            self.marked.set(self.applied_filters[1])
            return
        self.applied_filters = (self.low.get(), self.marked.get())
        previous = focus_id or self.current
        self.current=None
        self.table.delete(*self.table.get_children())
        for ident,r in self.rows.items():
            confidence=r.get('confidence')
            if self.low.get() and (r.get('edited') or (ident not in self.uncertain and (not isinstance(confidence,(int,float)) or confidence >= .65))): continue
            if self.marked.get() and bookmark_for(self.bookmarks, r) is None:
                continue
            self.table.insert('','end',iid=ident,values=(stamp(r['start'])[:8],r['speaker'],self.label(r),self.value(ident)))
        self.text.delete('1.0','end'); self.detail.set('Bir konuşma bölümü seçin.')
        visible = self.table.get_children()
        if visible:
            ident = previous if previous in visible else visible[0]
            self.table.selection_set(ident)
            self.table.see(ident)
            self.select()
        else:
            self.waveform.select(None)
            self.update_suggestion(None)
            self.update_bookmark_controls()

    def select(self,_=None):
        selected=self.table.selection()
        if not selected or selected[0]==self.current: return
        if not self.capture():
            if self.current is not None: self.table.selection_set(self.current)
            return
        self.current=selected[0]; r=self.rows[self.current]
        self.detail.set(f'{stamp(r["start"])[:8]} — {r["speaker"]} · {self.current}')
        self.text.delete('1.0','end'); self.text.insert('1.0',self.value(self.current)); self.text.edit_reset()
        self.waveform.select(r)
        self.update_suggestion(r)
        self.update_bookmark_controls()

    def update_suggestion(self,row):
        candidate=row.get('retry_suggestion') if row else None
        if row and row.get('edited'): candidate=None
        text=candidate.get('text') if isinstance(candidate,dict) else None
        if text:
            self.suggestion_text.set('İkinci analiz önerisi (doğrulanmadı): '+text[:180])
        else:
            self.suggestion_text.set('')
        self.suggestion_button.configure(state='normal' if text else 'disabled')
        words=self.uncertain.get(row['id'],[]) if row else []
        self.word_warning.set('Dinleyerek kontrol edin: '+', '.join(words) if words else '')

    def apply_suggestion(self):
        if self.current is None: return
        row=self.rows[self.current]
        candidate=row.get('retry_suggestion')
        if row.get('edited') or not isinstance(candidate,dict): return
        value=candidate.get('text')
        if not value: return
        if not messagebox.askyesno('İkinci analiz önerisi','Öneriyi düzenleme alanına al? Kaynak sesi kontrol edip raporu yenilemen gerekir.',parent=self.window): return
        self.text.delete('1.0','end'); self.text.insert('1.0',value)
        self.capture()

    def update_bookmark_controls(self):
        note = bookmark_for(self.bookmarks, self.rows[self.current]) if self.current else None
        self.bookmark_text.set(note or '')
        self.mark_button.configure(text='İşareti düzenle' if note else 'İşaretle',
                                   state='normal' if self.current else 'disabled')
        self.unmark_button.configure(state='normal' if note else 'disabled')

    def edit_bookmark(self):
        if not self.current:
            return
        note = simpledialog.askstring('Bölümü işaretle', 'Bu bölüm için kısa bir not yazın.',
                                      parent=self.window, initialvalue=self.bookmark_text.get())
        if note is not None:
            self.save_bookmark(note)

    def remove_bookmark(self):
        if self.current:
            self.save_bookmark(None)

    def save_bookmark(self, note):
        if not self.capture():
            return
        try:
            self.bookmarks = set_bookmark(self.directory, self.rows[self.current], note)
        except (OSError, ValueError) as exc:
            messagebox.showerror('Bölüm işareti', str(exc), parent=self.window)
            return
        self.refresh()

    def restore(self):
        if self.current is None: return
        r=self.rows[self.current]; self.text.delete('1.0','end'); self.text.insert('1.0',r.get('original_text',r['text']))
        self.capture()

    def step(self, direction):
        visible=self.table.get_children()
        if not visible: return
        index=visible.index(self.current) if self.current in visible else 0
        ident=visible[max(0,min(len(visible)-1,index+direction))]
        self.table.selection_set(ident); self.table.see(ident); self.select()

    def listen(self, full=False):
        if not full and self.current is None: return
        source=self.data.get('source')
        if not source or not Path(source).is_file():
            messagebox.showinfo('Ses oynatıcı','Orijinal ses dosyası bulunamıyor; metni yine düzenleyebilirsin.',parent=self.window); return
        try:
            verify_playback_source(source, self.data.get('source_signature'))
        except (OSError, ValueError) as error:
            messagebox.showinfo('Ses oynatıcı', str(error), parent=self.window)
            return
        if full: self.app.play(source,audio_index=track_index(self.data)); return
        r=self.rows[self.current]; self.app.play(source,r['start'],max(.1,r['end']-r['start']),audio_index=track_index(self.data))

    def export_clip(self):
        if self.app.job or self.current is None:
            return
        destination = filedialog.asksaveasfilename(
            parent=self.window, title='Kaynak klibini kaydet', defaultextension='.flac',
            filetypes=[('FLAC ses', '*.flac')], initialfile=f'{self.current}.flac')
        if destination:
            args = [sys.executable, '-u', '-m', 'sonalore', 'export-clip',
                    str(self.directory/'transcript.json'), self.current, destination]
            self.app.spawn(args, cwd=self.app.home, kind='clip')

    def close(self):
        if not self.capture(): return
        if self.pending:
            keep = messagebox.askyesnocancel('Yerel taslak',
                'Düzeltmeleri daha sonra sürdürmek için taslağı saklayalım mı?\n\n'
                'Evet: sakla · Hayır: taslağı sil · İptal: düzenlemeye dön.',
                parent=self.window)
            if keep is None:
                return
            if not keep:
                try:
                    self.draft_path.unlink(missing_ok=True)
                except OSError as exc:
                    messagebox.showerror('Metni düzelt',str(exc),parent=self.window)
                    return
        self.cancel_autosave()
        self.app.stop_player(); self.window.destroy()

    def apply(self):
        if self.app.job or not self.capture(): return
        if not self.pending:
            messagebox.showinfo('Metni düzelt','Henüz değişiklik yok.',parent=self.window); return
        data=self.data; directory=self.directory; app=self.app
        model=data.get('llm') or app.llm.get().strip()
        try: old=load(directory/'notes.json')
        except (OSError,ValueError): old={}
        if old.get('mode') in ('ollama','mixed') and not model:
            messagebox.showinfo('Yerel model','Önce önceki raporun Ollama modelini gelişmiş ayarlara yaz.',parent=self.window); return
        path=self.draft_path
        try:
            save(path, dict(version=1, base_revision=self.base_revision, changes=self.pending))
        except OSError as exc:
            messagebox.showerror('Metni düzelt',str(exc),parent=self.window); return
        args=[sys.executable,'-u','-m','sonalore','edit-transcript',str(directory),str(path),'--cache',str(app.home/'cache'),'--out',str(app.home/'reports'),'--report-language',data.get('report_language','Turkish')]
        if model: args+=['--llm',model]
        self.cancel_autosave()
        app.stop_player(); app.review_target=directory; self.window.destroy(); app.spawn(args,cwd=app.home,kind='review')

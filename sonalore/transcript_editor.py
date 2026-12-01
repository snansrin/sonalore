"""Native transcript review with a local draft and source playback."""
import tkinter as tk
import sys
import json
from pathlib import Path
from tkinter import ttk, filedialog, messagebox, simpledialog
from .core import key, load, save
from .report import stamp
from .corrections import validate_text, speaker_label, speaker_corrected
from .review import bookmark_for, bookmarks, set_bookmark, verify_playback_source
from .waveform_panel import WaveformPanel
from .media_clock import track_index
from .targeted_review import uncertain_words
from .ui_theme import DARK, WHITE, INK, SELECT, LINE
from .speaker_timeline import SpeakerTimeline
from .speaker_levels import speaker_levels
from .speaker_balance import gain_plan, validate_plan
from .transcript_marks import source_marks,match_marks,marked_extract
from .marked_assistant import selected_evidence
from .accepted_tasks import accept_tasks
from .marked_assistant_window import open_marked_assistant


def playing_rows(rows, position):
    """Keep all simultaneous speakers highlighted, without changing selection."""
    return {ident for ident, row in rows.items()
            if row['start'] <= position < row['end']}


class TranscriptEditor:
    def __init__(self, app, data, *, focus_id=None, base_revision=None):
        self.app, self.data, self.directory = app, data, app.selected
        self.rows = {r['id']:r for r in data['rows']}
        self.uncertain = uncertain_words(data)
        self.pending = {}
        self.speaker_pending = {}
        self.draft_dirty = False
        self.autosave_id = None
        self.draft_path = self.directory/'transcript-edits.pending.json'
        self.base_revision = key(data) if base_revision is None else base_revision
        self.stale_draft = False
        try:
            saved = load(self.draft_path)
            if isinstance(saved, dict) and saved.get('version') in (1,2):
                self.stale_draft = saved.get('base_revision') != self.base_revision
                if self.stale_draft:
                    self.draft_path = self.draft_path.with_name(
                        f'transcript-edits-{self.base_revision[:12]}.pending.json')
                    saved = load(self.draft_path)
                if isinstance(saved,dict) and saved.get('base_revision')==self.base_revision:
                    if saved.get('version')==2:
                        candidate=saved.get('speaker_changes',{})
                        speaker_corrected(data,candidate)  # Validate before exposing a saved draft.
                        self.speaker_pending=dict(candidate)
                    saved=saved.get('changes')
                else:
                    saved=None
            if isinstance(saved, dict):
                self.pending = {i:validate_text(v) for i,v in saved.items() if i in self.rows and v != self.rows[i]['text']}
        except (OSError, ValueError): pass
        self.current = None
        self.playing_ids = set()
        self.playing_source = None
        try:
            if data.get('source'):
                self.playing_source = Path(data['source']).resolve()
        except (OSError, RuntimeError):
            pass
        try:
            self.bookmarks = bookmarks(self.directory)
        except (OSError, ValueError):
            self.bookmarks = {}
        self.time_marks=[]
        self.time_matches={}
        self.mark_error=None
        self.reload_time_marks()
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
        ttk.Button(filters,text='Zaman işaretlerini yenile',command=self.refresh_time_marks).pack(side='left',padx=3)
        ttk.Button(filters,text='İşaret özeti',command=self.show_mark_extract).pack(side='left',padx=3)
        ttk.Button(filters,text='Yerel AI',command=self.analyze_marked).pack(side='left',padx=3)
        table_frame = ttk.Frame(frame); table_frame.pack(fill='both', expand=True, pady=8)
        self.table = ttk.Treeview(table_frame, columns=('time','speaker','confidence','text'), show='headings', selectmode='browse', height=7)
        for name,title,width in [('time','Zaman',85),('speaker','Konuşmacı',125),('confidence','İnceleme',120),('text','Konuşma',400)]:
            self.table.heading(name,text=title); self.table.column(name,width=width,stretch=name=='text')
        scroll = ttk.Scrollbar(table_frame,command=self.table.yview); self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y'); self.table.pack(fill='both',expand=True)
        self.table.tag_configure('playing', background='#29486a' if app.dark else '#d6eaff',
                                 foreground='#f2f6ff' if app.dark else '#16365b')
        self.table.tag_configure('time_mark',foreground='#e5ad57' if app.dark else '#86520b')
        self.table.bind('<<TreeviewSelect>>',self.select)
        self.table.bind('<Double-1>',lambda _: self.listen())
        self.detail = tk.StringVar(master=w, value='Bir konuşma bölümü seçin.')
        ttk.Label(frame,textvariable=self.detail).pack(anchor='w')
        speaker_bar=ttk.Frame(frame); speaker_bar.pack(fill='x',pady=(3,0))
        ttk.Label(speaker_bar,text='Bölümün konuşmacısı').pack(side='left')
        self.speaker_choice=tk.StringVar(master=w)
        self.speaker_box=ttk.Combobox(speaker_bar,textvariable=self.speaker_choice,state='readonly',width=29)
        self.speaker_box.pack(side='left',padx=5)
        self.speaker_box.bind('<<ComboboxSelected>>',self.change_speaker)
        self.new_speaker_button=ttk.Button(speaker_bar,text='Yeni etiket',command=self.new_speaker)
        self.new_speaker_button.pack(side='left')
        ttk.Label(speaker_bar,text='Dinleyerek doğrula · yalnız bu bölüm').pack(side='left',padx=7)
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
        self.speaker_timeline = None
        if hasattr(app, 'playback_visual'):
            app.playback_visual.attach(frame, on_position=self.highlight_playing)
            self.speaker_timeline = SpeakerTimeline(frame, self)
            ttk.Button(frame,text='Konuşmacı ses analizi',command=self.show_speaker_levels).pack(anchor='w',pady=(3,0))
        marks = ttk.Frame(frame)
        marks.pack(fill='x', pady=(10, 0))
        self.bookmark_text = tk.StringVar(master=w)
        self.mark_button = ttk.Button(marks, text='İşaretle', command=self.edit_bookmark)
        self.mark_button.pack(side='left')
        self.unmark_button = ttk.Button(marks, text='İşareti kaldır', command=self.remove_bookmark)
        self.unmark_button.pack(side='left', padx=4)
        ttk.Label(marks, textvariable=self.bookmark_text, wraplength=440).pack(side='left', padx=8)
        self.state = tk.StringVar(master=w, value=f'{self.change_count()} değişiklik · henüz rapora yazılmadı')
        bottom=ttk.Frame(frame); bottom.pack(fill='x',pady=(12,0))
        ttk.Label(bottom,textvariable=self.state).pack(side='left')
        ttk.Button(bottom,text='Düzeltmeleri uygula ve raporu yenile',command=self.apply,
                   style='WorkspacePrimary.TButton').pack(side='right')
        self.refresh(focus_id)
        self.text.edit_modified(False)
        self.text.bind('<<Modified>>', self.schedule_autosave)
        w.bind('<Destroy>', self.cancel_autosave, add='+')
        w.grab_set()

    def reload_time_marks(self):
        try:
            self.time_marks=source_marks(self.app.home,self.data)
            self.mark_error=None
        except (OSError,ValueError) as error:
            self.time_marks=[]
            self.mark_error=str(error)
        self.time_matches=match_marks(self.rows,self.time_marks)

    def refresh_time_marks(self):
        self.reload_time_marks()
        self.refresh()
        if self.mark_error:
            messagebox.showwarning('Zaman işaretleri',self.mark_error,parent=self.window)

    def analyze_marked(self):
        if self.app.job or self.app.recording_session is not None or not self.capture():
            return
        self.reload_time_marks()
        if self.mark_error:
            messagebox.showwarning('İşaretli analiz',self.mark_error,parent=self.window)
            return
        model=self.data.get('llm') or self.app.llm.get().strip()
        if not model:
            messagebox.showinfo('Yerel AI','Yüklü Ollama modelini gelişmiş ayarlarda seçin.',parent=self.window)
            return
        try:
            rows=selected_evidence({ident:dict(row,text=self.value(ident),speaker=self.current_label(ident))
                                    for ident,row in self.rows.items()},self.time_matches)
        except ValueError as error:
            messagebox.showwarning('İşaretli analiz',str(error),parent=self.window)
            return
        if not messagebox.askyesno('Yerel AI',f'{len(rows)} işaretli konuşma satırı yerel Ollama modeline gönderilsin mi? Rapor değişmeyecek.',parent=self.window):
            return
        directory=self.directory
        revision=key(self.data['rows'])
        def accept(actions):
            return accept_tasks(directory,revision,actions)
        open_marked_assistant(self.window,rows,model,self.data.get('report_language','Turkish'),
                              {row['id']:self.rows[row['id']]['start'] for row in rows},accept=accept)

    def show_mark_extract(self):
        if not self.capture():
            return
        self.reload_time_marks()
        if self.mark_error:
            messagebox.showwarning('Zaman işaretleri',self.mark_error,parent=self.window)
            return
        window=tk.Toplevel(self.window)
        window.title('İşaretli konuşma özeti')
        window.transient(self.window)
        frame=ttk.Frame(window,padding=10)
        frame.pack(fill='both',expand=True)
        ttk.Label(frame,text='İşaretlere bağlı kaynak alıntıları · AI tarafından üretilmiş özet değildir.').pack(anchor='w')
        text=tk.Text(frame,width=76,height=16,wrap='word')
        text.pack(fill='both',expand=True,pady=4)
        for mark,ids in marked_extract(self.rows,self.time_matches,self.time_marks):
            text.insert('end',f'{stamp(mark["ms"]/1000)} · {mark["note"]}\n')
            for ident in ids:
                row=self.rows[ident]
                text.insert('end',f'  [{stamp(row["start"])}] {self.display_label(self.current_label(ident))}: {self.value(ident)}\n')
            if not ids:
                text.insert('end','  Bu zamanda transkript satırı yok.\n')
            text.insert('end','\n')
        if not self.time_marks:
            text.insert('end','Bu kaynak ve ses izi için zaman işareti yok.')
        text.configure(state='disabled')
        ttk.Button(frame,text='Kapat',command=window.destroy).pack(anchor='e')
        window.bind('<Escape>',lambda event:window.destroy())

    def highlight_playing(self, path, audio_index, position):
        # Never select a row or modify an in-progress transcript edit.
        matches = (playing_rows(self.rows, position)
                   if path is not None and path == self.playing_source
                   and audio_index == track_index(self.data) else set())
        for ident in self.playing_ids ^ matches:
            if self.table.exists(ident):
                tags = set(self.table.item(ident, 'tags'))
                tags.discard('playing')
                if ident in matches:
                    tags.add('playing')
                self.table.item(ident, tags=tuple(sorted(tags)))
        self.playing_ids = matches
        if self.speaker_timeline is not None:
            self.speaker_timeline.update()

    def show_speaker_levels(self):
        visual = self.app.playback_visual
        if (self.playing_source is None or visual.path != self.playing_source
                or visual.audio_index != track_index(self.data) or not visual.data):
            messagebox.showinfo('Konuşmacı ses analizi','Önce bu kaydı dinleyin.',parent=self.window)
            return
        try:
            verify_playback_source(self.playing_source,self.data.get('source_signature'))
            if not visual.source_valid():
                return
        except (OSError,ValueError) as error:
            messagebox.showwarning('Konuşmacı ses analizi',str(error),parent=self.window)
            return
        data = visual.data
        turns = [(self.current_label(ident),row['start'],row['end']) for ident,row in self.rows.items()]
        rows = speaker_levels(data,turns)
        if not rows:
            messagebox.showinfo('Konuşmacı ses analizi',
                'Tek konuşmacıya ait yeterli ölçüm penceresi bulunamadı. Yakınlaştırmayı deneyin.',parent=self.window)
            return
        window = tk.Toplevel(self.window)
        window.title('SonaLore · Konuşmacı ses analizi')
        window.transient(self.window)
        frame = ttk.Frame(window,padding=12)
        frame.pack(fill='both',expand=True)
        ttk.Label(frame,text=f'{stamp(data["start"])} – {stamp(data["end"])} · Kaynak PCM ölçümü').pack(anchor='w')
        table = ttk.Treeview(frame,columns=('speaker','duration','rms','peak','gain'),show='headings',height=8)
        for key,title,width in [('speaker','Konuşmacı',150),('duration','Ölçülen süre',100),
                                ('rms','RMS dBFS',90),('peak','Tepe dBFS',90),('gain','Öneri dB',90)]:
            table.heading(key,text=title)
            table.column(key,width=width)
        table.pack(fill='both',expand=True,pady=6)
        for row in rows:
            gain = row['suggested_gain_db']
            table.insert('','end',values=(self.display_label(row['label']),f'{row["seconds"]:.1f} sn',
                f'{row["rms_dbfs"]:.1f}',f'{row["peak_dbfs"]:.1f}', '—' if gain is None else f'{gain:+.1f}'))
        ttk.Label(frame,text='Öneri: −20 dBFS RMS hedefi, en fazla ±12 dB; tepe sınırı −1,5 dBFS. '
                  'Karışık ve belirsiz zaman pencereleri dışlanır. Ölçüm konuşmacı etiketlerine bağlıdır; '
                  'sesler fiziksel olarak ayrılmaz. Öneriler otomatik uygulanmaz.',
                  wraplength=510).pack(anchor='w')
        plan = gain_plan(data,turns,rows)
        identity = (visual.path,visual.audio_index,list(visual.signature))
        controls = ttk.Frame(frame)
        controls.pack(fill='x',pady=(6,0))
        def export():
            if self.app.job or self.app.recording_session is not None:
                return
            source,ordinal,signature = identity
            try:
                verify_playback_source(source,signature)
                spans = validate_plan(data['start'],data['end'],plan)
            except (OSError,ValueError) as error:
                messagebox.showwarning('Ses dengeleme',str(error),parent=window)
                return
            if not messagebox.askyesno('Ses dengeleme',
                    'Yalnız ölçülen zaman penceresi yeni mono FLAC dosyasına aktarılır. '
                    'Belirsiz ve çakışan bölümler değiştirilmez. Devam edilsin mi?',parent=window):
                return
            dest = filedialog.asksaveasfilename(parent=window,title='Dengelenmiş sesi kaydet',
                       defaultextension='.flac',filetypes=[('FLAC ses','*.flac')],initialfile='dengelenmis.flac')
            if not dest or self.app.job or self.app.recording_session is not None:
                return
            self.app.spawn([sys.executable,'-u','-m','sonalore','export-speaker-balance',
                            str(source),dest,str(data['start']),str(data['end']),json.dumps(spans),
                            str(ordinal),json.dumps(signature)],cwd=self.app.home,kind='clip')
        ttk.Button(controls,text='Önerileri uygula ve FLAC aktar',command=export,
                   state='normal' if plan else 'disabled').pack(side='left')
        ttk.Button(controls,text='Kapat',command=window.destroy).pack(side='right')
        window.bind('<Escape>',lambda event:window.destroy())

    def draft(self):
        return dict(version=2 if self.speaker_pending else 1,base_revision=self.base_revision,
                    changes=self.pending,**({'speaker_changes':self.speaker_pending} if self.speaker_pending else {}))

    def change_count(self):
        return len(set(self.pending)|set(self.speaker_pending))

    def current_label(self,ident):
        return self.speaker_pending.get(ident,speaker_label(self.rows[ident]))

    def display_label(self,label):
        return self.data.get('speaker_names',{}).get(label) or label

    def update_speaker_controls(self):
        labels={speaker_label(r) for r in self.rows.values()}|set(self.speaker_pending.values())|{'UNKNOWN'}
        if self.current:
            original=self.rows[self.current].get('speaker_original')
            if original: labels.add(speaker_label(original))
        self.speaker_options={f'{self.display_label(k)} [{k}]':k for k in sorted(labels)}
        self.speaker_box.configure(values=tuple(self.speaker_options),state='readonly' if self.current else 'disabled')
        self.new_speaker_button.configure(state='normal' if self.current else 'disabled')
        self.speaker_choice.set(next((name for name,k in self.speaker_options.items() if self.current and k==self.current_label(self.current)),''))

    def set_speaker(self,label):
        if not self.current or not self.capture():
            self.update_speaker_controls(); return
        ident=self.current
        if label==speaker_label(self.rows[ident]): self.speaker_pending.pop(ident,None)
        else: self.speaker_pending[ident]=label
        self.draft_dirty=True
        self.table.set(ident,'speaker',self.display_label(label))
        self.table.set(ident,'confidence',self.label(self.rows[ident]))
        self.detail.set(f'{stamp(self.rows[ident]["start"])[:8]} — {self.display_label(label)} · {ident}')
        self.persist_draft()
        self.update_speaker_controls()
        if self.speaker_timeline is not None:
            self.speaker_timeline.invalidate()

    def change_speaker(self,event=None):
        label=self.speaker_options.get(self.speaker_choice.get())
        if label is not None: self.set_speaker(label)

    def new_speaker(self):
        if not self.current: return
        if not messagebox.askyesno('Yeni konuşmacı','Bu bölüme yeni bir yerel konuşmacı etiketi verilsin mi? Diğer bölümler otomatik değişmez.',parent=self.window): return
        labels=set(self.speaker_options.values())
        label=next((f'SPEAKER_MANUAL_{i:02d}' for i in range(1,101) if f'SPEAKER_MANUAL_{i:02d}' not in labels),None)
        if label is None:
            messagebox.showinfo('Konuşmacı','Yeni etiket sınırına ulaşıldı.',parent=self.window); return
        self.set_speaker(label)

    def value(self, ident):
        return self.pending.get(ident,self.rows[ident]['text'])

    def label(self,r):
        confidence = r.get('confidence')
        if r['id'] in self.pending or r['id'] in self.speaker_pending:
            text = 'Taslak'
        elif r.get('speaker_original'):
            text = 'Konuşmacı doğrulandı'
        elif r.get('edited'):
            text = 'Düzeltilmiş'
        elif r.get('speaker_status') in ('boundary','overlap','unassigned'):
            text = 'Konuşmacı kontrolü'
        elif r['id'] in self.uncertain:
            text = 'Kelime kontrolü'
        elif isinstance(confidence, (int, float)):
            text = 'Kontrol önerilir' if confidence < .65 else 'Normal'
        else:
            text = 'Ölçülmedi'
        prefix='◆ ' if r['id'] in getattr(self,'time_matches',{}) else ''
        return prefix+('★ ' if bookmark_for(self.bookmarks,r) is not None else '')+text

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
            save(self.draft_path,self.draft())
        except OSError as exc:
            self.state.set('Taslak kaydedilemedi · rapor değişmedi')
            if not quiet:
                messagebox.showerror('Taslağı kaydet',str(exc),parent=self.window)
            return False
        self.draft_dirty = False
        self.state.set(f'{self.change_count()} değişiklik · yerel taslak kaydedildi')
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
            speaker_uncertain=r.get('speaker_status') in ('boundary','overlap','unassigned') and ident not in self.speaker_pending
            text_uncertain=not r.get('edited') and (ident in self.uncertain or (isinstance(confidence,(int,float)) and confidence<.65))
            if self.low.get() and not (speaker_uncertain or text_uncertain): continue
            if self.marked.get() and bookmark_for(self.bookmarks, r) is None and ident not in self.time_matches:
                continue
            self.table.insert('','end',iid=ident,values=(stamp(r['start'])[:8],self.display_label(self.current_label(ident)),self.label(r),self.value(ident)),
                              tags=tuple(tag for tag,enabled in (('playing',ident in self.playing_ids),('time_mark',ident in self.time_matches)) if enabled))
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
            self.update_speaker_controls()

    def select(self,_=None):
        selected=self.table.selection()
        if not selected or selected[0]==self.current: return
        if not self.capture():
            if self.current is not None: self.table.selection_set(self.current)
            return
        self.current=selected[0]; r=self.rows[self.current]
        self.detail.set(f'{stamp(r["start"])[:8]} — {self.display_label(self.current_label(self.current))} · {self.current}')
        self.text.delete('1.0','end'); self.text.insert('1.0',self.value(self.current)); self.text.edit_reset()
        self.waveform.select(r)
        self.update_speaker_controls()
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
        source_notes=self.time_matches.get(self.current,[])
        self.bookmark_text.set(' · '.join(([note] if note else [])+[f'◆ {stamp(m["ms"]/1000)} {m["note"]}' for m in source_notes]))
        self.mark_button.configure(text='İşareti düzenle' if note else 'İşaretle',
                                   state='normal' if self.current else 'disabled')
        self.unmark_button.configure(state='normal' if note else 'disabled')

    def edit_bookmark(self):
        if not self.current:
            return
        note = simpledialog.askstring('Bölümü işaretle', 'Bu bölüm için kısa bir not yazın.',
                                      parent=self.window, initialvalue=bookmark_for(self.bookmarks,self.rows[self.current]) or '')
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
        if self.pending or self.speaker_pending:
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
        if not self.pending and not self.speaker_pending:
            messagebox.showinfo('Metni düzelt','Henüz değişiklik yok.',parent=self.window); return
        data=self.data; directory=self.directory; app=self.app
        model=data.get('llm') or app.llm.get().strip()
        try: old=load(directory/'notes.json')
        except (OSError,ValueError): old={}
        if old.get('mode') in ('ollama','mixed') and not model:
            messagebox.showinfo('Yerel model','Önce önceki raporun Ollama modelini gelişmiş ayarlara yaz.',parent=self.window); return
        path=self.draft_path
        try:
            save(path,self.draft())
        except OSError as exc:
            messagebox.showerror('Metni düzelt',str(exc),parent=self.window); return
        args=[sys.executable,'-u','-m','sonalore','edit-transcript',str(directory),str(path),'--cache',str(app.home/'cache'),'--out',str(app.home/'reports'),'--report-language',data.get('report_language','Turkish')]
        if model: args+=['--llm',model]
        self.cancel_autosave()
        app.stop_player(); app.review_target=directory; self.window.destroy(); app.spawn(args,cwd=app.home,kind='review')

"""Inline Studio controls for an explicitly started local microphone recording."""
import math
import queue
import threading
from time import monotonic
import tkinter as tk
from tkinter import font, messagebox, ttk, simpledialog

from .help_guide import LANGUAGES
from .live_preview import METER_HZ, METER_SECONDS
from .signal_meter import BAND_LABELS, dbfs, signal_status
from .live_meter import draw_meter, draw_waterfall
from .live_waveform import timeline_ticks,plot_bars
from .mic_test import mic_test_worker, calibration_hint
from .capture_marks import add_capture_mark, publish_capture_marks, visible_capture_marks
from .recorder import Recording, microphones, capture_pending, mark_capture_queued
from .report import stamp
from .core import save
from .ui_theme import ACCENT, DARK, INK, LINE, MUTED, PAPER, WHITE


def wave_geometry(width, height, levels):
    """Right-align real PCM windows on a fixed six-second scale."""
    step = width / (METER_HZ * METER_SECONDS)
    half = max(0, height / 2 - 4)
    return [(width - (len(levels) - i - .5) * step, peak * half, rms * half)
            for i, (peak, rms) in enumerate(levels)]


class RecorderPanel:
    def __init__(self, app, parent):
        self.app = app
        self.embedded = parent is not None
        self.window = tk.Frame(parent, highlightthickness=1) if self.embedded else tk.Toplevel(app.root)
        w = self.window
        self.events = queue.Queue()
        self.timer = self.session = self.saved = None
        self.test_cancel=self.test_timer=None
        self.test_events=queue.Queue()
        self.test_levels=[]
        self.capture_marks=[]
        self.preview_deadline = None
        self.meter_deadline = None
        self.quality = None
        self.levels = []
        self.spectrum = ()
        self.spectrum_history=[]
        self.playback_view = None
        self.seconds = 0
        self.devices = []
        self.status = tk.StringVar(master=w, value='Mikrofonlar aranıyor…')
        self.elapsed = tk.StringVar(master=w, value='00:00:00')
        self.level = tk.StringVar(master=w)
        self.preview_status = tk.StringVar(master=w, value='Geçici metin')
        self.live = tk.BooleanVar(master=w, value=False)
        self.clockfont = font.nametofont('TkFixedFont', root=w).copy()
        self.clockfont.configure(size=21, weight='bold')
        if self.embedded:
            w.pack(fill='x')
        else:
            w.title('SonaLore · Toplantı kaydı')
            w.transient(app.root)
            w.protocol('WM_DELETE_WINDOW', self.close)
        self.surface = tk.Frame(w, padx=12, pady=8)
        self.surface.pack(fill='both', expand=True)
        header = tk.Frame(self.surface)
        header.pack(fill='x')
        self.heading = tk.Label(header, text='Toplantı kaydı', font=(app.family, 13, 'bold'))
        self.heading.pack(side='left')
        self.close_button = self.button(header, 'Kapat', self.close)
        self.close_button.pack(side='right')
        self.clock = tk.Label(header, textvariable=self.elapsed, font=self.clockfont)
        self.clock.pack(side='right', padx=(4, 12))
        legend=tk.Frame(self.surface); legend.pack(fill='x',pady=(4,0))
        self.wave_legend=tk.Label(legend,text='CANLI DALGA · son 6 sn · tepe / RMS',font=(app.family,9,'bold'),anchor='w')
        self.wave_legend.pack(side='left',fill='x',expand=True)
        self.linear_wave=tk.BooleanVar(master=w,value=False)
        ttk.Checkbutton(legend,text='Doğrusal ölçek',variable=self.linear_wave,command=self.draw).pack(side='right')
        self.canvas = tk.Canvas(self.surface, height=124, highlightthickness=0)
        self.canvas.pack(fill='x', pady=(4, 3))
        self.canvas.bind('<Configure>', self.draw)
        info = tk.Frame(self.surface)
        info.pack(fill='x', pady=(0, 6))
        self.status_label = tk.Label(info, textvariable=self.status, font=(app.family, 9), anchor='w')
        self.status_label.pack(side='left', fill='x', expand=True)
        self.level_label = tk.Label(info, textvariable=self.level, font=(app.family, 9))
        self.level_label.pack(side='right')
        self.signal_canvas = tk.Canvas(self.surface, height=48, highlightthickness=0)
        self.signal_canvas.bind('<Configure>', self.draw_signal)
        self.spectrum_enabled=tk.BooleanVar(master=w,value=False)
        self.spectrum_button=ttk.Checkbutton(self.surface,text='Frekans spektrumu',variable=self.spectrum_enabled,command=self.toggle_spectrum)
        self.meter_canvas=tk.Canvas(self.surface,height=44,highlightthickness=0)
        self.meter_canvas.bind('<Configure>',self.draw_live_meter)
        self.waterfall_enabled=tk.BooleanVar(master=w,value=False)
        self.waterfall_button=ttk.Checkbutton(self.surface,text='12 sn frekans geçmişi',
                   variable=self.waterfall_enabled,command=self.toggle_waterfall)
        self.waterfall_canvas=tk.Canvas(self.surface,height=102,highlightthickness=0)
        self.waterfall_canvas.bind('<Configure>',self.draw_waterfall)
        self.test_meter=tk.Canvas(self.surface,height=44,highlightthickness=0)
        self.test_meter.bind('<Configure>',lambda event:self.draw_test_meter())
        self.test_hint=ttk.Label(self.surface,wraplength=480)
        self.quality_button = ttk.Button(self.surface, text='Kayıt sinyal raporu', command=self.show_quality)
        controls = tk.Frame(self.surface)
        controls.pack(fill='x')
        self.choice = ttk.Combobox(controls, state='disabled', width=15)
        self.choice.pack(side='left', fill='x', expand=True)
        self.choice.bind('<<ComboboxSelected>>', lambda _: self.status.set('Hazır'))
        self.active_mic = tk.Label(controls, anchor='w', width=1, font=(app.family, 10))
        self.start = self.button(controls, 'Kaydı başlat', self.begin, primary=True)
        self.start.configure(state='disabled')
        self.start.pack(side='right', padx=(5, 0))
        self.test_button=self.button(controls,'Mikrofon testi',self.start_test)
        self.test_button.configure(state='disabled')
        self.test_button.pack(side='right',padx=4)
        self.stop = self.button(controls, 'Kaydı bitir', self.end, primary=True)
        self.mark_button=self.button(controls,'İşaret ekle',self.add_mark)
        self.mark_list=ttk.Label(self.surface,text='',wraplength=480)
        self.play = self.button(controls, 'Dinle', self.listen)
        self.live_button = ttk.Checkbutton(self.surface, text='Canlı metin önizlemesi (isteğe bağlı)',
                                           variable=self.live, command=self.show_preview)
        self.live_button.pack(anchor='w', pady=(3, 0))
        self.preview = ttk.Frame(self.surface)
        ttk.Label(self.preview, textvariable=self.preview_status, wraplength=400).pack(anchor='w')
        self.preview_text = tk.Text(self.preview, width=32, height=3, wrap='word', state='disabled')
        self.preview_text.pack(fill='x')
        self.window.redraw_waveform = self.draw
        w.bind('<Destroy>', self.destroyed, add='+')
        self.draw()
        self.choice.focus_set()
        events=self.events
        def find_devices():
            try: events.put((microphones(),None))
            except Exception as exc: events.put(([],str(exc)))
        threading.Thread(target=find_devices, daemon=True).start()
        self.timer = w.after(50, self.poll_devices)

    def button(self, parent, text, command, primary=False):
        # Use the same button treatment as the rest of the workspace.
        parent.configure(bg=DARK[WHITE] if getattr(self.app, 'dark', False) else WHITE)
        if hasattr(self.app, 'button'):
            return self.app.button(parent, text, command, primary=primary)
        return ttk.Button(parent, text=text, command=command)

    def draw(self, event=None):
        dark = getattr(self.app, 'dark', False)
        colors = DARK if dark else {}
        surface, ink, muted, border = (colors.get(color, color) for color in (WHITE, INK, MUTED, LINE))
        self.window.configure(background=surface)
        if self.embedded:
            self.window.configure(highlightbackground=border)
        for part in (self.surface, self.heading.master, self.status_label.master, self.choice.master):
            part.configure(background=surface)
        self.heading.configure(bg=surface, fg=ink)
        self.clock.configure(bg=surface, fg=ink)
        recording_color = '#ffad96' if dark else '#a53a26'
        active = self.session is not None and self.session.stop_at is None and self.seconds > 0
        self.status_label.configure(bg=surface, fg=recording_color if active else muted)
        self.level_label.configure(bg=surface, fg=muted)
        self.active_mic.configure(bg=surface, fg=ink)
        self.wave_legend.configure(bg=surface,fg=muted)
        self.wave_legend.master.configure(bg=surface)
        if self.signal_canvas.winfo_ismapped():
            self.draw_signal()
        if self.meter_canvas.winfo_ismapped():
            self.draw_live_meter()
        if self.waterfall_canvas.winfo_ismapped():
            self.draw_waterfall()
        canvas = self.canvas
        canvas.configure(bg=colors.get(PAPER,PAPER))
        canvas.delete('all')
        width, height = canvas.winfo_width(), canvas.winfo_height()
        plot_height = max(1, height-17)
        mid = plot_height/2
        accent, quiet, clipped = ('#91b5fa', '#557ab0', '#ffb681') if dark else (ACCENT, '#a8c0e6', '#a7512c')
        grid='#35475b' if dark else '#d6e0ed'
        for y in (plot_height*.25,plot_height*.5,plot_height*.75):
            canvas.create_line(0,y,width,y,fill=border if y==mid else grid,dash=() if y==mid else (2,4))
        for x,second in timeline_ticks(self.seconds,width):
            if 0<=x<=width:
                canvas.create_line(x,0,x,plot_height+3,fill=grid)
                if second%2==0 and 28<x<width-28:
                    canvas.create_text(x,height-6,text=stamp(second)[:8],fill=muted,font=(self.app.family,8))
        if not self.levels:
            canvas.create_text(width/2,mid,text='Mikrofon PCM verisi bekleniyor',
                               fill=muted,font=(self.app.family,9))
            return
        stroke=max(1,int(width/(METER_HZ*METER_SECONDS)*.64))
        for x,peak,rms,near_limit in plot_bars(width,plot_height,self.levels,self.linear_wave.get()):
            canvas.create_line(x,mid-max(.5,peak),x,mid+max(.5,peak),
                               fill=clipped if near_limit else quiet,width=stroke,capstyle=tk.ROUND,tags='audio')
            if rms>=1:
                canvas.create_line(x,mid-rms,x,mid+rms,fill=accent,width=stroke,capstyle=tk.ROUND,tags='audio')
        for x,row in visible_capture_marks(self.capture_marks,self.seconds,width,METER_SECONDS):
            canvas.create_line(x,0,x,plot_height,fill='#e5ad57',width=2)
            canvas.create_polygon(x-4,0,x+4,0,x,7,fill='#e5ad57')
        canvas.create_line(width-1, 0, width-1, plot_height, fill=accent)

    def draw_live_meter(self,event=None):
        draw_meter(self.meter_canvas,self.levels,getattr(self.app,'dark',False))

    def draw_waterfall(self,event=None):
        draw_waterfall(self.waterfall_canvas,self.spectrum_history,getattr(self.app,'dark',False))

    def toggle_spectrum(self):
        if self.spectrum_enabled.get() and self.session is not None:
            self.signal_canvas.pack(fill='x',pady=(0,4),before=self.choice.master)
            self.draw_signal()
        else:
            self.signal_canvas.pack_forget()

    def toggle_waterfall(self):
        if self.waterfall_enabled.get() and self.session is not None:
            self.waterfall_canvas.pack(fill='x',pady=(0,4),before=self.choice.master)
            self.draw_waterfall()
        else:
            self.waterfall_canvas.pack_forget()

    def draw_signal(self, event=None):
        canvas = self.signal_canvas
        dark = getattr(self.app, 'dark', False)
        bg, ink, accent = ('#17212b','#c9d5e5','#91b5fa') if dark else ('#f4f6f9','#425572','#2158b4')
        canvas.configure(bg=bg)
        canvas.delete('all')
        width, height = max(1,canvas.winfo_width()), max(1,canvas.winfo_height())
        if not self.spectrum:
            canvas.create_text(width/2,height/2,text='Frekans spektrumu hazırlanıyor…',fill=ink,
                               font=(self.app.family,8))
            return
        step=width/len(BAND_LABELS)
        bottom=max(1,height-15)
        for i,(label,level) in enumerate(zip(BAND_LABELS,self.spectrum)):
            x=(i+.5)*step
            top=bottom-max(1,(bottom-3)*max(0,min(1,(level+90)/90)))
            canvas.create_rectangle(x-step*.29,top,x+step*.29,bottom,fill=accent,outline='')
            canvas.create_text(x,height-7,text=label,fill=ink,font=(self.app.family,8))

    def poll_devices(self):
        self.timer = None
        try:
            self.devices, error = self.events.get_nowait()
        except queue.Empty:
            self.timer = self.window.after(50, self.poll_devices)
            return
        if not self.devices:
            self.status.set(error or 'Mikrofon bulunamadı.')
            return
        self.choice.configure(state='readonly', values=[name for name, _ in self.devices])
        self.choice.current(0)
        self.start.configure(state='normal')
        self.test_button.configure(state='normal')
        self.status.set('Hazır')

    def show_preview(self):
        if self.live.get():
            self.preview.pack(fill='x', pady=(3, 0))
        else:
            self.preview.pack_forget()

    def draw_test_meter(self):
        draw_meter(self.test_meter,self.test_levels,getattr(self.app,'dark',False))

    def start_test(self):
        if self.test_cancel is not None:
            self.test_cancel.set()
            self.test_button.configure(state='disabled')
            return
        if self.app.job or self.app.recording_session is not None or self.choice.current()<0:
            return
        device=self.devices[self.choice.current()][1]
        self.app.stop_player()
        self.test_cancel=threading.Event()
        self.test_levels=[]
        self.test_hint.configure(text='8 saniye normal sesinizle konuşun. Ses dosyası oluşturulmaz.')
        self.test_meter.pack(fill='x',before=self.choice.master)
        self.test_hint.pack(fill='x',before=self.choice.master)
        self.start.configure(state='disabled')
        self.choice.configure(state='disabled')
        self.test_button.configure(text='Testi durdur')
        self.status.set('Mikrofon testi · kayıt yapılmıyor')
        threading.Thread(target=mic_test_worker,
            args=(device,self.test_cancel,self.test_events),
            daemon=True).start()
        self.test_timer=self.window.after(100,self.poll_test)

    def poll_test(self):
        self.test_timer=None
        while True:
            try:
                kind,value=self.test_events.get_nowait()
            except queue.Empty:
                break
            if kind=='meter':
                seconds,self.test_levels,quality=value
                self.draw_test_meter()
                self.status.set(f'Mikrofon testi · {seconds:.1f} sn')
                self.test_hint.configure(text=calibration_hint(quality))
            elif kind=='result':
                self.test_hint.configure(text=f"RMS {value['rms_dbfs']:.1f} · Tepe {value['peak_dbfs']:.1f} dBFS\n"+calibration_hint(value))
                self.status.set('Mikrofon testi tamamlandı')
            elif kind=='error':
                self.test_hint.configure(text=value)
                self.status.set('Mikrofon testi başarısız')
            elif kind=='done':
                if self.test_cancel.is_set():
                    self.status.set('Mikrofon testi durduruldu')
                self.test_cancel=None
                self.choice.configure(state='readonly')
                self.start.configure(state='normal')
                self.test_button.configure(text='Mikrofon testi',state='normal')
                return
        self.test_timer=self.window.after(100,self.poll_test)

    def add_mark(self):
        recording=self.session
        if recording is None or recording.stop_at is not None or recording.preview is None:
            return
        seconds,_=recording.preview.meter_snapshot()
        if seconds<=0:
            return
        note=simpledialog.askstring('Kayıt işareti','Önemli an için kısa not (1–160 karakter):',
                  initialvalue=f'İşaret {len(self.capture_marks)+1}',parent=self.window)
        if note is None or self.session is not recording or recording.stop_at is not None:
            return
        try:
            self.capture_marks=add_capture_mark(recording.path,seconds,note)
            self.mark_list.configure(text=f'{len(self.capture_marks)} işaret · {stamp(seconds)} · {note.strip()}')
            self.draw()
        except (OSError,ValueError) as error:
            messagebox.showwarning('Kayıt işareti',str(error),parent=self.window)

    def begin(self):
        if self.app.job or self.app.recording_session is not None or self.test_cancel is not None or self.session is not None or self.choice.current() < 0:
            return
        try:
            device = self.devices[self.choice.current()][1]
            self.session = Recording(self.app.home, device, live=self.live.get(),
                                     language=LANGUAGES.get(self.app.language.get(), 'auto'))
        except (OSError, ValueError) as exc:
            messagebox.showerror('Mikrofon', str(exc), parent=self.window)
            return
        self.app.recording_session = self.session
        self.preview_deadline = None
        self.meter_deadline = None
        self.quality = None
        self.quality_button.pack_forget()
        self.test_meter.pack_forget()
        self.test_hint.pack_forget()
        self.test_button.pack_forget()
        self.app.stop_player()
        self.saved = None
        self.capture_marks=[]
        self.mark_list.configure(text='Önemli anları kayıt sırasında işaretleyin.')
        self.mark_list.pack(fill='x',before=self.choice.master)
        if self.playback_view is not None:
            self.playback_view.destroy()
            self.playback_view = None
        self.levels.clear()
        self.spectrum = ()
        self.spectrum_history=[]
        self.meter_canvas.pack(fill='x',pady=(0,3),before=self.choice.master)
        self.spectrum_button.pack(anchor='w',before=self.choice.master)
        self.waterfall_button.pack(anchor='w',before=self.choice.master)
        self.toggle_spectrum()
        self.toggle_waterfall()
        self.seconds = 0
        self.elapsed.set('00:00:00')
        self.level.set('')
        self.draw()
        self.preview_text.configure(state='normal')
        self.preview_text.delete('1.0', 'end')
        self.preview_text.configure(state='disabled')
        self.preview_status.set('Yerel önizleme hazırlanıyor…')
        self.status.set('Mikrofon açılıyor…')
        self.choice.configure(state='disabled')
        self.choice.pack_forget()
        self.active_mic.configure(text=self.choice.get())
        self.active_mic.pack(side='left', fill='x', expand=True)
        self.live_button.configure(state='disabled')
        self.close_button.configure(state='disabled')
        self.live_button.pack_forget()
        self.close_button.pack_forget()
        self.start.pack_forget()
        self.play.pack_forget()
        self.stop.configure(state='normal')
        self.stop.pack(side='right', padx=(5, 0))
        self.mark_button.pack(side='right',padx=4)
        self.mark_button.configure(state='normal')
        self.timer = self.window.after(80, self.tick)

    def update_preview(self, preview):
        for _ in range(30):
            try:
                event = preview.events.get_nowait()
            except queue.Empty:
                return
            kind = event.get('kind')
            if kind == 'ready':
                self.preview_status.set('Canlı önizleme · geçici metin')
            elif kind == 'gap':
                self.preview_status.set('Önizleme bazı bölümleri atladı. Kayıt sürüyor.')
            elif kind == 'error':
                self.preview_status.set('Önizleme kullanılamıyor. Kayıt sürüyor.')
            elif kind == 'text':
                start = event.get('start', 0)
                self.preview_text.configure(state='normal')
                self.preview_text.insert('end', f'[{stamp(start)[:8]}] {event.get("text", "")}\n')
                if int(self.preview_text.index('end-1c').split('.')[0]) > 150:
                    self.preview_text.delete('1.0', '30.0')
                self.preview_text.see('end')
                self.preview_text.configure(state='disabled')

    def tick(self):
        self.timer = None
        recording = self.session
        if recording is None:
            return
        if recording.preview is not None:
            seconds, levels = recording.preview.meter_snapshot()
            if levels != self.levels or seconds != self.seconds:
                self.seconds, self.levels = seconds, levels
                self.elapsed.set(stamp(math.floor(seconds))[:8])
                self.draw()
                if levels:
                    peak, rms = levels[-1]
                    self.level.set(f'RMS {dbfs(rms):.0f} · Tepe {dbfs(peak):.0f} dBFS · {signal_status(peak,rms)}')
            if hasattr(recording.preview, 'spectrum_snapshot'):
                spectrum=recording.preview.spectrum_snapshot()
                if spectrum != self.spectrum:
                    self.spectrum=spectrum
                    if self.signal_canvas.winfo_ismapped():
                        self.draw_signal()
            if self.waterfall_enabled.get() and hasattr(recording.preview,'spectrum_history_snapshot'):
                history=recording.preview.spectrum_history_snapshot()
                if history!=self.spectrum_history:
                    self.spectrum_history=history
                    self.draw_waterfall()
            if self.live.get():
                self.update_preview(recording.preview)
        if recording.poll() is None:
            if recording.stop_at is None and self.seconds > 0:
                self.status.set('● Kayıt yapılıyor')
            self.timer = self.window.after(80, self.tick)
            return
        preview = recording.preview
        if preview is not None and hasattr(preview, 'input_finished') and not preview.input_finished.is_set():
            now = monotonic()
            if self.meter_deadline is None:
                self.meter_deadline = now + 1
            if now < self.meter_deadline:
                self.status.set('Sinyal ölçümleri tamamlanıyor…')
                self.timer = self.window.after(80, self.tick)
                return
        if self.live.get() and preview is not None and preview.process is not None:
            if not preview.finished.is_set():
                now = monotonic()
                if self.preview_deadline is None:
                    self.preview_deadline = now + 3
                if now < self.preview_deadline:
                    self.status.set('Önizlemenin son bölümü hazırlanıyor…')
                    self.timer = self.window.after(80, self.tick)
                    return
            self.update_preview(preview)
        self.finish(recording)

    def finish(self, recording):
        if recording.preview is not None:
            recording.preview.close()
        if recording.process.stdin:
            recording.process.stdin.close()
        self.session = self.app.recording_session = None
        self.signal_canvas.pack_forget()
        self.spectrum_button.pack_forget()
        self.meter_canvas.pack_forget()
        self.waterfall_button.pack_forget()
        self.waterfall_canvas.pack_forget()
        self.stop.pack_forget()
        self.mark_button.pack_forget()
        self.mark_list.pack_forget()
        self.active_mic.pack_forget()
        self.choice.configure(state='readonly')
        self.choice.pack(side='left', fill='x', expand=True)
        self.start.configure(state='normal')
        self.start.pack(side='right', padx=(5, 0))
        self.test_button.pack(side='right',padx=4)
        self.live_button.configure(state='normal')
        self.live_button.pack(anchor='w', pady=(3, 0), before=self.preview if self.preview.winfo_manager() else None)
        self.close_button.configure(state='normal')
        self.close_button.pack(side='right', before=self.clock)
        if recording.usable():
            self.saved = recording.path
            try:
                publish_capture_marks(self.app.home,recording.path)
            except (OSError,ValueError) as error:
                messagebox.showwarning('Kayıt işaretleri','İşaretler kayıt klasöründe korundu: '+str(error),parent=self.window)
            persisted=self.app.add([recording.path])
            if persisted and mark_capture_queued(recording.path):
                self.status.set('Disk alanı azaldı · kayıt kaydedildi ve kuyruğa eklendi' if getattr(recording,'low_disk',False)
                                else 'Kaydedildi · analiz kuyruğuna eklendi')
            else:
                self.status.set('Ses kaydedildi · kuyruk onayı alınamadı; kurtarma listesinde korunuyor')
            self.level.set('Son 6 saniye')
            self.save_quality(recording)
            self.play.pack(side='right', padx=(5, 0))
            if self.embedded:
                self.close_button.configure(text='Analize dön')
        else:
            self.status.set('Kayıt tamamlanamadı · kurtarma listesine bakın.')
            self.level.set('')
            messagebox.showwarning('Kayıt tamamlanamadı', f'Kayıt klasörü: {recording.path.parent}\nGünlük: {recording.log.name}',
                                   parent=self.window)
        self.draw()

    def save_quality(self, recording):
        preview = recording.preview
        if preview is None or not hasattr(preview, 'quality_snapshot'):
            return
        self.quality = preview.quality_snapshot()
        if not self.quality:
            return
        self.quality_saved = False
        try:
            save(recording.path.parent/'signal-quality.json', self.quality)
            self.quality_saved = True
        except OSError:
            pass  # The original audio and queue remain usable.
        self.quality_button.pack(anchor='w', pady=(3,0))

    def show_quality(self):
        q = self.quality
        if not q:
            return
        detail = (
            f"Ölçülen süre: {stamp(q['measured_seconds'])[:8]}\n"
            f"Ortalama RMS: {q['rms_dbfs']:.2f} dBFS\n"
            f"En yüksek tepe: {q['peak_dbfs']:.2f} dBFS\n"
            f"Çok düşük sinyal pencereleri: %{q['low_signal_percent']:.2f}\n"
            f"Tepe sınıra yakın pencereler: %{q['near_limit_percent']:.2f}\n\n"
            "16 kHz mono önizleme ölçümü; konuşma tespiti veya kesin kırpılma ölçümü değildir.\n"
            + ('PCM akışı sona ulaştı.' if q['meter_complete'] else 'Ölçüm kısmi olabilir.')
            + ('\nYerel rapor: signal-quality.json' if self.quality_saved else '\nRapor dosyası kaydedilemedi.')
        )
        messagebox.showinfo('Kayıt sinyal raporu', detail, parent=self.window)

    def listen(self):
        if self.saved is not None:
            if self.playback_view is None and hasattr(self.app, 'playback_visual'):
                self.playback_view = self.app.playback_visual.attach(self.surface)
            self.app.play(self.saved)

    def end(self):
        if self.session is not None:
            self.stop.configure(state='disabled')
            self.mark_button.configure(state='disabled')
            self.status.set('Kaydediliyor…')
            self.session.stop()
            self.draw()

    def close(self):
        if self.session is None:
            self.window.destroy()
            if self.embedded and hasattr(self.app, 'restore_analysis_controls'):
                self.app.restore_analysis_controls()

    def destroyed(self, event):
        if event.widget is not self.window:
            return
        if self.test_cancel is not None:
            self.test_cancel.set()
        if self.test_timer is not None:
            self.window.after_cancel(self.test_timer)
            self.test_timer=None
        if self.timer is not None:
            self.window.after_cancel(self.timer)
            self.timer = None
        # The bound redraw method otherwise keeps the panel/Tk widgets in a cycle.
        if hasattr(self.window, 'redraw_waveform'):
            del self.window.redraw_waveform
        self.playback_view = None
        if self.session is not None:
            self.session.stop()
        if self.embedded:
            self.app.recorder_panel = None


def open_recorder(app, parent=None):
    if app.job:
        return None
    existing = getattr(app, 'recorder_panel', None)
    if parent is not None and existing is not None:
        existing.focus_set()
        return existing
    panel = RecorderPanel(app, parent).window
    if parent is not None:
        app.recorder_panel = panel
    return panel


def open_capture_recovery(app):
    """Explicit recovery; incomplete files remain on disk and are never overwritten."""
    if app.job or app.recording_session is not None:
        messagebox.showinfo('Kayıt kurtarma','Önce mevcut işlemi tamamlayın.',parent=app.root)
        return None
    pending=capture_pending(app.home)
    if not pending:
        messagebox.showinfo('Kayıt kurtarma','Bekleyen kayıt bulunamadı.',parent=app.root)
        return None
    win=tk.Toplevel(app.root)
    win.title('SonaLore · Kayıt kurtarma')
    win.transient(app.root)
    win.geometry('600x330')
    body=ttk.Frame(win,padding=12)
    body.pack(fill='both',expand=True)
    ttk.Label(body,text='Kuyruğa eklenemeyen mikrofon kayıtları',font=(app.family,13,'bold')).pack(anchor='w')
    ttk.Label(body,text='Özgün ses dosyaları korunur. FLAC başlığı tamamlanmış kayıtlar kuyruğa eklenebilir; ses bütünlüğü analiz sırasında ayrıca kontrol edilir.',wraplength=550).pack(anchor='w',pady=6)
    items=ttk.Treeview(body,columns=('record','state'),show='headings',selectmode='browse',height=6)
    items.heading('record',text='Kayıt klasörü')
    items.heading('state',text='Durum')
    items.column('record',width=235)
    items.column('state',width=220)
    for index,(path,ready) in enumerate(pending):
        items.insert('','end',iid=str(index),values=(path.parent.name,'Başlık tamamlanmış' if ready else 'Eksik / tamamlanmamış'))
    items.pack(fill='both',expand=True)
    detail=tk.StringVar(master=win,value='Bir kayıt seçin.')
    ttk.Label(body,textvariable=detail,wraplength=550).pack(anchor='w',pady=6)
    actions=ttk.Frame(body); actions.pack(fill='x')
    def selected():
        ids=items.selection()
        return pending[int(ids[0])][0] if ids else None
    def choose(event=None):
        path=selected()
        ready=path is not None and dict(capture_pending(app.home)).get(path,False)
        detail.set(str(path.parent) if path is not None else 'Bir kayıt seçin.')
        recover.configure(state='normal' if ready else 'disabled')
    def queue_recording():
        path=selected()
        if app.job or app.recording_session is not None or path is None or not dict(capture_pending(app.home)).get(path,False):
            choose()
            return
        try:
            publish_capture_marks(app.home,path)
        except (OSError,ValueError) as error:
            messagebox.showwarning('Kayıt işaretleri','Yerel işaret dosyası korundu: '+str(error),parent=win)
        if not app.add([path]):
            detail.set('Kuyruk kaydedilemedi. Özgün kayıt ve kurtarma işareti korunuyor.')
            return
        if not mark_capture_queued(path):
            detail.set('Kayıt kuyrukta; kurtarma işareti temizlenemedi.')
            return
        items.delete(*items.selection())
        choose()
        app.status.set('Kurtarılan kayıt analiz kuyruğuna eklendi.')
    recover=ttk.Button(actions,text='Kuyruğa ekle',style='WorkspacePrimary.TButton',command=queue_recording,state='disabled')
    recover.pack(side='left')
    def folder():
        path=selected()
        if path is None: return
        try:
            import os,sys,subprocess
            if sys.platform=='win32': os.startfile(path.parent)
            else: subprocess.Popen(['xdg-open',str(path.parent)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        except OSError as exc:
            messagebox.showerror('Kayıt klasörü',str(exc),parent=win)
    ttk.Button(actions,text='Klasörü aç',command=folder).pack(side='left',padx=6)
    ttk.Button(actions,text='Kapat',command=win.destroy).pack(side='right')
    items.bind('<<TreeviewSelect>>',choose)
    win.bind('<Escape>',lambda event:win.destroy())
    win.grab_set()
    return win

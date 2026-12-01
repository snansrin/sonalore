"""Optional output-only effects dialog."""
import tkinter as tk
import queue
import threading
from .effect_preview import preview_worker, preview_interval
from .report import stamp
from tkinter import ttk, simpledialog, messagebox
from .clip_effects import validate_effects, EQ_FREQUENCIES, EQ_PROFILES, DYNAMICS_PROFILES
from .eq_response import draw_eq
from .dynamics_visual import draw_dynamics,profile_description
from .effect_presets import read_presets,add_preset,remove_preset,chain_labels
from .effect_comparison import open_comparison


class EffectsDialog(simpledialog.Dialog):
    def __init__(self,parent,title,*,context=None,lock=None,before_preview=None,initial=None,home=None):
        self.context,self.lock,self.before_preview = context,lock,before_preview
        self.initial=validate_effects(initial)
        self.preset_home=home
        self.events = queue.Queue()
        self.preview_cancel = self.timer = None
        self.comparison=None
        super().__init__(parent,title)

    def body(self,master):
        ttk.Label(master,text='Efektler yalnızca yeni FLAC dosyasına uygulanır.').grid(row=0,columnspan=2,sticky='w')
        self.values = {}
        for i,(key,label) in enumerate([('gain','Kazanç (−24 / +12 dB)'),
                                        ('fade_in','Yumuşak başlangıç (0–5 sn)'),
                                        ('fade_out','Yumuşak bitiş (0–5 sn)')],1):
            ttk.Label(master,text=label).grid(row=i,column=0,sticky='w',pady=3)
            entry = ttk.Entry(master,width=10)
            entry.insert(0,str(self.initial[key]))
            entry.grid(row=i,column=1)
            self.values[key] = entry
        self.peak = tk.BooleanVar(master=self,value=self.initial['peak'])
        self.cleanup = tk.BooleanVar(master=self,value=self.initial['cleanup'])
        ttk.Checkbutton(master,text='Tepe normalizasyonu (−1 dB, en fazla +12 dB)',variable=self.peak).grid(row=4,columnspan=2,sticky='w')
        ttk.Checkbutton(master,text='Konuşma gürültüsü azaltma',variable=self.cleanup).grid(row=5,columnspan=2,sticky='w')
        ttk.Label(master,text='Normalizasyon seçilirse manuel kazanç kullanılmaz.').grid(row=6,columnspan=2,sticky='w')
        equalizer = ttk.LabelFrame(master,text='5 bant ekolayzer · −6…+6 dB',padding=5)
        equalizer.grid(row=7,columnspan=2,sticky='ew',pady=(6,0))
        self.profile = ttk.Combobox(equalizer,values=tuple(EQ_PROFILES),state='readonly',width=22)
        self.profile.set(next((name for name,values in EQ_PROFILES.items() if list(values)==self.initial['eq']),'Düz'))
        self.profile.grid(row=0,columnspan=5,sticky='ew')
        self.profile.bind('<<ComboboxSelected>>',self.select_profile)
        self.eq_entries = []
        self.eq_vars=[]
        for column,frequency in enumerate(EQ_FREQUENCIES):
            ttk.Label(equalizer,text=f'{frequency} Hz').grid(row=1,column=column,padx=2)
            variable=tk.StringVar(master=self,value=str(self.initial['eq'][column]))
            entry = ttk.Spinbox(equalizer,from_=-6,to=6,increment=1,width=6,textvariable=variable)
            self.eq_vars.append(variable)
            entry.grid(row=2,column=column,padx=2,pady=2)
            self.eq_entries.append(entry)
        self.graph_visible=tk.BooleanVar(master=self,value=False)
        ttk.Checkbutton(equalizer,text='Frekans eğrisi (teorik EQ)',variable=self.graph_visible,
                        command=self.toggle_eq_graph).grid(row=3,column=0,columnspan=5,sticky='w')
        self.eq_graph=tk.Canvas(equalizer,height=110,width=360,highlightthickness=0)
        self.eq_graph.bind('<Configure>',self.refresh_eq_graph)
        self.eq_hint=ttk.Label(equalizer,text='16 kHz · yalnız EQ; kompresör ve limiter dahil değil.',wraplength=360)
        for variable in self.eq_vars:
            variable.trace_add('write',self.refresh_eq_graph)
        dynamics = ttk.LabelFrame(master,text='Dinamik ses kontrolü',padding=5)
        dynamics.grid(row=8,columnspan=2,sticky='ew',pady=(6,0))
        self.dynamics = ttk.Combobox(dynamics,values=tuple(DYNAMICS_PROFILES),
                                     state='readonly',width=22)
        self.dynamics.set(self.initial['dynamics'])
        self.dynamics.pack(anchor='w')
        self.limiter = tk.BooleanVar(master=self,value=self.initial['limiter'])
        ttk.Checkbutton(dynamics,text='Limiter (−1,5 dBFS tepe sınırı)',variable=self.limiter).pack(anchor='w')
        self.dynamics_visible=tk.BooleanVar(master=self,value=False)
        ttk.Checkbutton(dynamics,text='Kompresör eğrisi ve parametreler',variable=self.dynamics_visible,
                        command=self.toggle_dynamics).pack(anchor='w')
        self.dynamics_panel=ttk.Frame(dynamics)
        self.dynamics_graph=tk.Canvas(self.dynamics_panel,width=360,height=125,highlightthickness=0)
        self.dynamics_graph.pack(fill='x')
        self.dynamics_details=ttk.Label(self.dynamics_panel,wraplength=360)
        self.dynamics_details.pack(anchor='w')
        ttk.Label(self.dynamics_panel,text='Teorik sert diz eğrisi; gerçek RMS kompresörün zaman tepkisi, yumuşak diz ve son kazanç dahil değil. Sarı çizgi limiter hedefidir.',wraplength=360).pack(anchor='w')
        self.dynamics.bind('<<ComboboxSelected>>',self.refresh_dynamics)
        self.limiter.trace_add('write',self.refresh_dynamics)
        self.dynamics_graph.bind('<Configure>',self.refresh_dynamics)
        if self.context is not None:
            start,end = preview_interval(self.context[1],self.context[2])
            ttk.Label(master,text=f'Örnek: {stamp(start)} – {stamp(end)} · en fazla 10 sn').grid(row=9,columnspan=2,sticky='w',pady=(7,0))
            ttk.Label(master,text='Örnek normalizasyonu ve fade, tam klipten farklı olabilir.',wraplength=420).grid(row=10,columnspan=2,sticky='w')
            controls = ttk.Frame(master)
            controls.grid(row=11,columnspan=2,sticky='w',pady=4)
            self.before_button = ttk.Button(controls,text='Efektsiz dinle',command=lambda:self.preview(False))
            self.after_button = ttk.Button(controls,text='Efektli dinle',command=lambda:self.preview(True))
            self.stop_button = ttk.Button(controls,text='Durdur',command=self.stop_preview,state='disabled')
            for button in (self.before_button,self.after_button,self.stop_button):
                button.pack(side='left',padx=2)
            self.preview_status = ttk.Label(master,text='Önizleme hazır',wraplength=420)
            self.preview_status.grid(row=12,columnspan=2,sticky='w')
            self.preview_metrics=ttk.Label(master,text='Ölçüm: henüz önizleme yapılmadı.',wraplength=420)
            self.preview_metrics.grid(row=13,columnspan=2,sticky='w')
            self.compare_button=ttk.Button(controls,text='A/B grafik',state='disabled',command=self.show_comparison)
            self.compare_button.pack(side='left',padx=2)
            self.bind('<Destroy>',self.destroy_preview,add='+')
        if self.preset_home is not None:
            self.preset_controls(master)
        return self.values['gain']

    def preset_controls(self,master):
        panel=ttk.LabelFrame(master,text='Kişisel efekt profilleri',padding=4)
        panel.grid(row=14,columnspan=2,sticky='ew',pady=(5,0))
        self.preset_choice=ttk.Combobox(panel,state='readonly',width=28)
        self.preset_choice.pack(fill='x')
        row=ttk.Frame(panel); row.pack(fill='x',pady=2)
        ttk.Button(row,text='Yükle',command=self.load_preset).pack(side='left')
        ttk.Button(row,text='Yeni kaydet',command=self.save_preset).pack(side='left',padx=3)
        ttk.Button(row,text='Sil',command=self.delete_preset).pack(side='left')
        ttk.Button(row,text='Zinciri göster',command=self.show_chain).pack(side='right')
        self.preset_status=ttk.Label(panel,text='',wraplength=380)
        self.preset_status.pack(anchor='w')
        self.refresh_presets()

    def refresh_presets(self,selected=''):
        try:
            self.presets=read_presets(self.preset_home)
            self.preset_status.configure(text=f'{len(self.presets)} yerel profil')
        except (OSError,ValueError,TypeError) as error:
            self.presets={}
            self.preset_status.configure(text=str(error))
        self.preset_choice.configure(values=sorted(self.presets,key=str.casefold))
        self.preset_choice.set(selected if selected in self.presets else '')

    def load_preset(self):
        name=self.preset_choice.get()
        if name not in self.presets:
            return
        try:
            options=read_presets(self.preset_home).get(name)
            if options is None or options!=self.presets[name]:
                raise ValueError('Profil değişti. Yeniden seçin.')
        except (OSError,ValueError,TypeError) as error:
            self.refresh_presets()
            messagebox.showwarning('Efekt profili',str(error),parent=self)
            return
        for key,entry in self.values.items():
            entry.delete(0,'end'); entry.insert(0,str(options[key]))
        for entry,gain in zip(self.eq_entries,options['eq']):
            entry.set(str(gain))
        self.profile.set(next((n for n,v in EQ_PROFILES.items() if list(v)==options['eq']),'Özel'))
        self.peak.set(options['peak'])
        self.cleanup.set(options['cleanup'])
        self.dynamics.set(options['dynamics'])
        self.limiter.set(options['limiter'])
        self.refresh_eq_graph()
        self.refresh_dynamics()
        self.preset_status.configure(text='Profil ayarlara yüklendi; henüz ses işlenmedi.')

    def save_preset(self):
        if not self.validate():
            return
        name=simpledialog.askstring('Yeni efekt profili','Profil adı:',parent=self)
        if name is None:
            return
        try:
            add_preset(self.preset_home,name,self.options)
            self.refresh_presets(name.strip())
        except (OSError,ValueError,TypeError) as error:
            messagebox.showwarning('Efekt profili',str(error),parent=self)

    def delete_preset(self):
        name=self.preset_choice.get()
        if name not in self.presets:
            return
        if messagebox.askyesno('Efekt profili',f'{name} adlı ayar profili silinsin mi? Ses dosyaları etkilenmez.',parent=self):
            try:
                remove_preset(self.preset_home,name,self.presets[name])
                self.refresh_presets()
            except (OSError,ValueError,TypeError) as error:
                messagebox.showwarning('Efekt profili',str(error),parent=self)
                self.refresh_presets()

    def show_chain(self):
        if self.validate():
            labels=chain_labels(self.options)
            messagebox.showinfo('Sabit efekt sırası','\n'.join(f'{i+1}. {label} · '+('Etkin' if active else 'Kapalı') for i,(label,active) in enumerate(labels))+'\n\nSıra sabittir; kaynak ses değiştirilmez.',parent=self)

    def toggle_dynamics(self):
        if self.dynamics_visible.get():
            self.dynamics_panel.pack(fill='x',pady=3)
            self.refresh_dynamics()
        else:
            self.dynamics_panel.pack_forget()

    def refresh_dynamics(self,*args):
        if self.dynamics_visible.get():
            profile=self.dynamics.get()
            self.dynamics_details.configure(text=profile_description(profile,self.limiter.get()))
            draw_dynamics(self.dynamics_graph,profile,self.limiter.get())

    def toggle_eq_graph(self):
        if self.graph_visible.get():
            self.eq_graph.grid(row=4,column=0,columnspan=5,sticky='ew',pady=3)
            self.eq_hint.grid(row=5,column=0,columnspan=5,sticky='w')
            self.refresh_eq_graph()
        else:
            self.eq_graph.grid_remove()
            self.eq_hint.grid_remove()

    def refresh_eq_graph(self,*args):
        if not self.graph_visible.get():
            return
        try:
            gains=[float(entry.get().replace(',','.')) for entry in self.eq_entries]
        except ValueError:
            gains=[]
        draw_eq(self.eq_graph,gains)

    def select_profile(self,event=None):
        if self.profile.get() not in EQ_PROFILES:
            return
        for entry,gain in zip(self.eq_entries,EQ_PROFILES[self.profile.get()]):
            entry.set(str(gain))

    def validate(self):
        try:
            values = {key:float(entry.get().replace(',','.')) for key,entry in self.values.items()}
            eq = [float(entry.get().replace(',','.')) for entry in self.eq_entries]
            self.options = validate_effects(dict(values,peak=self.peak.get(),cleanup=self.cleanup.get(),eq=eq,
                                                 dynamics=self.dynamics.get(),limiter=self.limiter.get()))
            return True
        except ValueError as error:
            messagebox.showwarning('Ses efektleri',str(error),parent=self)
            return False

    def show_comparison(self):
        if self.comparison is None or self.preview_cancel is not None:
            return
        try:
            window=open_comparison(self,self.comparison)
            self.wait_window(window)
        finally:
            if self.winfo_exists():
                self.grab_set()

    def preview(self,processed):
        if self.preview_cancel is not None or (processed and not self.validate()):
            return
        if not self.lock.acquire(blocking=False):
            self.preview_status.configure(text='Önceki önizleme temizleniyor.')
            return
        try:
            if self.before_preview:
                self.before_preview()
            self.preview_cancel = threading.Event()
            self.before_button.configure(state='disabled')
            self.after_button.configure(state='disabled')
            self.stop_button.configure(state='normal')
            self.preview_status.configure(text='Örnek hazırlanıyor…')
            self.preview_metrics.configure(text='Yeni örnek ölçülüyor…')
            self.compare_button.configure(state='disabled')
            if processed:
                self.comparison=None
            threading.Thread(target=preview_worker,
                             args=(self.context,self.options if processed else None,
                                   self.preview_cancel,self.events,self.lock),daemon=True).start()
        except BaseException:
            self.lock.release()
            self.preview_cancel = None
            raise
        self.timer = self.after(80,self.poll_preview)

    def poll_preview(self):
        self.timer = None
        while True:
            try:
                kind,value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == 'done':
                if not self.preview_status.cget('text').startswith('Önizleme hatası'):
                    self.preview_status.configure(text='Önizleme tamamlandı')
                self.preview_cancel = None
                self.before_button.configure(state='normal')
                self.after_button.configure(state='normal')
                self.stop_button.configure(state='disabled')
                self.compare_button.configure(state='normal' if self.comparison is not None else 'disabled')
                return
            if kind=='comparison':
                self.comparison=value
            elif kind=='metrics':
                processed,before,after=value
                text=f"Kaynak · RMS {before['rms_dbfs']:.1f} · Tepe {before['peak_dbfs']:.1f} dBFS"
                if processed:
                    text+=f"\nSon efektli örnek · RMS {after['rms_dbfs']:.1f} · Tepe {after['peak_dbfs']:.1f} dBFS"
                self.preview_metrics.configure(text=text)
            else:
                self.preview_status.configure(text=('Önizleme hatası: ' if kind=='error' else '')+value)
                if kind=='error' and self.preview_metrics.cget('text')=='Yeni örnek ölçülüyor…':
                    self.preview_metrics.configure(text='Ölçüm tamamlanamadı.')
        self.timer = self.after(80,self.poll_preview)

    def stop_preview(self):
        if self.preview_cancel is not None:
            self.preview_cancel.set()
            self.preview_status.configure(text='Önizleme durduruluyor…')

    def destroy_preview(self,event):
        if event.widget is self:
            if self.preview_cancel is not None:
                self.preview_cancel.set()
            if self.timer is not None:
                self.after_cancel(self.timer)
                self.timer = None

    def apply(self):
        self.result = self.options

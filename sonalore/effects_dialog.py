"""Optional output-only effects dialog."""
import tkinter as tk
from tkinter import ttk, simpledialog, messagebox
from .clip_effects import validate_effects


class EffectsDialog(simpledialog.Dialog):
    def body(self,master):
        ttk.Label(master,text='Efektler yalnızca yeni FLAC dosyasına uygulanır.').grid(row=0,columnspan=2,sticky='w')
        self.values = {}
        for i,(key,label) in enumerate([('gain','Kazanç (−24 / +12 dB)'),
                                        ('fade_in','Yumuşak başlangıç (0–5 sn)'),
                                        ('fade_out','Yumuşak bitiş (0–5 sn)')],1):
            ttk.Label(master,text=label).grid(row=i,column=0,sticky='w',pady=3)
            entry = ttk.Entry(master,width=10)
            entry.insert(0,'0')
            entry.grid(row=i,column=1)
            self.values[key] = entry
        self.peak = tk.BooleanVar(master=self,value=False)
        self.cleanup = tk.BooleanVar(master=self,value=False)
        ttk.Checkbutton(master,text='Tepe normalizasyonu (−1 dB, en fazla +12 dB)',variable=self.peak).grid(row=4,columnspan=2,sticky='w')
        ttk.Checkbutton(master,text='Konuşma gürültüsü azaltma',variable=self.cleanup).grid(row=5,columnspan=2,sticky='w')
        ttk.Label(master,text='Normalizasyon seçilirse manuel kazanç kullanılmaz.').grid(row=6,columnspan=2,sticky='w')
        return self.values['gain']

    def validate(self):
        try:
            values = {key:float(entry.get().replace(',','.')) for key,entry in self.values.items()}
            self.options = validate_effects(dict(values,peak=self.peak.get(),cleanup=self.cleanup.get()))
            return True
        except ValueError as error:
            messagebox.showwarning('Ses efektleri',str(error),parent=self)
            return False

    def apply(self):
        self.result = self.options

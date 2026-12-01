"""Native time-marker list; selected action is returned to the playback controller."""
import tkinter as tk
from tkinter import ttk, simpledialog
from .report import stamp


class MarkerDialog(simpledialog.Dialog):
    def __init__(self, parent, rows):
        self.rows = rows
        self.action = 'jump'
        super().__init__(parent, 'Ses zaman işaretleri')

    def body(self, master):
        self.items = tk.Listbox(master, width=52, height=10, exportselection=False)
        scroll = ttk.Scrollbar(master, command=self.items.yview)
        self.items.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.items.pack(fill='both', expand=True)
        for row in self.rows:
            self.items.insert('end', f'{stamp(row["ms"]/1000)} · {row["note"]}')
        if self.rows:
            self.items.selection_set(0)
        self.items.bind('<Double-1>', lambda event: self.ok())
        return self.items

    def buttonbox(self):
        bar = ttk.Frame(self)
        bar.pack(pady=5)
        ttk.Button(bar, text='Konuma git', command=self.ok).pack(side='left', padx=4)
        ttk.Button(bar, text='İşareti sil', command=self.remove).pack(side='left', padx=4)
        ttk.Button(bar, text='Kapat', command=self.cancel).pack(side='left', padx=4)
        self.bind('<Escape>', self.cancel)

    def remove(self):
        self.action = 'remove'
        self.ok()

    def validate(self):
        return bool(self.items.curselection())

    def apply(self):
        self.result = (self.action, self.rows[self.items.curselection()[0]]['ms'])

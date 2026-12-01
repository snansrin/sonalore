"""Native ordered audio-section editor with source-time preview."""
import tkinter as tk
from tkinter import ttk, simpledialog

from .report import stamp


def move_part(parts, index, delta):
    result = list(parts)
    target = index+delta
    if 0 <= index < len(result) and 0 <= target < len(result):
        result[index],result[target] = result[target],result[index]
        return result,target
    return result,index


class PartsDialog(simpledialog.Dialog):
    def __init__(self,parent,parts,preview):
        self.parts = list(parts)
        self.preview = preview
        self.action = 'save'
        super().__init__(parent,'Ses bölümlerini düzenle')

    def body(self,master):
        ttk.Label(master,text='Çıktı sırası yukarıdan aşağıya · orijinal kayıt değişmez.').pack(anchor='w')
        self.table = ttk.Treeview(master,columns=('order','start','end','duration'),show='headings',
                                  selectmode='browse',height=9)
        for key,label,width in [('order','Sıra',55),('start','Başlangıç',105),
                               ('end','Bitiş',105),('duration','Süre',105)]:
            self.table.heading(key,text=label)
            self.table.column(key,width=width,stretch=False)
        self.table.pack(fill='both',expand=True,pady=5)
        controls = ttk.Frame(master)
        controls.pack(fill='x')
        self.up = ttk.Button(controls,text='↑ Yukarı',command=lambda:self.move(-1))
        self.down = ttk.Button(controls,text='↓ Aşağı',command=lambda:self.move(1))
        self.listen = ttk.Button(controls,text='Dinle',command=self.audition)
        self.remove = ttk.Button(controls,text='Sil',command=self.delete)
        for button in (self.up,self.down,self.listen,self.remove):
            button.pack(side='left',padx=2)
        self.total = ttk.Label(master)
        self.total.pack(anchor='w',pady=(5,0))
        self.table.bind('<<TreeviewSelect>>',self.update_buttons)
        self.table.bind('<Double-1>',self.audition)
        self.table.bind('<Delete>',self.delete)
        self.refresh(0)
        return self.table

    def buttonbox(self):
        bar = ttk.Frame(self)
        bar.pack(fill='x',padx=8,pady=8)
        ttk.Button(bar,text='Uygula',command=self.ok).pack(side='left',padx=3)
        ttk.Button(bar,text='Uygula ve aktar',command=self.export).pack(side='left',padx=3)
        ttk.Button(bar,text='Vazgeç',command=self.cancel).pack(side='right',padx=3)
        self.bind('<Escape>',self.cancel)

    def index(self):
        selected = self.table.selection()
        return int(selected[0]) if selected else -1

    def refresh(self,index):
        self.table.delete(*self.table.get_children())
        for i,(a,b) in enumerate(self.parts):
            self.table.insert('','end',iid=str(i),values=(i+1,stamp(a),stamp(b),stamp(b-a)))
        if self.parts:
            ident = str(max(0,min(index,len(self.parts)-1)))
            self.table.selection_set(ident)
            self.table.see(ident)
        self.total.configure(text=f'{len(self.parts)} bölüm · Toplam {stamp(sum(b-a for a,b in self.parts))}')
        self.update_buttons()

    def update_buttons(self,event=None):
        i = self.index()
        for button,enabled in ((self.up,i>0),(self.down,0<=i<len(self.parts)-1),
                               (self.listen,i>=0),(self.remove,i>=0)):
            button.configure(state='normal' if enabled else 'disabled')

    def move(self,delta):
        self.parts,index = move_part(self.parts,self.index(),delta)
        self.refresh(index)

    def delete(self,event=None):
        i = self.index()
        if i>=0:
            self.parts.pop(i)
            self.refresh(i)
        return 'break'

    def audition(self,event=None):
        i = self.index()
        if i>=0:
            self.preview(self.parts[i])
        return 'break'

    def export(self):
        if self.parts:
            self.action = 'export'
            self.ok()

    def apply(self):
        self.result = (self.action,list(self.parts))

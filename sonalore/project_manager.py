"""Searchable local project picker; no files are changed by browsing."""
import tkinter as tk
from tkinter import ttk,simpledialog,messagebox
from datetime import datetime
from .project_catalog import list_projects,filter_projects,reopen_project
from .report import stamp


class ProjectManager(simpledialog.Dialog):
    def __init__(self,parent,home):
        self.home=home
        self.entries,self.skipped,self.limited=list_projects(home)
        super().__init__(parent,'SonaLore · Ses projeleri')

    def body(self,master):
        ttk.Label(master,text='Kayıtlı projeler ve kurtarma taslakları · en son değiştirilen önce').pack(anchor='w')
        self.query=tk.StringVar(master=self)
        search=ttk.Entry(master,textvariable=self.query)
        search.pack(fill='x',pady=5)
        self.table=ttk.Treeview(master,columns=('name','kind','track','duration','date'),show='headings',
                                selectmode='browse',height=12)
        for key,label,width in [('name','Kaynak',230),('kind','Tür',90),('track','İz',40),
                                ('duration','Süre',80),('date','Değişiklik',130)]:
            self.table.heading(key,text=label)
            self.table.column(key,width=width)
        self.table.pack(fill='both',expand=True)
        self.detail=ttk.Label(master,wraplength=570)
        self.detail.pack(anchor='w',pady=4)
        self.status=ttk.Label(master)
        self.status.pack(anchor='w')
        self.table.bind('<<TreeviewSelect>>',self.selected)
        self.table.bind('<Double-1>',lambda event:self.ok())
        search.bind('<KeyRelease>',lambda event:self.refresh())
        self.refresh()
        return search

    def refresh(self):
        self.visible=filter_projects(self.entries,self.query.get())
        self.table.delete(*self.table.get_children())
        for i,row in enumerate(self.visible):
            self.table.insert('','end',iid=str(i),values=(row['name'],
                'Taslak' if row['kind']=='draft' else 'Proje',row['identity'][2]+1,
                stamp(row['duration']),datetime.fromtimestamp(row['mtime']).strftime('%d.%m.%Y %H:%M')))
        self.status.configure(text=f'{len(self.visible)} kayıt · {self.skipped} okunamadı'+
                              (' · tarama sınırı uygulandı' if self.limited else ''))
        self.detail.configure(text='')
        if self.visible:
            self.table.selection_set('0')
            self.selected()

    def selected(self,event=None):
        selection=self.table.selection()
        if selection:
            row=self.visible[int(selection[0])]
            self.detail.configure(text=f'{row["count"]} bölüm · {row["identity"][0]}')

    def validate(self):
        selection=self.table.selection()
        if not selection:
            return False
        try:
            self.choice=reopen_project(self.home,self.visible[int(selection[0])])
            return True
        except (OSError,ValueError,TypeError) as error:
            messagebox.showwarning('Ses projeleri','Kaynak veya proje açılamadı: '+str(error),parent=self)
            return False

    def apply(self):
        self.result=self.choice

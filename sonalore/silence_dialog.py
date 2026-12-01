"""Review low-level intervals before creating an editable clip list."""
from tkinter import ttk, simpledialog, messagebox
from .silence_trim import silence_plan
from .waveform_clip import validate_intervals
from .report import stamp


class SilenceDialog(simpledialog.Dialog):
    def __init__(self,parent,data):
        self.data=data
        self.keep=[]
        super().__init__(parent,'Akıllı sessizlik kırpma')

    def body(self,master):
        ttk.Label(master,text='Yalnız görüntülenen kaynak aralığı incelenir. '
                  'Düşük ses, mutlaka konuşma yok demek değildir.',
                  wraplength=460).grid(row=0,columnspan=2,sticky='w')
        self.fields=[]
        for i,(name,default) in enumerate([('RMS eşik (−70…−25 dBFS)','-45'),
                                           ('En kısa sessizlik (0,5…10 sn)','1'),
                                           ('Kenar payı (0,1…1 sn)','0.2')],1):
            ttk.Label(master,text=name).grid(row=i,column=0,sticky='w',pady=2)
            entry=ttk.Entry(master,width=10)
            entry.insert(0,default)
            entry.grid(row=i,column=1,sticky='w')
            self.fields.append(entry)
        ttk.Button(master,text='Sessiz aralıkları bul',command=self.scan).grid(row=4,columnspan=2,sticky='w',pady=4)
        self.table=ttk.Treeview(master,columns=('start','end','duration'),show='headings',height=8)
        for name,title in [('start','Çıkarılacak başlangıç'),('end','Bitiş'),('duration','Süre')]:
            self.table.heading(name,text=title)
            self.table.column(name,width=140)
        self.table.grid(row=5,columnspan=2,sticky='ew')
        self.status=ttk.Label(master,wraplength=460)
        self.status.grid(row=6,columnspan=2,sticky='w',pady=4)
        for field in self.fields:
            field.bind('<KeyRelease>',self.invalidate)
        self.scan()
        return self.fields[0]

    def invalidate(self,event=None):
        self.keep=[]
        self.table.delete(*self.table.get_children())
        self.status.configure(text='Ayar değişti; yeniden tara.')

    def scan(self):
        self.keep=[]
        self.table.delete(*self.table.get_children())
        try:
            values=[float(field.get().replace(',','.')) for field in self.fields]
            cuts,keep=silence_plan(self.data,*values)
            if not cuts:
                self.status.configure(text='Uygun düşük seviyeli aralık bulunmadı.')
                return
            self.keep=validate_intervals(keep)
        except ValueError as error:
            self.status.configure(text=str(error))
            return
        for a,b in cuts:
            self.table.insert('','end',values=(stamp(a),stamp(b),f'{b-a:.2f} sn'))
        self.status.configure(text=f'{len(cuts)} aralık · çıkarılacak {sum(b-a for a,b in cuts):.2f} sn · '
                                   f'{len(self.keep)} korunacak bölüm.')

    def validate(self):
        previous=list(self.keep)
        self.scan()
        if not self.keep:
            return False
        if self.keep!=previous:
            messagebox.showinfo('Sessizlik kırpma','Yeni sonuçları kontrol edip tekrar onaylayın.',parent=self)
            return False
        return messagebox.askyesno('Sessizlik kırpma',
               'Korunan bölümler düzenleme listesine alınsın mı? Kaynak değişmez.',parent=self)

    def apply(self):
        self.result=list(self.keep)

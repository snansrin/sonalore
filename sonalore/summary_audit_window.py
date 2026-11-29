"""Local human review UI; marks are separate from the original notes."""
import tkinter as tk
from tkinter import ttk,messagebox
from .summary_audit import AuditSession
from .report import LABELS,stamp

LABEL={**LABELS,'main_idea':'Ana fikir'}
VERDICTS={'supported':'Destekleniyor','contradicted':'Çelişiyor','uncertain':'Belirsiz'}


def open_audit(app):
    if app.job or app.recording_session is not None: return None
    if not app.selected:
        messagebox.showinfo('Özet denetimi','Önce arşivden bir rapor seçin.',parent=app.root)
        return None
    try:
        session=AuditSession(app.selected)
    except (OSError,ValueError,TypeError,KeyError) as exc:
        messagebox.showerror('Özet denetimi',str(exc),parent=app.root)
        return None
    if not session.claims:
        messagebox.showinfo('Özet denetimi','Bu raporda incelenecek not bulunamadı.',parent=app.root)
        return None
    window=tk.Toplevel(app.root); window.title('SonaLore · Kaynaklı özet denetimi')
    window.transient(app.root)
    window.geometry(f'{min(820,int(window.winfo_screenwidth()*.9))}x{min(650,int(window.winfo_screenheight()*.85))}')
    frame=ttk.Frame(window,padding=16); frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Özetin doğruluğunu kaynaklarla denetle',font=(app.family,16,'bold')).pack(anchor='w')
    ttk.Label(frame,text='Yalnız insan tarafından verilen değerlendirmeler sayılır. İşaretler asıl notları, görevleri veya ses kaydını değiştirmez.',wraplength=650).pack(anchor='w',pady=5)
    stats=tk.StringVar(master=window); ttk.Label(frame,textvariable=stats,wraplength=650).pack(anchor='w',pady=6)
    current=[0]
    status=tk.StringVar(master=window)
    ttk.Label(frame,textvariable=status,font=(app.family,12,'bold'),wraplength=650).pack(anchor='w')
    claim_view=tk.Text(frame,height=4,wrap='word',padx=7,pady=7)
    claim_view.pack(fill='x',pady=5)
    refs=ttk.Combobox(frame,state='readonly'); refs.pack(fill='x')
    evidence_frame=ttk.Frame(frame); evidence_frame.pack(fill='both',expand=True,pady=5)
    evidence=tk.Text(evidence_frame,height=7,wrap='word',padx=7,pady=7)
    scroll=ttk.Scrollbar(evidence_frame,command=evidence.yview)
    evidence.configure(yscrollcommand=scroll.set)
    scroll.pack(side='right',fill='y'); evidence.pack(fill='both',expand=True)
    decision_error=tk.BooleanVar(master=window)
    flag=ttk.Checkbutton(frame,text='Karar/görev yanlış sunulmuş',variable=decision_error)
    flag.pack(anchor='w')
    controls=ttk.Frame(frame); controls.pack(fill='x',pady=6)
    navigation=ttk.Frame(frame); navigation.pack(fill='x')
    def display(widget,value):
        widget.configure(state='normal'); widget.delete('1.0','end'); widget.insert('1.0',value); widget.configure(state='disabled')
    def selected():
        return session.claims[current[0]]
    def update_evidence(event=None):
        claim=selected(); index=refs.current()
        if not 0<=index<len(claim['refs']):
            display(evidence,'Geçerli kaynak yok. Bu bir doğruluk garantisi değildir.')
            open_button.configure(state='disabled'); return
        ident=claim['refs'][index]
        row=session.source[ident]
        display(evidence,f"{ident} · {stamp(row['start'])} · {row.get('speaker','UNKNOWN')}\n\n{row.get('text','')}")
        open_button.configure(state='normal' if ident in app.citations else 'disabled')
    def refresh():
        claim=selected(); m=session.metrics()
        stats.set(f"{m['reviewed_claims']}/{m['total_claims']} incelendi · {m['supported']} destekli · {m['contradicted']} çelişkili · {m['uncertain']} belirsiz · {m['decision_errors']} karar/görev hatası")
        previous=session.verdicts.get(claim['id'],{})
        verdict=VERDICTS.get(previous.get('verdict'),'Henüz incelenmedi')
        status.set(f"{current[0]+1}/{len(session.claims)} · {LABEL.get(claim['category'],claim['category'])} · {verdict}")
        text=(claim['title']+'\n' if claim['title'] else '')+claim['text']
        if claim['category']=='actions':
            text+=f"\nSorumlu: {claim['owner'] or 'Belirtilmedi'} · Tarih: {claim['due'] or 'Belirtilmedi'}"
        if claim['invalid_references']: text+='\nUYARI: Eksik veya geçersiz kaynak bağlantısı.'
        display(claim_view,text)
        refs.configure(values=tuple(claim['refs'])); refs.set('')
        if claim['refs']: refs.current(0)
        decision_error.set(previous.get('decision_error',False))
        flag.configure(state='normal' if claim['category'] in ('decisions','actions') else 'disabled')
        previous_button.configure(state='normal' if current[0]>0 else 'disabled')
        next_button.configure(state='normal' if current[0]+1<len(session.claims) else 'disabled')
        update_evidence()
    def step(delta):
        current[0]=max(0,min(len(session.claims)-1,current[0]+delta)); refresh()
    def pending():
        candidates=list(range(current[0]+1,len(session.claims)))+list(range(0,current[0]+1))
        index=next((i for i in candidates if session.claims[i]['id'] not in session.verdicts),None)
        if index is None:
            messagebox.showinfo('Özet denetimi','Tüm notlar işaretlendi.',parent=window); refresh(); return
        current[0]=index; refresh()
    def mark(verdict):
        try:
            session.mark(selected()['id'],verdict,decision_error.get())
        except (OSError,ValueError,TypeError,KeyError) as exc:
            messagebox.showerror('Özet denetimi',str(exc),parent=window); return
        refresh()
    def inspect():
        index=refs.current()
        if not 0<=index<len(selected()['refs']): return
        ident=selected()['refs'][index]
        if app.selected!=session.directory or ident not in app.citations: return
        window.destroy(); app.open_citation(ident)
    for verdict,label in VERDICTS.items():
        ttk.Button(controls,text=label,command=lambda v=verdict:mark(v)).pack(side='left',padx=(0,5))
    open_button=ttk.Button(controls,text='Kaynağı aç / dinle',command=inspect)
    open_button.pack(side='right')
    previous_button=ttk.Button(navigation,text='‹ Önceki',command=lambda:step(-1))
    previous_button.pack(side='left')
    next_button=ttk.Button(navigation,text='Sonraki ›',command=lambda:step(1))
    next_button.pack(side='left',padx=4)
    ttk.Button(navigation,text='Sonraki incelenmemiş',command=pending).pack(side='left',padx=4)
    ttk.Button(navigation,text='Kapat',command=window.destroy).pack(side='right')
    refs.bind('<<ComboboxSelected>>',update_evidence)
    window.grab_set(); refresh()
    return window

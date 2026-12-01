"""Native source-first workspace; no web runtime or extra GUI packages."""
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from .workspace_index import snapshot
from .archive import report_index
from .knowledge_graph import open_graph
from .related_memory_window import open_related_memory
from .decision_history_window import open_decision_history
from .task_board import change_board_status
from .task_board_window import open_task_board
from .ui_theme import WHITE, INK, SELECT, DARK


def toolbar_columns(width,scale=1.0):
    logical=width/max(1.0,scale)
    return 2 if logical<650 else 4

NAV = [('home','Ana sayfa'),('records','Kayıtlar'),('memory','Hafıza'),
       ('graph','Bilgi ağı'),('tasks','Görevler'),('people','Kişiler'),('projects','Projeler')]
DESCRIPTIONS = {
    'home': 'Son kayıtlar ve arşiv özeti.',
    'memory': 'Transkript, karar ve görev adaylarını kaynaklarıyla ara.',
    'graph': 'Arama sonuçlarındaki ortak sözcükleri incele; bunlar doğrulanmış ilişkiler değildir.',
    'tasks': 'Kayıtlar arası görev adayları. Durum düzenleme için ilgili kaydı aç.',
    'people': 'Kayıt içi konuşmacı etiketleri; kayıtlar arası kimlik eşleştirilmez.',
    'projects': 'Kaynaklı proje notları; otomatik çıkarılan adayları doğrula.',
}


def compact_navigation(width, scale=1.0):
    """Use logical pixels so navigation remains usable at high DPI."""
    return width < 1040 * max(1.0, scale)


METRICS = (('records','Kayıtlar'), ('segments','Konuşma bölümü'),
           ('decisions','Karar adayı'), ('tasks','Görev adayı'))


class Workspace:
    def __init__(self, app):
        self.app=app
        self.root=app.root
        self.view='records'
        self.cancel=None
        self.timer=None
        self.generation=0
        self.results=[]
        self.events=queue.Queue()
        self.rail=ttk.Frame(self.root,padding=(8,3),style='WorkspaceRail.TFrame')
        self.rail.pack(side='top',fill='x',before=app.workspace_panes)
        self.nav={}
        self.rail_title=ttk.Label(self.rail,text='STUDIO',style='WorkspaceRail.TLabel',font=(app.family,9,'bold'))
        self.rail_title.pack(anchor='w',padx=10,pady=(4,8))
        for key,label in NAV:
            button=ttk.Button(self.rail,text=label,style='WorkspaceNav.TButton',takefocus=True,command=lambda v=key:self.switch(v))
            button.pack(fill='x',pady=2)
            self.nav[key]=button
        ttk.Separator(self.rail).pack(fill='x',pady=12)
        ttk.Button(self.rail,text='Depolama',style='WorkspaceNav.TButton',command=app.show_storage).pack(fill='x',pady=2)
        self.local=ttk.Label(self.rail,text='Veriler bu cihazda',style='WorkspaceRail.TLabel',font=(app.family,9))
        self.local.pack(anchor='w',pady=(12,0))
        self.panel=ttk.Frame(self.root,padding=16)
        self.heading=ttk.Label(self.panel,font=(app.family,23,'bold'))
        self.heading.pack(anchor='w')
        self.subtitle=ttk.Label(self.panel,wraplength=680)
        self.subtitle.pack(anchor='w',pady=(3,12))
        self.metric_strip=ttk.Frame(self.panel)
        self.metric_strip.pack(fill='x',pady=(0,12))
        self.metric_values={}
        self.metric_tiles=[]
        for i,(key,label) in enumerate(METRICS):
            self.metric_strip.columnconfigure(i,weight=1,uniform='metrics')
            tile=ttk.Frame(self.metric_strip,style=f'WorkspaceMetric.{key}.TFrame',padding=(14,10))
            tile.grid(row=0,column=i,sticky='nsew',padx=3,pady=2)
            self.metric_tiles.append(tile)
            value=tk.StringVar(master=self.root,value='—')
            self.metric_values[key]=value
            ttk.Label(tile,textvariable=value,style=f'WorkspaceMetricValue.{key}.TLabel',font=(app.family,22,'bold')).pack(anchor='w')
            ttk.Label(tile,text=label,style=f'WorkspaceMetricCaption.{key}.TLabel',font=(app.family,10)).pack(anchor='w')
        self.home_strip=ttk.Frame(self.panel,padding=(0,2))
        self.home_summary=tk.StringVar(master=self.root,value='')
        self.home_summary_label=ttk.Label(self.home_strip,textvariable=self.home_summary,wraplength=750,style='WorkspaceMuted.TLabel')
        self.home_summary_label.pack(anchor='w')
        self.shortcuts=ttk.Frame(self.home_strip); self.shortcuts.pack(fill='x',pady=4)
        self.new_record=ttk.Button(self.shortcuts,text='Yeni ses kaydı',style='WorkspacePrimary.TButton',command=lambda:self.record_action(self.app.record_meeting))
        self.add_media=ttk.Button(self.shortcuts,text='Dosya ekle',command=lambda:self.record_action(self.app.add_files))
        self.task_menu=ttk.Menubutton(self.shortcuts,text='Görevler')
        task_choices=tk.Menu(self.task_menu,tearoff=False)
        for label in ('Gecikmiş','Bugün','Yaklaşan','Tümü'):
            task_choices.add_command(label=label,command=lambda state=label:self.open_task_filter(state))
        self.task_menu.configure(menu=task_choices)
        self.tools_menu=ttk.Menubutton(self.shortcuts,text='Hafıza ve araçlar')
        tools=tk.Menu(self.tools_menu,tearoff=False)
        tools.add_command(label='Karar geçmişi',command=self.show_decision_history)
        tools.add_command(label='Anlamsal hafıza',command=self.open_semantic)
        tools.add_separator()
        tools.add_command(label='Yerel AI kaynakları',command=self.app.show_ai_resources)
        tools.add_command(label='Performans ve benchmark',command=self.app.show_performance)
        tools.add_command(label='Depolama ve modeller',command=self.app.show_storage)
        self.tools_menu.configure(menu=tools)
        self.home_buttons=(self.new_record,self.add_media,self.task_menu,self.tools_menu)
        self.toolbar_mode=None
        self.arrange_home(4)
        self.home_mode=tk.StringVar(master=self.root,value='Son kayıtlar')
        self.home_data={}
        self.home_rows=[]
        self.home_choice=ttk.Combobox(self.home_strip,textvariable=self.home_mode,state='readonly',values=('Son kayıtlar','Görev gündemi','Karar adayları','İşaretli konuşmalar'),width=24)
        self.home_choice.pack(anchor='w',pady=(0,4))
        self.home_choice.bind('<<ComboboxSelected>>',lambda _:self.display_home())
        searchbar=self.searchbar=ttk.Frame(self.panel); searchbar.pack(fill='x',pady=(0,6))
        ttk.Label(searchbar,text='Arşivde ara',style='WorkspaceMuted.TLabel').pack(side='top',anchor='w',pady=(0,4))
        search_controls=ttk.Frame(searchbar); search_controls.pack(fill='x')
        self.query=tk.StringVar(master=self.root)
        self.entry=ttk.Entry(search_controls,textvariable=self.query)
        self.entry.pack(side='left',fill='x',expand=True)
        self.entry.bind('<Return>',lambda _:self.run())
        ttk.Button(search_controls,text='Ara',command=self.run).pack(side='left',padx=5)
        ttk.Button(search_controls,text='Temizle',command=self.clear_search).pack(side='left')
        self.semantic_button=ttk.Button(search_controls,text='Anlamsal arama',command=self.open_semantic)
        self.semantic_button.pack(side='left',padx=(5,0))
        self.task_filter=tk.StringVar(master=self.root,value='Tümü')
        self.task_filter_control=ttk.Combobox(search_controls,textvariable=self.task_filter,
                                               values=('Tümü','Açık','Devam ediyor','Tamamlandı','Gecikmiş','Bugün','Yaklaşan','Tarihsiz'),
                                               state='readonly',width=14)
        self.task_filter_control.bind('<<ComboboxSelected>>',lambda _:self.run())
        self.board_button=ttk.Button(search_controls,text='Pano / takvim',command=self.show_task_board,state='disabled')
        self.result_total=0
        self.result_heading=ttk.Label(self.panel,text='Son kayıtlar',font=(app.family,12,'bold'))
        self.result_heading.pack(anchor='w',pady=(0,5))
        split=ttk.Panedwindow(self.panel,orient='vertical'); split.pack(fill='both',expand=True)
        self.split=split
        top=ttk.Frame(split); split.add(top,weight=3)
        self.table=ttk.Treeview(top,columns=('record','time','kind','content'),show='headings',selectmode='browse')
        for key,label,width in [('record','Kayıt',140),('time','Zaman',80),('kind','Tür',140),('content','İçerik',350)]:
            self.table.heading(key,text=label); self.table.column(key,width=width,minwidth=50,stretch=key=='content')
        scroll=ttk.Scrollbar(top,command=self.table.yview); self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y')
        horizontal=ttk.Scrollbar(top,orient='horizontal',command=self.table.xview)
        self.table.configure(xscrollcommand=horizontal.set)
        horizontal.pack(side='bottom',fill='x')
        self.table.pack(fill='both',expand=True)
        bottom=ttk.Frame(split,padding=(0,8)); split.add(bottom,weight=2)
        ttk.Label(bottom,text='Kaynak ve ayrıntılar',font=(app.family,12,'bold')).pack(anchor='w')
        detail_frame=ttk.Frame(bottom); detail_frame.pack(fill='both',expand=True,pady=5)
        self.detail=tk.Text(detail_frame,height=4,wrap='word',state='disabled',font=(app.family,11),
                            relief='flat',padx=12,pady=10,highlightthickness=0,
                            bg=DARK[WHITE] if app.dark else WHITE, fg=DARK[INK] if app.dark else INK,
                            selectbackground=DARK[SELECT] if app.dark else SELECT)
        detail_scroll=ttk.Scrollbar(detail_frame,command=self.detail.yview)
        self.detail.configure(yscrollcommand=detail_scroll.set)
        detail_scroll.pack(side='right',fill='y')
        self.detail.pack(fill='both',expand=True)
        controls=ttk.Frame(bottom); controls.pack(fill='x')
        self.source=ttk.Button(controls,text='Kaynağı aç / dinle',style='WorkspacePrimary.TButton',command=self.jump,state='disabled')
        self.source.pack(side='right')
        self.actions=ttk.Menubutton(controls,text='Kaynak araçları')
        self.action_menu=tk.Menu(self.actions,tearoff=False)
        self.action_menu.add_command(label='Görev durumunu düzenle',command=lambda:self.jump(tasks=True),state='disabled')
        self.action_menu.add_command(label='Sonuçların bilgi ağı',command=self.show_graph,state='disabled')
        self.action_menu.add_command(label='Diğer kayıtlarla karşılaştır',command=self.show_related,state='disabled')
        self.action_menu.add_separator()
        self.action_menu.add_command(label='Karar geçmişi',command=self.show_decision_history)
        self.actions.configure(menu=self.action_menu)
        self.actions.pack(side='left')
        self.status=tk.StringVar(master=self.root,value='')
        ttk.Label(self.panel,textvariable=self.status,style='WorkspaceMuted.TLabel',wraplength=650).pack(anchor='w',pady=(5,0))
        self.completed_query=''
        self.panel.bind('<Configure>',self.resize_panel,add='+')
        self.table.bind('<<TreeviewSelect>>',self.select)
        self.table.bind('<Double-1>',lambda _:self.jump())
        self.table.bind('<Return>',lambda _:self.jump())
        self.root.bind('<Control-k>',self.focus_search,add='+')
        self.root.bind('<Destroy>',self.destroyed,add='+')
        self.root.bind('<Configure>',self.resize,add='+')
        self.resize_mode=None
        self.paint_nav()

    def resize(self,event):
        if event.widget is not self.root: return
        compact=compact_navigation(event.width,self.root.winfo_fpixels('1i')/96)
        if compact==self.resize_mode: return
        self.resize_mode=compact
        self.rail.pack_forget()
        target=self.app.workspace_panes if self.view=='records' else self.panel
        self.rail.pack(side='top',fill='x',before=target)
        widgets=self.rail.winfo_children()
        for widget in widgets:
            widget.pack_forget()
            widget.grid_forget()
        visible=[w for w in widgets if not isinstance(w,ttk.Separator) and w not in (self.rail_title,self.local)]
        columns=4 if compact else 8
        for col in range(8):
            self.rail.columnconfigure(col,weight=1 if col<columns else 0,uniform='nav' if col<columns else '')
        for i,widget in enumerate(visible):
            widget.grid(row=i//columns,column=i%columns,sticky='ew',padx=2,pady=1)

    def resize_panel(self,event):
        if event.widget is self.panel:
            width=max(220,event.width-40)
            self.subtitle.configure(wraplength=width)
            self.home_summary_label.configure(wraplength=width)
            self.arrange_home(toolbar_columns(width,self.root.winfo_fpixels('1i')/96))

    def arrange_home(self,columns):
        if columns==self.toolbar_mode:
            return
        self.toolbar_mode=columns
        for frame,widgets in ((self.metric_strip,self.metric_tiles),(self.shortcuts,self.home_buttons)):
            for col in range(4):
                frame.columnconfigure(col,weight=int(col<columns),uniform='home' if col<columns else '')
            for i,widget in enumerate(widgets):
                widget.grid(row=i//columns,column=i%columns,sticky='nsew',padx=3,pady=2)

    def record_action(self,action):
        if self.app.job or self.app.recording_session is not None:
            return
        self.switch('records')
        if self.view=='records':
            action()

    def clear_search(self):
        self.query.set('')
        self.task_filter.set('Tümü')
        self.run()

    def paint_nav(self):
        for key,label in NAV:
            self.nav[key].configure(text=('• ' if key==self.view else '')+label,
                                    style='WorkspaceSelected.TButton' if key==self.view else 'WorkspaceNav.TButton')

    def stop(self):
        if self.cancel: self.cancel.set()
        if self.timer is not None:
            self.root.after_cancel(self.timer); self.timer=None

    def destroyed(self,event):
        if event.widget is self.root:
            self.stop()

    def switch(self,view):
        if view==self.view:
            if view!='records': self.run()
            return
        if self.app.job or self.app.recording_session is not None:
            messagebox.showinfo('Çalışma alanı','Önce mevcut işlemi tamamla.',parent=self.root); return
        self.stop()
        self.view=view; self.paint_nav()
        if view=='records':
            self.panel.pack_forget()
            self.app.workspace_panes.pack(fill='both',expand=True)
            return
        if self.app.player is not None:
            self.app.stop_player()
        self.app.close_recording_player()
        self.app.workspace_panes.pack_forget()
        self.panel.pack(fill='both',expand=True)
        self.heading.configure(text='Bilgi hafızası' if view=='memory' else dict(NAV)[view])
        self.subtitle.configure(text=DESCRIPTIONS[view])
        self.result_heading.configure(text={
            'home':'Son kayıtlar','memory':'Kaynak sonuçları','graph':'Bilgi ağı kaynakları',
            'tasks':'Görev adayları','people':'Kayıt içi konuşmacılar','projects':'Proje adayları',
        }[view])
        if view=='memory':
            self.semantic_button.pack(side='left',padx=(5,0))
        else:
            self.semantic_button.pack_forget()
        if view=='home':
            self.metric_strip.pack(fill='x',pady=(0,4),before=self.searchbar)
            self.home_strip.pack(fill='x',before=self.searchbar)
        else:
            self.metric_strip.pack_forget()
            self.home_strip.pack_forget()
        if view=='tasks':
            self.task_filter_control.pack(side='left',padx=(5,0))
            self.board_button.pack(side='left',padx=4)
        else:
            self.task_filter_control.pack_forget()
            self.board_button.pack_forget()
        self.task_filter.set('Tümü')
        self.query.set('')
        self.run()

    def focus_search(self,event=None):
        self.switch('memory')
        if self.view=='memory': self.entry.focus_set()
        return 'break'

    def open_semantic(self):
        self.app.show_memory()

    def run(self):
        if self.view=='records': return
        self.stop(); self.generation+=1; generation=self.generation
        cancel=self.cancel=threading.Event()
        self.results=[]; self.table.delete(*self.table.get_children()); self.select()
        self.board_button.configure(state='disabled')
        if self.view=='home':
            self.home_data={}; self.home_rows=[]
            self.home_summary.set('Arşiv hesaplanıyor…')
            self.home_choice.configure(state='disabled')
        for value in self.metric_values.values(): value.set('—')
        self.status.set('Yerel arşiv okunuyor…')
        view,query=self.view,self.query.get()
        self.completed_query=query
        task_status=self.task_filter.get() if view=='tasks' else 'Tümü'
        home, events = self.app.home, self.events
        def worker():
            try: result=snapshot(home,view,query,cancel=cancel,
                                 task_status=None if task_status=='Tümü' else task_status)
            except InterruptedError: return
            except Exception: result=None
            events.put((generation,result))
        threading.Thread(target=worker,daemon=True).start()
        self.timer=self.root.after(100,self.poll)

    def poll(self):
        self.timer=None
        try: generation,result=self.events.get_nowait()
        except queue.Empty:
            self.timer=self.root.after(100,self.poll); return
        if generation!=self.generation:
            self.timer=self.root.after(100,self.poll); return
        if result is None:
            self.status.set('Arşiv okunamadı. Yeniden deneyin.'); return
        self.results=result['hits']; counts=result['counts']
        self.result_total=result['total']
        self.board_button.configure(state='normal' if self.view=='tasks' and self.results else 'disabled')
        for key,value in self.metric_values.items(): value.set(str(counts.get(key,0)))
        if self.view=='home':
            self.home_rows=list(self.results)
            self.home_data=result.get('dashboard',{})
            self.home_summary.set(f"Bekleyen: {counts.get('tasks_pending',0)} · Geciken: {counts.get('tasks_overdue',0)} · Bugün: {counts.get('tasks_today',0)} · Tamamlanan: {counts.get('tasks_completed',0)} · Zaman işaretleri: {counts.get('marks',0)} · Karar incelemeleri: {counts.get('decision_reviews','—')}"+(' · Bazı kaynaklar okunamadı' if self.home_data.get('warnings') else ''))
            self.home_choice.configure(state='readonly')
            self.display_home()
            return
        for i,r in enumerate(self.results):
            kind=r['kind']
            if self.view=='tasks':
                kind=r.get('timing',r.get('status',kind))+' · '+r.get('priority','Normal')
            self.table.insert('','end',iid=str(i),values=(r['title'],r['time'],kind,r['text'][:240]))
        if result['total']:
            self.status.set(f"{len(self.results)} / {result['total']} sonuç · Kaynağı incelemek için bir satır seçin.")
        elif not counts.get('records'):
            self.status.set('Arşiv boş. Kayıtlar bölümünden bir ses veya video ekleyip analiz edin.')
        else:
            self.status.set('Bu görünümde eşleşen kaynak yok. Arama sözcüklerini değiştirin.')
        self.action_menu.entryconfigure(1,state='normal' if self.results else 'disabled')

    def open_task_filter(self,state):
        self.switch('tasks')
        if self.view=='tasks':
            self.task_filter.set(state)
            self.run()

    def display_home(self):
        if self.view!='home':
            return
        mode=self.home_mode.get()
        mapping={'Görev gündemi':'agenda','Karar adayları':'decisions','İşaretli konuşmalar':'marked'}
        self.results=list(self.home_data.get(mapping[mode],[])) if mode in mapping else list(self.home_rows)
        self.table.delete(*self.table.get_children())
        for i,row in enumerate(self.results):
            kind=row.get('timing',row['kind'])
            self.table.insert('','end',iid=str(i),values=(row['title'],row['time'],kind,row['text'][:240]))
        self.result_heading.configure(text=mode)
        self.status.set(f'{len(self.results)} sonuç · '+('Son kayıt araması' if mode=='Son kayıtlar' else 'Arşiv geneli · en fazla 10 sonuç'))
        self.select()

    def current(self):
        selection=self.table.selection()
        if not selection: return None
        index=int(selection[0])
        return self.results[index] if 0<=index<len(self.results) else None

    def select(self,event=None):
        hit=self.current()
        self.detail.configure(state='normal'); self.detail.delete('1.0','end')
        if hit:
            parts=[hit['text'],f"{hit['title']} · {hit['time']} · {hit['speaker']}"]
            if hit.get('status'): parts.append('Durum: '+str(hit['status']))
            if hit.get('priority'): parts.append('Öncelik: '+hit['priority']+' · Kesin teslim: '+str(hit.get('deadline') or 'Belirtilmedi')+' · '+hit.get('timing',''))
            if hit.get('owner') or hit.get('due'): parts.append('Sorumlu: '+str(hit.get('owner') or 'Belirtilmedi')+' · Tarih: '+str(hit.get('due') or 'Belirtilmedi'))
            if hit.get('evidence'): parts.append('Kaynak alıntısı:\n'+hit['evidence'])
            self.detail.insert('1.0','\n\n'.join(parts))
        else:
            self.detail.insert('1.0','Bir satır seçildiğinde kaynak metni, zaman ve varsa görev ayrıntıları burada görünür.')
        self.detail.configure(state='disabled')
        self.source.configure(state='normal' if hit else 'disabled')
        self.action_menu.entryconfigure(0,state='normal' if hit and hit.get('status') else 'disabled')
        self.action_menu.entryconfigure(1,state='normal' if self.results else 'disabled')
        self.action_menu.entryconfigure(2,state='normal' if hit else 'disabled')

    def jump(self,tasks=False):
        hit=self.current()
        if not hit or self.app.job or self.app.recording_session is not None: return
        if hit['directory'] not in report_index(self.app.home):
            messagebox.showinfo('Kaynak','Kayıt artık arşivde değil.',parent=self.root); self.run(); return
        self.switch('records')
        if self.app.in_trash: self.app.toggle_trash()
        self.app.filter.set('')
        self.app.refresh(select=hit['directory'])
        if tasks: self.app.tasks()
        else: self.app.open_citation(hit['ident'])

    def show_decision_history(self):
        if self.app.job or self.app.recording_session is not None:
            return
        def source(row):
            if self.app.job or self.app.recording_session is not None:
                return
            if row['directory'] not in report_index(self.app.home):
                messagebox.showinfo('Kaynak','Kayıt artık arşivde değil.',parent=self.root)
                return
            self.switch('records')
            if self.app.in_trash: self.app.toggle_trash()
            self.app.filter.set('')
            self.app.refresh(select=row['directory'])
            self.app.open_citation(row['ident'])
        open_decision_history(self.root,self.app.home,source)

    def show_related(self):
        hit=self.current()
        if not hit or self.app.job or self.app.recording_session is not None:
            return
        def source(row):
            if self.app.job or self.app.recording_session is not None:
                return
            if row['directory'] not in report_index(self.app.home):
                messagebox.showinfo('Kaynak','Kayıt artık arşivde değil.',parent=self.root)
                return
            self.switch('records')
            if self.app.in_trash: self.app.toggle_trash()
            self.app.filter.set('')
            self.app.refresh(select=row['directory'])
            self.app.open_citation(row['ident'])
        open_related_memory(self.root,self.app.home,hit,source,model=lambda:self.app.llm.get().strip())

    def show_task_board(self):
        if self.view!='tasks' or not self.results or self.app.job or self.app.recording_session is not None:
            return
        def change(row,state):
            if self.app.job or self.app.recording_session is not None:
                raise ValueError('Önce mevcut işlemi tamamlayın.')
            change_board_status(self.app.home,row,state)
            self.run()
        def source(row):
            if self.app.job or self.app.recording_session is not None:
                return
            if row['directory'] not in report_index(self.app.home):
                messagebox.showinfo('Kaynak','Kayıt artık arşivde değil.',parent=self.root)
                return
            self.switch('records')
            if self.app.in_trash: self.app.toggle_trash()
            self.app.filter.set('')
            self.app.refresh(select=row['directory'])
            self.app.open_citation(row['ident'])
        open_task_board(self.root,self.results,change,source,total=self.result_total)

    def show_graph(self):
        if not self.results: return
        def choose(index):
            if 0<=index<len(self.results):
                self.table.selection_set(str(index)); self.table.see(str(index)); self.select()
        open_graph(self.root,self.results,self.completed_query or 'Arşiv',choose,self.app.family,self.app.dark)

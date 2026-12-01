"""Native Kanban and monthly calendar for the current bounded task result set."""
import tkinter as tk
from tkinter import ttk,messagebox
from datetime import date
from .task_board import STATES,board_groups,calendar_groups
from .task_planning import timing

MONTHS=('Ocak','Şubat','Mart','Nisan','Mayıs','Haziran','Temmuz','Ağustos','Eylül','Ekim','Kasım','Aralık')


def open_task_board(parent,rows,change,open_source,*,total):
    rows=[dict(row) for row in rows if row.get('task_key') and row.get('status') in STATES]
    win=tk.Toplevel(parent)
    win.title('SonaLore · Görev panosu ve takvim')
    win.transient(parent)
    win.geometry(f'{min(1040,int(win.winfo_screenwidth()*.9))}x{min(620,int(win.winfo_screenheight()*.85))}')
    body=ttk.Frame(win,padding=10); body.pack(fill='both',expand=True)
    ttk.Label(body,text=f'Mevcut arama: {len(rows)} / {total} görev · daha fazla görev için aramayı daraltın.').pack(anchor='w')
    book=ttk.Notebook(body); book.pack(fill='both',expand=True,pady=6)
    board=ttk.Frame(book,padding=6); book.add(board,text='Kanban')
    cal=ttk.Frame(book,padding=6); book.add(cal,text='Aylık takvim')
    cols={}
    groups={}
    selected=None
    drag=None
    detail=tk.StringVar(master=win,value='Bir görev seçin.')
    cal_rows=[]
    today=date.today()
    year,month=today.year,today.month

    def caption(row):
        return f"{row.get('priority','Normal')} · {row.get('deadline') or 'Tarihsiz'} · {row['text'][:100]}"

    def describe(row):
        nonlocal selected
        selected=row
        detail.set(f"{row['title']} · {row['time']} · {row['text'][:240]}")

    def refresh_board():
        nonlocal groups
        groups=board_groups(rows)
        for state,(heading,items) in cols.items():
            heading.configure(text=f'{state} ({len(groups[state])})')
            items.delete(0,'end')
            for row in groups[state]:
                items.insert('end',caption(row))

    def choose(state,event=None):
        items=cols[state][1]
        indexes=items.curselection()
        if indexes:
            describe(groups[state][indexes[0]])
            for other,(_,widget) in cols.items():
                if other!=state:
                    widget.selection_clear(0,'end')

    def press(state,event):
        nonlocal drag
        widget=cols[state][1]
        index=widget.nearest(event.y)
        bounds=widget.bbox(index)
        drag=None
        if bounds and index<len(groups[state]) and bounds[1]<=event.y<bounds[1]+bounds[3]:
            drag=(groups[state][index],event.x_root,event.y_root)

    def move(row,state):
        if row is None or state==row['status']:
            return
        try:
            change(row,state)
        except (OSError,ValueError,KeyError,TypeError) as error:
            messagebox.showwarning('Görev panosu',str(error),parent=win)
            return
        row['status']=state
        row['timing']=timing(row,state)
        refresh_board()
        refresh_calendar()
        describe(row)

    def release(event):
        nonlocal drag
        start=drag
        drag=None
        if start is None or abs(event.x_root-start[1])+abs(event.y_root-start[2])<8:
            return
        for state,(_,widget) in cols.items():
            if (widget.winfo_rootx()<=event.x_root<widget.winfo_rootx()+widget.winfo_width()
                    and widget.winfo_rooty()<=event.y_root<widget.winfo_rooty()+widget.winfo_height()):
                move(start[0],state)
                break

    for i,state in enumerate(STATES):
        board.columnconfigure(i,weight=1,uniform='board')
        lane=ttk.Frame(board,padding=4); lane.grid(row=0,column=i,sticky='nsew')
        heading=ttk.Label(lane,font=('TkDefaultFont',11,'bold')); heading.pack(anchor='w')
        items=tk.Listbox(lane,width=28,height=14,exportselection=False)
        scroll=ttk.Scrollbar(lane,command=items.yview)
        items.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y'); items.pack(fill='both',expand=True)
        cols[state]=(heading,items)
        items.bind('<<ListboxSelect>>',lambda event,s=state:choose(s,event))
        items.bind('<ButtonPress-1>',lambda event,s=state:press(s,event))
        items.bind('<ButtonRelease-1>',release)
        items.bind('<Double-1>',lambda event:source())
    board.rowconfigure(0,weight=1)
    actions=ttk.Frame(board); actions.grid(row=1,column=0,columnspan=3,sticky='w',pady=5)
    ttk.Label(actions,text='Seçilen görevi taşı:').pack(side='left')
    for state in STATES:
        ttk.Button(actions,text=state,command=lambda s=state:move(selected,s)).pack(side='left',padx=2)

    nav=ttk.Frame(cal); nav.pack(fill='x')
    month_label=ttk.Label(nav,font=('TkDefaultFont',12,'bold')); month_label.pack(side='left',padx=5)
    def shift(delta):
        nonlocal year,month
        index=year*12+month-1+delta
        y,m=divmod(index,12)
        if 1<=y<=9999:
            year,month=y,m+1
            refresh_calendar()
    ttk.Button(nav,text='‹',width=3,command=lambda:shift(-1)).pack(side='right')
    ttk.Button(nav,text='›',width=3,command=lambda:shift(1)).pack(side='right')
    grid=ttk.Frame(cal); grid.pack(fill='x',pady=5)
    cal_items=tk.Listbox(cal,height=7,exportselection=False); cal_items.pack(fill='both',expand=True)
    def choose_day(items):
        nonlocal cal_rows,selected
        cal_rows=items
        selected=None
        detail.set('Bir görev seçin.')
        cal_items.delete(0,'end')
        for row in items:
            cal_items.insert('end',caption(row))
    def refresh_calendar():
        month_label.configure(text=f'{MONTHS[month-1]} {year}')
        for child in grid.winfo_children():
            child.destroy()
        weeks,days=calendar_groups(rows,year,month)
        for col,day in enumerate(('Pzt','Sal','Çar','Per','Cum','Cmt','Paz')):
            grid.columnconfigure(col,weight=1,uniform='day')
            ttk.Label(grid,text=day,anchor='center').grid(row=0,column=col,sticky='ew')
        for line,week in enumerate(weeks,1):
            for col,day in enumerate(week):
                if day:
                    items=days.get(day,[])
                    ttk.Button(grid,text=f'{day}'+(f' · {len(items)}' if items else ''),
                        command=lambda items=items:choose_day(items)).grid(row=line,column=col,sticky='ew',padx=1,pady=1)
        choose_day([])
    def cal_select(event=None):
        if cal_items.curselection():
            describe(cal_rows[cal_items.curselection()[0]])
    cal_items.bind('<<ListboxSelect>>',cal_select)
    cal_items.bind('<Double-1>',lambda event:source())
    def source():
        if selected is not None:
            row=selected
            win.destroy()
            open_source(row)
    ttk.Label(body,textvariable=detail,wraplength=800).pack(anchor='w')
    footer=ttk.Frame(body); footer.pack(fill='x',pady=4)
    ttk.Button(footer,text='Kaynağı aç',command=source).pack(side='left')
    ttk.Button(footer,text='Kapat',command=win.destroy).pack(side='right')
    refresh_board()
    refresh_calendar()
    win.bind('<Escape>',lambda event:win.destroy())
    win.grab_set()

"""A source-linked graph of current archive search results, not inferred facts."""
import math
import tkinter as tk
from tkinter import ttk
from .memory import terms

STOP={'bir','bunu','olan','olarak','için','daha','sonra','önce','kadar','göre','şekilde',
      'burada','orada','diğer','bütün','şimdi','değil','evet','yani','bence','about','with',
      'that','this','from','have','were','will','what','when','then','they','their','would'}


def graph_data(hits,limit=6):
    grouped={}
    for index,hit in enumerate(hits):
        path=hit['directory']
        if path not in grouped:
            if len(grouped)>=limit: continue
            grouped[path]=dict(title=hit['title'],indices=[],terms=set(),text=hit['text'])
        g=grouped[path]
        g['indices'].append(index)
        g['terms'].update(t for t in terms(hit['text']) if len(t)>=4 and t not in STOP)
    nodes=list(grouped.values())
    edges=[]
    for i in range(len(nodes)):
        for j in range(i+1,len(nodes)):
            shared=nodes[i]['terms'] & nodes[j]['terms']
            if shared:
                similarity=len(shared)/max(1,len(nodes[i]['terms'] | nodes[j]['terms']))
                edges.append(dict(a=i,b=j,terms=sorted(shared)[:4],score=similarity))
    edges.sort(key=lambda x:(-x['score'],x['a'],x['b']))
    return nodes,edges[:6]


def open_graph(parent,hits,query,choose,family,dark=False):
    nodes,edges=graph_data(hits)
    if not nodes: return None
    previous_grab=parent.grab_current()
    w=tk.Toplevel(parent); w.title('SonaLore · Görsel bilgi ağı'); w.transient(parent)
    w.geometry(f'{min(850,int(w.winfo_screenwidth()*.9))}x{min(650,int(w.winfo_screenheight()*.88))}')
    frame=ttk.Frame(w,padding=16); frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Görsel bilgi ağı',font=(family,19,'bold')).pack(anchor='w')
    ttk.Label(frame,text='Arama sonuçlarındaki kayıtlar ve ortak sözcükler. Kesikli çizgiler anlam veya neden-sonuç kanıtı değildir.',wraplength=700).pack(anchor='w',pady=(4,8))
    canvas=tk.Canvas(frame,bg='#121a26' if dark else '#f5f7fb',highlightthickness=0,height=350)
    canvas.pack(fill='both',expand=True)
    detail=tk.StringVar(master=w,value='Bir kayıt düğümünü seçerek kaynak bölümünü incele.')
    ttk.Label(frame,textvariable=detail,wraplength=700,justify='left').pack(anchor='w',pady=8)
    selected=[None]
    open_button=ttk.Button(frame,text='Kaynağı seç',state='disabled')
    open_button.pack(anchor='e')
    bg='#233851' if dark else '#ffffff'; ink='#eaf0f6' if dark else '#17212b'; line='#8297b3' if dark else '#99acc5'
    def close(event=None):
        w.destroy()
        if previous_grab is not None and previous_grab.winfo_exists(): previous_grab.grab_set()
    def activate(i):
        selected[0]=i
        node=nodes[i]
        shared=sorted({word for edge in edges if i in (edge['a'],edge['b']) for word in edge['terms']})
        detail.set(node['title']+' · '+str(len(node['indices']))+' kaynak bölüm\n'+node['text']+
                   ('\nOrtak sözcükler: '+', '.join(shared) if shared else ''))
        open_button.configure(state='normal')
        draw()
    def go():
        if selected[0] is not None:
            index=nodes[selected[0]]['indices'][0]
            close(); choose(index)
    open_button.configure(command=go)
    def draw(event=None):
        canvas.delete('all')
        width=max(300,canvas.winfo_width()); height=max(230,canvas.winfo_height())
        cx,cy=width/2,height/2
        rx,ry=max(60,width/2-105),max(50,height/2-52)
        positions=[]
        for i in range(len(nodes)):
            angle=-math.pi/2+2*math.pi*i/len(nodes)
            positions.append((cx+rx*math.cos(angle),cy+ry*math.sin(angle)))
        for edge in edges:
            a,b=positions[edge['a']],positions[edge['b']]
            canvas.create_line(*a,*b,fill=line,width=1,dash=(4,3))
        for x,y in positions:
            canvas.create_line(cx,cy,x,y,fill=line,width=2)
        canvas.create_rectangle(cx-77,cy-29,cx+77,cy+29,fill='#2158b4',outline='')
        canvas.create_text(cx,cy,text=query[:54],width=143,fill='white',font=(family,10,'bold'))
        for i,(x,y) in enumerate(positions):
            tag=f'node{i}'; node=nodes[i]
            canvas.create_rectangle(x-85,y-28,x+85,y+28,fill=bg,outline='#3475d1' if selected[0]==i else line,width=3 if selected[0]==i else 1,tags=(tag,))
            canvas.create_text(x,y-7,text=node['title'][:36],width=155,fill=ink,font=(family,10,'bold'),tags=(tag,))
            canvas.create_text(x,y+15,text=f'{len(node["indices"])} bölüm',fill=ink,font=(family,9),tags=(tag,))
            canvas.tag_bind(tag,'<Button-1>',lambda _,n=i:activate(n))
    canvas.bind('<Configure>',draw)
    w.protocol('WM_DELETE_WINDOW',close); w.bind('<Escape>',close); w.grab_set()
    return w

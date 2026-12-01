"""Bounded live recording meter geometry and native canvas rendering."""
from .signal_meter import BAND_LABELS, dbfs

HISTORY_SECONDS=12
SPECTRUM_HZ=5
HISTORY_FRAMES=HISTORY_SECONDS*SPECTRUM_HZ


def meter_values(levels):
    if not levels:
        return None
    peak,rms=levels[-1]
    return dict(peak=dbfs(peak),rms=dbfs(rms),
                hold=dbfs(max(p for p,r in levels)),near_limit=peak>=.98)


def waterfall_cells(history):
    """Right-aligned frequency history in normalized coordinates."""
    history=list(history)[-HISTORY_FRAMES:]
    result=[]
    for i,bands in enumerate(history):
        if len(bands)!=len(BAND_LABELS):
            continue
        x=(HISTORY_FRAMES-len(history)+i)/HISTORY_FRAMES
        for j,value in enumerate(bands):
            strength=max(0,min(1,(value+90)/90))
            result.append((x,j,strength))
    return result


def heat_color(strength,dark):
    low=(23,33,43) if dark else (238,243,249)
    high=(80,190,158) if dark else (28,101,156)
    return '#'+''.join(f'{round(a+(b-a)*strength):02x}' for a,b in zip(low,high))


def draw_meter(canvas,levels,dark):
    bg,ink,line=('#17212b','#dce3ec','#344359') if dark else ('#f4f6f9','#425572','#d5dde8')
    canvas.configure(bg=bg)
    canvas.delete('all')
    width,height=max(1,canvas.winfo_width()),max(1,canvas.winfo_height())
    values=meter_values(levels)
    if values is None:
        canvas.create_text(width/2,height/2,text='PCM sinyali bekleniyor…',fill=ink)
        return
    left,right=40,max(41,width-12)
    def x(db):
        return left+(right-left)*max(0,min(1,(db+60)/60))
    for i,key in enumerate(('rms','peak')):
        y=7+i*15
        canvas.create_text(5,y+5,text=key.upper(),fill=ink,anchor='w')
        canvas.create_rectangle(left,y,right,y+10,fill=line,outline='')
        if values[key]>-60:
            canvas.create_rectangle(left,y,x(values[key]),y+10,
                fill='#db8b65' if values[key]>=-1 else '#60a987' if i==0 else '#85a9dc',outline='')
    canvas.create_line(x(values['hold']),21,x(values['hold']),34,fill='#e5ad57',width=2)
    for db in (-60,-40,-20,-10,0):
        canvas.create_text(x(db),height-6,text=str(db),fill=ink,font=('TkDefaultFont',8))


def draw_waterfall(canvas,history,dark):
    bg,ink=('#17212b','#dce3ec') if dark else ('#f4f6f9','#425572')
    canvas.configure(bg=bg)
    canvas.delete('all')
    width,height=max(1,canvas.winfo_width()),max(1,canvas.winfo_height())
    left,right=60,max(61,width-8)
    top,bottom=4,max(5,height-15)
    step=(bottom-top)/len(BAND_LABELS)
    for j,label in enumerate(BAND_LABELS):
        y=bottom-(j+.5)*step
        canvas.create_text(left-4,y,text=label,fill=ink,anchor='e',font=('TkDefaultFont',8))
    for x,j,strength in waterfall_cells(history):
        px=left+x*(right-left)
        y=bottom-(j+1)*step
        canvas.create_rectangle(px,y,px+(right-left)/HISTORY_FRAMES+.5,y+step,
                                fill=heat_color(strength,dark),outline='')
    canvas.create_text(left,height-6,text='−12 sn',fill=ink,anchor='w',font=('TkDefaultFont',8))
    canvas.create_text(right,height-6,text='Şimdi',fill=ink,anchor='e',font=('TkDefaultFont',8))

"""Source waveform levels; not a measurement of the playback device."""
import math

from .signal_meter import dbfs


def level_at(data, position):
    if not data or not math.isfinite(position):
        return None
    start,end = data['start'],data['end']
    peaks,rms = data.get('peaks',()),data.get('rms',())
    if not (start <= position < end and len(peaks)==len(rms) and peaks):
        return None
    i = min(len(peaks)-1,int((position-start)/(end-start)*len(peaks)))
    return dbfs(peaks[i]),dbfs(rms[i]),(end-start)/len(peaks)


def draw_levels(canvas,data,position,dark):
    levels = level_at(data,position)
    width,height = max(1,canvas.winfo_width()),max(1,canvas.winfo_height())
    key = (levels,width,height,dark)
    if getattr(canvas,'_levels_key',None)==key:
        return
    canvas._levels_key = key
    canvas.delete('all')
    bg,ink,track = ('#17212b','#cbd5e1','#344359') if dark else ('#f4f6f9','#334155','#dce3ec')
    canvas.configure(bg=bg)
    if levels is None:
        canvas.create_text(5,12,text='Kaynak seviyesi · veri bekleniyor',fill=ink,anchor='w')
        return
    peak,rms,seconds = levels
    left,right = 48,max(49,width-90)
    for row,(name,value) in enumerate((('Tepe',peak),('RMS',rms))):
        y=3+row*16
        canvas.create_text(4,y+6,text=name,fill=ink,anchor='w')
        canvas.create_rectangle(left,y,right,y+12,fill=track,outline='')
        x=left+(right-left)*max(0,min(1,(value+60)/60))
        color='#d69b37' if value>=-3 else '#50a789'
        canvas.create_rectangle(left,y,x,y+12,fill=color,outline='')
        canvas.create_text(right+5,y+6,text=f'{value:.1f} dBFS',fill=ink,anchor='w')
    canvas.create_text(4,42,text=f'Kaynak PCM · {seconds:.2f} sn pencere · yaklaşık konum',
                       fill=ink,anchor='w',font=('TkDefaultFont',8))

"""Native ordered audio-section editor with source-time preview."""
import tkinter as tk
import queue
import threading
import time
from .sequence_preview import sequence_preview_worker, sequence_options
from .effects_dialog import EffectsDialog
from .part_waveforms import load_part_peaks, visible_peaks, reorder_part
from tkinter import ttk, simpledialog, messagebox
from .part_history import PartHistory, split_part, replace_part, sequence_layout, trim_edge

from .report import stamp


def move_part(parts, index, delta):
    result = list(parts)
    target = index+delta
    if 0 <= index < len(result) and 0 <= target < len(result):
        result[index],result[target] = result[target],result[index]
        return result,target
    return result,index


class PartsDialog(simpledialog.Dialog):
    def __init__(self,parent,parts,preview,*,source_context=None,preview_lock=None,before_preview=None,draft=None,autosave=None,home=None):
        self.preset_home=home
        self.history = PartHistory(parts)
        self.parts = list(self.history.current)
        self.preview = preview
        self.action = 'save'
        self.source_context=source_context
        self.peak_cache={}
        self.peak_cancel=threading.Event()
        self.peak_timer=None
        self.drag=None
        self.trim_drag=None
        self.timeline_zoom=1
        self.preview_lock=preview_lock
        self.before_preview=before_preview
        self.sequence_cancel=None
        self.sequence_timer=None
        self.sequence_clock=None
        self.sequence_position=0.
        self.sequence_events=queue.Queue()
        self.sequence_effects=draft['effects'] if draft is not None else None
        self.sequence_crossfade=draft['crossfade'] if draft is not None else 0
        self.autosave=autosave
        self.rendered_duration=None
        super().__init__(parent,'Ses bölümlerini düzenle')

    def body(self,master):
        ttk.Label(master,text='Çıktı sırası yukarıdan aşağıya · orijinal kayıt değişmez.').pack(anchor='w')
        toolbar=ttk.Frame(master)
        toolbar.pack(fill='x')
        ttk.Label(toolbar,text='Kenar: kırp · orta: sırala').pack(side='left')
        self.zoom_label=ttk.Label(toolbar,text='1×')
        self.zoom_label.pack(side='right',padx=4)
        ttk.Button(toolbar,text='+',width=3,command=lambda:self.zoom_timeline(2)).pack(side='right')
        ttk.Button(toolbar,text='−',width=3,command=lambda:self.zoom_timeline(.5)).pack(side='right')
        ttk.Button(toolbar,text='Sığdır',command=lambda:self.zoom_timeline(0)).pack(side='right')
        self.timeline=tk.Canvas(master,height=90,width=580,bg='#17212b',highlightthickness=0)
        self.timeline.pack(fill='x',pady=(3,0))
        scroll=ttk.Scrollbar(master,orient='horizontal',command=self.timeline.xview)
        scroll.pack(fill='x')
        self.timeline.configure(xscrollcommand=scroll.set)
        self.timeline.bind('<Configure>',lambda event:self.draw_timeline())
        self.timeline.bind('<Button-1>',self.select_timeline)
        self.timeline.bind('<B1-Motion>',self.drag_timeline)
        self.timeline.bind('<ButtonRelease-1>',self.drop_timeline)
        transport=ttk.Frame(master)
        transport.pack(fill='x',pady=3)
        self.sequence_play=ttk.Button(transport,text='▶ Birleşik önizleme',command=self.play_sequence)
        self.sequence_play.pack(side='left')
        self.sequence_stop=ttk.Button(transport,text='■ Durdur',command=self.stop_sequence,state='disabled')
        self.sequence_stop.pack(side='left',padx=4)
        self.effect_button=ttk.Button(transport,text='Efektler / geçiş',command=self.configure_sequence)
        self.effect_button.pack(side='left',padx=4)
        self.sequence_time=ttk.Label(transport,text='00:00')
        self.sequence_time.pack(side='right')
        self.sequence_status=ttk.Label(master,text='Cetvele tıkla: başlangıç · Efektsiz, geçişsiz önizleme.',wraplength=580)
        self.sequence_status.pack(anchor='w')
        self.draft_status=ttk.Label(master,text='Yerel kurtarma taslağı · değişikliklerde otomatik kayıt' if self.autosave else '')
        self.draft_status.pack(anchor='w')
        self.render_progress=ttk.Progressbar(master,maximum=1)
        self.render_progress.pack(fill='x',pady=(0,3))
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
        editing=ttk.Frame(master)
        editing.pack(fill='x',pady=3)
        self.trim=ttk.Button(editing,text='Zamanı düzenle',command=self.trim_part)
        self.split=ttk.Button(editing,text='Böl',command=self.split_selected)
        self.undo_button=ttk.Button(editing,text='↶ Geri al',command=self.undo)
        self.redo_button=ttk.Button(editing,text='↷ İleri al',command=self.redo)
        for button in (self.trim,self.split,self.undo_button,self.redo_button):
            button.pack(side='left',padx=2)
        self.total = ttk.Label(master)
        self.total.pack(anchor='w',pady=(5,0))
        self.table.bind('<<TreeviewSelect>>',self.update_buttons)
        self.table.bind('<Double-1>',self.audition)
        self.table.bind('<Delete>',self.delete)
        self.bind('<Control-z>',self.undo)
        self.bind('<Control-y>',self.redo)
        self.refresh(0)
        if self.sequence_effects is not None:
            self.sequence_status.configure(text='Kurtarılan efekt ayarları · baştan önizleme.')
        if self.source_context is not None:
            self.peak_events=queue.Queue()
            self.bind('<Destroy>',self.close_peaks,add='+')
            threading.Thread(target=load_part_peaks,
                args=(self.source_context,list(self.parts),self.peak_cancel,self.peak_events),
                daemon=True).start()
            self.peak_timer=self.after(80,self.poll_peaks)
        return self.table

    def buttonbox(self):
        bar = ttk.Frame(self)
        bar.pack(fill='x',padx=8,pady=8)
        ttk.Button(bar,text='Uygula',command=self.ok).pack(side='left',padx=3)
        ttk.Button(bar,text='Uygula ve aktar',command=self.export).pack(side='left',padx=3)
        ttk.Button(bar,text='Vazgeç (taslak kalır)' if self.autosave else 'Vazgeç',command=self.cancel).pack(side='right',padx=3)
        self.bind('<Escape>',self.cancel)

    def index(self):
        selected = self.table.selection()
        return int(selected[0]) if selected else -1

    def refresh(self,index):
        self.drag=self.trim_drag=None
        self.rendered_duration=None
        self.sequence_position=min(self.sequence_position,max(0,sum(b-a for a,b in self.parts)-.001))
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
        busy=self.sequence_cancel is not None
        self.sequence_play.configure(state='normal' if self.parts and self.source_context and self.preview_lock and not busy else 'disabled')
        self.sequence_stop.configure(state='normal' if busy else 'disabled')
        self.effect_button.configure(state='normal' if self.parts and not busy else 'disabled')
        for button,enabled in ((self.up,i>0),(self.down,0<=i<len(self.parts)-1),
                               (self.listen,i>=0),(self.remove,i>=0),(self.trim,i>=0),
                               (self.split,i>=0),(self.undo_button,bool(self.history.past)),
                               (self.redo_button,bool(self.history.future))):
            button.configure(state='normal' if enabled and not busy else 'disabled')
        self.draw_timeline()

    def draw_timeline(self):
        if not hasattr(self,'table'):
            return
        canvas=self.timeline
        canvas.delete('all')
        rows=sequence_layout(self.parts)
        if not rows:
            canvas.configure(scrollregion=(0,0,max(1,canvas.winfo_width()),90))
            canvas.create_text(8,25,text='Bölüm yok',fill='#cbd5e1',anchor='w')
            return
        width=self.timeline_width()
        canvas.configure(scrollregion=(0,0,width+16,90))
        total=rows[-1][1]
        selected=self.index()
        for i,(a,b,_,_) in enumerate(rows):
            x1,x2=8+a/total*width,8+b/total*width
            color='#85c4f7' if i==selected else ('#60a987' if i%2 else '#557a9e')
            canvas.create_rectangle(x1,5,x2,67,fill='#223246',outline=color,width=2 if i==selected else 1)
            if x2-x1>22:
                canvas.create_text((x1+x2)/2,15,text=str(i+1),fill='#e2e8f0')
            canvas.create_line(x1,43,x2,43,fill='#415368')
            points=visible_peaks(self.peak_cache,self.parts[i])
            for fraction,peak in points:
                x=x1+fraction*(x2-x1)
                h=peak*21
                canvas.create_line(x,43-h,x,43+h,fill=color)
            if i==selected and x2-x1>=20:
                for x in (x1+2,x2-2):
                    canvas.create_line(x,26,x,62,fill='#e2e8f0',width=3)
            if not points and x2-x1>65:
                canvas.create_text((x1+x2)/2,43,text='Dalga yok',fill='#cbd5e1',font=('TkDefaultFont',8))
        canvas.create_text(8,79,text='0',fill='#cbd5e1',anchor='w')
        canvas.create_text(width+8,79,text=stamp(total),fill='#cbd5e1',anchor='e')
        self.draw_sequence_cursor()

    def configure_sequence(self):
        if self.sequence_cancel is not None:
            return
        crossfade=simpledialog.askfloat('Bölüm geçişleri','Crossfade (0–500 ms)',
                           minvalue=0,maxvalue=500,initialvalue=self.sequence_crossfade,parent=self)
        if crossfade is None:
            return
        effects=EffectsDialog(self,'Birleşik çıktı efektleri',initial=self.sequence_effects,home=self.preset_home).result
        if effects is None:
            return
        self.sequence_effects,self.sequence_crossfade=sequence_options(effects,crossfade)
        self.sequence_position=0.
        self.rendered_duration=None
        self.sequence_status.configure(text='Efektli önizleme · çıktı süresi ayrı ölçülür; baştan dinlenir.')
        self.draw_sequence_cursor()
        self.save_recovery()

    def draw_sequence_cursor(self):
        self.timeline.delete('playhead')
        total=sum(b-a for a,b in self.parts)
        if total and self.sequence_effects is None and not self.sequence_crossfade:
            x=8+min(total,self.sequence_position)/total*self.timeline_width()
            self.timeline.create_line(x,2,x,70,fill='#f5c56b',width=2,tags='playhead')
        duration=self.rendered_duration if self.rendered_duration is not None else (total if self.sequence_effects is None else 0)
        self.sequence_time.configure(text=f'{stamp(self.sequence_position)} / {stamp(duration)}')
        self.render_progress.configure(value=min(1,self.sequence_position/duration) if duration else 0)

    def play_sequence(self):
        if not self.parts or self.sequence_cancel is not None or not self.preview_lock:
            return
        if not self.preview_lock.acquire(blocking=False):
            self.sequence_status.configure(text='Başka bir ses önizlemesi sürüyor.')
            return
        try:
            volume=self.before_preview() if self.before_preview else 80
            if volume is None:
                self.preview_lock.release()
                return
            self.sequence_cancel=threading.Event()
            total=sum(b-a for a,b in self.parts)
            if self.sequence_effects is not None or self.sequence_crossfade or self.sequence_position>=total-.01:
                self.sequence_position=0.
            threading.Thread(target=sequence_preview_worker,
                args=(self.source_context,list(self.parts),self.sequence_position,volume,
                      self.sequence_cancel,self.sequence_events,self.preview_lock),
                kwargs=dict(effects=self.sequence_effects,crossfade=self.sequence_crossfade),daemon=True).start()
        except BaseException:
            self.sequence_cancel=None
            self.preview_lock.release()
            raise
        self.sequence_status.configure(text='Önizleme hazırlanıyor…')
        self.update_buttons()
        self.sequence_timer=self.after(80,self.poll_sequence)

    def stop_sequence(self):
        if self.sequence_cancel is not None:
            self.sequence_cancel.set()
            self.sequence_status.configure(text='Önizleme durduruluyor…')

    def poll_sequence(self):
        self.sequence_timer=None
        while True:
            try:
                kind,value=self.sequence_events.get_nowait()
            except queue.Empty:
                break
            if kind=='playing':
                self.sequence_clock=value
                self.rendered_duration=value[1]
                self.sequence_status.configure(text='İşlenmiş çıktı oynatılıyor · süre yaklaşık.' if self.sequence_effects is not None else 'Birleşik ses oynatılıyor · imleç yaklaşık.')
            elif kind=='finished':
                self.sequence_clock=None
                self.sequence_position=value
                self.sequence_status.configure(text='Önizleme tamamlandı.')
            elif kind=='error':
                self.sequence_clock=None
                self.sequence_status.configure(text='Önizleme hatası: '+value)
            elif kind=='done':
                if self.sequence_cancel.is_set():
                    self.sequence_status.configure(text='Önizleme durduruldu.')
                self.sequence_cancel=None
                self.sequence_clock=None
                self.update_buttons()
                return
            else:
                self.sequence_status.configure(text=value)
        if self.sequence_clock is not None:
            start,duration,started=self.sequence_clock
            self.sequence_position=min(duration,start+max(0,time.monotonic()-started))
            self.draw_sequence_cursor()
        self.sequence_timer=self.after(80,self.poll_sequence)

    def timeline_width(self):
        return max(1,self.timeline.winfo_width()-16)*self.timeline_zoom

    def zoom_timeline(self,factor):
        self.drag=self.trim_drag=None
        old=self.timeline_zoom
        center=self.timeline.canvasx(self.timeline.winfo_width()/2)
        fraction=max(0,min(1,(center-8)/self.timeline_width()))
        self.timeline_zoom=max(1,min(16,old*factor)) if factor else 1
        self.zoom_label.configure(text=f'{self.timeline_zoom:g}×')
        self.draw_timeline()
        if self.timeline_zoom==1:
            self.timeline.xview_moveto(0)
        else:
            self.timeline.xview_moveto(max(0,fraction-self.timeline.winfo_width()/(2*(self.timeline_width()+16))))

    def timeline_index(self,x):
        rows=sequence_layout(self.parts)
        if not rows:
            return
        fraction=max(0,min(1,(x-8)/self.timeline_width()))
        position=fraction*rows[-1][1]
        return next((i for i,(a,b,_,_) in enumerate(rows) if a<=position<b),len(rows)-1)

    def select_timeline(self,event):
        if self.sequence_cancel is not None:
            return
        x=self.timeline.canvasx(event.x)
        if event.y>=70:
            if self.sequence_effects is not None:
                self.sequence_status.configure(text='Efektli önizleme baştan oynatılır; cetvel kaynak klip sırasını gösterir.')
                return
            total=sum(b-a for a,b in self.parts)
            self.sequence_position=max(0,min(total,(x-8)/self.timeline_width()*total))
            self.draw_sequence_cursor()
            return
        index=self.timeline_index(x)
        if index is None:
            return
        rows=sequence_layout(self.parts)
        selected=self.index()
        scale=self.timeline_width()/rows[-1][1]
        if selected>=0:
            a,b,_,_=rows[selected]
            lo,hi=8+a*scale,8+b*scale
            if 26<=event.y<=62 and hi-lo>=20:
                edge='left' if abs(x-lo)<=6 else 'right' if abs(x-hi)<=6 else None
                if edge:
                    self.trim_drag=(selected,edge,x,scale,self.parts[selected])
                    self.drag=None
                    return
        self.drag=(index,x)
        self.table.selection_set(str(index))
        self.table.see(str(index))
        self.update_buttons()

    def drag_timeline(self,event):
        x=self.timeline.canvasx(event.x)
        if self.trim_drag is not None:
            i,edge,origin,scale,part=self.trim_drag
            updated=trim_edge(part,edge,(x-origin)/scale)
            rows=sequence_layout(self.parts)
            lo,hi=rows[i][:2]
            boundary=lo+(updated[0]-part[0]) if edge=='left' else hi+(updated[1]-part[1])
            px=8+boundary*scale
            self.timeline.delete('drop-target')
            self.timeline.create_line(px,4,px,69,fill='#f5c56b',width=3,tags='drop-target')
            self.timeline.create_text(px,75,text=f'{updated[1]-updated[0]:.2f} s',
                                      fill='#f5c56b',tags='drop-target')
            return
        if self.drag is None or abs(x-self.drag[1])<5:
            return
        self.timeline.delete('drop-target')
        target=self.timeline_index(x)
        if target is not None:
            rows=sequence_layout(self.parts)
            boundary=rows[target][1] if target>self.drag[0] else rows[target][0]
            x=8+boundary/rows[-1][1]*self.timeline_width()
            self.timeline.create_line(x,4,x,69,fill='#f5c56b',width=3,tags='drop-target')

    def drop_timeline(self,event):
        x=self.timeline.canvasx(event.x)
        if self.trim_drag is not None:
            i,edge,origin,scale,part=self.trim_drag
            self.trim_drag=None
            self.timeline.delete('drop-target')
            if i<len(self.parts) and self.parts[i]==part:
                updated=trim_edge(part,edge,(x-origin)/scale)
                self.change(replace_part(self.parts,i,*updated),i)
            return
        if self.drag is None:
            return
        source,start_x=self.drag
        self.drag=None
        self.timeline.delete('drop-target')
        target=self.timeline_index(x)
        if target is not None and abs(x-start_x)>=5:
            self.change(reorder_part(self.parts,source,target),target)

    def poll_peaks(self):
        self.peak_timer=None
        done=False
        while True:
            try:
                part,data=self.peak_events.get_nowait()
            except queue.Empty:
                break
            if part is None:
                done=True
            else:
                self.peak_cache[part]=data
        self.draw_timeline()
        if not done:
            self.peak_timer=self.after(100,self.poll_peaks)

    def close_peaks(self,event):
        if event.widget is self:
            self.peak_cancel.set()
            if self.sequence_cancel is not None:
                self.sequence_cancel.set()
            if self.sequence_timer is not None:
                self.after_cancel(self.sequence_timer)
                self.sequence_timer=None
            if self.peak_timer is not None:
                self.after_cancel(self.peak_timer)
                self.peak_timer=None

    def save_recovery(self):
        if self.autosave is None:
            return
        try:
            self.autosave(list(self.parts),self.sequence_effects,self.sequence_crossfade)
            self.draft_status.configure(text='Kurtarma taslağı kaydedildi')
        except (OSError,ValueError) as error:
            self.draft_status.configure(text='Taslak kaydedilemedi: '+str(error))

    def change(self,parts,index):
        if self.sequence_cancel is not None:
            return
        try:
            if self.history.commit(parts):
                self.parts=list(self.history.current)
                self.refresh(index)
                self.save_recovery()
        except ValueError as error:
            messagebox.showwarning('Ses bölümleri',str(error),parent=self)

    def undo(self,event=None):
        if self.sequence_cancel is not None:
            return 'break'
        index=self.index()
        self.parts=self.history.undo()
        self.refresh(index)
        self.save_recovery()
        return 'break'

    def redo(self,event=None):
        if self.sequence_cancel is not None:
            return 'break'
        index=self.index()
        self.parts=self.history.redo()
        self.refresh(index)
        self.save_recovery()
        return 'break'

    def trim_part(self):
        i=self.index()
        if i<0:
            return
        a,b=self.parts[i]
        # Narrow an existing interval only; never extend beyond known source bounds.
        start=simpledialog.askfloat('Başlangıç','Kaynak başlangıcı (saniye)',initialvalue=a,
                                    minvalue=a,maxvalue=b-.1,parent=self)
        if start is None:
            return
        end=simpledialog.askfloat('Bitiş','Kaynak bitişi (saniye)',initialvalue=b,
                                  minvalue=start+.1,maxvalue=b,parent=self)
        if end is not None:
            self.change(replace_part(self.parts,i,start,end),i)

    def split_selected(self):
        i=self.index()
        if i<0:
            return
        a,b=self.parts[i]
        if b-a<.2:
            messagebox.showinfo('Böl','Bölüm en az 0,2 saniye olmalı.',parent=self)
            return
        at=simpledialog.askfloat('Böl','Kaynak bölme zamanı (saniye)',initialvalue=(a+b)/2,
                                 minvalue=a+.1,maxvalue=b-.1,parent=self)
        if at is not None:
            try:
                self.change(split_part(self.parts,i,at),i)
            except ValueError as error:
                messagebox.showwarning('Böl',str(error),parent=self)

    def move(self,delta):
        parts,index = move_part(self.parts,self.index(),delta)
        self.change(parts,index)

    def delete(self,event=None):
        i = self.index()
        if i>=0:
            self.change(self.parts[:i]+self.parts[i+1:],i)
        return 'break'

    def audition(self,event=None):
        if self.sequence_cancel is not None:
            return 'break'
        i = self.index()
        if i>=0:
            self.preview(self.parts[i])
        return 'break'

    def validate(self):
        if self.sequence_cancel is not None:
            self.sequence_status.configure(text='Önce birleşik önizlemeyi durdurun.')
            return False
        return True

    def export(self):
        if self.parts and self.sequence_cancel is None:
            self.action = 'export'
            self.ok()

    def apply(self):
        self.save_recovery()
        self.result = (self.action,list(self.parts))
        self.output_options=(self.sequence_effects,self.sequence_crossfade) if self.sequence_effects is not None else None

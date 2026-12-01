"""Shared playback visual: one bounded local worker and native Tk views."""
import math
import re
import json
import sys
import queue
import subprocess
import threading
import time
import weakref
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from .waveform_marks import marker_file, read_markers, set_marker
from .marker_dialog import MarkerDialog
from .parts_dialog import PartsDialog
from .silence_dialog import SilenceDialog
from .effects_dialog import EffectsDialog
from .spectrogram_window import open_spectrogram
from .track_compare import open_tracks
from .stereo_window import open_stereo
from .spectrogram import MAX_SECONDS

from .report import stamp
from .review import verify_playback_source
from .waveform import playback_waveform
from .playback_levels import draw_levels
from .voice_activity import analyze_vad, draw_vad, speech_parts, speech_target
from .vad_region_levels import open_region_report
from .waveform_clip import validate_intervals
from .waveform_project import project_identity, project_path, save_project, load_project
from .waveform_draft import save_draft, load_draft
from .project_manager import ProjectManager


ZOOM_OPTIONS=(5,15,30,60,120)
TOOL_GROUPS=('Seçim ve döngü','İşaretler','Bölümler ve projeler','Konuşma analizi','Kanallar ve seviyeler')


def parse_source_time(value):
    """Accept source seconds or HH:MM:SS[.mmm], never relative to the zoom window."""
    value=value.strip()
    if re.fullmatch(r'\d{1,7}(?:[.,]\d{1,3})?',value):
        return float(value.replace(',','.'))
    match=re.fullmatch(r'(\d{1,4}):([0-5]\d):([0-5]\d(?:[.,]\d{1,3})?)',value)
    if match:
        hours,minutes,seconds=match.groups()
        return int(hours)*3600+int(minutes)*60+float(seconds.replace(',','.'))
    raise ValueError('Saniye veya saat:dakika:saniye biçiminde kaynak zamanı girin (ör. 00:01:25.500).')


def pointer_time(data,x,width):
    if not data or width<=0:
        return None
    return data['start']+max(0,min(1,x/width))*(data['end']-data['start'])


def selected_interval(data, first, last):
    """Map normalized pointer coordinates to an actual decoded time interval."""
    if not data:
        return None
    a, b = sorted(max(0, min(1, float(x))) for x in (first, last))
    start, end = data['start'], data['end']
    lower, upper = start+a*(end-start), start+b*(end-start)
    return (lower, upper) if upper-lower >= .1 else None


def timeline_ticks(start, end, width):
    """Choose readable, source-aligned tick marks for the current window."""
    if not (math.isfinite(start) and math.isfinite(end) and end > start):
        return []
    target = (end-start)/max(1, int(width/85))
    # Common subsecond, second and minute divisions.
    steps = (.01,.02,.05,.1,.2,.5,1,2,5,10,15,30,60,120,300,600,900,1800,3600)
    step = next((s for s in steps if s >= target), max(3600, math.ceil(target/3600)*3600))
    first = math.ceil(start/step)
    last = math.floor(end/step)
    return [i*step for i in range(first, min(last+1,first+1000))]


def update_ruler(canvas, data, dark):
    width = max(1, canvas.winfo_width())
    interval = (data['start'], data['end']) if data else None
    key = (interval,width,dark)
    if getattr(canvas, '_ruler_cache', None) == key:
        return
    canvas._ruler_cache = key
    canvas.delete('all')
    canvas.configure(bg='#17212b' if dark else '#f4f6f9')
    if not interval or interval[1] <= interval[0]:
        return
    start,end = interval
    color = '#b4c6dc' if dark else '#536986'
    canvas.create_line(0,1,width,1,fill=color)
    for tick in timeline_ticks(start,end,width):
        x = (tick-start)/(end-start)*width
        canvas.create_line(x,1,x,5,fill=color)
        label = stamp(tick) if end-start < 10 else stamp(tick)[:8]
        if 38 <= x <= width-38:
            canvas.create_text(x,14,text=label,fill=color,font=('TkDefaultFont',8))


def draw_bars(canvas, peaks, dark, fraction=None):
    """Rounded amplitude bars, with an independent played/unplayed color."""
    width, height = max(1, canvas.winfo_width()), max(1, canvas.winfo_height())
    background, axis, played, remaining = (
        ('#17212b', '#3d5068', '#8db9ff', '#536986') if dark else
        ('#f4f6f9', '#c9d5e5', '#2158b4', '#9cafd0'))
    canvas.configure(bg=background)
    canvas.delete('all')
    mid = height / 2
    canvas.create_line(0, mid, width, mid, fill=axis)
    if not peaks:
        return
    step = width / len(peaks)
    if fraction is not None:
        fraction = max(0, min(1, fraction))
    for i, peak in enumerate(peaks):
        x = (i+.5)*step
        size = max(.5, math.sqrt(max(0, min(1, peak)))*max(0, mid-5))
        canvas.create_line(x, mid-size, x, mid+size,
                           fill=played if fraction is None or (i+.5)/len(peaks) <= fraction else remaining,
                           width=max(1, int(step*.64)), capstyle=tk.ROUND)
    if fraction is not None and fraction > 0:
        x = min(width-1, fraction*width)
        canvas.create_line(x, 3, x, height-3, fill=played, width=2)


def update_bars(canvas, peaks, dark, fraction):
    """Retain native canvas items; recolor only newly crossed bars."""
    width, height = max(1, canvas.winfo_width()), max(1, canvas.winfo_height())
    background, axis, played, remaining = (
        ('#17212b', '#3d5068', '#8db9ff', '#536986') if dark else
        ('#f4f6f9', '#c9d5e5', '#2158b4', '#9cafd0'))
    fraction = max(0, min(1, fraction))
    count = len(peaks)
    crossed = min(count, max(0, math.floor(fraction*count+.5)))
    # Peaks are immutable in the controller once a worker result is delivered.
    cache = getattr(canvas, '_wave_cache', None)
    if cache is None or cache['peaks'] is not peaks or cache['geometry'] != (width,height,dark):
        canvas.delete('wave-bars')
        canvas.configure(bg=background)
        mid = height/2
        canvas.create_line(0, mid, width, mid, fill=axis, tags='wave-bars')
        bars = []
        step = width/max(1,count)
        for i, peak in enumerate(peaks):
            x = (i+.5)*step
            size = max(.5, math.sqrt(max(0,min(1,peak)))*max(0,mid-5))
            bars.append(canvas.create_line(x, mid-size, x, mid+size,
                         fill=played if i < crossed else remaining,
                         width=max(1,int(step*.64)), capstyle=tk.ROUND, tags='wave-bars'))
        cursor = canvas.create_line(0, 3, 0, max(3,height-3), fill=played,
                                    width=2, tags=('wave-bars','wave-cursor'))
        cache = canvas._wave_cache = dict(peaks=peaks, geometry=(width,height,dark),
                                          bars=bars, cursor=cursor, crossed=crossed)
        canvas.tag_lower('wave-bars')
    else:
        old = cache['crossed']
        for i in range(min(old,crossed),max(old,crossed)):
            canvas.itemconfigure(cache['bars'][i], fill=played if i < crossed else remaining)
        cache['crossed'] = crossed
    x = min(width-1, fraction*width)
    canvas.coords(cache['cursor'], x, 3, x, max(3,height-3))
    canvas.itemconfigure(cache['cursor'], state='normal' if count and fraction > 0 else 'hidden')
    canvas.tag_raise('wave-cursor')


def update_overlays(canvas, data, selection, marks, dark):
    """Rebuild selection/marker items only when their inputs change."""
    width, height = max(1,canvas.winfo_width()), max(1,canvas.winfo_height())
    interval = (data['start'],data['end']) if data else None
    cached = getattr(canvas, '_overlay_cache', None)
    if (cached is not None and cached[0] == interval and cached[1] == selection
            and cached[2] is marks and cached[3:] == (width,height,dark)):
        return
    canvas._overlay_cache = (interval,selection,marks,width,height,dark)
    canvas.delete('wave-overlay')
    if not interval or interval[1] <= interval[0]:
        return
    start, end = interval
    span = end-start
    if selection:
        x1, x2 = ((x-start)/span*width for x in selection)
        canvas.create_rectangle(x1,2,x2,max(2,height-2),
                                outline='#d6a53f' if dark else '#98610a',
                                width=2,tags='wave-overlay')
    for mark in marks:
        position = mark['ms']/1000
        if start <= position < end:
            x = (position-start)/span*width
            canvas.create_line(x,0,x,height,fill='#d69b37',width=1,tags='wave-overlay')
            canvas.create_polygon(x-4,0,x+4,0,x,7,fill='#d69b37',outline='',tags='wave-overlay')
    canvas.tag_raise('wave-cursor')


class PlaybackVisual:
    def __init__(self, app):
        # Studio owns this controller; avoid a reference cycle across Tk shutdown.
        try:
            self.app = weakref.proxy(app)
        except TypeError:
            self.app = app  # lightweight test doubles may not support weak references
        self.views = weakref.WeakSet()
        self.events = queue.Queue()
        self.vad_events = queue.Queue()
        self.vad_busy = False
        self.vad_data = None
        self.generation = 0
        self.busy = False
        self.pending = None
        self.data = None
        self.state = 'idle'
        self.start = self.position = 0.0
        self.duration = None
        self.source_name = ''
        self.path = None
        self.signature = None
        self.audio_index = 0
        self.paused = False
        self.limit = None
        self.origin = 0.0
        self.zoom_seconds = None
        self.selection = None
        self.drag = None
        self.parts = []
        self.loop_range = None
        self.loop_count = 0
        self.spectrogram_lock = threading.Lock()
        self.track_compare_lock = threading.Lock()
        self.stereo_lock = threading.Lock()
        self.effect_preview_lock = threading.Lock()
        self.marks = []
        self.marks_path = None
        self.active = False
        self.speed = 1.0
        self.started = 0.0

    def attach(self, parent, *, on_position=None):
        frame = ttk.Frame(parent)
        frame.pack(fill='x', pady=(3, 0))
        view = tk.Canvas(frame, height=64, highlightthickness=0)
        view.pack(fill='x')
        view.ruler = tk.Canvas(frame, height=23, highlightthickness=0)
        view.ruler.pack(fill='x')
        view.ruler.bind('<Button-1>', self.ruler_seek)
        heading = ttk.Frame(frame)
        heading.pack(fill='x')
        view.caption = ttk.Label(heading, text='Ses dalgası · dinleme başladığında görünür',width=1,anchor='w')
        view.caption.pack(side='left',fill='x',expand=True)
        view.advanced_button = ttk.Button(heading,text='Araçlar ▸',
                                         command=lambda:self.toggle_tools(view))
        view.advanced_button.pack(side='right')
        view.clock=ttk.Label(heading,text='—',font=('TkFixedFont',10,'bold'))
        view.clock.pack(side='right',padx=5)
        view.advanced = ttk.Frame(frame)
        view.tool_choice=ttk.Combobox(view.advanced,values=TOOL_GROUPS,state='readonly',width=24)
        view.tool_choice.current(0)
        view.tool_choice.pack(fill='x',pady=(2,4))
        view.tool_panels={name:ttk.Frame(view.advanced) for name in TOOL_GROUPS}
        view.tool_choice.bind('<<ComboboxSelected>>',lambda _:self.show_tool_group(view))
        view.levels = tk.Canvas(view.tool_panels['Kanallar ve seviyeler'],height=50,highlightthickness=0)
        view.levels.pack(fill='x')
        view.levels.bind('<Configure>',self.configure_levels)
        view.vad = tk.Canvas(view.tool_panels['Konuşma analizi'],height=30,highlightthickness=0)
        view.vad.pack(fill='x')
        view.vad.bind('<Configure>',self.configure_vad)
        view.on_position = weakref.WeakMethod(on_position) if on_position is not None else None
        controls = ttk.Frame(frame)
        controls.pack(fill='x', pady=(2, 0))
        view.pause_button = ttk.Button(controls, text='Duraklat', style='WorkspacePrimary.TButton',command=self.toggle_pause)
        view.pause_button.pack(side='left')
        view.back_button = ttk.Button(controls, text='−10 sn', command=lambda: self.skip(-10))
        view.back_button.pack(side='left', padx=(4, 0))
        view.forward_button = ttk.Button(controls, text='+10 sn', command=lambda: self.skip(10))
        view.forward_button.pack(side='left', padx=(4, 0))
        view.zoom_button = ttk.Menubutton(controls,text='Yakınlaştır')
        zoom_menu=tk.Menu(view.zoom_button,tearoff=False)
        zoom_menu.add_command(label='Genel görünüm',command=lambda:self.zoom(None))
        for seconds in ZOOM_OPTIONS:
            zoom_menu.add_command(label=f'{seconds} sn',command=lambda length=seconds:self.zoom(length))
        view.zoom_button.configure(menu=zoom_menu)
        view.zoom_button.pack(side='left',padx=(4,0))
        view.goto_button=ttk.Button(controls,text='Zamana git',command=self.goto_time)
        view.goto_button.pack(side='left',padx=(4,0))
        # One category is visible at a time. Two columns avoid a wide row
        # of buttons clipping the embedded player on narrower displays.
        groups=(
            ('Seçim ve döngü',(
                ('clip_button','Seçimi dinle',self.play_selection),
                ('loop_button','A-B döngü',self.toggle_loop),
                ('export_button','Seçimi FLAC aktar',self.export_selection),
                ('clear_button','Seçimi temizle',self.clear_selection),
            )),
            ('İşaretler',(
                ('mark_button','İşaret +',self.add_mark),
                ('marks_button','İşaretler',self.open_marks),
            )),
            ('Bölümler ve projeler',(
                ('add_part_button','Bölüm ekle',self.add_part),
                ('parts_button','Bölümler (0)',self.edit_parts),
                ('reset_parts_button','Listeyi temizle',self.reset_parts),
                ('save_project_button','Proje kaydet',self.save_parts_project),
                ('load_project_button','Proje aç',self.load_parts_project),
                ('project_manager_button','Projeler',self.open_project_manager),
            )),
            ('Konuşma analizi',(
                ('vad_button','VAD tara',self.scan_vad),
                ('trim_button','Sessizlik kırp',self.trim_silence),
                ('prev_speech','‹ Konuşma',lambda:self.jump_speech(-1)),
                ('next_speech','Konuşma ›',lambda:self.jump_speech(1)),
                ('keep_speech','Konuşmaları ayır',self.keep_speech_parts),
                ('region_report','Konuşma seviyeleri',self.show_region_report),
            )),
            ('Kanallar ve seviyeler',(
                ('tracks_button','Ses izleri',self.show_tracks),
                ('stereo_button','Stereo L/R',self.show_stereo),
                ('spectrum_button','Spektrogram',self.show_spectrogram),
            )),
        )
        for category,actions in groups:
            panel=view.tool_panels[category]
            grid=ttk.Frame(panel); grid.pack(fill='x')
            for column in range(2):
                grid.columnconfigure(column,weight=1,uniform='tools')
            for index,(attr,label,command) in enumerate(actions):
                button=ttk.Button(grid,text=label,command=command)
                button.grid(row=index//2,column=index%2,sticky='ew',padx=2,pady=1)
                setattr(view,attr,button)
        self.show_tool_group(view)
        view.bind('<Button-1>', self.seek_event)
        view.bind('<Motion>',self.hover_time)
        view.bind('<Leave>',self.clear_hover)
        view.bind('<Shift-Button-1>', self.select_start)
        view.bind('<Shift-B1-Motion>', self.select_motion)
        view.bind('<Shift-ButtonRelease-1>', self.select_end)
        view.configure(takefocus=True)
        view.bind('<Left>', lambda _: self.skip(-10))
        view.bind('<Right>', lambda _: self.skip(10))
        view.bind('<space>', lambda _: self.toggle_pause())
        view.bind('<Shift-Left>', lambda _: self.skip(-1))
        view.bind('<Shift-Right>', lambda _: self.skip(1))
        view.bind('<Home>', lambda _: self.seek_edge(False))
        view.bind('<End>', lambda _: self.seek_edge(True))
        view.bind('<Key-m>', lambda _: self.run_shortcut(self.add_mark))
        view.bind('<Key-l>', lambda _: self.run_shortcut(self.toggle_loop))
        view.bind('<Key-z>', lambda _: self.run_shortcut(self.zoom,30))
        view.bind('<Key-0>', lambda _: self.run_shortcut(self.zoom,None))
        view.bind('<Escape>', lambda _: self.run_shortcut(self.clear_selection) if self.selection or self.loop_range else None)
        view.bind('<F1>', lambda _: self.run_shortcut(self.shortcut_help))
        self.views.add(view)
        view.bind('<Configure>', self.configure_view)
        view.bind('<Destroy>', self.detach_view, add='+')
        view.ruler.bind('<Configure>', self.configure_ruler)
        self.draw(view)
        return frame

    def show_tool_group(self,view):
        for name,panel in view.tool_panels.items():
            if name==view.tool_choice.get():
                panel.pack(fill='x')
            else:
                panel.pack_forget()
        if view.advanced.winfo_ismapped():
            self.draw(view)

    def toggle_tools(self,view):
        if view.advanced.winfo_manager():
            view.advanced.pack_forget()
            view.advanced_button.configure(text='Araçlar ▸')
        else:
            view.advanced.pack(fill='x',pady=(2,0))
            view.advanced_button.configure(text='Araçlar ▾')
            self.draw(view)

    def configure_view(self, event):
        self.draw(event.widget)

    def configure_vad(self,event):
        draw_vad(event.widget,self.current_vad(),self.data,self.app.dark)

    def current_vad(self):
        return self.vad_data[1] if self.vad_data and self.vad_data[0]==self.generation else None

    def jump_speech(self,direction):
        data=self.current_vad()
        target=speech_target(data,self.position,direction)
        if target is None:
            self.app.playback_state.set('Bu yönde başka konuşma başlangıcı yok.')
            return
        if self.loop_range or not self.source_valid():
            return
        self.seek(target)

    def keep_speech_parts(self):
        data=self.current_vad()
        if not data or not self.source_valid():
            return
        parent=self.app.root.grab_current() or self.app.root
        identity=self.part_identity()
        try:
            parts=validate_intervals(speech_parts(data))
        except ValueError as error:
            messagebox.showinfo('Konuşmaları ayır',str(error),parent=parent)
            return
        total=sum(b-a for a,b in parts)
        if not messagebox.askyesno('Konuşmaları ayır',
                f'{len(parts)} olası konuşma bölümü · {total:.1f} sn korunacak. '
                'Yalnız taranan pencere kullanılır. VAD konuşmaları kaçırabilir; '
                'bölümleri dinleyerek doğrulayın. Mevcut bölüm listesi değiştirilsin mi?',
                parent=parent):
            return
        if self.part_identity()!=identity or self.current_vad() is not data or not self.source_valid():
            return
        self.parts=parts
        self.redraw()
        self.edit_parts()

    def show_region_report(self):
        data=self.current_vad()
        if data and data.get('region_levels') and not self.vad_busy and self.source_valid():
            parent=self.app.root.grab_current() or self.app.root
            open_region_report(parent,data)

    def scan_vad(self):
        if self.vad_busy or not self.data or not self.source_valid():
            return
        start,end=self.data['start'],self.data['end']
        if end-start>60:
            self.app.playback_state.set('VAD için 30 sn görünümüne yakınlaştırın.')
            return
        self.vad_busy=True
        generation,path,ordinal,signature=self.generation,self.path,self.audio_index,list(self.signature)
        events=self.vad_events
        def worker():
            try:
                events.put((generation,analyze_vad(path,start,end,ordinal,signature),None))
            except Exception as error:
                events.put((generation,None,str(error)))
        threading.Thread(target=worker,daemon=True).start()
        self.app.playback_state.set('Yerel konuşma algılama sürüyor…')
        self.redraw()

    def configure_levels(self,event):
        draw_levels(event.widget,self.data,self.position,self.app.dark)

    def configure_ruler(self, event):
        update_ruler(event.widget,self.data,self.app.dark)

    def ruler_seek(self, event):
        if self.data and (self.active or self.paused):
            fraction = max(0,min(1,event.x/max(1,event.widget.winfo_width())))
            self.seek(self.data['start']+fraction*(self.data['end']-self.data['start']))
        return 'break'

    def hover_time(self,event):
        view=event.widget
        target=pointer_time(self.data,event.x,max(1,view.winfo_width()))
        view.delete('hover-time')
        if target is None:
            return
        width=max(1,view.winfo_width())
        x=max(0,min(width-1,event.x))
        color='#d2e0f2' if self.app.dark else '#365b88'
        view.create_line(x,0,x,view.winfo_height(),fill=color,dash=(2,3),tags='hover-time')
        # Keep the label inside the waveform even near either edge.
        view.create_text(min(max(45,x),max(45,width-45)),5,text=stamp(target),anchor='n',
                         fill=color,font=('TkDefaultFont',8,'bold'),tags='hover-time')

    def clear_hover(self,event):
        event.widget.delete('hover-time')

    def goto_time(self):
        if not self.data or not (self.active or self.paused):
            return
        generation=self.generation
        parent=self.app.root.grab_current() or self.app.root
        lower,upper=self.data['start'],self.data['end']
        value=simpledialog.askstring('Kaynak zamanına git',
            f'Görünür aralık: {stamp(lower)} – {stamp(upper)}\nKaynak saniyesi veya saat:dakika:saniye girin.',
            initialvalue=stamp(self.position),parent=parent)
        if value is None or generation!=self.generation or not self.data:
            return
        try:
            target=parse_source_time(value)
            if not lower<=target<=upper:
                raise ValueError('Zaman görünür aralığın dışında. Önce genel görünüme geçin.')
        except ValueError as error:
            messagebox.showwarning('Kaynak zamanı',str(error),parent=parent)
            return
        self.seek(target)

    def run_shortcut(self, action, *args):
        action(*args)
        return 'break'

    def seek_edge(self, end):
        if self.data:
            self.seek(self.data['end' if end else 'start'])
        return 'break'

    def shortcut_help(self):
        parent = self.app.root.grab_current() or self.app.root
        messagebox.showinfo('Ses dalgası kısayolları',
            'Ses dalgasına tıklayarak odaklanın.\n\n'
            'Boşluk: duraklat / devam\n'
            'Sol / sağ: 10 saniye geri / ileri\n'
            'Shift + sol / sağ: 1 saniye geri / ileri\n'
            'Home / End: görünür aralığın başı / sonu\n'
            'M: zaman işareti · L: A-B döngü\n'
            'Z: 30 saniye · 0: genel görünüm\n'
            'Shift + sürükle: seçim · Esc: seçimi temizle',
            parent=parent)

    def detach_view(self, event):
        view = event.widget
        self.views.discard(view)
        # Release sibling widget references and the editor callback on the UI thread.
        for name in ('caption', 'pause_button', 'back_button', 'forward_button',
                     'zoom_button', 'overview_button', 'goto_button', 'clock', 'clip_button', 'export_button',
                     'clear_button', 'mark_button', 'marks_button', 'loop_button', 'on_position',
                     '_wave_cache', '_overlay_cache', 'spectrum_button', 'ruler',
                     'add_part_button','parts_button','reset_parts_button',
                     'save_project_button','load_project_button','project_manager_button','levels','trim_button','vad','vad_button',
                     'prev_speech','next_speech','keep_speech','advanced','advanced_button','tracks_button','stereo_button',
                     'tool_choice','tool_panels','region_report'):
            if hasattr(view, name):
                delattr(view, name)

    def begin(self, path, start, duration, audio_index, speed):
        self.generation += 1
        self.parts = []
        self.start = self.position = self.origin = float(start)
        self.zoom_seconds = None
        self.loop_range, self.loop_count = None, 0
        self.selection = self.drag = None
        self.duration = None if duration is None else float(duration)
        self.speed = float(speed)
        self.path = Path(path).resolve()
        stat = self.path.stat()
        self.signature = [stat.st_size, stat.st_mtime_ns, stat.st_ino]
        self.audio_index = audio_index
        self.marks, self.marks_path = [], None
        if hasattr(self.app, 'home'):
            try:
                self.marks_path = marker_file(self.app.home, self.path, self.signature, audio_index)
                self.marks = read_markers(self.marks_path)
            except (OSError, ValueError):
                self.marks_path = None
        self.limit = None if duration is None else float(start)+float(duration)
        self.paused = False
        self.source_name = self.path.name
        self.active = True
        self.started = time.monotonic()
        self.state, self.data = 'loading', None
        self.pending = (self.generation, self.path, self.start, self.duration, audio_index, self.signature)
        self.launch()
        self.redraw()

    def launch(self):
        if self.busy or self.pending is None:
            return
        generation, path, start, duration, ordinal, signature = self.pending
        self.pending = None
        self.busy = True
        events = self.events

        def worker():
            try:
                verify_playback_source(path, signature)
                data = playback_waveform(path, start, duration, audio_index=ordinal)
                verify_playback_source(path, signature)
                events.put((generation, data))
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                events.put((generation, None))

        threading.Thread(target=worker, daemon=True).start()

    def stop(self):
        self.generation += 1
        self.pending = self.data = None
        self.parts = []
        self.loop_range, self.loop_count = None, 0
        self.selection = self.drag = None
        self.state = 'idle'
        self.active = self.paused = False
        self.path = self.signature = None
        self.marks, self.marks_path = [], None
        self.redraw()

    def poll(self, active):
        dirty = False
        try:
            generation,result,error = self.vad_events.get_nowait()
        except queue.Empty:
            pass
        else:
            self.vad_busy = False
            if generation == self.generation:
                self.vad_data = (generation,result) if result is not None else None
                self.app.playback_state.set('VAD: '+error if error else 'Konuşma algılama tamamlandı')
            dirty = True
        try:
            generation, data = self.events.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy = False
            if generation == self.generation and self.state != 'idle':
                self.data = data
                self.state = 'ready' if data else 'unavailable'
                dirty = True
            self.launch()
        if (active or self.active) and not self.paused and self.state != 'idle':
            self.position = self.start + max(0, time.monotonic()-self.started)*self.speed
            if self.duration is not None:
                self.position = min(self.position, self.start+self.duration)
            dirty = True
        if self.active != active:
            dirty = True
        self.active = active
        if active and not self.loop_range and self.advance_preview():
            dirty = True
        if dirty:
            self.redraw()

    def advance_preview(self):
        """Advance to another bounded window, without restarting the audio."""
        data = self.data
        if self.paused or not data or self.position < data['end']:
            return False
        end = data.get('source_end')
        if self.limit is not None:
            end = self.limit if end is None else min(end, self.limit)
        if end is None or self.position >= end-.1:
            return False
        if not self.source_valid():
            return False
        self.generation += 1
        self.selection = self.drag = None
        self.data = None
        self.state = 'loading'
        length = end-self.position
        if self.zoom_seconds is not None:
            length = min(length, self.zoom_seconds)
        self.pending = (self.generation, self.path, self.position, length,
                        self.audio_index, self.signature)
        self.launch()
        return True

    def zoom(self, seconds):
        """Decode a new, higher-resolution window; keep the audio process intact."""
        if not self.data or not (self.active or self.paused):
            return
        if not self.source_valid():
            return
        self.loop_range, self.loop_count = None, 0
        end = self.data.get('source_end')
        if self.limit is not None:
            end = self.limit if end is None else min(end, self.limit)
        length = 1800 if seconds is None else seconds
        start = max(self.origin, self.position-(length/4 if seconds else 0))
        if end is not None:
            start = min(start, max(self.origin, end-length))
            length = min(length, end-start)
        if length <= 0:
            return
        self.zoom_seconds = seconds
        self.selection = self.drag = None
        self.generation += 1
        self.data = None
        self.state = 'loading'
        self.pending = (self.generation, self.path, start, length,
                        self.audio_index, self.signature)
        self.launch()
        self.redraw()

    def select_start(self, event):
        if self.data:
            self.loop_range, self.loop_count = None, 0
            event.widget.focus_set()
            self.drag = (self.generation, event.x/max(1, event.widget.winfo_width()))
            self.selection = None
            self.redraw()
        return 'break'

    def select_motion(self, event):
        if self.drag and self.drag[0] == self.generation and self.data:
            self.selection = selected_interval(self.data, self.drag[1],
                                               event.x/max(1, event.widget.winfo_width()))
            self.redraw()
        return 'break'

    def select_end(self, event):
        self.select_motion(event)
        self.drag = None
        return 'break'

    def play_selection(self):
        if not self.selection or not self.data or not self.source_valid():
            return
        start, end = self.selection
        # Explicitly bounded clip; retain the original source and track identity.
        parts,identity = list(self.parts),self.part_identity()
        self.app.play(self.path, start, end-start, audio_index=self.audio_index)
        if self.part_identity() == identity:
            self.parts = parts
        # Preserve the selection for repeat playback/export after the new decode.
        if self.path is not None and self.state != 'idle':
            self.selection = (start, end)
            self.redraw()

    def clear_selection(self):
        self.loop_range, self.loop_count = None, 0
        self.selection = self.drag = None
        self.redraw()

    def toggle_loop(self):
        if self.loop_range:
            self.loop_range, self.loop_count = None, 0
            self.redraw()
            return
        if not self.selection or not self.data or not self.source_valid():
            return
        start, end = self.selection
        if end-start < .5:
            return
        source, ordinal = self.path, self.audio_index
        self.play_selection()
        if self.active and self.path == source and self.audio_index == ordinal:
            self.loop_range, self.loop_count = (start,end), 1
            self.redraw()

    def playback_finished(self, code):
        """Repeat only after natural, successful completion of the bounded player."""
        if not self.loop_range:
            return False
        if code != 0 or self.paused or not self.active:
            self.loop_range, self.loop_count = None, 0
            return False
        # Avoid rapidly restarting an audio device/process that exits prematurely.
        elapsed = (time.monotonic()-self.started)*self.speed
        if self.duration is None or elapsed < max(.1, self.duration-.5):
            self.loop_range, self.loop_count = None, 0
            return False
        start, end = self.loop_range
        self.limit = end
        self.restart(start)
        if not self.active or not self.loop_range:
            return False
        self.loop_count += 1
        self.redraw()
        return True

    def trim_silence(self):
        if not self.data or not self.source_valid():
            return
        parent = self.app.root.grab_current() or self.app.root
        identity = self.part_identity()
        data = self.data
        result = SilenceDialog(parent,data).result
        if not result or self.part_identity()!=identity or not self.source_valid():
            return
        if self.parts and not messagebox.askyesno('Sessizlik kırpma',
                'Mevcut bölüm listesi değiştirilsin mi?',parent=parent):
            return
        if self.part_identity()!=identity or not self.source_valid():
            return
        self.parts = validate_intervals(result)
        self.app.playback_state.set(f'{len(self.parts)} korunacak bölüm hazır')
        self.redraw()
        self.edit_parts()

    def add_part(self):
        if not self.selection or not self.data or not self.source_valid():
            return
        try:
            self.parts = validate_intervals([*self.parts,self.selection])
        except ValueError as error:
            self.app.playback_state.set(str(error))
        else:
            self.app.playback_state.set(f'{len(self.parts)} ses bölümü listede')
        self.redraw()

    def reset_parts(self):
        self.parts = []
        self.redraw()

    def part_identity(self):
        return (self.path,tuple(self.signature or ()),self.audio_index)

    def preview_part(self,part,identity):
        if self.part_identity() != identity or not self.source_valid():
            return
        parts = list(self.parts)
        a,b = part
        self.app.play(self.path,a,b-a,audio_index=self.audio_index)
        if self.part_identity() == identity:
            self.parts = parts
            self.redraw()

    def open_project_manager(self):
        if self.app.job or self.app.recording_session is not None or self.effect_preview_lock.locked():
            return
        parent=self.app.root.grab_current() or self.app.root
        dialog=ProjectManager(parent,self.app.home)
        if dialog.result is None:
            return
        identity,state=dialog.result
        source,signature,ordinal=identity
        try:
            verify_playback_source(source,signature)
            if self.parts and not messagebox.askyesno('Ses projeleri','Mevcut bölüm listesi değiştirilsin mi?',parent=parent):
                return
            if self.app.job or self.app.recording_session is not None:
                return
            self.app.play(source,state['parts'][0][0],audio_index=ordinal)
            if self.part_identity()!=(Path(source).resolve(),tuple(signature),ordinal):
                return
            self.parts=state['parts']
            self.redraw()
            self.edit_parts(recovered_state=state)
        except (OSError,ValueError) as error:
            messagebox.showwarning('Ses projeleri',str(error),parent=parent)

    def edit_parts(self,*,recovered_state=None):
        if not self.path or not self.source_valid():
            return
        parent = self.app.root.grab_current() or self.app.root
        identity = self.part_identity()
        parts=list(self.parts)
        draft=recovered_state
        try:
            recovered=load_draft(self.app.home,*identity) if recovered_state is None else recovered_state
            if recovered_state is not None:
                parts=recovered['parts']
            elif recovered['parts']!=parts or recovered['effects'] is not None:
                if messagebox.askyesno('Ses projesi kurtarma',
                        f'Yerel taslak bulundu: {len(recovered["parts"])} bölüm. '
                        'Klipleri ve efekt ayarlarını geri yükle? '
                        'Hayır seçerseniz sonraki düzenleme taslağı değiştirebilir.',parent=parent):
                    draft=recovered
                    parts=recovered['parts']
            else:
                draft=recovered
        except FileNotFoundError:
            pass
        except (OSError,ValueError) as error:
            messagebox.showwarning('Ses projesi kurtarma',str(error),parent=parent)
        if not parts:
            messagebox.showinfo('Ses bölümleri','Önce bir ses aralığı seçip bölüm listesine ekleyin.',parent=parent)
            return
        if self.part_identity()!=identity or not self.source_valid():
            return
        home=self.app.home
        def autosave(parts,effects,crossfade):
            save_draft(home,*identity,parts,effects,crossfade)
        dialog = PartsDialog(parent,parts,lambda part:self.preview_part(part,identity),
                             source_context=(self.path,list(self.signature),self.audio_index),
                             preview_lock=self.effect_preview_lock,before_preview=self.before_stereo_preview,
                             draft=draft,autosave=autosave,home=home)
        if dialog.result is None or self.part_identity() != identity or not self.source_valid():
            return
        action,parts = dialog.result
        self.parts = validate_intervals(parts) if parts else []
        self.redraw()
        if action == 'export' and self.parts:
            self.export_parts(options=dialog.output_options)

    def save_parts_project(self):
        if not self.parts or self.path is None or not self.source_valid():
            return
        parent = self.app.root.grab_current() or self.app.root
        identity = self.part_identity()
        try:
            saved = project_path(self.app.home,project_identity(*identity))
            if saved.exists() and not messagebox.askyesno('Ses projesi',
                    'Bu kaynağın kayıtlı düzenlemesi güncellensin mi?',parent=parent):
                return
            if self.part_identity() != identity or not self.source_valid():
                return
            save_project(self.app.home,*identity,self.parts)
            self.app.playback_state.set(f'Ses projesi kaydedildi · {len(self.parts)} bölüm')
        except (OSError,ValueError) as error:
            messagebox.showwarning('Ses projesi',str(error),parent=parent)

    def load_parts_project(self):
        if self.path is None or not self.source_valid():
            return
        parent = self.app.root.grab_current() or self.app.root
        identity = self.part_identity()
        try:
            parts = load_project(self.app.home,*identity)
            if self.parts and self.parts != parts and not messagebox.askyesno('Ses projesi',
                    'Mevcut bölüm listesi kayıtlı projeyle değiştirilsin mi?',parent=parent):
                return
            if self.part_identity() != identity or not self.source_valid():
                return
            self.parts = parts
            self.app.playback_state.set(f'Ses projesi açıldı · {len(parts)} bölüm')
            self.redraw()
        except FileNotFoundError:
            messagebox.showinfo('Ses projesi','Bu kaynak ve ses izi için kayıtlı proje yok.',parent=parent)
        except (OSError,ValueError) as error:
            messagebox.showwarning('Ses projesi',str(error),parent=parent)

    def effects_options(self,parent,source,start,end,ordinal,signature):
        context = (source,start,end,ordinal,signature,float(self.app.play_volume.get()))
        return EffectsDialog(parent,'Çıktı ses efektleri',context=context,
                             lock=self.effect_preview_lock,home=self.app.home,
                             before_preview=lambda:self.toggle_pause() if self.active else None).result

    def export_parts(self,*,options=None):
        if not self.parts or self.app.job or self.app.recording_session is not None or not self.source_valid():
            return
        parent = self.app.root.grab_current() or self.app.root
        source, ordinal, signature = self.path,self.audio_index,list(self.signature)
        parts = list(self.parts)
        preview = '\n'.join(f'{i+1}. {stamp(a)} – {stamp(b)}' for i,(a,b) in enumerate(parts))
        if not messagebox.askokcancel('Bölümleri birleştir',
                'Bölümler aşağıdaki sırayla tek FLAC dosyasına aktarılır:\n'+preview,parent=parent):
            return
        crossfade = 0
        if options is not None:
            effects,crossfade=options
        elif len(parts)>1:
            crossfade = simpledialog.askfloat('Bölüm geçişleri',
                'Yumuşak geçiş süresi (0–500 ms; 0 = kapalı). '
                'Geçişler toplam süreyi kısaltır; çok kısa bölümlerde süre otomatik sınırlanır. '
                'Tek bölüm efekt önizlemesi geçişleri içermez.',
                initialvalue=0,minvalue=0,maxvalue=500,parent=parent)
            if crossfade is None:
                return
        if options is None:
            effects = self.effects_options(parent,source,*parts[0],ordinal,signature)
        if effects is None:
            return
        destination = filedialog.asksaveasfilename(parent=parent,title='Birleşik ses klibini kaydet',
                      defaultextension='.flac',filetypes=[('FLAC ses','*.flac')],initialfile='birlesik-klip.flac')
        if not destination or self.app.job or self.app.recording_session is not None:
            return
        self.app.spawn([sys.executable,'-u','-m','sonalore','export-waveform-sequence',
                        str(source),destination,json.dumps(parts),str(ordinal),json.dumps(signature),
                        '--effects',json.dumps(effects),'--crossfade-ms',str(crossfade)],
                       cwd=self.app.home,kind='clip')

    def export_selection(self, parent=None):
        if parent is None:
            parent = self.app.root.grab_current() or self.app.root
        if not self.selection or not self.data or self.app.job or self.app.recording_session is not None:
            return
        if not self.source_valid():
            return
        source, signature, ordinal = self.path, list(self.signature), self.audio_index
        start, end = self.selection
        effects = self.effects_options(parent,source,start,end,ordinal,signature)
        if effects is None:
            return
        destination = filedialog.asksaveasfilename(parent=parent, title='Seçili sesi FLAC olarak aktar',
                    defaultextension='.flac', filetypes=[('FLAC ses', '*.flac')], initialfile='ses-klibi.flac')
        if not destination:
            return
        if Path(destination).exists() or Path(destination).is_symlink():
            messagebox.showwarning('Ses klibi', 'Mevcut dosyanın üzerine yazılmaz. Yeni bir ad seçin.', parent=parent)
            return
        if self.app.job or self.app.recording_session is not None:
            return
        self.app.spawn([sys.executable, '-u', '-m', 'sonalore', 'export-waveform-clip',
                        str(source), destination, str(start), str(end), str(ordinal), json.dumps(signature),'--effects',json.dumps(effects)],
                       cwd=self.app.home, kind='clip')

    def add_mark(self):
        if not self.data or self.marks_path is None or not self.source_valid():
            return
        parent = self.app.root.grab_current() or self.app.root
        identity = self.marks_path
        position = max(self.data['start'], min(self.position, self.data['end']-.001))
        note = simpledialog.askstring('Zaman işareti', f'{stamp(position)} · Not:',
                                      parent=parent, initialvalue='İşaret')
        if note is None or self.marks_path != identity or not self.source_valid():
            return
        try:
            self.marks = set_marker(identity, position, note)
        except (OSError, ValueError) as exc:
            messagebox.showwarning('Zaman işareti', str(exc), parent=parent)
        self.redraw()

    def open_marks(self):
        if not self.marks or self.marks_path is None or not self.source_valid():
            return
        parent = self.app.root.grab_current() or self.app.root
        identity = self.marks_path
        result = MarkerDialog(parent, list(self.marks)).result
        if not result or self.marks_path != identity or not self.source_valid():
            return
        action, ms = result
        if action == 'remove':
            try:
                self.marks = set_marker(identity, ms/1000, None)
            except (OSError, ValueError) as exc:
                messagebox.showwarning('Zaman işareti', str(exc), parent=parent)
            self.redraw()
        else:
            self.app.play(self.path, ms/1000, audio_index=self.audio_index)

    def show_stereo(self):
        if not self.data or not self.source_valid() or self.stereo_lock.locked():
            return
        lower,upper=self.data['start'],self.data['end']
        start,end=self.selection or (max(lower,min(self.position,upper)-5),upper)
        end=min(end,start+30)
        if end<=start:
            return
        parent=self.app.root.grab_current() or self.app.root
        open_stereo(parent,self.path,start,end,self.audio_index,list(self.signature),
                    self.stereo_lock,self.export_stereo_window,
                    preview_lock=self.effect_preview_lock,before_preview=self.before_stereo_preview)

    def before_stereo_preview(self):
        if self.app.job or self.app.recording_session is not None:
            return None
        if self.active:
            self.toggle_pause()
        return float(self.app.play_volume.get())

    def export_stereo_window(self,parent,source,start,end,ordinal,signature,left,right,mix=None):
        if self.app.job or self.app.recording_session is not None:
            return
        verify_playback_source(source,signature)
        dest=filedialog.asksaveasfilename(parent=parent,title='Stereo FLAC kaydet',
                 defaultextension='.flac',filetypes=[('FLAC ses','*.flac')],initialfile='stereo.flac')
        if not dest or self.app.job or self.app.recording_session is not None:
            return
        self.app.spawn([sys.executable,'-u','-m','sonalore','export-stereo',str(source),dest,
                        str(start),str(end),str(ordinal),json.dumps(signature),str(left),str(right),'--mix',json.dumps(mix)],
                       cwd=self.app.home,kind='clip')

    def show_tracks(self):
        if not self.data or not self.source_valid() or self.track_compare_lock.locked():
            return
        lower,upper=self.data['start'],self.data['end']
        if self.selection:
            start,end=self.selection
        else:
            start=max(lower,min(self.position,upper)-5)
            end=upper
        end=min(end,start+30)
        if end<=start:
            return
        parent=self.app.root.grab_current() or self.app.root
        open_tracks(parent,self.path,start,end,self.audio_index,list(self.signature),
                    self.track_compare_lock,self.app.play)

    def show_spectrogram(self):
        if not self.data or not self.source_valid():
            return
        if self.spectrogram_lock.locked():
            self.app.playback_state.set('Spektrogram analizi sürüyor')
            return
        lower,upper = self.data['start'],self.data['end']
        if self.selection:
            start,end = max(lower,self.selection[0]),min(upper,self.selection[1])
        else:
            start = max(lower,min(self.position,upper)-5)
            end = upper
        end = min(end,start+MAX_SECONDS)
        if end <= start:
            return
        parent = self.app.root.grab_current() or self.app.root
        open_spectrogram(parent,self.path,start,end,self.audio_index,list(self.signature),
                         self.spectrogram_lock)

    def seek_event(self, event):
        if self.data and (self.active or self.paused):
            event.widget.focus_set()
            fraction = max(0, min(1, event.x/max(1, event.widget.winfo_width())))
            self.seek(self.data['start'] + fraction*(self.data['end']-self.data['start']))

    def skip(self, delta):
        if self.data and (self.active or self.paused):
            self.seek(self.position + delta)
        return 'break'

    def seek(self, target):
        if not self.data or not (self.active or self.paused):
            return
        lower, upper = self.data['start'], self.data['end']
        if self.limit is not None:
            upper = min(upper, self.limit)
        if self.loop_range:
            lower = max(lower, self.loop_range[0])
            upper = min(upper, self.loop_range[1])
        target = max(lower, min(target, max(lower, upper-.1)))
        if not self.source_valid():
            return
        if self.paused:
            self.position = target
            self.redraw()
        else:
            self.restart(target)

    def source_valid(self):
        try:
            verify_playback_source(self.path, self.signature)
        except (OSError, ValueError, TypeError):
            self.app.stop_player()
            self.app.playback_state.set('Kaynak değişti veya bulunamadı')
            return False
        return True

    def restart(self, target):
        if not self.source_valid():
            return
        remaining = None if self.limit is None else max(.1, self.limit-target)
        if self.app.restart_playback(self.path, target, remaining, self.audio_index):
            self.start = self.position = target
            self.duration = remaining
            self.speed = float(self.app.play_speed.get())
            self.started = time.monotonic()
            self.active, self.paused = True, False
            self.redraw()
        else:
            self.stop()

    def toggle_pause(self):
        if self.paused:
            self.restart(self.position)
        elif self.active:
            self.position = self.start + max(0, time.monotonic()-self.started)*self.speed
            if self.limit is not None:
                self.position = min(self.position, max(self.start,self.limit-.1))
            self.app.terminate_player()
            self.active, self.paused = False, True
            self.app.playback_state.set('Duraklatıldı · yaklaşık konum')
            self.redraw()
        return 'break'

    def redraw(self):
        for view in list(self.views):
            if view.winfo_exists() and view.winfo_ismapped():
                self.draw(view)

    def draw(self, view):
        data = self.data
        fraction = 0 if not data else (self.position-data['start'])/(data['end']-data['start'])
        update_bars(view, data['peaks'] if data else (), self.app.dark, fraction)
        update_overlays(view, data, self.selection, self.marks, self.app.dark)
        update_ruler(view.ruler,data,self.app.dark)
        if view.levels.winfo_ismapped():
            draw_levels(view.levels,data,self.position,self.app.dark)
        if view.vad.winfo_ismapped():
            draw_vad(view.vad,self.current_vad(),data,self.app.dark)
        if data:
            label = f'{self.source_name[:30]} · {stamp(data["start"])[:8]} – {stamp(data["end"])[:8]}'
            if self.position >= data['end']:
                label += ' · önizleme sonu'
        else:
            label = {'idle': 'Ses dalgası · dinleme başladığında görünür',
                     'loading': 'Gerçek ses dalgası hazırlanıyor…',
                     'unavailable': 'Ses dalgası okunamadı · oynatma etkilenmez'}[self.state]
        if data and self.selection:
            start, end = self.selection
            label += f' · Seçim {stamp(start)} – {stamp(end)}'
        elif data:
            label += ' · Shift+sürükle: bölüm seç · F1: kısayollar'
        if self.loop_range:
            label += f' · A-B tekrar {self.loop_count}'
        view.caption.configure(text=label)
        view.clock.configure(text=f'~{stamp(self.position)[:8]}' if self.active or self.paused else '—')
        view.zoom_button.configure(text='Genel ▾' if self.zoom_seconds is None else f'{self.zoom_seconds} sn ▾')
        can_loop = bool(data and self.selection and self.selection[1]-self.selection[0] >= .5)
        view.loop_button.configure(text='Döngüyü kapat' if self.loop_range else 'A-B döngü',
                                   state='normal' if self.loop_range or can_loop else 'disabled')
        view.spectrum_button.configure(state='normal' if data else 'disabled')
        view.tracks_button.configure(state='normal' if data else 'disabled')
        view.stereo_button.configure(state='normal' if data else 'disabled')
        view.mark_button.configure(state='normal' if data and self.marks_path else 'disabled')
        view.marks_button.configure(text=f'İşaretler ({len(self.marks)})', state='normal' if self.marks else 'disabled')
        view.clip_button.configure(state='normal' if data and self.selection else 'disabled')
        view.export_button.configure(state='normal' if data and self.selection else 'disabled')
        view.clear_button.configure(state='normal' if self.selection else 'disabled')
        view.add_part_button.configure(state='normal' if data and self.selection else 'disabled')
        view.parts_button.configure(text=f'Bölümler / Kurtar ({len(self.parts)})',state='normal' if self.path else 'disabled')
        view.reset_parts_button.configure(state='normal' if self.parts else 'disabled')
        view.save_project_button.configure(state='normal' if self.parts and self.path else 'disabled')
        view.load_project_button.configure(state='normal' if self.path else 'disabled')
        view.trim_button.configure(state='normal' if data and data.get('rms') else 'disabled')
        view.vad_button.configure(text='VAD taranıyor…' if self.vad_busy else 'VAD tara',
                                  state='normal' if data and not self.vad_busy else 'disabled')
        enabled = self.active or self.paused
        vad = self.current_vad()
        view.region_report.configure(state='normal' if vad and vad.get('region_levels') and not self.vad_busy else 'disabled')
        has_speech = bool(vad and vad['speech'])
        for button,direction in ((view.prev_speech,-1),(view.next_speech,1)):
            target = speech_target(vad,self.position,direction) if has_speech else None
            button.configure(state='normal' if enabled and not self.loop_range and target is not None else 'disabled')
        view.keep_speech.configure(state='normal' if has_speech else 'disabled')
        view.pause_button.configure(text='Devam et' if self.paused else 'Duraklat',
                                    state='normal' if enabled else 'disabled')
        for button in (view.back_button, view.forward_button, view.zoom_button, view.goto_button):
            button.configure(state='normal' if enabled and data else 'disabled')
        view.configure(cursor='hand2' if enabled and data else '')
        callback = view.on_position() if view.on_position is not None else None
        if callback is not None:
            callback(self.path if enabled else None, self.audio_index, self.position)

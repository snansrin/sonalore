"""Shared playback visual: one bounded local worker and native Tk views."""
import math
import queue
import subprocess
import threading
import time
import weakref
from pathlib import Path
import tkinter as tk
from tkinter import ttk

from .report import stamp
from .waveform import playback_waveform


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


class PlaybackVisual:
    def __init__(self, app):
        self.app = app
        self.views = weakref.WeakSet()
        self.events = queue.Queue()
        self.generation = 0
        self.busy = False
        self.pending = None
        self.data = None
        self.state = 'idle'
        self.start = self.position = 0.0
        self.duration = None
        self.source_name = ''
        self.active = False
        self.speed = 1.0
        self.started = 0.0

    def attach(self, parent):
        frame = ttk.Frame(parent)
        frame.pack(fill='x', pady=(3, 0))
        view = tk.Canvas(frame, height=64, highlightthickness=0)
        view.pack(fill='x')
        view.caption = ttk.Label(frame, text='Ses dalgası · dinleme başladığında görünür')
        view.caption.pack(anchor='w')
        self.views.add(view)
        view.bind('<Configure>', lambda _: self.draw(view))
        self.draw(view)
        return frame

    def begin(self, path, start, duration, audio_index, speed):
        self.generation += 1
        self.start = self.position = float(start)
        self.duration = None if duration is None else float(duration)
        self.speed = float(speed)
        self.source_name = Path(path).name
        self.active = True
        self.started = time.monotonic()
        self.state, self.data = 'loading', None
        self.pending = (self.generation, path, self.start, self.duration, audio_index)
        self.launch()
        self.redraw()

    def launch(self):
        if self.busy or self.pending is None:
            return
        generation, path, start, duration, ordinal = self.pending
        self.pending = None
        self.busy = True
        events = self.events

        def worker():
            try:
                data = playback_waveform(path, start, duration, audio_index=ordinal)
                events.put((generation, data))
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                events.put((generation, None))

        threading.Thread(target=worker, daemon=True).start()

    def stop(self):
        self.generation += 1
        self.pending = self.data = None
        self.state = 'idle'
        self.active = False
        self.redraw()

    def poll(self, active):
        dirty = False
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
        if (active or self.active) and self.state != 'idle':
            self.position = self.start + max(0, time.monotonic()-self.started)*self.speed
            if self.duration is not None:
                self.position = min(self.position, self.start+self.duration)
            dirty = True
        self.active = active
        if dirty:
            self.redraw()

    def redraw(self):
        for view in list(self.views):
            if view.winfo_exists() and view.winfo_ismapped():
                self.draw(view)

    def draw(self, view):
        data = self.data
        fraction = 0 if not data else (self.position-data['start'])/(data['end']-data['start'])
        draw_bars(view, data['peaks'] if data else (), self.app.dark, fraction)
        if data:
            label = (f'{self.source_name[:36]} · {stamp(self.position)[:8]} yaklaşık · '
                     f'Dalga {stamp(data["start"])[:8]} – {stamp(data["end"])[:8]}')
            if self.position >= data['end']:
                label += ' · önizleme sonu'
        else:
            label = {'idle': 'Ses dalgası · dinleme başladığında görünür',
                     'loading': 'Gerçek ses dalgası hazırlanıyor…',
                     'unavailable': 'Ses dalgası okunamadı · oynatma etkilenmez'}[self.state]
        view.caption.configure(text=label)

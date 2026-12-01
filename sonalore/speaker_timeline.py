"""Compact source-time speaker strip for transcript review; no audio analysis."""
import hashlib
import math
import tkinter as tk
import weakref
from tkinter import ttk

from .media_clock import track_index
from .report import stamp

PALETTE = ('#3989ba', '#c97e37', '#4c9b76', '#9c77c5', '#c56887', '#6d8d38')


def speaker_color(label):
    if label == 'UNKNOWN':
        return '#80858f'
    digest = hashlib.sha256(str(label).encode('utf-8')).digest()
    return PALETTE[int.from_bytes(digest[:4], 'big') % len(PALETTE)]


def visible_turns(rows, start, end):
    """Clip source-time turns to the decoded window; keep simultaneous rows."""
    result = []
    if not (math.isfinite(start) and math.isfinite(end) and end > start):
        return result
    for ident, row in rows.items():
        lower, upper = float(row['start']), float(row['end'])
        if math.isfinite(lower) and math.isfinite(upper):
            lower, upper = max(start, lower), min(end, upper)
            if upper > lower:
                result.append((ident, lower, upper))
    return sorted(result, key=lambda turn: (turn[1], turn[2], str(turn[0])))


class SpeakerTimeline:
    def __init__(self, parent, editor):
        self.editor = weakref.ref(editor)
        self.canvas = tk.Canvas(parent, height=25, highlightthickness=0)
        self.canvas.pack(fill='x', pady=(3,0))
        self.caption = ttk.Label(parent, text='Konuşmacılar · ilgili kaynak dinlenirken görünür')
        self.caption.pack(anchor='w')
        self.cache = None
        self.turns = []
        self.canvas.bind('<Configure>', self.invalidate)
        self.canvas.bind('<Button-1>', self.jump)
        self.canvas.bind('<Motion>', self.hover)
        self.canvas.bind('<Leave>', self.leave)
        self.update()

    def context(self):
        editor = self.editor()
        if editor is None:
            return None, None
        visual = editor.app.playback_visual
        if (visual.path != editor.playing_source or
                visual.audio_index != track_index(editor.data) or not visual.data):
            return editor, None
        return editor, visual

    def invalidate(self, event=None):
        self.cache = None
        self.update()

    def update(self):
        editor, visual = self.context()
        if editor is None or not self.canvas.winfo_exists():
            return
        width = max(1, self.canvas.winfo_width())
        dark = editor.app.dark
        data = visual.data if visual else None
        key = (visual.generation if visual else None, width, dark)
        if key == self.cache:
            return
        self.cache = key
        self.turns = []
        self.canvas.configure(bg='#17212b' if dark else '#f4f6f9')
        self.canvas.delete('all')
        self.caption.configure(text='Konuşmacılar · ilgili kaynak dinlenirken görünür')
        if not data:
            return
        start, end = data['start'], data['end']
        if end <= start:
            return
        lanes = [-math.inf]*3
        for ident, a, b in visible_turns(editor.rows, start, end):
            free = next((i for i, value in enumerate(lanes) if value <= a), None)
            if free is None:
                # More than three overlapping segments: share the last lane.
                free = 2
            lanes[free] = max(lanes[free], b)
            label = editor.current_label(ident)
            x1, x2 = (a-start)/(end-start)*width, (b-start)/(end-start)*width
            y1, y2 = free*8+1, free*8+7
            self.canvas.create_rectangle(x1, y1, max(x1+1,x2), y2,
                                         fill=speaker_color(label), outline='')
            self.turns.append((x1,x2,y1,y2,a,b,label))
        self.caption.configure(text='Konuşmacılar · renkli şeride tıklayarak konuma git')

    def hit(self, event):
        return next((turn for turn in reversed(self.turns)
                     if turn[0] <= event.x <= max(turn[0]+1,turn[1])
                     and turn[2] <= event.y <= turn[3]), None)

    def hover(self, event):
        editor, visual = self.context()
        turn = self.hit(event)
        if editor and visual and turn:
            self.caption.configure(text=f'{editor.display_label(turn[6])} · {stamp(turn[4])[:8]} – {stamp(turn[5])[:8]}')
        else:
            self.leave()

    def leave(self, event=None):
        if self.turns:
            self.caption.configure(text='Konuşmacılar · renkli şeride tıklayarak konuma git')

    def jump(self, event):
        editor, visual = self.context()
        turn = self.hit(event)
        if visual and turn:
            visual.seek(turn[4])

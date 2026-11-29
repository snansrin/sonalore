"""Rounded, DPI-aware native ttk buttons with short color transitions."""
import math
import tkinter as tk
from tkinter import ttk
from .interaction import blend
from .ui_theme import ACCENT, DARK, INK, PAPER, SIDEBAR, WHITE

STEPS=6
PALETTES={
    (False,True):(ACCENT,'#3066ae','#174078',WHITE,'#d9e2ee','#64748b',ACCENT),
    (False,False):(WHITE,'#e1edff','#c6dcff',INK,'#edf0f4','#8493a7','#becbdb'),
    (True,True):('#e9c778','#f7dc9b','#c9a359','#17212b','#293c53','#9daec2','#e9c778'),
    (True,False):('#1d2c3c','#29476b','#355c8b','#eaf0f6','#202a37','#8b9aae','#3c516c'),
}


def rounded_image(master,radius,fill,border):
    size=radius*2+5
    img=tk.PhotoImage(master=master,width=size,height=size)
    center=radius-.5
    for y in range(size):
        dy=max(0,center-y,y-(size-1-center))
        inset=max(0,math.ceil(center-math.sqrt(max(0,center*center-dy*dy))))
        if size-inset<=inset: continue
        img.put(border,to=(inset,y,size-inset,y+1))
        if 0<y<size-1 and size-inset-1>inset+1:
            img.put(fill,to=(inset+1,y,size-inset-1,y+1))
    return img


class MotionButtons:
    """Actual ttk.Button semantics: keyboard invocation, disabled state and focus."""
    def __init__(self,root,family,enabled):
        self.root,self.family,self.enabled=root,family,enabled
        self.style=ttk.Style(root)
        self.dark=False
        self.radius=max(5,round(root.winfo_fpixels('1i')*6/96))
        self.images=[]
        self.buttons=[]
        for dark in (False,True):
            for primary in (False,True):
                self.build(dark,primary)

    @staticmethod
    def name(dark,primary,step,surface=''):
        return f'Sona{int(dark)}{int(primary)}{step}{surface}.TButton'

    def image(self,fill,border):
        img=rounded_image(self.root,self.radius,fill,border)
        self.images.append(img)
        return img

    def build(self,dark,primary):
        base,hover,pressed,fg,disabled,muted,border=PALETTES[dark,primary]
        press=self.image(pressed,pressed)
        inactive=self.image(disabled,disabled)
        for step in range(STEPS+1):
            color=blend(base,hover,step/STEPS)
            normal=self.image(color,border)
            focus=self.image(color,'#8ebdff' if dark else '#2158b4')
            name=self.name(dark,primary,step)
            element=name+'.rounded'
            self.style.element_create(element,'image',normal,('disabled',inactive),('pressed',press),('focus',focus),
                                      border=self.radius,padding=(3,2,3,2),sticky='nsew')
            for suffix, color in (('',WHITE), ('P',PAPER), ('S',SIDEBAR)):
                variant=self.name(dark,primary,step,suffix)
                surface=DARK[color] if dark else color
                self.style.layout(variant,[(element,{'sticky':'nsew','children':[
                    ('Button.padding',{'sticky':'nsew','children':[('Button.label',{'sticky':'nsew'})]})]})])
                self.style.configure(variant,font=(self.family,10,'bold'),padding=(11,5),foreground=fg,
                                     background=surface,anchor='center')
                self.style.map(variant,foreground=[('disabled',muted),('!disabled',fg)],
                               background=[('disabled',surface),('!disabled',surface)])

    def button(self,parent,text,command,primary=False):
        background = str(parent.cget('background'))
        surface = ('P' if background in (PAPER,DARK[PAPER]) else
                   'S' if background in (SIDEBAR,DARK[SIDEBAR]) else '')
        widget=ttk.Button(parent,text=text,command=command,takefocus=True,
                          cursor='hand2',width=0,style=self.name(self.dark,primary,0,surface))
        self.buttons=[w for w in self.buttons if w.winfo_exists()]
        self.buttons.append(widget)
        widget.motion_step=0
        widget.motion_target=0
        widget.motion_timer=None
        widget.motion_primary=primary
        widget.motion_surface=surface
        def cancel():
            if widget.motion_timer is not None:
                try: widget.after_cancel(widget.motion_timer)
                except tk.TclError: pass
                widget.motion_timer=None
        def transition(target):
            cancel()
            widget.motion_target=target
            if widget.instate(['disabled']): target=0
            def tick():
                widget.motion_timer=None
                if not widget.winfo_exists(): return
                if widget.instate(['disabled']):
                    widget.motion_step=0
                elif not self.enabled():
                    widget.motion_step=target
                elif widget.motion_step<target:
                    widget.motion_step+=1
                elif widget.motion_step>target:
                    widget.motion_step-=1
                widget.configure(style=self.name(self.dark,primary,widget.motion_step,surface))
                if widget.motion_step!=target and not widget.instate(['disabled']):
                    widget.motion_timer=widget.after(18,tick)
            tick()
        widget.bind('<Enter>',lambda _:transition(STEPS),add='+')
        widget.bind('<Leave>',lambda _:transition(0),add='+')
        widget.bind('<Destroy>',lambda _:cancel(),add='+')
        return widget

    def set_dark(self,dark):
        self.dark=dark
        for widget in self.buttons:
            if widget.winfo_exists():
                widget.configure(style=self.name(dark,widget.motion_primary,widget.motion_step,widget.motion_surface))

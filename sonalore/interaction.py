"""Brief, optional motion; no animation loop while idle."""
import sys
import tkinter as tk


def system_motion_enabled():
    if sys.platform != 'win32':
        return True
    try:
        import ctypes
        enabled = ctypes.c_int(1)
        # SPI_GETCLIENTAREAANIMATION
        ok = ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0)
        return bool(enabled.value) if ok else False
    except (AttributeError, OSError):
        return False


def blend(first, second, fraction):
    a = tuple(int(first[i:i+2],16) for i in (1,3,5))
    b = tuple(int(second[i:i+2],16) for i in (1,3,5))
    return '#'+''.join(f'{round(x+(y-x)*fraction):02x}' for x,y in zip(a,b))


def hover_motion(widget, base, highlight, enabled):
    timer = None
    def stop():
        nonlocal timer
        if timer is not None:
            try: widget.after_cancel(timer)
            except tk.TclError: pass
            timer = None
    def change(target):
        stop()
        if widget.cget('state') == 'disabled':
            widget.configure(bg=base); return
        if not enabled():
            widget.configure(bg=target); return
        origin = widget.cget('bg')
        def tick(step):
            nonlocal timer
            timer = None
            if not widget.winfo_exists(): return
            if not enabled() or widget.cget('state')=='disabled':
                widget.configure(bg=base if widget.cget('state')=='disabled' else target); return
            widget.configure(bg=blend(origin,target,step/6))
            if step < 6: timer = widget.after(18,lambda:tick(step+1))
        tick(1)
    widget.bind('<Enter>',lambda _:change(highlight),add='+')
    widget.bind('<Leave>',lambda _:change(base),add='+')
    widget.bind('<Destroy>',lambda _:stop(),add='+')

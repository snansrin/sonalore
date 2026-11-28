"""Native typography and Windows DPI awareness, without extra GUI dependencies."""
import sys
import tkinter as tk
from tkinter import font, ttk

INK = '#17212b'
PAPER = '#f5f6f8'
WHITE = '#ffffff'
MUTED = '#53616e'
ACCENT = '#2158b4'
LINE = '#d6dce4'
SELECT = '#e0eafb'


def enable_dpi_awareness():
    """Call before creating any HWND. PMv2 first, then older Windows APIs."""
    if sys.platform != 'win32':
        return
    import ctypes
    try:
        if ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except (AttributeError, OSError):
        pass
    try:
        if ctypes.windll.shcore.SetProcessDpiAwareness(2) == 0:
            return
    except (AttributeError, OSError):
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except (AttributeError, OSError):
        pass


def create_root():
    enable_dpi_awareness()
    root = tk.Tk()
    if sys.platform == 'win32':
        import ctypes
        try:
            root.update_idletasks()
            dpi = ctypes.windll.user32.GetDpiForWindow(ctypes.c_void_p(root.winfo_id()))
            if dpi:
                root.tk.call('tk', 'scaling', dpi / 72.0)
        except (AttributeError, OSError, tk.TclError):
            pass
    return root


def configure(root):
    families = set(font.families(root))
    family = 'Segoe UI' if 'Segoe UI' in families else 'DejaVu Sans' if 'DejaVu Sans' in families else font.nametofont('TkDefaultFont').actual('family')
    for name in ('TkDefaultFont', 'TkTextFont', 'TkMenuFont', 'TkHeadingFont'):
        font.nametofont(name).configure(family=family, size=11)
    root.option_add('*Font', (family, 11))
    style = ttk.Style(root)
    style.theme_use('clam')
    style.configure('.', font=(family, 11), foreground=INK, background=PAPER)
    style.configure('TNotebook', background=PAPER, borderwidth=0, tabmargins=0)
    style.configure('TNotebook.Tab', padding=(13, 9), background=PAPER, foreground=MUTED, borderwidth=0)
    style.map('TNotebook.Tab', background=[('selected', WHITE), ('active', SELECT)], foreground=[('selected', ACCENT)])
    style.configure('TProgressbar', background=ACCENT, troughcolor=LINE, borderwidth=0, lightcolor=ACCENT, darkcolor=ACCENT, thickness=6)
    style.configure('TCombobox', padding=5, fieldbackground=WHITE, foreground=INK, bordercolor=LINE, arrowsize=15)
    style.map('TCombobox', fieldbackground=[('readonly', WHITE)], foreground=[('readonly', INK)])
    style.configure('TEntry', padding=6, fieldbackground=WHITE, bordercolor=LINE)
    style.configure('TCheckbutton', background=PAPER, foreground=INK)
    return family

"""Native typography and Windows DPI awareness, without extra GUI dependencies."""
import os
import subprocess
import sys
from pathlib import Path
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


APP_ID = 'SonaLore.Studio.Desktop'
APP_ICON = Path(__file__).resolve().parents[1] / 'SonaLore-quill-v4.ico'


def refresh_windows_shortcut():
    """Apply a newer icon on the first launch after a fast-forward update."""
    if sys.platform != 'win32' or os.environ.get('SONALORE_SHORTCUT_ICON') == APP_ICON.name:
        return
    root = APP_ICON.parent
    host = Path(os.environ.get('SystemRoot', r'C:\Windows'))/'System32'/'wscript.exe'
    try:
        subprocess.Popen([str(host), '//B', '//Nologo', str(root/'SonaLore.vbs'), '--shortcut-only'],
                         cwd=root, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except OSError:
        # Older shortcuts still load the current app and can refresh on the next launch.
        pass


def set_windows_app_identity():
    """Give Windows Shell a stable identity independent of python.exe."""
    if sys.platform != 'win32':
        return False
    import ctypes
    try:
        setter = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
        setter.argtypes = [ctypes.c_wchar_p]
        setter.restype = ctypes.c_long
        return setter(APP_ID) == 0
    except (AttributeError, OSError):
        return False


def set_window_icon(root):
    """Set both the Tk default for child windows and this window's icon."""
    if sys.platform != 'win32':
        return
    try:
        root.iconbitmap(default=str(APP_ICON))
        root.iconbitmap(str(APP_ICON))
    except tk.TclError:
        # Tk builds differ in support for PNG-compressed ICO entries.
        pass

    # Load the same ICO using Windows itself, independent of Tk's decoder.
    import ctypes
    from ctypes import wintypes
    try:
        user = ctypes.windll.user32
        ancestor = user.GetAncestor
        ancestor.argtypes = [wintypes.HWND, wintypes.UINT]
        ancestor.restype = wintypes.HWND
        hwnd = ancestor(root.winfo_id(), 2)
        if not hwnd:
            return
        load = user.LoadImageW
        load.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
        load.restype = wintypes.HANDLE
        send = user.SendMessageW
        send.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        send.restype = ctypes.c_ssize_t
        destroy = user.DestroyIcon
        destroy.argtypes = [wintypes.HICON]
        destroy.restype = wintypes.BOOL
        metrics = user.GetSystemMetrics
        metrics.argtypes = [ctypes.c_int]
        metrics.restype = ctypes.c_int
        metrics_for_dpi = getattr(user, 'GetSystemMetricsForDpi', None)
        window_dpi = getattr(user, 'GetDpiForWindow', None)
        if metrics_for_dpi and window_dpi:
            metrics_for_dpi.argtypes = [ctypes.c_int, wintypes.UINT]
            metrics_for_dpi.restype = ctypes.c_int
            window_dpi.argtypes = [wintypes.HWND]
            window_dpi.restype = wintypes.UINT
            dpi = window_dpi(hwnd)
        else:
            dpi = 0
        icons = {}
        for kind, x, y in ((0, 49, 50), (1, 11, 12)):
            width, height = (metrics_for_dpi(x, dpi), metrics_for_dpi(y, dpi)) if dpi else (metrics(x), metrics(y))
            handle = load(None, str(APP_ICON), 1, width, height, 0x0010)
            if handle:
                previous = send(hwnd, 0x0080, kind, handle)
                icons[kind] = (handle, previous)
        root._sonalore_native_icons = icons

        def release(event):
            if event.widget is root:
                # Detach our handles before destroying them; Tk owns the old ones.
                for kind, (handle, previous) in icons.items():
                    if send(hwnd, 0x007F, kind, 0) == handle:
                        send(hwnd, 0x0080, kind, previous)
                    destroy(handle)
                icons.clear()
        root.bind('<Destroy>', release, add='+')
    except (AttributeError, OSError, tk.TclError):
        # The window is still usable with its Tk icon.
        pass


def create_root():
    set_windows_app_identity()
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
    set_window_icon(root)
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

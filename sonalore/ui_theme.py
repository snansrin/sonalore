"""Native typography and Windows DPI awareness, without extra GUI dependencies."""
import os
import subprocess
import sys
from pathlib import Path
import tkinter as tk
from tkinter import font, ttk

INK = '#17212b'
PAPER = '#edf2f8'
WHITE = '#ffffff'
SIDEBAR = '#dce6f2'
MUTED = '#4c5b70'
ACCENT = '#214f98'
LINE = '#c4d1e1'
SELECT = '#dce9fd'
CONTROL_BORDER = '#718198'
DARK = {WHITE:'#17212b', PAPER:'#101820', SIDEBAR:'#182735', INK:'#eaf0f6',
        MUTED:'#b8c5d2', LINE:'#455361', CONTROL_BORDER:'#788da1', SELECT:'#294368'}
ACTIVE_LINK = '#aacbff'
BRAND_LIGHT = '#85521c'
BRAND_DARK = '#ffeec1'


def brand_drawing(root, source, dark=False):
    """Reuse the existing gold quill/wave silhouette without its icon tile.

    The packaged app icon is left untouched for Windows Shell. Tk creates
    a transparent, monochrome brand drawing for the application header.
    """
    drawing = tk.PhotoImage(master=root, width=source.width(), height=source.height())
    color = BRAND_DARK if dark else BRAND_LIGHT
    for y in range(source.height()):
        for x in range(source.width()):
            if source.transparency_get(x, y):
                continue
            red, green, blue = source.get(x, y)
            # The original quill and waveform are gold; the tile is blue.
            if red > blue + 16 and green > blue + 8:
                drawing.put(color, to=(x, y))
    return drawing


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
APP_ICON = Path(__file__).resolve().with_name('logo.ico')


def refresh_windows_shortcut():
    """Apply a newer icon on the first launch after a fast-forward update."""
    if sys.platform != 'win32':
        return
    runtime=Path(sys.prefix)
    install=runtime.parent
    if runtime.name=='runtime' and (install/'installed.json').is_file() and (install/'launch_studio.py').is_file():
        try:
            dest=install/'SonaLore.ico'
            payload=APP_ICON.read_bytes()
            if not dest.is_file() or dest.read_bytes()!=payload:
                temp=install/'SonaLore.icon.tmp'
                temp.write_bytes(payload)
                temp.replace(dest)
                import ctypes
                ctypes.windll.shell32.SHChangeNotify(0x08000000,0,None,None)
        except (OSError,AttributeError):
            pass
        return
    root = APP_ICON.parent.parent
    if not (root/'SonaLore.vbs').is_file() or os.environ.get('SONALORE_SHORTCUT_ICON') in ('SonaLore-quill-v5.ico',APP_ICON.name):
        return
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


def apply_theme(root, dark=False):
    colors = DARK if dark else {}
    paper, surface, ink, muted, line, selected = (
        colors.get(color, color) for color in (PAPER, WHITE, INK, MUTED, LINE, SELECT)
    )
    accent = ACTIVE_LINK if dark else ACCENT
    style = ttk.Style(root)
    style.configure('.', foreground=ink, background=paper, bordercolor=line,
                    lightcolor=paper, darkcolor=paper, focuscolor=accent)
    # Navigation is a low-emphasis surface; the selected destination is distinct
    # from action buttons and retains a visible keyboard-focus state.
    nav_surface = colors.get(SIDEBAR, SIDEBAR)
    for name, bg, fg, weight in (
        ('WorkspaceNav.TButton', nav_surface, ink, 'normal'),
        ('WorkspaceSelected.TButton', selected, accent, 'bold'),
    ):
        style.configure(name, background=bg, foreground=fg, borderwidth=1,
                        bordercolor=bg, lightcolor=bg, darkcolor=bg,
                        anchor='w', padding=(10, 7), font=(font.nametofont('TkDefaultFont').actual('family'), 10, weight))
        style.map(name, background=[('pressed', selected), ('active', selected)],
                  foreground=[('active', accent)],
                  bordercolor=[('focus', accent), ('active', line)])
    style.configure('WorkspaceRail.TFrame', background=nav_surface)
    style.configure('WorkspaceRail.TLabel', background=nav_surface, foreground=muted)
    style.configure('WorkspaceCard.TFrame', background=surface, relief='solid', borderwidth=1, bordercolor=line)
    style.configure('WorkspaceValue.TLabel', background=surface, foreground=ink)
    style.configure('WorkspaceCaption.TLabel', background=surface, foreground=muted)
    style.configure('WorkspaceMuted.TLabel', background=paper, foreground=muted)
    action_bg, action_fg = ('#e9c778', INK) if dark else (ACCENT, WHITE)
    style.configure('WorkspacePrimary.TButton', background=action_bg, foreground=action_fg,
                    bordercolor=action_bg, lightcolor=action_bg, darkcolor=action_bg, padding=(10,6))
    style.map('WorkspacePrimary.TButton',
              background=[('disabled',line),('active','#f7dc9b' if dark else '#183e7c')],
              foreground=[('disabled',muted),('active',action_fg)],
              bordercolor=[('focus',accent)])
    for name, shades in {'records':('#e3edff','#243a55'),'segments':('#eee8fa','#382e50'),
                         'decisions':('#e1f2e9','#243e35'),'tasks':('#fbefdf','#453829')}.items():
        bg=shades[int(dark)]
        style.configure(f'WorkspaceMetric.{name}.TFrame',background=bg,borderwidth=0)
        style.configure(f'WorkspaceMetricValue.{name}.TLabel',background=bg,foreground=ink)
        style.configure(f'WorkspaceMetricCaption.{name}.TLabel',background=bg,foreground=muted)
    style.configure('Treeview', background=surface, fieldbackground=surface, foreground=ink,
                    rowheight=max(26, round(root.winfo_fpixels('1i') * 28 / 96)), bordercolor=line)
    style.map('Treeview', background=[('selected', selected)], foreground=[('selected', ink)])
    style.configure('Treeview.Heading', background=paper, foreground=ink, padding=(6, 5))
    style.configure('TNotebook', background=surface, borderwidth=0, tabmargins=0)
    style.configure('TNotebook.Tab', padding=(12, 7), foreground=muted, background=paper, borderwidth=0)
    style.map('TNotebook.Tab', background=[('selected', selected), ('active', surface)],
              foreground=[('selected', accent), ('active', ink)])
    style.configure('TProgressbar', background=ACCENT, troughcolor=line, borderwidth=0,
                    lightcolor=ACCENT, darkcolor=ACCENT, thickness=5)
    style.configure('TCombobox', padding=5, fieldbackground=surface, foreground=ink,
                    bordercolor=line, arrowcolor=ink, arrowsize=14)
    style.map('TCombobox', fieldbackground=[('readonly', surface)], foreground=[('readonly', ink)])
    style.configure('TEntry', padding=5, fieldbackground=surface, bordercolor=line)
    style.map('TEntry', bordercolor=[('focus', accent)])
    style.configure('TCheckbutton', background=paper, foreground=ink)
    style.configure('TMenubutton', padding=(9,5), background=surface, arrowcolor=ink)
    style.configure('Vertical.TScrollbar', background=line, troughcolor=surface, arrowcolor=muted, arrowsize=11)


def configure(root):
    families = set(font.families(root))
    family = 'Segoe UI' if 'Segoe UI' in families else 'DejaVu Sans' if 'DejaVu Sans' in families else font.nametofont('TkDefaultFont').actual('family')
    for name in ('TkDefaultFont', 'TkTextFont', 'TkMenuFont', 'TkHeadingFont'):
        font.nametofont(name).configure(family=family, size=11)
    root.option_add('*Font', (family, 11))
    style = ttk.Style(root)
    style.theme_use('clam')
    style.configure('.', font=(family, 11))
    apply_theme(root)
    return family

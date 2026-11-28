"""Windows windowed bootstrap: run the normal locked updater without a console."""
import os
from pathlib import Path
import subprocess
import sys
import tkinter as tk
from tkinter import messagebox, ttk

ROOT = Path(__file__).resolve().parents[1]


def console_python(executable):
    path = Path(executable)
    return path.with_name('python.exe') if path.name.lower() == 'pythonw.exe' else path


def launch_command(root=ROOT, executable=sys.executable):
    return [str(console_python(executable)), '-u', str(root / 'scripts' / 'launch.py'), 'desktop']


def main():
    sys.path.insert(0, str(ROOT))
    from sonalore.privacy import private_home
    from sonalore.ui_theme import create_root, configure
    root = create_root()
    configure(root)
    root.title('SonaLore Studio'); root.resizable(False, False)
    try: root.iconbitmap(str(ROOT / 'SonaLore.ico'))
    except tk.TclError: pass
    frame = ttk.Frame(root, padding=24); frame.pack(fill='both', expand=True)
    ttk.Label(frame, text='SonaLore Studio', font=('Segoe UI', 16, 'bold')).pack(anchor='w')
    status = tk.StringVar(value='GitHub güncellemeleri kontrol ediliyor…')
    ttk.Label(frame, textvariable=status, wraplength=380).pack(anchor='w', pady=(10, 12))
    bar = ttk.Progressbar(frame, mode='indeterminate', length=350); bar.pack(fill='x'); bar.start(14)
    root.protocol('WM_DELETE_WINDOW', lambda: messagebox.showinfo('SonaLore', 'Başlangıç işlemi devam ediyor.', parent=root))
    last_lines = []
    try:
        log_dir = private_home() / 'logs'; log_dir.mkdir(exist_ok=True)
        log = log_dir / f'startup-{os.getpid()}.log'
        # Keep only a small number of previous startup logs. Never touch reports or caches.
        for old in sorted(log_dir.glob('startup-*.log'), key=lambda p: p.stat().st_mtime, reverse=True)[4:]:
            try: old.unlink()
            except OSError: pass
    except (OSError, ValueError) as exc:
        messagebox.showerror('SonaLore başlangıcı', str(exc), parent=root); root.destroy(); return 1

    # File-backed output lets the splash exit without breaking the updater's pipe.
    # The updater still owns its lock until the actual desktop process exits.
    try:
        with log.open('wb') as output:
            env = dict(os.environ, SONALORE_WINDOWED='1', PYTHONIOENCODING='utf-8')
            proc = subprocess.Popen(launch_command(), cwd=ROOT, env=env,
                                    stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
                                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except OSError as exc:
        messagebox.showerror('SonaLore başlatılamadı', str(exc), parent=root); root.destroy(); return 1

    position = 0
    pending = b''
    result = 0

    def poll():
        nonlocal position, pending, result
        try:
            with log.open('rb') as source:
                source.seek(position)
                block = source.read(65536)
                position = source.tell()
        except OSError:
            block = b''
        code = proc.poll()
        lines = (pending + block).split(b'\n')
        pending = lines.pop()
        if code is not None and not block and pending:
            lines.append(pending); pending = b''
        for raw in lines:
            value = raw.decode('utf-8', errors='replace').strip()
            last_lines.append(value); del last_lines[:-12]
            if value == '@desktop-ready':
                bar.stop(); root.destroy(); return
            if value.startswith('@startup '):
                status.set(value[9:])
            elif value.startswith(('Sürüm', 'Güncellendi', 'Güncelleme', 'Installing', 'Collecting', 'Downloading')):
                status.set(value[:160])
        if code is not None and not block:
            if code:
                result = code
                bar.stop()
                messagebox.showerror('SonaLore başlatılamadı', f'Başlangıç işlemi başarısız ({code}).\n\n' + "\n".join(last_lines[-3:])[:900] + f'\n\nGünlük: {log}', parent=root)
            root.destroy(); return
        root.after(75, poll)

    root.after(75, poll); root.mainloop(); return result


if __name__ == '__main__':
    raise SystemExit(main())

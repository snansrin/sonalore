"""Windows windowed bootstrap: run the normal locked updater without a console."""
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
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
    events = queue.Queue()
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

    def worker():
        code = 1
        try:
            with log.open('w', encoding='utf-8') as output:
                env = dict(os.environ, SONALORE_WINDOWED='1', PYTHONIOENCODING='utf-8')
                with subprocess.Popen(launch_command(), cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as proc:
                    for line in proc.stdout:
                        output.write(line); output.flush(); events.put(('line', line.strip()))
                    code = proc.wait()
        except OSError as exc:
            events.put(('line', str(exc)))
        events.put(('done', code))

    def poll():
        for _ in range(100):
            try: kind, value = events.get_nowait()
            except queue.Empty: break
            if kind == 'done':
                if value:
                    root.deiconify(); bar.stop()
                    messagebox.showerror('SonaLore başlatılamadı', f'Başlangıç işlemi başarısız ({value}).\n\n' + "\n".join(last_lines[-3:])[:900] + f'\n\nGünlük: {log}', parent=root)
                root.destroy(); return
            last_lines.append(value); del last_lines[:-12]
            if value == '@desktop-ready':
                bar.stop(); root.withdraw()
            elif value.startswith('@startup '):
                status.set(value[9:])
            elif value.startswith(('Sürüm', 'Güncellendi', 'Güncelleme', 'Installing', 'Collecting', 'Downloading')):
                status.set(value[:160])
        root.after(75, poll)

    threading.Thread(target=worker, daemon=True).start()
    root.after(75, poll); root.mainloop(); return 0


if __name__ == '__main__':
    raise SystemExit(main())

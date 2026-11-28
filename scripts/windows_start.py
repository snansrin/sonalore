"""Silent Windows bootstrap. Only the real desktop creates a normal window."""
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def console_python(executable):
    path = Path(executable)
    return path.with_name('python.exe') if path.name.lower() == 'pythonw.exe' else path


def launch_command(root=ROOT, executable=sys.executable):
    return [str(console_python(executable)), '-u', str(root / 'scripts' / 'launch.py'), 'desktop']


def show_error(message):
    # A native error dialog is the only window the bootstrap may create.
    if os.name == 'nt':
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, message, 'SonaLore Studio', 0x10)
    elif sys.stderr is not None:
        print(message, file=sys.stderr)


def main():
    sys.path.insert(0, str(ROOT))
    from sonalore.privacy import private_home
    last_lines = []
    try:
        log_dir = private_home() / 'logs'; log_dir.mkdir(exist_ok=True)
        log = log_dir / f'startup-{os.getpid()}.log'
        for old in sorted(log_dir.glob('startup-*.log'), key=lambda p: p.stat().st_mtime, reverse=True)[4:]:
            try: old.unlink()
            except OSError: pass
        # No live pipe or Tk window; the updater retains its lock independently.
        with log.open('wb') as output:
            env = dict(os.environ, SONALORE_WINDOWED='1', PYTHONIOENCODING='utf-8')
            proc = subprocess.Popen(launch_command(), cwd=ROOT, env=env,
                                    stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
                                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, ValueError) as exc:
        show_error(f'SonaLore başlatılamadı: {exc}'); return 1

    position = 0
    pending = b''
    while True:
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
            if value == '@desktop-ready':
                return 0
            last_lines.append(value); del last_lines[:-12]
        if code is not None and not block:
            if code:
                show_error(f'Başlangıç işlemi başarısız ({code}).\n\n' + '\n'.join(last_lines[-3:])[:900] + f'\n\nGünlük: {log}')
            return code
        time.sleep(.1)


if __name__ == '__main__':
    raise SystemExit(main())

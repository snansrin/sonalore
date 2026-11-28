"""Explicit local microphone capture through FFmpeg DirectShow on Windows."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path


def parse_devices(stderr):
    found=[]
    pending=None
    for line in stderr.splitlines():
        match=re.search(r'"([^"]+)"\s+\(audio\)\s*$',line)
        if match:
            pending=match.group(1)
            found.append((pending,pending))
        elif pending and 'Alternative name' in line:
            alternative=re.search(r'Alternative name\s+"([^"]+)"',line)
            if alternative: found[-1]=(pending,alternative.group(1))
            pending=None
        else:
            pending=None
    return list(dict.fromkeys(found))


def microphones():
    if sys.platform!='win32':
        raise ValueError('Bu ilk mikrofon sürümü Windows içindir.')
    exe=shutil.which('ffmpeg')
    if not exe: raise ValueError('FFmpeg bulunamadı.')
    r=subprocess.run([exe,'-hide_banner','-list_devices','true','-f','dshow','-i','dummy'],
                     capture_output=True,encoding='utf-8',errors='replace',timeout=12,
                     creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    devices=parse_devices(r.stderr)
    if not devices: raise ValueError('Mikrofon bulunamadı. Windows mikrofon izinlerini kontrol edin.')
    return devices


def capture_command(exe,device,path):
    if not device or '\0' in device: raise ValueError('Geçersiz mikrofon.')
    return [exe,'-hide_banner','-loglevel','warning','-n','-f','dshow','-i','audio='+device,
            '-vn','-c:a','flac',str(path)]


class Recording:
    def __init__(self,home,device):
        if sys.platform!='win32': raise ValueError('Mikrofon kaydı şimdilik Windows içindir.')
        exe=shutil.which('ffmpeg')
        if not exe: raise ValueError('FFmpeg bulunamadı.')
        parent=Path(home)/'recordings'
        parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        folder=Path(tempfile.mkdtemp(prefix=datetime.now().strftime('%Y-%m-%d_%H-%M-%S-'),dir=parent))
        self.path=folder/'toplanti.flac'
        self.log=folder/'capture.log'
        self.started=time.monotonic(); self.stop_at=None
        with self.log.open('wb') as errors:
            self.process=subprocess.Popen(capture_command(exe,device,self.path),stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,stderr=errors,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))

    def stop(self):
        if self.stop_at is not None: return
        self.stop_at=time.monotonic()
        if self.process.poll() is None:
            try:
                self.process.stdin.write(b'q\n'); self.process.stdin.flush()
            except (OSError,ValueError):
                self.process.terminate()

    def poll(self):
        code=self.process.poll()
        if code is None and self.stop_at is not None and time.monotonic()-self.stop_at>12:
            self.process.kill()
        return code

    def usable(self):
        return self.process.poll()==0 and self.stop_at is not None and self.path.is_file() and self.path.stat().st_size>8192

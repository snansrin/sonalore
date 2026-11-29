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


def capture_command(exe,device,path,live=False,*,meter=False):
    if not device or '\0' in device: raise ValueError('Geçersiz mikrofon.')
    args=[exe,'-hide_banner','-loglevel','warning','-n','-f','dshow','-i','audio='+device,
          '-map','0:a:0','-vn','-c:a','flac',str(path)]
    if live or meter: args+=['-map','0:a:0','-vn','-ac','1','-ar','16000','-c:a','pcm_s16le','-f','s16le','pipe:1']
    return args


RECORDING_DISK_RESERVE = 32 * 1024**2
CAPTURE_PENDING = 'capture-pending-v1.json'


def flac_sample_count(path):
    """Read finalized STREAMINFO only; this is not a full decode integrity check."""
    try:
        with Path(path).open('rb') as stream:
            header=stream.read(42)
        if len(header)!=42 or header[:4]!=b'fLaC' or header[4]&127!=0 or int.from_bytes(header[5:8],'big')!=34:
            return 0
        return int.from_bytes(header[18:26],'big') & ((1<<36)-1)
    except OSError:
        return 0


def capture_pending(home):
    """Only marked, application-owned captures. Never discover arbitrary media."""
    from .core import load
    parent=Path(home)/'recordings'
    if not parent.is_dir() or parent.is_symlink() or parent.resolve()!=Path(home).resolve()/'recordings':
        return []
    found=[]
    for marker in parent.glob('*/'+CAPTURE_PENDING):
        folder=marker.parent
        try:
            if folder.is_symlink() or folder.resolve()!=parent.resolve()/folder.name or marker.is_symlink():
                continue
            if not marker.is_file() or marker.stat().st_size>4096:
                continue
            if load(marker)!={'version':1,'filename':'toplanti.flac'}:
                continue
            path=folder/'toplanti.flac'
            if path.is_symlink() or (path.exists() and path.resolve()!=folder.resolve()/path.name):
                continue
            found.append((path,path.is_file() and flac_sample_count(path)>0))
        except (OSError,ValueError):
            continue
    return sorted(found,key=lambda item:item[0].parent.name,reverse=True)


def mark_capture_queued(path):
    """Clear only the recovery marker, never any original audio."""
    try:
        (Path(path).parent/CAPTURE_PENDING).unlink(missing_ok=True)
        return True
    except OSError:
        return False


class Recording:
    def __init__(self,home,device,*,live=False,language='auto'):
        if sys.platform!='win32': raise ValueError('Mikrofon kaydı şimdilik Windows içindir.')
        exe=shutil.which('ffmpeg')
        if not exe: raise ValueError('FFmpeg bulunamadı.')
        parent=Path(home)/'recordings'
        parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        if shutil.disk_usage(parent).free < RECORDING_DISK_RESERVE:
            raise ValueError('Kayıt için en az 32 MiB boş disk alanı gerekli.')
        folder=Path(tempfile.mkdtemp(prefix=datetime.now().strftime('%Y-%m-%d_%H-%M-%S-'),dir=parent))
        self.path=folder/'toplanti.flac'
        self.log=folder/'capture.log'
        from .core import save
        save(folder/CAPTURE_PENDING,{'version':1,'filename':self.path.name})
        self.started=time.monotonic(); self.stop_at=None
        self.next_disk_check = self.started + 2
        self.low_disk = False
        self.preview=None
        with self.log.open('wb') as errors:
            self.process=subprocess.Popen(capture_command(exe,device,self.path,live,meter=True),stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,stderr=errors,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        from .live_preview import LivePreview
        self.preview=LivePreview(self.process.stdout,language,enabled=live)

    def stop(self):
        if self.stop_at is not None: return
        self.stop_at=time.monotonic()
        if self.process.poll() is None:
            try:
                self.process.stdin.write(b'q\n'); self.process.stdin.flush()
            except (OSError,ValueError):
                if self.process.poll() is None:
                    try: self.process.terminate()
                    except OSError: pass

    def poll(self):
        code=self.process.poll()
        if code is None and self.stop_at is None:
            now = time.monotonic()
            if now >= self.next_disk_check:
                self.next_disk_check = now + 2
                try:
                    self.low_disk = shutil.disk_usage(self.path.parent).free < RECORDING_DISK_RESERVE
                except OSError:
                    pass
                if self.low_disk:
                    self.stop()
        if code is None and self.stop_at is not None and time.monotonic()-self.stop_at>12:
            try: self.process.kill()
            except OSError: pass
        return code

    def usable(self):
        if self.process.poll()!=0 or self.stop_at is None or not self.path.is_file(): return False
        return flac_sample_count(self.path)>0

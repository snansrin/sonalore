"""Optional, disposable microphone text preview in an isolated CPU worker.

The capture reader always drains the FFmpeg pipe independently of ASR speed.
The full FLAC remains authoritative; dropped preview chunks are never lost
from the recording. No network, credentials or preview text logs.
"""
import json
from collections import deque
import math
import os
import queue
import struct
import subprocess
import sys
import threading
from pathlib import Path
from .signal_meter import pcm_spectrum, RecordingStats
from .live_meter import HISTORY_FRAMES

RATE=16000
SECONDS=8
CHUNK=RATE*SECONDS*2
HEADER=struct.Struct('<II')
METER_HZ=20
METER_SECONDS=6
METER_BYTES=RATE//METER_HZ*2


def pcm_levels(data):
    samples=[x[0] for x in struct.iter_unpack('<h',data[:len(data)//2*2])]
    if not samples: return 0.,0.
    return min(1.,max(abs(x) for x in samples)/32768), min(1.,math.sqrt(sum(x*x for x in samples)/len(samples))/32768)


def frame(index,data):
    if not data or len(data)>CHUNK or len(data)%2: raise ValueError('Geçersiz PCM çerçevesi.')
    return HEADER.pack(index,len(data))+data


def read_frame(stream):
    head=stream.read(HEADER.size)
    if not head: return None
    if len(head)!=HEADER.size: raise ValueError('Eksik PCM başlığı.')
    index,size=HEADER.unpack(head)
    if not 0<size<=CHUNK or size%2: raise ValueError('Geçersiz PCM uzunluğu.')
    data=stream.read(size)
    if len(data)!=size: raise ValueError('Eksik PCM verisi.')
    return index,data


def cached_whisper():
    from faster_whisper.utils import download_model
    from faster_whisper import WhisperModel
    for name in ('base','tiny','small'):
        try: path=Path(download_model(name,local_files_only=True))
        except Exception: continue
        if all((path/f).is_file() and (path/f).stat().st_size>0 for f in ('model.bin','config.json','tokenizer.json')):
            return WhisperModel(str(path),device='cpu',compute_type='int8',local_files_only=True,
                                cpu_threads=min(4,os.cpu_count() or 1))
    raise ValueError('Canlı önizleme için önceden indirilmiş base, tiny veya small model gerekli.')


def decode_pcm(data):
    import numpy as np
    return np.frombuffer(data,dtype='<i2').astype(np.float32)/32768


def infer(stream,emit,language,model=None,converter=decode_pcm):
    model=model or cached_whisper()
    emit(dict(kind='ready'))
    while True:
        item=read_frame(stream)
        if item is None: break
        index,data=item
        # Skip very short trailing chunks; the complete FLAC is unchanged.
        if len(data)<RATE: continue
        pcm=converter(data)
        segments,_=model.transcribe(pcm,language=None if language=='auto' else language,
                                   beam_size=1,vad_filter=True,condition_on_previous_text=False)
        text=' '.join(s.text.strip() for s in segments if s.text.strip())
        if text: emit(dict(kind='text',start=index*SECONDS,text=text[:3000]))


class LivePreview:
    def __init__(self,stream,language,*,enabled=True):
        self.stream=stream
        self.pending=queue.Queue(maxsize=2)
        self.events=queue.Queue(maxsize=64)
        self.closed=threading.Event()
        self.input_finished=threading.Event()
        self.finished=threading.Event()
        self.dropped=False
        self.process=None
        self.levels=deque(maxlen=METER_SECONDS*METER_HZ)
        self.level_lock=threading.Lock()
        self.sample_count=0
        self.spectrum=()
        self.spectrum_history=deque(maxlen=HISTORY_FRAMES)
        self.stats=RecordingStats()
        self.meter_complete=False
        try:
            if not enabled: raise StopIteration
            self.process=subprocess.Popen([sys.executable,'-u','-m','sonalore.live_preview',language],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                env=dict(os.environ,HF_HUB_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',PYTHONIOENCODING='utf-8'),
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except StopIteration: pass
        except OSError: self.emit(dict(kind='error'))
        # Even if the model process fails, the capture reader must stay alive.
        threading.Thread(target=self.drain,daemon=True).start()
        if self.process is not None:
            threading.Thread(target=self.send,daemon=True).start()
            threading.Thread(target=self.receive,daemon=True).start()

    def emit(self,event):
        try: self.events.put_nowait(event)
        except queue.Full:
            try: self.events.get_nowait()
            except queue.Empty: pass
            try: self.events.put_nowait(event)
            except queue.Full: pass

    def snapshot(self):
        with self.level_lock: return list(self.levels)

    def meter_snapshot(self):
        with self.level_lock:
            return self.sample_count/RATE, list(self.levels)

    def spectrum_snapshot(self):
        with self.level_lock:
            return self.spectrum

    def spectrum_history_snapshot(self):
        with self.level_lock:
            return list(self.spectrum_history)

    def quality_snapshot(self):
        with self.level_lock:
            return self.stats.summary(self.meter_complete)

    def drain(self):
        index=0; chunk=bytearray()
        meter_frame=0
        stats=RecordingStats()
        with self.level_lock:
            self.stats=stats
            self.meter_complete=False
            self.spectrum_history=deque(maxlen=HISTORY_FRAMES)
        try:
            while True:
                data=self.stream.read(METER_BYTES)
                if not data:
                    with self.level_lock:
                        self.meter_complete=True
                    break
                level=pcm_levels(data)
                # Bounded optional visual analysis at 5 Hz, no buffering of raw audio.
                spectrum=pcm_spectrum(data) if meter_frame%4==0 else None
                meter_frame+=1
                with self.level_lock:
                    self.levels.append(level)
                    self.sample_count+=len(data)//2
                    stats.add(*level,len(data)//2)
                    if spectrum is not None:
                        self.spectrum=spectrum
                        if spectrum:
                            self.spectrum_history.append(spectrum)
                if self.closed.is_set() or self.process is None or self.process.poll() is not None:
                    chunk.clear(); continue
                chunk.extend(data)
                if len(chunk)>=CHUNK:
                    item=(index,bytes(chunk[:CHUNK])); del chunk[:CHUNK]; index+=1
                    self.enqueue(item)
            if len(chunk)>=RATE and not self.closed.is_set():
                self.enqueue((index,bytes(chunk[:len(chunk)//2*2])))
        except (OSError,ValueError):
            if not self.closed.is_set(): self.emit(dict(kind='error'))
        finally:
            self.input_finished.set()
            self.stream.close()

    def enqueue(self, item):
        try: self.pending.put_nowait(item)
        except queue.Full:
            try: self.pending.get_nowait()
            except queue.Empty: pass
            try: self.pending.put_nowait(item)
            except queue.Full: pass
            if not self.dropped:
                self.dropped=True; self.emit(dict(kind='gap'))

    def send(self):
        try:
            while not self.closed.is_set() and self.process.poll() is None:
                try: index,data=self.pending.get(timeout=.2)
                except queue.Empty:
                    if self.input_finished.is_set() and self.pending.empty():
                        self.process.stdin.close()
                        return
                    continue
                self.process.stdin.write(frame(index,data)); self.process.stdin.flush()
        except (OSError,ValueError): pass

    def receive(self):
        try:
            for line in self.process.stdout:
                try: event=json.loads(line)
                except (ValueError,UnicodeError): continue
                if isinstance(event,dict): self.emit(event)
        except (OSError,ValueError): pass
        finally:
            self.process.stdout.close()
            if not self.closed.is_set() and not self.input_finished.is_set():
                self.emit(dict(kind='error'))
            self.finished.set()

    def close(self):
        self.closed.set()
        process=self.process
        if process is None: return
        def finish():
            try:
                if process.poll() is None: process.terminate()
                try: process.wait(timeout=3)
                except subprocess.TimeoutExpired: process.kill(); process.wait(timeout=3)
            except (OSError,subprocess.SubprocessError): pass
            finally:
                try: process.stdin.close()
                except (OSError,ValueError): pass
        threading.Thread(target=finish,daemon=True).start()


if __name__=='__main__':
    def output(value): print(json.dumps(value,ensure_ascii=False),flush=True)
    try: infer(sys.stdin.buffer,output,sys.argv[1] if len(sys.argv)>1 else 'auto')
    except Exception: output(dict(kind='error')); sys.exit(1)

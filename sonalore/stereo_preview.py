"""Bounded A/B preview using the same stereo processing as FLAC export."""
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path
from array import array

from .stereo_audio import stereo_pcm, adjust_stereo, channel_levels, RATE
from .review import playback_command

PREVIEW_SECONDS=10


def preview_samples(samples,settings=None):
    """Process the full window before slicing so peak guards match export."""
    result=array('h',samples)
    if settings is not None:
        left,right,mix=settings
        adjust_stereo(result,left,right,mix)
    levels=channel_levels(result)
    return result[:PREVIEW_SECONDS*RATE*2],levels


def stereo_preview_worker(context,settings,cancel,events,lock):
    player=None
    try:
        if cancel.is_set():
            return
        path,start,end,ordinal,signature,volume=context
        samples=stereo_pcm(path,start,end,ordinal,signature)
        if cancel.is_set():
            return
        preview,levels=preview_samples(samples,settings)
        if cancel.is_set():
            return
        events.put(('levels',levels))
        if sys.byteorder!='little':
            preview.byteswap()
        with tempfile.TemporaryDirectory(prefix='sonalore-stereo-preview-') as folder:
            target=Path(folder)/'preview.wav'
            with wave.open(str(target),'wb') as stream:
                stream.setparams((2,2,RATE,0,'NONE','not compressed'))
                stream.writeframes(preview.tobytes())
            if cancel.is_set():
                return
            player=subprocess.Popen(playback_command(target,volume=volume),
                     stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                     creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            events.put(('status','Stereo örneği dinleniyor…'))
            deadline=time.monotonic()+PREVIEW_SECONDS+10
            try:
                while player.poll() is None:
                    if cancel.wait(.08):
                        break
                    if time.monotonic()>deadline:
                        raise ValueError('Stereo önizleme zaman aşımı.')
                if not cancel.is_set() and player.poll() not in (None,0):
                    raise ValueError('Stereo örneği oynatılamadı.')
            finally:
                if player.poll() is None:
                    player.terminate()
                    try:
                        player.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        player.kill()
                        player.wait(timeout=2)
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as error:
        events.put(('error',str(error)))
    finally:
        lock.release()
        events.put(('done',None))

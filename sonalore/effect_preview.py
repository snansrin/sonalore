"""Bounded local A/B listening; workers never access Tk."""
import math
import subprocess
import tempfile
import wave
from pathlib import Path

from .media_clock import interval_pcm
from .review import verify_playback_source, playback_command
from .waveform_clip import export_waveform_clip
from .dynamics_visual import pcm_metrics
from .effect_comparison import compare_pcm


def preview_interval(start,end):
    start,end = float(start),float(end)
    if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end):
        raise ValueError('Geçersiz önizleme aralığı.')
    return start,min(end,start+10)


def preview_worker(context,effects,cancel,events,lock):
    source,start,end,ordinal,signature,volume = context
    try:
        if cancel.is_set():
            return
        start,end = preview_interval(start,end)
        events.put(('status','Ses örneği hazırlanıyor…'))
        with tempfile.TemporaryDirectory(prefix='sonalore-preview-') as folder:
            original = Path(folder)/'original.wav'
            verify_playback_source(source,signature)
            pcm = interval_pcm(source,start,end,audio_index=ordinal,timeout=30)
            verify_playback_source(source,signature)
            if cancel.is_set():
                return
            if len(pcm)<3200:
                raise ValueError('Önizleme için yeterli ses örneği yok.')
            with wave.open(str(original),'wb') as output:
                output.setparams((1,2,16000,0,'NONE','not compressed'))
                output.writeframes(pcm)
            target = original
            if effects is not None:
                events.put(('status','Efektli ses hazırlanıyor…'))
                stat = original.stat()
                target = Path(folder)/'processed.flac'
                export_waveform_clip(original,target,0,len(pcm)/32000,0,
                      [stat.st_size,stat.st_mtime_ns,stat.st_ino],effects=effects)
            if cancel.is_set():
                return
            before=pcm_metrics(pcm)
            processed_pcm=pcm if effects is None else interval_pcm(target,0,len(pcm)/32000,audio_index=0,timeout=30)
            after=before if effects is None else pcm_metrics(processed_pcm)
            if after['samples']!=before['samples']:
                raise ValueError('Önizleme ölçüm süreleri eşleşmiyor.')
            if cancel.is_set():
                return
            if effects is not None:
                comparison=compare_pcm(pcm,processed_pcm,start)
                if cancel.is_set():
                    return
                events.put(('comparison',comparison))
            events.put(('metrics',(effects is not None,before,after)))
            events.put(('status','Efektli örnek çalıyor' if effects is not None else 'Efektsiz örnek çalıyor'))
            with subprocess.Popen(playback_command(target,volume=volume),stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL,
                                  creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as player:
                try:
                    while player.poll() is None:
                        if cancel.wait(.1):
                            break
                    if not cancel.is_set() and player.returncode != 0:
                        raise ValueError('Önizleme oynatılamadı.')
                finally:
                    if player.poll() is None:
                        player.terminate()
                        try:
                            player.wait(timeout=2)
                        except subprocess.TimeoutExpired:
                            player.kill()
                            player.wait()
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as error:
        events.put(('error',str(error)))
    finally:
        lock.release()
        events.put(('done',None))

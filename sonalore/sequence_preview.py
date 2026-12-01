"""Continuous dry sequence preview, with bounded local PCM and no Tk references."""
import math
import json
import os
import sys
import subprocess
import tempfile
import time
import wave
from pathlib import Path

from .media_clock import interval_pcm
from .review import verify_playback_source, playback_command
from .waveform_clip import validate_intervals, crossfade_samples
from .clip_effects import validate_effects
from .recorder import flac_sample_count

RATE=16000


def build_preview(context,parts,target,cancel,events):
    source,signature,ordinal=context
    parts=validate_intervals(parts)
    verify_playback_source(source,signature)
    count=0
    with wave.open(str(target),'wb') as stream:
        stream.setparams((1,2,RATE,0,'NONE','not compressed'))
        for i,(a,b) in enumerate(parts):
            if cancel.is_set():
                return None
            events.put(('status',f'Önizleme hazırlanıyor · {i+1}/{len(parts)}'))
            pcm=interval_pcm(source,a,b,audio_index=ordinal,rate=RATE,timeout=30)
            verify_playback_source(source,signature)
            if cancel.is_set():
                return None
            # Do not silently misalign output time when the source ends early.
            if len(pcm)%2 or not pcm or abs(len(pcm)//2-round((b-a)*RATE))>2:
                raise ValueError('Bölüm süresi kaynak örnekleriyle uyuşmuyor.')
            stream.writeframesraw(pcm)
            count+=len(pcm)//2
    return count/RATE


def sequence_options(effects=None,crossfade=0):
    crossfade_samples([],crossfade)
    return validate_effects(effects),float(crossfade)


def render_preview(context,parts,target,cancel,events,effects,crossfade):
    source,signature,ordinal=context
    effects,crossfade=sequence_options(effects,crossfade)
    parts=validate_intervals(parts)
    verify_playback_source(source,signature)
    if cancel.is_set():
        return None
    cancel_file=target.parent/'cancel-preview'
    env=dict(os.environ,SONALORE_CANCEL_FILE=str(cancel_file),SONALORE_PROGRESS='0')
    args=[sys.executable,'-m','sonalore','export-waveform-sequence',
          str(source),str(target),json.dumps(parts),str(ordinal),json.dumps(signature),
          '--effects',json.dumps(effects),'--crossfade-ms',str(crossfade)]
    events.put(('status','Birleşik ses efektleri ve geçişleri hazırlanıyor…'))
    with subprocess.Popen(args,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                          creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as process:
        while process.poll() is None:
            if cancel.wait(.1):
                cancel_file.touch(exist_ok=True)
                time.sleep(.15)
        if cancel.is_set():
            return None
        if process.returncode!=0:
            raise ValueError('Efektli önizleme oluşturulamadı.')
    verify_playback_source(source,signature)
    count=flac_sample_count(target)
    if count<=0:
        raise ValueError('Önizleme örneği bulunamadı.')
    return count/RATE


def sequence_preview_worker(context,parts,position,volume,cancel,events,lock,*,effects=None,crossfade=0):
    try:
        if cancel.is_set():
            return
        with tempfile.TemporaryDirectory(prefix='sonalore-sequence-preview-') as folder:
            if effects is not None or crossfade:
                target=Path(folder)/'preview.flac'
                duration=render_preview(context,parts,target,cancel,events,effects,crossfade)
            else:
                target=Path(folder)/'preview.wav'
                duration=build_preview(context,parts,target,cancel,events)
            if duration is None or cancel.is_set():
                return
            if not math.isfinite(position) or not 0<=position<duration:
                raise ValueError('Önizleme başlangıcı geçersiz.')
            with subprocess.Popen(playback_command(target,start=position,volume=volume),
                                  stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                                  creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as player:
                started=time.monotonic()
                events.put(('playing',(position,duration,started)))
                try:
                    while player.poll() is None:
                        if cancel.wait(.08):
                            break
                        if time.monotonic()-started>duration-position+15:
                            raise ValueError('Önizleme zaman aşımı.')
                    if not cancel.is_set() and player.returncode!=0:
                        raise ValueError('Birleşik ses oynatılamadı.')
                finally:
                    if player.poll() is None:
                        player.terminate()
                        try:
                            player.wait(timeout=2)
                        except subprocess.TimeoutExpired:
                            player.kill()
                            player.wait(timeout=2)
            if not cancel.is_set():
                events.put(('finished',duration))
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as error:
        events.put(('error',str(error)))
    finally:
        lock.release()
        events.put(('done',None))

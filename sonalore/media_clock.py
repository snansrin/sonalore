"""Common source clock metadata and explicit audio stream selectors.

Source seconds are measured from container start, not the first audio sample.
Audio ordinal is independent of the container-wide stream index and defaults
to the historical first audio track. Do not infer selection from default flags.
"""
import json
import math
import subprocess
from fractions import Fraction
from pathlib import Path


def audio_selector(ordinal=0):
    if isinstance(ordinal,bool) or not isinstance(ordinal,int) or ordinal<0:
        raise ValueError('Ses izi numarası negatif olmayan bir tam sayı olmalı.')
    return f'a:{ordinal}'


def seconds(value):
    try: v=float(value)
    except (TypeError,ValueError,OverflowError): return None
    return v if math.isfinite(v) else None


def valid_time_base(value):
    try: return str(value) if Fraction(value)>0 else None
    except (TypeError,ValueError,ZeroDivisionError): return None


def media_clock(document, audio_index=0):
    audio_selector(audio_index)
    if not isinstance(document,dict) or not isinstance(document.get('streams'),list):
        raise ValueError('Medya bilgisi okunamadı.')
    fmt=document.get('format') or {}
    if not isinstance(fmt,dict): raise ValueError('Medya biçimi okunamadı.')
    origin=seconds(fmt.get('start_time'))
    duration=seconds(fmt.get('duration'))
    tracks=[]
    for stream in document['streams']:
        if not isinstance(stream,dict) or stream.get('codec_type')!='audio': continue
        absolute=stream.get('index')
        if isinstance(absolute,bool) or not isinstance(absolute,int) or absolute<0:
            raise ValueError('Medya iz kimliği geçersiz.')
        start=seconds(stream.get('start_time'))
        tags=stream.get('tags') or {}
        disposition=stream.get('disposition') or {}
        if not isinstance(tags,dict) or not isinstance(disposition,dict):
            raise ValueError('Medya iz bilgisi geçersiz.')
        tracks.append(dict(ordinal=len(tracks),stream_index=absolute,
            language=tags.get('language'),channels=stream.get('channels'),
            codec=stream.get('codec_name'),start_time=start,
            relative_start=start-origin if start is not None and origin is not None else None,
            duration=seconds(stream.get('duration')),
            time_base=valid_time_base(stream.get('time_base')),
            default=disposition.get('default')==1))
    if not tracks: raise ValueError('Medya dosyasında ses izi yok.')
    if audio_index>=len(tracks): raise ValueError('Seçilen ses izi bulunamadı.')
    return dict(version=1,origin=origin,duration=duration,tracks=tracks,selected=tracks[audio_index])


def probe_media(path,audio_index=0):
    path=Path(path).resolve(strict=True)
    if not path.is_file(): raise ValueError('Medya dosyası bulunamadı.')
    args=['ffprobe','-v','error','-protocol_whitelist','file,pipe,crypto',
          '-show_format','-show_streams','-of','json',str(path)]
    try:
        output=subprocess.check_output(args,stderr=subprocess.PIPE,timeout=15,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        return media_clock(json.loads(output),audio_index)
    except (OSError,subprocess.SubprocessError,UnicodeError,json.JSONDecodeError) as error:
        raise ValueError('FFprobe medya bilgilerini okuyamadı.') from error


def track_index(data):
    """Legacy reports used audio ordinal zero; reject corrupt newer selections."""
    ordinal=data.get('audio_index',0)
    audio_selector(ordinal)
    return ordinal


def source_filter(rate):
    return f'aresample={rate}:async=1:first_pts=0'


def interval_command(path,start,end,*,audio_index=0,rate=16000):
    """Use the same normalized source clock as ASR, including pre-audio silence."""
    start,end=float(start),float(end)
    if not (math.isfinite(start) and math.isfinite(end) and 0<=start<end):
        raise ValueError('Kaynak zaman aralığı geçersiz.')
    path=Path(path).resolve(strict=True)
    if not path.is_file(): raise ValueError('Kaynak ses dosyası bulunamadı.')
    return ['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file,pipe,crypto',
          '-i',str(path),'-map','0:'+audio_selector(audio_index),'-vn',
          '-af',source_filter(rate)+f',atrim=start={start}:end={end},asetpts=PTS-STARTPTS',
          '-t',str(end-start),'-ac','1','-ar',str(rate),'-f','s16le','-c:a','pcm_s16le','pipe:1']
 

def interval_pcm(path,start,end,*,audio_index=0,rate=16000,timeout=30):
    args=interval_command(path,start,end,audio_index=audio_index,rate=rate)
    result=subprocess.run(args,capture_output=True,check=True,timeout=timeout,
                          creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    return result.stdout


def interval_pcm_to(path,start,end,output,*,audio_index=0,rate=16000,timeout=30):
    """Decode into an empty seekable binary stream without collecting PCM in RAM."""
    args=interval_command(path,start,end,audio_index=audio_index,rate=rate)
    subprocess.run(args,stdout=output,stderr=subprocess.DEVNULL,check=True,timeout=timeout,
                   creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    output.seek(0,2)
    size=output.tell()
    output.seek(0)
    if size%2:
        raise ValueError('Eksik PCM örneği.')
    # A small tolerance permits resampler rounding, but not unexpected unbounded output.
    if size//2>math.ceil((float(end)-float(start))*rate)+2:
        raise ValueError('PCM çıktısı beklenen süreyi aşıyor.')
    return size//2

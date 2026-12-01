"""Optional local Silero VAD on short source-time windows."""
import math
from .media_clock import interval_pcm
from .review import verify_playback_source
from .vad_region_levels import measure_regions

RATE = 16000
MAX_SECONDS = 60


def detect_segments(pcm,start):
    """Use faster-whisper's bundled VAD, without downloading a model."""
    try:
        import numpy as np
        from faster_whisper.vad import get_speech_timestamps, VadOptions
    except ImportError as error:
        raise ValueError('Yerel VAD için faster-whisper kurulu olmalı.') from error
    audio = np.frombuffer(pcm,dtype='<i2').astype(np.float32)/32768
    if not len(audio):
        raise ValueError('Ses örneği bulunamadı.')
    chunks = get_speech_timestamps(audio,VadOptions(min_speech_duration_ms=250,
                                    min_silence_duration_ms=300,speech_pad_ms=120))
    return normalize_segments(chunks,start,len(audio))


def normalize_segments(chunks,start,count):
    result=[]
    for chunk in chunks:
        a,b=chunk['start'],chunk['end']
        if not (0<=a<b<=count):
            continue
        a,b=start+a/RATE,start+b/RATE
        if result and a<=result[-1][1]:
            result[-1]=(result[-1][0],max(b,result[-1][1]))
        else:
            result.append((a,b))
    return result


def analyze_vad(path,start,end,ordinal,signature):
    if not (math.isfinite(start) and math.isfinite(end) and 0<=start<end
            and end-start<=MAX_SECONDS):
        raise ValueError('VAD için en fazla 60 saniyelik pencereye yakınlaştırın.')
    verify_playback_source(path,signature)
    pcm=interval_pcm(path,start,end,audio_index=ordinal,rate=RATE,timeout=30)
    verify_playback_source(path,signature)
    if not pcm or len(pcm)%2 or len(pcm)//2>MAX_SECONDS*RATE+2:
        raise ValueError('Geçersiz veya çok uzun VAD örneği.')
    segments=detect_segments(pcm,start)
    levels=measure_regions(pcm,start,segments)
    verify_playback_source(path,signature)
    return dict(start=start,end=min(end,start+len(pcm)/(2*RATE)),speech=segments,region_levels=levels)


def speech_parts(data, padding=.15, join_gap=.25):
    """Keep detected speech plus context; merge short gaps, never drop excess parts."""
    if not data:
        return []
    start,end=data['start'],data['end']
    result=[]
    for lo,hi in sorted(data['speech']):
        if not (math.isfinite(lo) and math.isfinite(hi) and start<=lo<hi<=end+1e-6):
            continue
        lo,hi=max(start,lo-padding),min(end,hi+padding)
        if result and lo-result[-1][1]<=join_gap:
            result[-1]=(result[-1][0],max(hi,result[-1][1]))
        else:
            result.append((lo,hi))
    return result


def speech_target(data, position, direction):
    """Navigate detected starts; previous restarts the current turn if inside it."""
    starts=[a for a,b in speech_parts(data,padding=0,join_gap=0)]
    if direction>0:
        return next((a for a in starts if a>position+.15),None)
    return next((a for a in reversed(starts) if a<position-.15),None)


def draw_vad(canvas,data,window,dark):
    width=max(1,canvas.winfo_width())
    key=(id(data),id(window),width,dark)
    if getattr(canvas,'_vad_key',None)==key:
        return
    canvas._vad_key=key
    canvas.delete('all')
    bg,ink=('#17212b','#cbd5e1') if dark else ('#f4f6f9','#334155')
    canvas.configure(bg=bg)
    if not data or not window:
        canvas.create_text(4,10,text='Konuşma algılama · VAD düğmesiyle tara',anchor='w',fill=ink)
        return
    a,b=window['start'],window['end']
    if b<=a:
        return
    x=lambda t: max(0,min(width,(t-a)/(b-a)*width))
    canvas.create_rectangle(x(data['start']),1,x(data['end']),12,fill='#69768a',outline='')
    for lo,hi in data['speech']:
        canvas.create_rectangle(x(lo),1,x(hi),12,fill='#399d78',outline='')
    canvas.create_text(4,21,text='Yeşil: olası konuşma · gri: konuşma algılanmadı',anchor='w',fill=ink,
                       font=('TkDefaultFont',8))

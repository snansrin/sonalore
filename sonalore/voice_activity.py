"""Optional local Silero VAD on short source-time windows."""
import math
from .media_clock import interval_pcm
from .review import verify_playback_source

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
    segments=detect_segments(pcm,start)
    return dict(start=start,end=min(end,start+len(pcm)/(2*RATE)),speech=segments)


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

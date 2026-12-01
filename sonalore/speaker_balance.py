"""Non-destructive speaker-labelled gain adjustment of a bounded source window."""
import math
import os
import subprocess
import sys
import tempfile
from array import array
from pathlib import Path

from .media_clock import interval_pcm, audio_selector
from .progress import check_cancel, stage
from .recorder import flac_sample_count
from .review import verify_playback_source
from .speaker_levels import exclusive_spans

RATE = 16000
MAX_SECONDS = 1800
MAX_SPANS = 240


def gain_plan(data, turns, rows):
    gains = {r['label']:r['suggested_gain_db'] for r in rows
             if r['suggested_gain_db'] is not None}
    return [(a,b,gains[label]) for label,a,b in exclusive_spans(turns,data['start'],data['end'])
            if label in gains and abs(gains[label])>=.05]


def validate_plan(start,end,spans):
    if not (math.isfinite(start) and math.isfinite(end) and 0<=start<end
            and end-start<=MAX_SECONDS):
        raise ValueError('Geçersiz ses penceresi.')
    if not isinstance(spans,(tuple,list)) or not 1<=len(spans)<=MAX_SPANS:
        raise ValueError('1–240 kazanç aralığı gerekli.')
    previous=start
    result=[]
    for span in spans:
        if (not isinstance(span,(list,tuple)) or len(span)!=3
                or any(type(x) not in (int,float) or not math.isfinite(x) for x in span)):
            raise ValueError('Geçersiz kazanç aralığı.')
        a,b,gain=span
        if not previous<=a<b<=end or not -12<=gain<=12:
            raise ValueError('Kazanç aralığı çakışıyor veya sınır dışında.')
        result.append((a,b,gain))
        previous=b
    return result


def adjust_pcm(samples,start,spans):
    """Leave unassigned PCM untouched; ramp gain within each exclusive span."""
    for a,b,gain in spans:
        check_cancel()
        lo=max(0,math.ceil((a-start)*RATE))
        hi=min(len(samples),math.floor((b-start)*RATE))
        if hi<=lo:
            continue
        peak=max(abs(x) for x in samples[lo:hi])
        factor=10**(gain/20)
        if factor>1 and peak:
            factor=max(1,min(factor,27570/peak))
        ramp=max(1,min(320,(hi-lo)//2))
        for i in range(lo,hi):
            mix=min(1,(i-lo)/ramp,(hi-1-i)/ramp)
            samples[i]=max(-32768,min(32767,round(samples[i]*(1+(factor-1)*mix))))
    return samples


def export_speaker_balance(source,destination,start,end,spans,audio_index,signature):
    spans=validate_plan(start,end,spans)
    audio_selector(audio_index)
    if not isinstance(signature,list) or len(signature)!=3 or any(type(x) is not int for x in signature):
        raise ValueError('Kaynak kimliği geçersiz.')
    source=Path(source).resolve(strict=True)
    destination=Path(destination)
    if destination.suffix.lower()!='.flac':
        raise ValueError('Yeni bir FLAC dosyası seçin.')
    destination=destination.parent.resolve(strict=True)/destination.name
    if destination.exists() or destination.is_symlink():
        raise ValueError('Mevcut dosyanın üzerine yazılmaz.')
    verify_playback_source(source,signature)
    stage('Kaynak ses penceresi okunuyor')
    samples=array('h',interval_pcm(source,start,end,audio_index=audio_index,timeout=90))
    if sys.byteorder!='little':
        samples.byteswap()
    if not samples:
        raise ValueError('Ses örneği bulunamadı.')
    stage('Konuşmacı kazançları uygulanıyor')
    adjust_pcm(samples,start,spans)
    if sys.byteorder!='little':
        samples.byteswap()
    with tempfile.TemporaryDirectory(prefix='.sonalore-balance-',dir=destination.parent) as folder:
        raw=Path(folder)/'samples.pcm'
        target=Path(folder)/'balanced.flac'
        with raw.open('wb') as stream:
            samples.tofile(stream)
        check_cancel()
        subprocess.run(['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file,pipe',
                        '-f','s16le','-ar',str(RATE),'-ac','1','-i',str(raw),
                        '-c:a','flac',str(target)],check=True,timeout=120,
                       stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,
                       creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if flac_sample_count(target)!=len(samples):
            raise ValueError('Çıktının örnek sayısı doğrulanamadı.')
        check_cancel()
        verify_playback_source(source,signature)
        os.link(target,destination)
    return destination

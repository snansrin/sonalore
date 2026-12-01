"""Validated local clip effects, applied only to a staged output."""
import math
import re
import subprocess
from .progress import stage, check_cancel
from .recorder import flac_sample_count


def validate_effects(value=None):
    defaults = dict(gain=0, peak=False, fade_in=0, fade_out=0, cleanup=False)
    if value is None:
        return defaults
    if not isinstance(value,dict) or set(value)-set(defaults):
        raise ValueError('Geçersiz ses efekti.')
    defaults.update(value)
    for name,low,high in [('gain',-24,12),('fade_in',0,5),('fade_out',0,5)]:
        n = defaults[name]
        if type(n) not in (int,float) or not math.isfinite(n) or not low<=n<=high:
            raise ValueError('Ses efekti sınır dışında: '+name)
    for name in ('peak','cleanup'):
        if type(defaults[name]) is not bool:
            raise ValueError('Geçersiz ses efekti: '+name)
    return defaults


def apply_effects(source,target,options):
    options = validate_effects(options)
    gain = options['gain']
    samples = flac_sample_count(source)
    if samples <= 0:
        raise ValueError('Ses örneği bulunamadı.')
    if not (gain or options['peak'] or options['fade_in'] or options['fade_out']):
        return source
    stage('Ses seviyesi ve geçişler hazırlanıyor')
    args = ['ffmpeg','-nostdin','-protocol_whitelist','file,pipe,crypto','-i',str(source)]
    kw = dict(check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,
              timeout=120,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    try:
        # Measure the actual peak before changing gain. Leave 1 dB headroom.
        if gain or options['peak']:
            result = subprocess.run(args+['-af','volumedetect','-f','null','-'],**kw)
            found = re.search(rb'max_volume:\s*(-?\d+(?:\.\d+)?) dB',result.stderr)
            if not found:
                raise ValueError('Ses tepe seviyesi ölçülemedi.')
            peak = float(found.group(1))
            if options['peak']:
                gain = min(12,max(-24,-1.1-peak))
            else:
                gain = min(gain,-1.1-peak)
        filters = [f'volume={gain:.4f}dB']
        for name,mode in [('fade_in','in'),('fade_out','out')]:
            count = min(samples//2,round(options[name]*16000))
            if count:
                start = 0 if mode=='in' else samples-count
                filters.append(f'afade=t={mode}:ss={start}:ns={count}')
        check_cancel()
        subprocess.run(args+['-v','error','-af',','.join(filters),'-c:a','flac',str(target)],**kw)
    except subprocess.SubprocessError as error:
        raise ValueError('Ses efektleri uygulanamadı.') from error
    if flac_sample_count(target)!=samples:
        raise ValueError('Ses efektleri örnek sayısını değiştirdi.')
    check_cancel()
    return target

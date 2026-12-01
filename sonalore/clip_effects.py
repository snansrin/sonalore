"""Validated local clip effects, applied only to a staged output."""
import math
import re
import subprocess
from .progress import stage, check_cancel
from .recorder import flac_sample_count


EQ_FREQUENCIES = (100, 300, 1000, 3000, 6000)
EQ_PROFILES = {
    'Düz': (0,0,0,0,0),
    'Konuşma netliği': (-4,-2,1,4,1),
    'Bas vurgusu': (4,2,0,-1,-2),
    'Tiz vurgusu': (-2,-1,0,2,4),
    'Yumuşak konuşma': (-3,-1,1,0,-3),
}


def validate_effects(value=None):
    defaults = dict(gain=0, peak=False, fade_in=0, fade_out=0, cleanup=False,
                    eq=[0]*len(EQ_FREQUENCIES))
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
    eq = defaults['eq']
    if (not isinstance(eq,(list,tuple)) or len(eq)!=len(EQ_FREQUENCIES)
            or any(type(n) not in (float,int) or not math.isfinite(n) or not -6<=n<=6 for n in eq)):
        raise ValueError('Ekolayzer için beş adet −6…+6 dB değeri gerekli.')
    defaults['eq'] = list(eq)
    return defaults


def eq_filters(eq):
    # Keep the intermediate signal floating point, including peaks above 0 dBFS.
    return ['aformat=sample_fmts=fltp'] + [
        f'equalizer=f={frequency}:t=o:w=1.5:g={gain:g}'
        for frequency,gain in zip(EQ_FREQUENCIES,eq) if gain]


def apply_effects(source,target,options):
    options = validate_effects(options)
    gain = options['gain']
    samples = flac_sample_count(source)
    if samples <= 0:
        raise ValueError('Ses örneği bulunamadı.')
    eq = options['eq']
    if not (gain or options['peak'] or options['fade_in'] or options['fade_out'] or any(eq)):
        return source
    stage('Ses seviyesi ve geçişler hazırlanıyor')
    args = ['ffmpeg','-nostdin','-protocol_whitelist','file,pipe,crypto','-i',str(source)]
    kw = dict(check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,
              timeout=120,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    try:
        # Measure the post-EQ floating-point peak, then leave 1.1 dB headroom.
        filters = eq_filters(eq)
        if gain or options['peak'] or any(eq):
            result = subprocess.run(args+['-af',','.join(filters+['astats=metadata=0:reset=0']),
                                           '-f','null','-'],**kw)
            found = re.findall(rb'Peak level dB:\s*(-?inf|-?\d+(?:\.\d+)?)',result.stderr)
            if not found:
                raise ValueError('Ses tepe seviyesi ölçülemedi.')
            peak = max(float(n) for n in found)
            if peak != -math.inf:
                if options['peak']:
                    gain = min(12,-1.1-peak)
                else:
                    gain = min(gain,-1.1-peak)
        filters.append(f'volume={gain:.4f}dB')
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

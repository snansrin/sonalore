"""Conservative low-level interval suggestions from real PCM preview bins."""
import math
from .signal_meter import dbfs


def silence_plan(data, threshold=-45, minimum=1.0, padding=.2):
    """Return removable low-level interiors and complementary keep intervals.

    This is amplitude-based, not speech detection. Unknown/unmeasured bins
    are never treated as silence. Keep padding at both sides of quiet runs.
    """
    if not (-70<=threshold<=-25 and .5<=minimum<=10 and .1<=padding<=1):
        raise ValueError('Sessizlik ayarları sınır dışında.')
    if not data:
        raise ValueError('Ses dalgası hazır değil.')
    start,end=data['start'],data['end']
    peaks,rms=data.get('peaks',()),data.get('rms',())
    if not (math.isfinite(start) and math.isfinite(end) and 0<=start<end
            and peaks and len(peaks)==len(rms)):
        raise ValueError('Ölçülen ses penceresi geçersiz.')
    width=(end-start)/len(peaks)
    # Long overview bins cannot reliably locate short pauses.
    if width>minimum/2:
        raise ValueError('Bu eşik için daha kısa bir zaman penceresine yakınlaştırın.')
    cuts=[]
    run=None
    for i in range(len(peaks)+1):
        quiet=(i<len(peaks) and math.isfinite(peaks[i]) and math.isfinite(rms[i])
               and 0<=rms[i]<=peaks[i]<=1 and dbfs(rms[i])<=threshold
               and dbfs(peaks[i])<=threshold+6)
        if quiet and run is None:
            run=i
        elif not quiet and run is not None:
            a,b=start+run*width,min(end,start+i*width)
            if b-a>=minimum-1e-9 and b-a>2*padding+.1:
                cuts.append((a+padding,b-padding))
            run=None
    if not cuts:
        return [],[(start,end)]
    keep=[]
    cursor=start
    for a,b in cuts:
        if a-cursor<.099999:
            raise ValueError('Kalan bölüm çok kısa; kenar payını artırın.')
        keep.append((cursor,a))
        cursor=b
    if end-cursor<.099999:
        raise ValueError('Kalan bölüm çok kısa; kenar payını artırın.')
    keep.append((cursor,end))
    return cuts,keep

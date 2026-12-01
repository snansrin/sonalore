"""Bounded descriptive signal-quality diagnostics, not speech/noise classification."""
import math
import sys
from array import array
from .dynamics_visual import pcm_metrics
from .signal_meter import RATE,dbfs

WINDOW=RATE//20
QUIET=.001
ACTIVE=.01
NEAR=.98


def analyze_quality(pcm):
    metrics=pcm_metrics(pcm)
    samples=array('h',pcm)
    if sys.byteorder!='little':
        samples.byteswap()
    total=len(samples)
    quiet=near=full_scale=0
    active=[]
    for offset in range(0,total,WINDOW):
        row=samples[offset:offset+WINDOW]
        count=len(row)
        peak=max(abs(v) for v in row)/32768
        rms=math.sqrt(sum(v*v for v in row)/count)/32768
        quiet+=count if rms<QUIET else 0
        near+=count if peak>=NEAR else 0
        full_scale+=sum(v in (-32768,32767) for v in row)
        if rms>=ACTIVE:
            active.append(dbfs(rms))
    active.sort()
    spread=None
    if len(active)>=10:
        spread=active[round(.9*(len(active)-1))]-active[round(.1*(len(active)-1))]
    return dict(metrics,seconds=total/RATE,
                quiet_percent=100*quiet/total,near_percent=100*near/total,
                full_scale_percent=100*full_scale/total,
                active_windows=len(active),active_spread_db=spread)


def suggestions(q):
    """Conservative listening suggestions; never change user settings."""
    notes=[]
    if q['near_percent']>0 or q['full_scale_percent']>0:
        notes.append('Tepe sınırına yaklaşan örnekler var. Kaynağı dinleyin; yeni taşmaları azaltmak için limiter veya negatif kazanç deneyin. Önceden oluşmuş kırpılma geri alınamaz.')
    if q['quiet_percent']>=70:
        notes.append('Örneğin büyük bölümü çok düşük seviyede. Sessizlik, uzak mikrofon veya düşük giriş olabilir. Önce konuşma içeren bir bölüm seçin.')
    elif q['rms_dbfs']<-30 and q['peak_dbfs']<-6 and q['active_windows']>=10:
        notes.append('Ortalama seviye düşük. Gürültüyü de yükseltebileceğini dikkate alarak tepe normalizasyonunu A/B dinleyin.')
    if q['active_spread_db'] is not None and q['active_spread_db']>=12:
        notes.append('Sinyal bulunan pencerelerde belirgin seviye farkı var. Hafif kompresör profilini karşılaştırarak deneyin.')
    if not notes:
        notes.append('Bu eşiklerde belirgin bir uyarı yok. Bu, gürültüsüz kayıt veya doğru transkript garantisi değildir.')
    return notes


def quality_rows(before,after):
    rows=[]
    for label,key in (('Ölçülen süre (sn)','seconds'),
                      ('RMS (dBFS)','rms_dbfs'),('Tepe (dBFS)','peak_dbfs'),
                      ('Çok düşük RMS penceresi (%)','quiet_percent'),
                      ('Tepe sınıra yakın pencere (%)','near_percent'),
                      ('Tam ölçek PCM örneği (%)','full_scale_percent'),
                      ('Aktif RMS P90–P10 (dB)','active_spread_db')):
        def fmt(q):
            value=q[key]
            return '—' if value is None else f'{value:.3f}' if key=='full_scale_percent' else f'{value:.1f}'
        rows.append((label,fmt(before),fmt(after)))
    return rows

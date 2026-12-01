"""Local bounded ASR benchmark sessions, without audio, paths, or transcript text."""
from datetime import datetime,timezone
from pathlib import Path
from uuid import uuid4
import math
from .benchmark_history import MAX_HISTORY,MAX_BYTES,FILENAME
from .core import load,save
from .storage import is_link
from .asr_benchmark import checked_result,MODELS,LANGUAGES,DEVICES

DIRECTORY='asr-benchmark-history'


def validate_session(value):
    if not isinstance(value,dict) or value.get('version')!=1:
        raise ValueError('Geçersiz Whisper ölçüm biçimi.')
    model,language,duration=value.get('model'),value.get('language'),value.get('audio_seconds')
    reference=value.get('with_reference')
    requested=value.get('requested')
    if model not in MODELS or language not in LANGUAGES or type(reference) is not bool or type(duration) not in (int,float) or not 1<=duration<=30:
        raise ValueError('Geçersiz Whisper ölçüm ayarı.')
    if not isinstance(requested,list) or not 1<=len(requested)<=2 or any(d not in DEVICES for d in requested) or len(set(requested))!=len(requested):
        raise ValueError('Geçersiz cihaz seçimi.')
    results=value.get('results')
    if not isinstance(results,list) or not 1<=len(results)<=len(requested):
        raise ValueError('Tamamlanan ölçüm bulunamadı.')
    clean=[]
    seen=set()
    for row in results:
        if not isinstance(row,dict) or row.get('device') not in requested or row['device'] in seen:
            raise ValueError('Geçersiz cihaz ölçümü.')
        seen.add(row['device'])
        clean.append(checked_result(row,model,row['device'],duration,reference))
    return dict(version=1,model=model,language=language,audio_seconds=duration,with_reference=reference,
                requested=requested[:],results=clean)


def history_paths(home):
    folder=Path(home)/DIRECTORY
    if not folder.exists() and not folder.is_symlink():
        return []
    if is_link(folder) or not folder.is_dir():
        raise ValueError('Whisper geçmişi klasörü geçersiz.')
    paths=[]
    for path in folder.iterdir():
        if FILENAME.fullmatch(path.name):
            paths.append(path)
            if len(paths)>MAX_HISTORY:
                raise ValueError('Whisper geçmişi sınırı aşıldı.')
    return paths


def store_session(home,value):
    entry=validate_session(value)
    if len(history_paths(home))>=MAX_HISTORY:
        raise ValueError('Whisper geçmişi dolu (200 oturum).')
    folder=Path(home)/DIRECTORY
    folder.mkdir(parents=True,exist_ok=True)
    if is_link(folder):
        raise ValueError('Whisper geçmişi klasörü geçersiz.')
    entry['recorded_at']=datetime.now(timezone.utc).isoformat(timespec='seconds')
    save(folder/(uuid4().hex+'.json'),entry)
    return entry


def read_sessions(home):
    result=[]
    invalid=0
    for path in history_paths(home):
        try:
            if is_link(path) or not path.is_file() or path.stat().st_size>MAX_BYTES:
                raise ValueError('Geçersiz geçmiş dosyası.')
            raw=load(path)
            row=validate_session(raw)
            time=datetime.fromisoformat(raw['recorded_at'])
            if time.utcoffset() is None:
                raise ValueError('Saat dilimi eksik.')
            result.append(dict(row,recorded_at=time.astimezone(timezone.utc).isoformat()))
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            invalid+=1
    return sorted(result,key=lambda r:r['recorded_at'],reverse=True),invalid


def session_summary(entry):
    entry=validate_session(entry)
    if len(entry['results'])!=2:
        return 'İki tamamlanmış cihaz ölçümü yok; karşılaştırma yapılamaz.'
    fast,slow=sorted(entry['results'],key=lambda row:row['runs'][1]['seconds'])
    ratio=slow['runs'][1]['seconds']/fast['runs'][1]['seconds']
    if not math.isfinite(ratio):
        return 'Hız oranı hesaplanamadı.'
    text=(f'İkinci tur: {fast["device"].upper()} {ratio:.2f}× daha hızlı.'
          if ratio>1.05 else 'İkinci tur süreleri birbirine yakın (≤%5 fark).')
    if not entry['with_reference']:
        return text+' Referans yok; doğruluk karşılaştırılmadı.'
    a,b=fast['runs'][1],slow['runs'][1]
    if a['wer']<=b['wer'] and a['cer']<=b['cer']:
        text+=' Hızlı cihazın WER ve CER değerleri bu örnekte daha yüksek değil.'
    else:
        text+=' Hızlı cihaz en az bir hata ölçümünde daha kötü; hız ve doğruluk arasında seçim gerekebilir.'
    return text+' Bu sonuç yalnız aynı test oturumuna aittir.'

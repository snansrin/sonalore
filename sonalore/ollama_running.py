"""Read-only snapshot of models resident in the local Ollama server."""
import re
from datetime import datetime,timezone
from .privacy import local_model_name

MIB=1024**2


def running_models(payload):
    if not isinstance(payload,dict) or not isinstance(payload.get('models'),list):
        raise ValueError('Geçersiz çalışan model listesi.')
    if len(payload['models'])>200:
        raise ValueError('Çalışan model listesi sınırı aşıldı.')
    rows=[]
    seen=set()
    for item in payload['models']:
        if not isinstance(item,dict):
            continue
        name=item.get('name')
        if not isinstance(name,str) or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._/:\-]{0,119}',name):
            continue
        try:
            local_model_name(name)
        except ValueError:
            continue
        if name in seen:
            raise ValueError('Çalışan model adı tekrarlanıyor.')
        seen.add(name)
        size,vram=item.get('size'),item.get('size_vram')
        size=size if type(size) is int and 0<size<=10**15 else None
        vram=vram if size is not None and type(vram) is int and 0<=vram<=size else None
        expires=None
        raw=item.get('expires_at')
        if isinstance(raw,str) and len(raw)<=64:
            try:
                parsed=datetime.fromisoformat(raw.replace('Z','+00:00'))
                if parsed.utcoffset() is not None and parsed.year>=1970:
                    expires=parsed.astimezone(timezone.utc)
            except (ValueError,OverflowError):
                pass
        rows.append(dict(name=name,size=size,vram=vram,expires=expires))
    return sorted(rows,key=lambda row:row['name'].casefold())


def running_summary(rows):
    if not rows:
        return 'Ollama: bellekte listelenen yerel model yok.'
    lines=[f'Ollama: bellekte {len(rows)} yerel model adayı (anlık durum).']
    for row in rows[:6]:
        size,vram=row['size'],row['vram']
        total='?' if size is None else f'{size/MIB:.0f} MiB'
        gpu='?' if vram is None else f'{vram/MIB:.0f} MiB (%{100*vram/size:.0f})'
        expires=row['expires']
        expiry='bilinmiyor' if expires is None else expires.strftime('%Y-%m-%d %H:%M UTC')
        lines.append(f"{row['name']} · Toplam: {total} · VRAM: {gpu} · Süre sonu: {expiry}")
    if len(rows)>6:
        lines.append(f'{len(rows)-6} ek model gösterilmiyor.')
    lines.append('VRAM payı bellek dağılımıdır; GPU işlem yükü değildir.')
    return '\n'.join(lines)


def read_running_summary(request=None):
    if request is None:
        from .model_setup import api
        request=api
    return running_summary(running_models(request('/api/ps',timeout=5)))

"""Local Community-1 setup. The access token is never written by SonaLore."""
import os
from pathlib import Path

MODEL='pyannote/speaker-diarization-community-1'


def cached_snapshot(model=MODEL):
    try:
        from huggingface_hub import snapshot_download
        p=Path(snapshot_download(repo_id=model,local_files_only=True))
        return p if complete_snapshot(p) else None
    except Exception:
        return None


def complete_snapshot(path):
    p=Path(path)
    return (p/'config.yaml').is_file() and all(
        any(f.is_file() and f.stat().st_size>0 for f in (p/name).rglob('*'))
        for name in ('embedding','segmentation','plda'))


def model_location(model=MODEL):
    path=Path(model).expanduser()
    if path.exists(): return path
    return cached_snapshot(model) if model==MODEL else None


def ready_message(package_present, model_present):
    if not package_present: return 'Konuşmacı kurulumu gerekli'
    if not model_present: return 'Konuşmacı modeli hazırlanmalı'
    return 'Konuşmacı modeli yerelde mevcut'


def prepare():
    from huggingface_hub import snapshot_download,get_token
    from pyannote.audio import Pipeline
    from .progress import stage
    os.environ.setdefault('PYANNOTE_METRICS_ENABLED','0')
    path=cached_snapshot()
    if path is None:
        token=os.environ.get('HF_TOKEN','').strip() or get_token()
        if not token:
            raise ValueError('Önce Community-1 koşullarını kabul edin ve erişim anahtarını girin.')
        stage('Konuşmacı modeli indiriliyor')
        path=Path(snapshot_download(repo_id=MODEL,token=token,
                                    allow_patterns=['config.yaml','embedding/*','segmentation/*','plda/*']))
    if not complete_snapshot(path): raise ValueError('Konuşmacı model dosyaları eksik.')
    stage('Yerel konuşmacı modeli yükleniyor')
    pipeline=Pipeline.from_pretrained(str(path))
    if pipeline is None: raise ValueError('Yerel konuşmacı modeli yüklenemedi.')
    print('Konuşmacı modeli hazır.',flush=True)


if __name__=='__main__':
    import sys
    try: prepare()
    except Exception:
        print('HATA: Konuşmacı kurulumu tamamlanamadı. Model erişim koşullarını, anahtarı, interneti veya PyTorch kurulumunu kontrol edin.',file=sys.stderr)
        sys.exit(1)

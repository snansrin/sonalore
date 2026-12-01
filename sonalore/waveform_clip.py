"""Export an explicitly selected waveform interval without overwriting files."""
import math
import os
import subprocess
import tempfile
from pathlib import Path

from .core import normalize
from .review import verify_playback_source
from .recorder import flac_sample_count


def export_waveform_clip(source, destination, start, end, audio_index, signature):
    source = Path(source).resolve(strict=True)
    destination = Path(destination)
    if destination.suffix.lower() != '.flac':
        raise ValueError('FLAC uzantılı yeni bir dosya seçin.')
    destination = destination.parent.resolve(strict=True)/destination.name
    if destination.exists() or destination.is_symlink():
        raise ValueError('Klip dosyası zaten var. Farklı bir ad seçin.')
    start, end = float(start), float(end)
    if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end
            and .099999 <= end-start <= 1800):
        raise ValueError('Geçersiz klip aralığı.')
    if not isinstance(signature, list) or len(signature) != 3 or any(type(n) is not int for n in signature):
        raise ValueError('Kaynak kimliği geçersiz.')
    if type(audio_index) is not int or audio_index < 0:
        raise ValueError('Geçersiz ses izi.')
    verify_playback_source(source, signature)
    # Stage on the destination filesystem, then atomically publish only if absent.
    with tempfile.TemporaryDirectory(prefix='.sonalore-clip-', dir=destination.parent) as folder:
        staged = Path(folder)/'clip.flac'
        try:
            normalize(source, staged, interval=(start,end), audio_index=audio_index)
        except subprocess.CalledProcessError as error:
            raise ValueError('FFmpeg klibi oluşturamadı.') from error
        if flac_sample_count(staged) <= 0:
            raise ValueError('Seçili aralıkta ses örneği bulunamadı.')
        verify_playback_source(source, signature)
        try:
            os.link(staged, destination)
        except FileExistsError as error:
            raise ValueError('Klip dosyası zaten var. Farklı bir ad seçin.') from error
    return destination

"""Export an explicitly selected waveform interval without overwriting files."""
import math
import os
import subprocess
import tempfile
from pathlib import Path

from .core import normalize
from .review import verify_playback_source
from .recorder import flac_sample_count
from .progress import check_cancel, stage
from .clip_effects import validate_effects, apply_effects

MAX_PARTS = 20
MAX_TOTAL_SECONDS = 1800


def export_waveform_clip(source, destination, start, end, audio_index, signature, *, effects=None):
    effects = validate_effects(effects)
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
            normalize(source, staged, cleanup=effects['cleanup'], interval=(start,end), audio_index=audio_index)
        except subprocess.CalledProcessError as error:
            raise ValueError('FFmpeg klibi oluşturamadı.') from error
        if flac_sample_count(staged) <= 0:
            raise ValueError('Seçili aralıkta ses örneği bulunamadı.')
        staged = apply_effects(staged,Path(folder)/'effects.flac',effects)
        verify_playback_source(source, signature)
        try:
            os.link(staged, destination)
        except FileExistsError as error:
            raise ValueError('Klip dosyası zaten var. Farklı bir ad seçin.') from error
    return destination

def validate_intervals(intervals):
    if not isinstance(intervals, (list, tuple)) or not 1 <= len(intervals) <= MAX_PARTS:
        raise ValueError('1–20 ses bölümü seçin.')
    result = []
    for pair in intervals:
        if (not isinstance(pair, (list, tuple)) or len(pair) != 2
                or any(type(x) not in (int,float) for x in pair)):
            raise ValueError('Geçersiz bölüm.')
        a,b = map(float,pair)
        if not (math.isfinite(a) and math.isfinite(b) and 0 <= a < b
                and .099999 <= b-a <= MAX_TOTAL_SECONDS):
            raise ValueError('Geçersiz bölüm zamanı.')
        result.append((a,b))
    if sum(b-a for a,b in result) > MAX_TOTAL_SECONDS:
        raise ValueError('Toplam klip süresi en fazla 30 dakika olabilir.')
    return result


def crossfade_samples(counts, milliseconds):
    """Bound each overlap to half of either adjacent decoded clip."""
    if type(milliseconds) not in (int,float) or not math.isfinite(milliseconds) or not 0<=milliseconds<=500:
        raise ValueError('Geçiş süresi 0–500 ms olmalı.')
    requested=round(milliseconds*16)
    return [min(requested,a//2,b//2) for a,b in zip(counts,counts[1:])]


def crossfade_graph(overlaps):
    nodes=[]
    for i,count in enumerate(overlaps):
        left='0:a:0' if i==0 else f'mix{i-1}'
        right=f'{i+1}:a:0'
        operation=f'acrossfade=ns={count}:c1=tri:c2=tri' if count else 'concat=n=2:v=0:a=1'
        nodes.append(f'[{left}][{right}]{operation}[mix{i}]')
    return ';'.join(nodes),f'[mix{len(overlaps)-1}]'


def export_waveform_sequence(source, destination, intervals, audio_index, signature, *, effects=None,
                             crossfade_ms=0):
    crossfade_samples([],crossfade_ms)
    effects = validate_effects(effects)
    intervals = validate_intervals(intervals)
    source = Path(source).resolve(strict=True)
    destination = Path(destination)
    if destination.suffix.lower() != '.flac':
        raise ValueError('FLAC uzantılı yeni bir dosya seçin.')
    destination = destination.parent.resolve(strict=True)/destination.name
    if destination.exists() or destination.is_symlink():
        raise ValueError('Mevcut dosyanın üzerine yazılmaz.')
    with tempfile.TemporaryDirectory(prefix='.sonalore-sequence-', dir=destination.parent) as folder:
        folder = Path(folder)
        names = []
        counts = []
        for i,(a,b) in enumerate(intervals):
            stage(f'Ses bölümü {i+1}/{len(intervals)} hazırlanıyor')
            name = f'part-{i:02}.flac'
            export_waveform_clip(source, folder/name, a,b,audio_index,signature,
                                 effects={'cleanup':effects['cleanup']})
            names.append(name)
            counts.append(flac_sample_count(folder/name))
        overlaps = crossfade_samples(counts,crossfade_ms)
        total_samples = sum(counts)-sum(overlaps)
        # Only generated relative filenames enter the concat manifest.
        (folder/'parts.txt').write_text(''.join(f"file '{name}'\n" for name in names),encoding='ascii')
        target = folder/'joined.flac'
        stage('Ses bölümleri birleştiriliyor')
        args = ['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file,pipe',
                '-f','concat','-safe','1','-i','parts.txt','-map','0:a:0',
                '-c:a','flac','joined.flac']
        if any(overlaps):
            graph,output = crossfade_graph(overlaps)
            args = ['ffmpeg','-nostdin','-v','error','-filter_complex_threads','1']
            for name in names:
                args.extend(['-protocol_whitelist','file,pipe','-i',name])
            args.extend(['-filter_complex',graph,'-map',output,'-c:a','flac','joined.flac'])
        check_cancel()
        try:
            subprocess.run(args,cwd=folder,check=True,stdout=subprocess.DEVNULL,
                           stderr=subprocess.PIPE,timeout=120,
                           creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except subprocess.SubprocessError as error:
            raise ValueError('Ses bölümleri birleştirilemedi.') from error
        if flac_sample_count(target) != total_samples:
            raise ValueError('Birleşik klibin örnek sayısı doğrulanamadı.')
        target = apply_effects(target,folder/'effects.flac',effects)
        check_cancel()
        verify_playback_source(source,signature)
        os.link(target,destination)
    return destination

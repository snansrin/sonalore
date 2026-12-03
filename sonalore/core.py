"""Media, transcription, speaker attribution, content-addressed cache."""
import hashlib
import json
import os
import glob
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from importlib.metadata import version, PackageNotFoundError
from .progress import check_cancel, stage
from .media_clock import audio_selector, source_filter
from .runtime import check_cuda
from .speaker_setup import model_location
from .speaker_evidence import attribution
from . import open_speakers

MEDIA = set('.wav .mp3 .m4a .aac .flac .ogg .opus .wma .aiff .mp4 .mkv .mov .webm .avi .mpeg .mpg .m4v .ts .3gp .mts .m2ts'.split())
# At 16 kHz afftdn's two 200-sample advances delay audio by 25 ms.
# Pad before filtering and remove the delay afterwards to keep the source timebase.
SPEECH_FILTER = ('aformat=sample_rates=16000:channel_layouts=mono,highpass=f=70,'
                 'apad=pad_len=400,afftdn=nr=6:nf=-42,atrim=start_sample=400,asetpts=N/SR/TB')


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def key(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def package(name):
    try:
        return version(name)
    except PackageNotFoundError:
        return 'not-installed'


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as f:
        try:
            f.write(data)
            f.close()
            os.replace(f.name, path)
        finally:
            Path(f.name).unlink(missing_ok=True)


def save(path, value):
    write(path, json.dumps(value, ensure_ascii=False, indent=2))


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def cached(root, namespace, config, create):
    return cached_with_status(root, namespace, config, create)[0]


def cached_with_status(root, namespace, config, create):
    path = root / namespace / (key(config) + '.json')
    try:
        value = load(path)
        from .storage import is_link
        from .privacy import data_home
        if root == data_home()/'cache' and not is_link(path) and not is_link(path.parent):
            try:
                os.utime(path, None, follow_symlinks=False)
            except (OSError, NotImplementedError):
                # Windows may not support no-follow timestamp updates. Cache
                # recency is best-effort; never discard an already valid hit.
                pass
        return value, True
    except (FileNotFoundError, ValueError):
        pass  # Replace incomplete or invalid JSON only after successful recomputation.
    value = create()
    save(path, value)
    from .storage import maintain_default_cache
    maintain_default_cache(root, path)
    return value, False


def discover(inputs, manifests=()):
    specs = [(str(s), Path.cwd()) for s in inputs]
    for manifest in manifests:
        p = Path(manifest).expanduser().resolve()
        specs.extend((s.strip(), p.parent) for s in p.read_text(encoding='utf-8-sig').splitlines() if s.strip() and not s.lstrip().startswith('#'))
    found, errors = {}, []
    for spec, base in specs:
        p = Path(spec).expanduser()
        if not p.is_absolute():
            p = base / p
        matches = [p] if p.exists() else [Path(x) for x in glob.glob(str(p), recursive=True)]
        count = 0
        for m in matches:
            candidates = m.rglob('*') if m.is_dir() else [m]
            for c in candidates:
                if c.is_file() and c.suffix.lower() in MEDIA:
                    found[c.resolve()] = None
                    count += 1
        if not count:
            errors.append(spec)
    if errors:
        raise ValueError('Medya bulunamadı: ' + ', '.join(errors))
    if not found:
        raise ValueError('En az bir medya yolu gerekli.')
    return sorted(found)


def normalize(source, target, cleanup=False, *, interval=None, audio_index=0):
    args = ['ffmpeg', '-nostdin', '-v', 'error', '-y', '-protocol_whitelist',
            'file,pipe,crypto', '-i', str(source), '-map', '0:'+audio_selector(audio_index), '-vn']
    # Preserve the source timeline when the first audio packet starts late.
    filters = source_filter(16000)
    if cleanup:
        filters += ',' + SPEECH_FILTER
    if interval is not None:
        start, end = interval
        filters += f',atrim=start={start}:end={end},asetpts=PTS-STARTPTS'
    args += ['-af', filters]
    target = Path(target)
    check_cancel()
    with tempfile.TemporaryDirectory(prefix='.normalize-', dir=target.parent) as directory:
        codec, filename = ('pcm_s16le', 'audio.wav') if interval is None else ('flac', 'audio.flac')
        staged = Path(directory)/filename
        args += ['-ac', '1', '-ar', '16000', '-c:a', codec]
        if interval is not None:
            args += ['-t', str(end-start)]
        args.append(str(staged))
        flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0) if os.environ.get('SONALORE_WINDOWED') == '1' else 0
        with subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                              creationflags=flags) as process:
            try:
                while True:
                    check_cancel()
                    try:
                        _, stderr = process.communicate(timeout=.25)
                    except subprocess.TimeoutExpired:
                        continue
                    break
            except KeyboardInterrupt:
                process.kill()
                process.communicate()
                raise
            if process.returncode:
                raise subprocess.CalledProcessError(process.returncode, args, stderr=stderr)
        check_cancel()
        os.replace(staged, target)


def file_signature(path):
    stat = path.stat()
    return [str(path.resolve()), stat.st_size, stat.st_mtime_ns]


def model_signature(name):
    """Detect changes to a local model without hashing gigabytes on every run."""
    path = Path(name).expanduser()
    if path.is_dir():
        return [str(path.resolve()), [file_signature(p) for p in sorted(path.rglob('*')) if p.is_file()]]
    return file_signature(path) if path.is_file() else name


def ffmpeg_signature():
    executable = shutil.which('ffmpeg')
    return file_signature(Path(executable)) if executable else None


def asr_options(quality):
    if quality == 'fast':
        return dict(beam_size=1, best_of=1)
    if quality == 'precision':
        return dict(beam_size=8, vad_parameters=dict(min_speech_duration_ms=100,
                    min_silence_duration_ms=300, speech_pad_ms=400))
    return dict(beam_size=5)


def auto_diarization_ready(model, offline):
    if model == open_speakers.MODEL: return open_speakers.ready()
    if package('pyannote.audio') == 'not-installed':
        return False
    if model_location(model) is not None:
        return True
    if offline:
        return False
    if os.environ.get('HF_TOKEN', '').strip():
        return True
    try:
        from huggingface_hub import get_token
        return bool(get_token())
    except (ImportError, OSError):
        return False


def speaker_at(start, end, turns):
    return attribution(start, end, turns)['speaker']


def group_words(words, turns):
    rows = []
    ordered = iter(sorted(turns, key=lambda turn: turn['start']))
    upcoming = next(ordered, None)
    active = []
    previous_start = -float('inf')
    sorted_words = True
    for w in words:
        start, end = w['start'], w['end']
        sorted_words = sorted_words and start >= previous_start
        previous_start = start
        if sorted_words:
            while upcoming is not None and upcoming['start'] < end:
                active.append(upcoming)
                upcoming = next(ordered, None)
            active = [turn for turn in active if turn['end'] > start]
        evidence = attribution(start, end, active if sorted_words else turns)
        if rows and all(rows[-1].get(k) == evidence[k] for k in ('speaker', 'speaker_status', 'speaker_candidates')) and 0 <= w['start'] - rows[-1]['end'] < 1.2 and w['end'] - rows[-1]['start'] < 25:
            rows[-1]['end'] = w['end']
            rows[-1]['text'] += w['text']
            rows[-1]['speaker_overlap'] = max(rows[-1].get('speaker_overlap', 0.0), evidence.get('speaker_overlap', 0.0))
            rows[-1]['word_probs'].append(w.get('probability'))
        else:
            rows.append(dict(start=w['start'], end=w['end'], text=w['text'], word_probs=[w.get('probability')], **evidence))
    for r in rows:
        probs = [p for p in r.pop('word_probs') if isinstance(p, (int,float))]
        r['confidence'] = sum(probs)/len(probs) if probs else None
    return [dict(r, text=r['text'].strip()) for r in rows if r['text'].strip()]


def group_segments(data, turns):
    """Recover valid word-level alignment per segment, without dropping text.

    Old ASR caches remain usable. If an individual segment has incomplete or
    ambiguous word timing, retain its exact text and segment-level attribution.
    """
    import bisect
    import math
    rows=data['rows']
    words=data.get('words') or []
    if data.get('words_complete') and words:
        return group_words(words,turns)
    if not rows or not words:
        return [dict(r,**attribution(r['start'],r['end'],turns)) for r in rows]
    starts=[r['start'] for r in rows]
    if starts!=sorted(starts) or any(rows[i]['end']>rows[i+1]['start'] for i in range(len(rows)-1)):
        return [dict(r,**attribution(r['start'],r['end'],turns)) for r in rows]
    groups=[[] for _ in rows]
    for word in words:
        start,end=word['start'],word['end']
        if not (math.isfinite(start) and math.isfinite(end) and start<=end):
            continue
        index=bisect.bisect_right(starts,(start+end)/2)-1
        if index>=0 and start>=rows[index]['start']-.05 and end<=rows[index]['end']+.05:
            groups[index].append(word)
    result=[]
    for row,group in zip(rows,groups):
        if group and ''.join(w['text'] for w in group).split()==row['text'].split():
            aligned=group_words(group,turns)
            if ' '.join(' '.join(r['text'].split()) for r in aligned).split()==row['text'].split():
                result.extend(aligned)
                continue
        result.append(dict(row,**attribution(row['start'],row['end'],turns)))
    return result


def pcm_input(wav):
    """Use normalized PCM directly; bypass incompatible PyAV decoding APIs."""
    import numpy as np
    with wave.open(str(wav), "rb") as src:
        if (src.getnchannels(), src.getsampwidth(), src.getframerate()) != (1, 2, 16000):
            raise ValueError("Beklenen ses biçimi: 16 kHz mono PCM16.")
        # Allocate the final float32 array once. Keep transient PCM blocks small
        # instead of holding the complete int16 input and another float32 copy.
        count=src.getnframes()
        samples=np.empty(count,dtype=np.float32)
        offset=0
        while offset<count:
            check_cancel()
            block=src.readframes(min(count-offset,16000*30))
            if not block or len(block)%2:
                raise ValueError('PCM ses dosyası eksik veya bozuk.')
            values=np.frombuffer(block,dtype='<i2')
            samples[offset:offset+len(values)]=values
            offset+=len(values)
        samples *= np.float32(1/32768)
        return samples


class Engine:
    def __init__(self, args):
        self.args, self.model, self.diarizer = args, None, None

    def transcribe(self, wav, *, quality=None, language=None, progress=True):
        a = self.args
        if self.model is None:
            from .model_setup import prepare_whisper
            if a.device == 'cuda':
                check_cuda(a.compute_type)
            from faster_whisper import WhisperModel
            path = prepare_whisper(a.model, offline=a.offline or getattr(a,'smart_cached',False) or getattr(a,'no_model_download',False))
            from .hardware import check_load_memory
            check_load_memory(a.model,a.device,a.compute_type)
            stage("Yerel Whisper modeli belleğe yükleniyor")
            self.model = WhisperModel(str(path), device=a.device, compute_type=a.compute_type, local_files_only=True)
        if progress: stage("Ses metne dönüştürülüyor", 0)
        selected_language=language or a.language
        segments, info = self.model.transcribe(
            pcm_input(wav), language=None if selected_language == 'auto' else selected_language,
            task='transcribe', vad_filter=True, word_timestamps=True,
            initial_prompt=a.vocabulary or None, condition_on_previous_text=False,
            **asr_options(quality or a.quality))
        rows, words = [], []
        words_complete = True
        for s in segments:
            stage("Transkripsiyon (kayıt zamanına göre)", min(99, int(100*s.end/max(info.duration, 0.001)))) if progress else stage('İkinci analiz sürüyor')
            timed = [w for w in s.words or [] if w.start is not None and w.end is not None]
            if s.text.strip():
                rows.append(dict(start=s.start, end=s.end, text=s.text.strip(), speaker='UNKNOWN', avg_logprob=s.avg_logprob, confidence=(sum(w.probability for w in s.words)/len(s.words)) if s.words else None))
                words_complete &= ''.join(w.word for w in timed).split() == s.text.split()
            words.extend(dict(start=w.start, end=w.end, text=w.word, probability=w.probability) for w in timed)
        if progress: stage("Transkripsiyon tamamlandı", 100)
        return dict(language=info.language, duration=info.duration, rows=rows, words=words,
                    words_complete=words_complete)

    def diarize(self, wav):
        a = self.args
        if a.diar_model == open_speakers.MODEL:
            if not open_speakers.ready(): raise ValueError('Yerel konuşmacı motoru hazır değil.')
            if self.diarizer is None: self.diarizer=open_speakers.build(num_speakers=a.speakers)
            return open_speakers.turns(self.diarizer,pcm_input(wav))
        if self.diarizer is None:
            os.environ.setdefault('PYANNOTE_METRICS_ENABLED', '0')
            from pyannote.audio import Pipeline
            model_path = model_location(a.diar_model)
            if a.offline and model_path is None:
                raise ValueError('Çevrimdışı konuşmacı modeli hazır değil; önce kurulumu tamamlayın.')
            from huggingface_hub import get_token
            self.diarizer = Pipeline.from_pretrained(str(model_path) if model_path else a.diar_model,
                                                     token=None if model_path or a.offline else get_token())
            if self.diarizer is None:
                raise RuntimeError('Diarization modeli yüklenemedi.')
            # Keep speaker inference on CPU independently of Whisper CUDA availability.
        kwargs = {'num_speakers': a.speakers} if a.speakers else {}
        # The already decoded PCM also avoids a second decoder dependency on Windows.
        import torch
        result = self.diarizer(dict(waveform=torch.from_numpy(pcm_input(wav)).unsqueeze(0),
                                    sample_rate=16000), **kwargs)
        annotation = result.speaker_diarization
        return [dict(start=t.start, end=t.end, speaker=str(s)) for t, _, s in annotation.itertracks(yield_label=True)]


def tracks(wav, turns, directory):
    """Time-masked mono tracks, not source separation; overlapping voices remain."""
    directory.mkdir(parents=True, exist_ok=True)
    with wave.open(str(wav), 'rb') as src:
        rate, width, total = src.getframerate(), src.getsampwidth(), src.getnframes()
        for i, label in enumerate(sorted({t['speaker'] for t in turns}), 1):
            with wave.open(str(directory / f'speaker-{i:02d}.wav'), 'wb') as out:
                out.setparams(src.getparams())
                cursor = 0
                def silence(n):
                    while n > 0:
                        count = min(n, rate * 10)
                        out.writeframesraw(b'\0' * (count * width))
                        n -= count
                for t in sorted((t for t in turns if t['speaker'] == label), key=lambda x: x['start']):
                    start = max(cursor, min(total, round(t['start'] * rate)))
                    end = min(total, round(t['end'] * rate))
                    if end <= start:
                        continue
                    silence(start - cursor)
                    src.setpos(start)
                    left = end - start
                    while left:
                        n = min(left, rate * 10)
                        out.writeframesraw(src.readframes(n))
                        left -= n
                    cursor = end
                silence(total - cursor)
    save(directory / 'speakers.json', {f'speaker-{i:02d}.wav': s for i, s in enumerate(sorted({t['speaker'] for t in turns}), 1)})

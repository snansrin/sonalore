"""Media, transcription, speaker attribution, content-addressed cache."""
import hashlib
import json
import os
import glob
import subprocess
import tempfile
import wave
from pathlib import Path
from importlib.metadata import version, PackageNotFoundError
from .progress import stage
from .runtime import check_cuda

MEDIA = set('.wav .mp3 .m4a .aac .flac .ogg .opus .wma .aiff .mp4 .mkv .mov .webm .avi .mpeg .mpg .m4v .ts .3gp .mts .m2ts'.split())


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
    path = root / namespace / (key(config) + '.json')
    if path.exists():
        return load(path)
    value = create()
    save(path, value)
    return value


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


def normalize(source, target):
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-protocol_whitelist', 'file,pipe,crypto', '-i', str(source), '-map', '0:a:0', '-vn', '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', str(target)], check=True, capture_output=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0) if os.environ.get('SONALORE_WINDOWED') == '1' else 0)


def speaker_at(start, end, turns):
    overlaps = [(max(0., min(end, t['end']) - max(start, t['start'])), t['speaker']) for t in turns]
    score, label = max(overlaps, default=(0, 'UNKNOWN'))
    return label if score > 0 else 'UNKNOWN'


def group_words(words, turns):
    rows = []
    for w in words:
        label = speaker_at(w['start'], w['end'], turns)
        if rows and rows[-1]['speaker'] == label and w['start'] - rows[-1]['end'] < 1.2 and w['end'] - rows[-1]['start'] < 25:
            rows[-1]['end'] = w['end']
            rows[-1]['text'] += w['text']
            rows[-1]['word_probs'].append(w.get('probability'))
        else:
            rows.append(dict(start=w['start'], end=w['end'], speaker=label, text=w['text'], word_probs=[w.get('probability')]))
    for r in rows:
        probs = [p for p in r.pop('word_probs') if isinstance(p, (int,float))]
        r['confidence'] = sum(probs)/len(probs) if probs else None
    return [dict(r, text=r['text'].strip()) for r in rows if r['text'].strip()]


def pcm_input(wav):
    """Use normalized PCM directly; bypass incompatible PyAV decoding APIs."""
    import numpy as np
    with wave.open(str(wav), "rb") as src:
        if (src.getnchannels(), src.getsampwidth(), src.getframerate()) != (1, 2, 16000):
            raise ValueError("Beklenen ses biçimi: 16 kHz mono PCM16.")
        return np.frombuffer(src.readframes(src.getnframes()), dtype="<i2").astype(np.float32) / 32768.0


class Engine:
    def __init__(self, args):
        self.args, self.model, self.diarizer = args, None, None

    def transcribe(self, wav):
        a = self.args
        if self.model is None:
            stage("Whisper modeli hazırlanıyor / ilk kullanımda indiriliyor")
            if a.device == 'cuda':
                check_cuda(a.compute_type)
            from faster_whisper import WhisperModel
            self.model = WhisperModel(a.model, device=a.device, compute_type=a.compute_type, local_files_only=a.offline)
        stage("Ses metne dönüştürülüyor", 0)
        segments, info = self.model.transcribe(pcm_input(wav), language=None if a.language == 'auto' else a.language, beam_size=8 if getattr(a, "quality", "standard")=="precision" else 5, vad_filter=True, vad_parameters={"min_speech_duration_ms": 100, "min_silence_duration_ms": 300, "speech_pad_ms": 400} if getattr(a, "quality", "standard")=="precision" else None, word_timestamps=True, initial_prompt=a.vocabulary or None, condition_on_previous_text=False)
        rows, words = [], []
        for s in segments:
            stage("Transkripsiyon (kayıt zamanına göre)", min(99, int(100*s.end/max(info.duration, 0.001))))
            if s.text.strip():
                rows.append(dict(start=s.start, end=s.end, text=s.text.strip(), speaker='UNKNOWN', avg_logprob=s.avg_logprob, confidence=(sum(w.probability for w in s.words)/len(s.words)) if s.words else None))
            for w in s.words or []:
                if w.start is not None and w.end is not None:
                    words.append(dict(start=w.start, end=w.end, text=w.word, probability=w.probability))
        stage("Transkripsiyon tamamlandı", 100)
        return dict(language=info.language, duration=info.duration, rows=rows, words=words)

    def diarize(self, wav):
        a = self.args
        if self.diarizer is None:
            os.environ.setdefault('PYANNOTE_METRICS_ENABLED', '0')
            from pyannote.audio import Pipeline
            if a.offline and not Path(a.diar_model).exists():
                raise ValueError('--offline ile --diar-model yerel model klasörü olmalı.')
            self.diarizer = Pipeline.from_pretrained(a.diar_model, token=os.environ.get('HF_TOKEN'))
            if self.diarizer is None:
                raise RuntimeError('Diarization modeli yüklenemedi.')
            if a.device == 'cuda':
                import torch
                self.diarizer.to(torch.device('cuda'))
        kwargs = {'num_speakers': a.speakers} if a.speakers else {}
        result = self.diarizer(str(wav), **kwargs)
        annotation = result.exclusive_speaker_diarization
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

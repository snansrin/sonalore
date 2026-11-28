"""Local speaker examples and user-assigned labels; no identity inference."""
import math
import wave
from pathlib import Path
from .core import load, save


def samples(wav, turns, directory):
    """Up to three continuous clips per speaker, capped at 8 seconds each."""
    target = directory / 'samples'
    target.mkdir(parents=True, exist_ok=True)
    groups = {}
    for t in turns:
        start, end = float(t['start']), float(t['end'])
        if math.isfinite(start) and math.isfinite(end) and end > start >= 0:
            groups.setdefault(str(t['speaker']), []).append((start, end))
    manifest = {}
    with wave.open(str(wav), 'rb') as source:
        rate, length = source.getframerate(), source.getnframes()
        for i, (label, spans) in enumerate(sorted(groups.items()), 1):
            clips = []
            for j, (start, end) in enumerate(sorted(spans, key=lambda x: x[1]-x[0], reverse=True)[:3], 1):
                a = min(length, round(start*rate)); b = min(length, round(min(end,start+8)*rate))
                if b <= a: continue
                name = f'speaker-{i:02d}-{j}.wav'
                source.setpos(a)
                with wave.open(str(target/name), 'wb') as out:
                    out.setparams(source.getparams()); out.writeframes(source.readframes(b-a))
                clips.append(dict(file=name, start=a/rate, end=b/rate))
            if clips: manifest[label] = clips
    save(target/'index.json', manifest)
    return manifest


def labeled(data, names):
    """Preserve original IDs so repeated edits are reversible, not string substitutions."""
    rows = []
    for r in data['rows']:
        label = r.get('speaker_id', r['speaker'])
        rows.append(dict(r, speaker_id=label, speaker=names.get(label) or label))
    return dict(data, rows=rows, speaker_names=names)


def relabel(directory, names, analyst):
    from .report import render, transcript
    directory = Path(directory)
    data = load(directory/'transcript.json')
    labels = {r.get('speaker_id', r['speaker']) for r in data['rows']}
    if not isinstance(names, dict) or any(k not in labels or not isinstance(v, str) or len(v)>100 or '\n' in v or '\r' in v for k,v in names.items()):
        raise ValueError('Geçersiz konuşmacı adı veya etiketi.')
    data = labeled(data, {k:v.strip() for k,v in names.items() if v.strip()})
    data['llm'] = analyst.a.llm
    data['report_language'] = analyst.a.report_language
    rows = data['rows']
    notes, mode = analyst.summarize(rows)
    # Do not change existing reports until summarization succeeded.
    save(directory/'transcript.json', data)
    transcript(directory, rows)
    render(directory, Path(data.get('source') or directory.name).name, rows, notes, mode, analyst.overview(notes))
    return data

"""Conservative attribution of ASR intervals to local diarization turns.

Coverage thresholds are explicit heuristics, not calibrated probabilities.
Keep simultaneous speakers distinct from a sequential boundary or silence.
"""
import math
from collections import defaultdict

VERSION = 'speaker-evidence-v3-partial-word-alignment'


def activity_spans(turns, start=None, end=None):
    """Yield nonoverlapping elementary spans with distinct active speakers."""
    events = defaultdict(list)
    for turn in turns:
        a, b = float(turn['start']), float(turn['end'])
        if not math.isfinite(a) or not math.isfinite(b):
            continue
        a = max(a, start) if start is not None else a
        b = min(b, end) if end is not None else b
        label = str(turn['speaker'])
        if b <= a or label == 'UNKNOWN':
            continue
        events[a].append((label, 1))
        events[b].append((label, -1))
    active = {}
    previous = None
    for point, changes in sorted(events.items()):
        if previous is not None and point > previous and active:
            yield previous, point, tuple(sorted(active))
        for label, delta in changes:
            count = active.get(label, 0) + delta
            if count:
                active[label] = count
            else:
                active.pop(label, None)
        previous = point


def attribution(start, end, turns):
    length = end - start
    if not math.isfinite(length) or length <= 0:
        return dict(speaker='UNKNOWN', speaker_status='unassigned', speaker_candidates=[],
                    speaker_overlap=0.0)
    totals = defaultdict(float)
    overlap = 0.
    for a, b, labels in activity_spans(turns, start, end):
        duration = b - a
        if len(labels) > 1:
            overlap += duration
        for label in labels:
            totals[label] += duration
    ordered = sorted(totals, key=lambda label: (-totals[label], label))
    candidates = [label for label in ordered if totals[label] / length >= .10]
    if overlap / length >= .20:
        status = 'overlap'
    elif not ordered or totals[ordered[0]] / length < .50:
        status = 'unassigned'
    elif len(ordered) > 1 and (totals[ordered[0]] - totals[ordered[1]]) / length < .20:
        status = 'boundary'
    else:
        status = 'assigned'
    return dict(speaker=ordered[0] if status == 'assigned' else 'UNKNOWN',
                speaker_status=status, speaker_candidates=candidates,
                speaker_overlap=round(min(1., overlap / length), 4))


def clean_turns(turns):
    """Only single-speaker spans for reference clips; do not claim isolation."""
    result = []
    for start, end, labels in activity_spans(turns):
        if len(labels) != 1:
            continue
        label = labels[0]
        if result and result[-1]['speaker'] == label and result[-1]['end'] == start:
            result[-1]['end'] = end
        else:
            result.append(dict(start=start, end=end, speaker=label))
    return result


def overlap_windows(turns, duration, limit=30):
    """Candidate windows for the existing experimental two-channel separator."""
    if not isinstance(duration, (float, int)) or not math.isfinite(duration) or duration < 1:
        return []
    result = []
    for start, end, labels in activity_spans(turns, 0., duration):
        if len(labels) < 2 or end - start < .10:
            continue
        while start < end and len(result) < limit:
            last = min(end, start + 12)
            first = start
            if last - first < 1:
                last = min(duration, first + 1)
                first = max(0., last - 1)
            if last - first >= 1:
                result.append(dict(start=first, end=last, speakers=list(labels)))
            start += 12
        if len(result) >= limit:
            break
    return result


STATUS_LABELS = {
    'reviewed': 'Konuşmacı kullanıcı tarafından doğrulandı',
    'overlap': 'Üst üste konuşma · konuşmacı belirsiz',
    'boundary': 'Konuşmacı geçişi · kontrol et',
    'unassigned': 'Konuşmacı belirlenemedi',
}

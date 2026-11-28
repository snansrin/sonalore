"""Local independent transcript evaluation, without external services."""
import math
import re
import unicodedata


def tokens(text, turkish=True):
    text = unicodedata.normalize('NFC', text)
    if turkish:
        text = text.translate(str.maketrans({'I':'ı', 'İ':'i'}))
    return re.findall(r'[^\W_]+', text.casefold())


def distance(a, b):
    """Exact Levenshtein distance using a bit vector instead of a matrix."""
    if len(a) > len(b):
        a, b = b, a
    n = len(a)
    if not n:
        return len(b)
    masks = {}
    for i, value in enumerate(a):
        masks[value] = masks.get(value, 0) | (1 << i)
    mask = (1 << n) - 1
    top = 1 << (n-1)
    positive, negative, score = mask, 0, n
    for value in b:
        eq = masks.get(value, 0)
        vertical = eq | negative
        horizontal = (((eq & positive) + positive) ^ positive) | eq
        ph = negative | ~(horizontal | positive)
        mh = positive & horizontal
        score += bool(ph & top) - bool(mh & top)
        ph = ((ph << 1) | 1) & mask
        mh = (mh << 1) & mask
        positive = (mh | ~(vertical | ph)) & mask
        negative = ph & vertical
    return score


def compare(reference, hypothesis, *, turkish=True):
    if max(len(reference), len(hypothesis)) > 100000:
        raise ValueError('Ölçüm için metinleri 100.000 karakterden kısa bölümlere ayırın.')
    ref, hyp = tokens(reference, turkish), tokens(hypothesis, turkish)
    if not ref:
        raise ValueError('Referans metinde karşılaştırılabilir kelime yok.')
    chars, other = ''.join(ref), ''.join(hyp)
    errors, char_errors = distance(ref, hyp), distance(chars, other)
    return dict(reference_words=len(ref), hypothesis_words=len(hyp), word_errors=errors,
                char_errors=char_errors, wer=errors/len(ref), cer=char_errors/len(chars))


def evaluate(data, reference):
    rows = data['rows']
    tr = data.get('language') in ('tr', None)
    original = ' '.join(r.get('original_text',r['text']) for r in rows)
    reviewed = ' '.join(r['text'] for r in rows)
    return dict(original=compare(reference, original, turkish=tr),
                reviewed=compare(reference, reviewed, turkish=tr))


def diagnostics(data):
    rows = data['rows']
    values = [r.get('confidence') for r in rows]
    scores = [x for x in values if isinstance(x,(int,float)) and math.isfinite(x)]
    return dict(segments=len(rows), measured=len(scores),
                low=sum(x < .65 for x in scores), edited=sum(bool(r.get('edited')) for r in rows),
                unknown=len(rows)-len(scores))

import html
from .core import write, save
from .summary import FIELDS

LABELS = dict(topics='Ana konular', projects='Projeler', decisions='Kararlar', actions='Yapılacaklar', risks='Riskler / sorunlar', questions='Açık sorular', details='Detaylı notlar')


def stamp(t, sep='.'):
    ms = max(0, round(t * 1000)); sec, ms = divmod(ms, 1000); minutes, sec = divmod(sec, 60); hours, minutes = divmod(minutes, 60)
    return f'{hours:02}:{minutes:02}:{sec:02}{sep}{ms:03}'


def md(s):
    # Transcript data never becomes executable HTML or a Markdown link.
    s = html.escape(str(s), quote=False).replace('\n', ' ')
    for c in '\\`*_[]|#':
        s = s.replace(c, '\\'+c)
    return s


def transcript(directory, rows):
    write(directory/'transcript.txt', '\n'.join(f"[{stamp(r['start'])}–{stamp(r['end'])}] {r['speaker']}: {r['text']}" for r in rows)+'\n')
    for ext, sep in [('srt', ','), ('vtt', '.')]:
        blocks = [f"{i}\n{stamp(r['start'],sep)} --> {stamp(r['end'],sep)}\n{r['speaker']}: {r['text'].replace('-->', '→')}" for i,r in enumerate(rows,1)]
        write(directory/f'transcript.{ext}', ('WEBVTT\n\n' if ext=='vtt' else '')+'\n\n'.join(blocks)+'\n')


def render(directory, title, rows, notes, mode, overview):
    source = {r['id']:r for r in rows}
    def item(n):
        refs = ', '.join(f"{i} · {stamp(source[i]['start'])}" for i in n['refs'] if i in source)
        suffix = ''
        if 'owner' in n:
            suffix = f" | Sorumlu: {md(n['owner'] or 'belirtilmedi')} | Tarih: {md(n['due'] or 'belirtilmedi')}"
        return f"- **{md(n['title'])}:** {md(n['text'])}{suffix} ({md(refs)})"
    warning = 'Otomatik alıntı / anahtar kelime adayları; doğrulanmış karar veya görev değildir.' if mode=='extractive' else 'AI notları hatalı olabilir; referansları transkript ile doğrulayın.'
    lines = [f'# {md(title)}', '', warning, '', '## Tek bakışta', '']
    for f in FIELDS[:-1]:
        lines.extend([f'### {LABELS[f]} ({len(notes[f])})', *[item(n) for n in overview[f]], *(['- Belirlenmedi.'] if not notes[f] else []), ''])
    write(directory/'overview.md', '\n'.join(lines))
    full = [f'# {md(title)} — Tam ve detaylı özet', '', warning, '']
    for f in FIELDS:
        full.extend([f'## {LABELS[f]}', *[item(n) for n in notes[f]], *(['- Belirlenmedi.'] if not notes[f] else []), ''])
    write(directory/'summary.md', '\n'.join(full))
    save(directory/'notes.json', dict(mode=mode, sections=notes))
    # Standalone safe offline HTML, no scripts or external content.
    esc = html.escape
    sections = []
    for f in FIELDS:
        cards = []
        for n in notes[f]:
            refs = ' '.join(f'<a href="#{esc(i,quote=True)}">{esc(i)} · {stamp(source[i]["start"])}</a>' for i in n['refs'] if i in source)
            meta = f'<small>Sorumlu: {esc(n.get("owner") or "belirtilmedi")} · Tarih: {esc(n.get("due") or "belirtilmedi")}</small>' if f=='actions' else ''
            cards.append(f'<article><b>{esc(n["title"])}</b><p>{esc(n["text"])}</p>{meta}<div>{refs}</div></article>')
        sections.append(f'<details {"open" if f!="details" else ""}><summary>{LABELS[f]} · {len(cards)}</summary>{"".join(cards) or "<p>Belirlenmedi.</p>"}</details>')
    transcript_rows = ''.join(f'<p id="{esc(r["id"],quote=True)}"><small>{esc(r["id"])} · {stamp(r["start"])} · {esc(r["speaker"])}</small><br>{esc(r["text"])}</p>' for r in rows)
    write(directory/'report.html', f'''<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"><title>{esc(title)}</title><style>body{{font:16px/1.6 system-ui;max-width:960px;margin:auto;padding:24px;background:#f5f6fa;color:#172033}}h1{{letter-spacing:-.04em}}details,article{{background:white;border:1px solid #e0e4ee;border-radius:12px;padding:16px;margin:12px 0}}summary{{font-weight:700;cursor:pointer}}small{{color:#52617a}}a{{color:#145da0;margin-right:10px}}:target{{background:#fff0ab}}</style><h1>{esc(title)}</h1><p>{esc(warning)}</p><nav><a href="overview.md">Tek bakışta</a><a href="summary.md">Tam özet</a><a href="transcript.txt">Transkript</a></nav>{''.join(sections)}<h2>Kaynak transkript</h2>{transcript_rows}</html>''')

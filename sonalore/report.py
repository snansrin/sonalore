import html
import os
import shutil
from pathlib import Path
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from .core import write, save, load, key, digest
from .report_profiles import PROFILES
import tempfile
from .mindmap import evidence_map, MAP_CSS
from .speaker_evidence import STATUS_LABELS
from .memory_ledger import ledger_entries
from .recall import recall_overview, RECALL_ORDER, RECALL_LABELS

LABELS = dict(topics='Ana konular', projects='Projeler', decisions='Kararlar', actions='Yapılacaklar', risks='Riskler / sorunlar', questions='Açık sorular', details='Detaylı notlar')
REPORT_ORDER = ('decisions', 'actions', 'topics', 'projects', 'risks', 'questions', 'details')
NOTE_WARNINGS = {
    'extractive': 'Anahtar kelimelerle seçilen alıntıları ve görev adaylarını kaynaktan kontrol edin.',
    'ollama': 'AI notlarını ilgili kaynak bölümlerini dinleyerek doğrulayın.',
    'mixed': 'Yerel AI notları ve çıktı sınırına ulaşan bölümlerden kaynak alıntıları içerir. Alıntı adaylarını ve AI notlarını kaynaklarından doğrulayın.',
}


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


def render(directory, title, rows, notes, mode, overview, *, profile=None, ai_profile=False):
    view = PROFILES.get(profile) if profile else None
    if profile and view is None: raise ValueError('Geçersiz rapor şablonu.')
    html_order = view['order'] if view else REPORT_ORDER
    source = {r['id']:r for r in rows}
    main_ideas=recall_overview({'topics':overview.get('_main_idea',[])},rows,limit=3)['topics']
    overview=recall_overview(notes,rows)
    def item(n):
        refs = ', '.join(f"{i} · {stamp(source[i]['start'])}" for i in n['refs'] if i in source)
        suffix = ''
        if 'owner' in n:
            suffix = f" | Sorumlu: {md(n['owner'] or 'belirtilmedi')} | Tarih: {md(n['due'] or 'belirtilmedi')}"
        speakers = ', '.join(dict.fromkeys(source[i]['speaker'] for i in n['refs'] if i in source))
        return f"- **{md(n['title'])}:** {md(n['text'])}{suffix} | Konuşan: {md(speakers)} ({md(refs)})"
    ledger = ledger_entries(rows, notes)
    warning = NOTE_WARNINGS[mode]
    lines = [f'# {md(title)}', '', warning, '', '## Tek bakışta', '']
    if main_ideas:
        lines.extend(['### Ana fikir · seçili kaynaklardan yerel AI sentezi',*[item(n) for n in main_ideas],''])
    lines.extend(['Kaynaklı hatırlama kartları; öncelik veya kesin karar iddiası değildir.',''])
    for f in RECALL_ORDER:
        lines.extend([f'### {RECALL_LABELS[f]} ({len(notes[f])})', *[item(n) for n in overview[f]], *(['- Belirlenmedi.'] if not notes[f] else []), ''])
    write(directory/'overview.md', '\n'.join(lines))
    full = [f'# {md(title)} — Tam ve detaylı özet', '', warning, '']
    for f in REPORT_ORDER:
        full.extend([f'## {LABELS[f]}', *[item(n) for n in notes[f]], *(['- Belirlenmedi.'] if not notes[f] else []), ''])
    full.extend(['## Hafıza zaman çizelgesi', '', 'Kaynaklı not adayları; insan onayı yerine geçmez.', ''])
    for entry in ledger:
        full.append(f"- {stamp(entry['start'])} · **{md(entry['kind'])}** · {md(entry['text'])} ({md(', '.join(entry['refs']))})")
    write(directory/'summary.md', '\n'.join(full))
    stored=dict(mode=mode,sections=notes)
    if main_ideas: stored['main_idea']=main_ideas
    save(directory/'notes.json',stored)
    # Standalone safe offline HTML, no scripts, network requests or remote fonts.
    esc = html.escape
    counts = Counter(r['speaker'] for r in rows)
    known_speakers = [name for name in counts if name != 'UNKNOWN']
    palette = ['#2257a7','#08746a','#9b4b12','#8152a2','#9e3457','#4b6475']
    colors = {name:palette[i%len(palette)] for i,name in enumerate(counts)}
    def speaker_badges(names):
        return ' '.join(f'<span class="speaker" style="--speaker:{colors[name]}">{esc(name)}</span>'
                        for name in dict.fromkeys(names) if name != 'UNKNOWN')

    def source_links(refs):
        return ' '.join(f'<a class="source" href="#{esc(i,quote=True)}">{esc(i)} · {stamp(source[i]["start"])[:8]}</a>'
                        for i in refs if i in source)

    def review_badges(row):
        labels = []
        if row.get('edited'): labels.append('Düzeltilmiş')
        status = STATUS_LABELS.get(row.get('speaker_status'))
        if status: labels.append(status)
        if isinstance(row.get('confidence'), (int, float)) and row['confidence'] < .65:
            labels.append('Dinleyerek kontrol edin')
        return ' '.join('<span class="review">' + esc(label) + '</span>' for label in labels)
    ledger_cards = []
    for entry in ledger:
        meta = ''
        if entry['category'] == 'actions':
            meta = '<p class="meta">Sorumlu: ' + esc(entry['owner'] or 'Belirtilmedi') + ' · Tarih: ' + esc(entry['due'] or 'Belirtilmedi') + '</p>'
        ledger_cards.append(f'<article class="memory-entry"><time>{stamp(entry["start"])[:8]}</time><div><span class="meta">{esc(entry["kind"])}</span><h3>{esc(entry["title"])}</h3><p>{esc(entry["text"])}</p>{meta}<blockquote>{esc(entry["evidence"])}</blockquote><footer>{source_links(entry["refs"])}</footer></div></article>')
    ledger_html = '<section id="memory"><h2>Hafıza zaman çizelgesi</h2><p class="meta">Kaynak zamanı sıralı not adayları. Alıntıyı kontrol edin; doğrulanmış karar veya görev değildir.</p>' + (''.join(ledger_cards) or '<p class="empty">Kaynaklı not adayı yok.</p>') + '</section>'
    map_html = evidence_map(notes, LABELS, source, source_links)
    focus_order=view['focus'] if view else RECALL_ORDER
    overview_cards=[]
    for category in focus_order:
        selected=overview[category][:3 if category=='topics' else 2]
        items=''.join(f'<li><strong>{esc(n["title"])}</strong><p>{esc(n["text"])}</p>{source_links(n["refs"])}</li>' for n in selected)
        overview_cards.append(f'<article><h3>{esc(RECALL_LABELS[category])}</h3><ul class="highlights">{items}</ul></article>' if items else f'<article><h3>{esc(RECALL_LABELS[category])}</h3><p class="empty">Kaynaklı not bulunamadı.</p></article>')
    if main_ideas:
        items=''.join(f'<li><strong>{esc(n["title"])}</strong><p>{esc(n["text"])}</p>{source_links(n["refs"])}</li>' for n in main_ideas)
        overview_cards.insert(0,'<article><h3>Ana fikir · seçili kaynaklardan yerel AI sentezi</h3><ul class="highlights">'+items+'</ul></article>')
    overview_html='<section id="overview"><h2>Hatırlama kartları · Tek bakışta</h2><p class="meta">Kaydın tamamındaki mevcut kaynaklı notlardan seçilmiştir; önem sıralaması veya kesin karar iddiası değildir.</p><div class="cards">'+''.join(overview_cards)+'</div></section>'
    sections = []
    for f in html_order:
        cards = []
        for n in notes[f]:
            refs = source_links(n['refs'])
            meta = (f'<dl class="action-meta"><div><dt>Sorumlu</dt><dd>{esc(n.get("owner") or "Belirtilmedi")}</dd></div>'
                    f'<div><dt>Tarih</dt><dd>{esc(n.get("due") or "Belirtilmedi")}</dd></div></dl>') if f=='actions' else ''
            people = speaker_badges(source[i]['speaker'] for i in n['refs'] if i in source)
            cards.append(f'<article><h3>{esc(n["title"])}</h3><p>{esc(n["text"])}</p>{meta}{people}<footer>{refs}</footer></article>')
        sections.append(f'<section id="section-{f}"><div class="sectionhead"><h2>{LABELS[f]}</h2><span>{len(cards)} not</span></div><div class="cards">{"".join(cards) or "<p class=empty>Belirlenmedi.</p>"}</div></section>')
    transcript_rows = ''.join(f'<article class="utterance" id="{esc(r["id"],quote=True)}"><div class="meta">{esc(r["id"])} · {stamp(r["start"])} {speaker_badges([r["speaker"]])} {review_badges(r)}</div><p>{esc(r["text"])}</p></article>' for r in rows)
    duration = max((r['end'] for r in rows), default=0)
    metrics = ''.join(f'<a class="metric" href="#section-{f}"><strong>{len(notes[f])}</strong><span>{LABELS[f]}</span></a>' for f in (view['metrics'] if view else ('decisions','actions','risks','questions')))
    nav = ''.join(f'<a href="#section-{f}">{LABELS[f]}</a>' for f in html_order)
    css = """*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:#f4f6f9;color:#17212b;font:16px/1.65 system-ui,sans-serif}main{max-width:1140px;margin:auto;padding:36px 24px 80px}.hero{background:#fff;border:1px solid #dce3eb;border-top:5px solid #245db6;border-radius:12px;padding:28px}.brand{font-size:12px;letter-spacing:.14em;font-weight:750;color:#245db6}h1{font-size:clamp(26px,4vw,40px);line-height:1.2;letter-spacing:-.035em;margin:12px 0}h2{font-size:23px;letter-spacing:-.02em;margin:0}h3{font-size:16px;margin:0 0 6px}p{margin:6px 0 12px;overflow-wrap:anywhere;white-space:pre-wrap}.meta,.warning{color:#53616e;font-size:13px}.warning{border-left:3px solid #bc7920;padding-left:12px;margin-top:18px}.metrics,.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr));gap:12px}.metrics{margin:18px 0}.metric,article{background:#fff;border:1px solid #dce3eb;border-radius:10px;padding:18px}.metric{text-decoration:none;color:inherit}.metric strong{font-size:30px;display:block;color:#245db6;line-height:1.1}.metric span{font-size:13px;font-weight:650}nav{display:flex;gap:10px 18px;flex-wrap:wrap;padding:12px 0;border-bottom:1px solid #dce3eb}a{color:#2257a7;text-underline-offset:3px}nav a{font-size:13px}section{margin-top:30px;scroll-margin-top:12px}.sectionhead{display:flex;align-items:center;justify-content:space-between;margin-bottom:12px}.sectionhead span{color:#53616e;font-size:13px}footer{margin-top:12px;display:flex;gap:8px;flex-wrap:wrap}.source{font-size:12px;background:#edf3fa;padding:3px 8px;border-radius:5px;text-decoration:none}.speaker{font-size:12px;font-weight:650;color:var(--speaker);border-left:3px solid var(--speaker);padding:2px 8px;display:inline-block;margin:3px 4px 3px 0;background:#f4f6f9}.utterance{margin:8px 0;border-radius:6px}.review{font-size:12px;color:#92520c}.empty{color:#53616e}:target{outline:2px solid #245db6;outline-offset:3px}#section-details .cards{grid-template-columns:1fr}@media print{body{background:white}main{padding:0}article{break-inside:avoid}nav{display:none}}"""
    css += """
        .highlights{list-style:none;margin:12px 0 0;padding:0;display:grid;gap:1px;background:#dce3eb;
                    border:1px solid #dce3eb;border-radius:10px;overflow:hidden}
        .highlights li{background:#fff;padding:16px 20px}
        .highlights .source{display:inline-block;margin:4px 4px 0 0}
        .action-meta{display:flex;flex-wrap:wrap;gap:8px 22px;background:#f4f6f9;padding:8px 12px;
                     border-radius:6px;margin:12px 0}
        .action-meta dt{color:#53616e;font-size:12px}.action-meta dd{margin:0;font-weight:600;overflow-wrap:anywhere}
        #section-actions article{border-left:3px solid #2257a7}
        .memory-entry{display:grid;grid-template-columns:5.5em minmax(0,1fr);gap:16px;margin:10px 0}
        .memory-entry time{font-variant-numeric:tabular-nums;color:#2257a7;font-weight:650}
        .memory-entry blockquote{margin:8px 0;border-left:2px solid #dce3eb;padding-left:12px;white-space:pre-wrap;overflow-wrap:anywhere;color:#53616e}
        @media(max-width:500px){.memory-entry{grid-template-columns:1fr;gap:4px}}
        @media(prefers-color-scheme:dark){body{background:#121a26;color:#eaf0f6}.hero,article,.metric,.highlights li{background:#1d2939;border-color:#3c4c60}.meta,.warning,.empty,.memory-entry blockquote,.sectionhead span,.action-meta dt{color:#c0cddd}.source,.action-meta,.speaker{background:#293b51}.speaker{color:#eaf0f6}.brand,.metric strong,a,.memory-entry time{color:#9ac5ff}.review{color:#ffd39a}}
        @media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
    """
    css += MAP_CSS
    mode_label = {'ollama':'Yerel AI','extractive':'Alıntı modu','mixed':'Yerel AI + kaynak alıntıları'}[mode]
    speaker_count = f' · {len(known_speakers)} konuşmacı etiketi' if known_speakers else ''
    profile_description = 'Transkript üzerinden bu şablona özel yerel AI notları oluşturuldu.' if ai_profile else 'Mevcut kaynaklı notların farklı görünümü; yeni AI özeti değildir.'
    profile_intro = (f'<p class="meta">{esc(view["label"])} · {esc(view["intro"])}. {profile_description}</p>' if view else '')
    write(directory/'report.html', f"""<!doctype html>
<html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{esc(title)}</title><style>{css}</style></head>
<body><main><header class="hero"><div class="brand">SONALORE / KAYIT RAPORU</div>
<h1>{esc(title)}</h1><div class="meta">{stamp(duration)[:8]} · {len(rows)} konuşma bölümü{speaker_count} · {mode_label}</div>
{profile_intro}{speaker_badges(known_speakers)}<p class="warning">{esc(warning)}</p></header>
<div class="metrics">{metrics}</div>
<nav aria-label="Rapor bölümleri">{nav}{"<a href=#mindmap>Zihin haritası</a>" if map_html else ""}<a href="#memory">Hafıza zaman çizelgesi</a><a href="#transcript">Transkript</a></nav>
{overview_html}{ledger_html}{map_html}{"".join(sections)}
<section id="transcript"><h2>Kaynak transkript</h2>{transcript_rows}</section>
</main></body></html>""")


def template_report(directory, title, profile):
    """Create an immutable-by-content local view; never overwrite base reports."""
    if profile not in PROFILES:
        raise ValueError('Geçersiz rapor şablonu.')
    data_path = directory/'transcript.json'
    if not data_path.is_file(): data_path = directory/'batch-transcript.json'
    data = load(data_path); stored = load(directory/'notes.json')
    rows, notes = data['rows'], stored['sections']
    ident = key(['report-view-v2',title,profile,rows,stored])[:16]
    target = directory/f'report-{profile}-{ident}.html'
    if target.exists(): return target
    overview = {name:notes[name][:5] for name in REPORT_ORDER}
    overview['_main_idea']=stored.get('main_idea',[])
    with tempfile.TemporaryDirectory(prefix='.template-',dir=directory) as tmp:
        from pathlib import Path
        work=Path(tmp)
        render(work,title,rows,notes,stored['mode'],overview,profile=profile)
        write(target,(work/'report.html').read_text(encoding='utf-8'))
    return target


def ai_template_report(directory, title, profile, analyst):
    """Keep AI variants separate from the original notes and all prior versions."""
    if profile not in PROFILES:
        raise ValueError('Geçersiz rapor şablonu.')
    data_path = directory/'transcript.json'
    if not data_path.is_file(): data_path = directory/'batch-transcript.json'
    data = load(data_path)
    rows = data['rows']
    notes, mode = analyst.summarize_profile(rows, profile)
    if mode != 'ollama':
        raise ValueError('Yerel AI raporu oluşturulamadı.')
    if not any(notes.values()):
        raise ValueError('AI kaynaklı not üretemedi; önceki raporlar korundu.')
    model = analyst.a.llm
    ident = key(['report-ai-v2', title, profile, rows, notes, model, analyst.a.report_language])[:16]
    target = directory/f'report-ai-{profile}-{ident}.html'
    if target.exists(): return target
    from .progress import stage
    from pathlib import Path
    stage('Şablona özel rapor hazırlanıyor')
    with tempfile.TemporaryDirectory(prefix='.template-ai-',dir=directory) as tmp:
        work = Path(tmp)
        render(work,title,rows,notes,mode,analyst.overview(notes),profile=profile,ai_profile=True)
        stage('Şablona özel rapor kaydediliyor')
        write(target,(work/'report.html').read_text(encoding='utf-8'))
    return target


def report_revision(directory):
    try:
        return key(load(Path(directory)/'transcript.json'))
    except FileNotFoundError:
        return None


@contextmanager
def report_publish_lock(directory):
    with (directory/'.publish.lock').open('a+b') as lock:
        lock.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise ValueError('Bu rapor başka bir işlem tarafından kaydediliyor.') from error
        yield


_NO_REVISION_CHECK = object()
REVISION_DIRECTORY = '.revisions'
_CONTENT_FILES = ('transcript.txt', 'transcript.srt', 'transcript.vtt',
                  'overview.md', 'summary.md', 'notes.json', 'report.html',
                  'transcript.json')
ARTIFACT_MANIFEST = 'artifact-manifest.json'
_BUNDLE_FILES = (*_CONTENT_FILES, ARTIFACT_MANIFEST)


def bundle_manifest(folder):
    """Describe every rendered artifact, without copying private contents or paths."""
    artifacts={}
    for name in _CONTENT_FILES:
        path=folder/name
        if path.is_symlink() or not path.is_file():
            raise ValueError('Rapor çıktı dosyası eksik veya güvenli değil: '+name)
        size=path.stat().st_size
        fingerprint=digest(path)
        if path.stat().st_size!=size:
            raise ValueError('Rapor çıktı dosyası değişti: '+name)
        artifacts[name]=dict(bytes=size,sha256=fingerprint)
    return dict(schema_version=1,artifacts=artifacts)


def verify_bundle_manifest(folder):
    path=folder/ARTIFACT_MANIFEST
    if path.is_symlink() or not path.is_file():
        raise ValueError('Rapor çıktı manifesti eksik veya güvenli değil.')
    stored=load(path)
    if stored!=bundle_manifest(folder):
        raise ValueError('Rapor çıktı doğrulaması başarısız.')


def prepare_bundle_manifest(folder):
    # A pre-manifest legacy snapshot may be restored, but new writes are verified.
    path=folder/ARTIFACT_MANIFEST
    if not path.exists() and not path.is_symlink():
        save(path,bundle_manifest(folder))
    verify_bundle_manifest(folder)


def restore_bundle(backup, directory, present):
    if (not isinstance(present, list) or any(name not in _BUNDLE_FILES for name in present)
            or len(set(present)) != len(present)):
        raise ValueError('Rapor kurtarma dosya listesi geçersiz.')
    if any(not (backup/name).is_file() or (backup/name).is_symlink() for name in present):
        raise ValueError('Önceki raporun kurtarma kopyası eksik.')
    with tempfile.TemporaryDirectory(prefix='.restore-', dir=directory) as temporary:
        recovery = Path(temporary)
        # Finish copying and verify the entire recovery snapshot before changing active files.
        for filename in present:
            shutil.copy2(backup/filename, recovery/filename)
        if ARTIFACT_MANIFEST in present:
            verify_bundle_manifest(recovery)
        for filename in _BUNDLE_FILES:
            current = directory/filename
            if filename in present:
                os.replace(recovery/filename, current)
            else:
                current.unlink(missing_ok=True)


def recover_report(directory):
    directory = Path(directory)
    candidates = list(directory.glob('.report-backup-*/pending.json'))
    if not candidates:
        return False
    with report_publish_lock(directory):
        return recover_pending_reports(directory)


def report_revision_info(folder):
    """Describe a local snapshot without trusting links or treating corrupt data as restorable."""
    folder = Path(folder)
    if folder.is_symlink() or not folder.is_dir():
        return None
    if not (folder/'report.html').is_file() or (folder/'report.html').is_symlink():
        return None
    result = dict(name=folder.name, complete=False, rows=None, mode=None)
    try:
        source, notes = folder/'transcript.json', folder/'notes.json'
        if source.is_symlink() or notes.is_symlink():
            return result
        data, stored = load(source), load(notes)
        rows = data.get('rows')
        if not isinstance(rows, list) or not isinstance(stored.get('sections'), dict):
            return result
        result['rows'] = len(rows)
        mode = stored.get('mode')
        result['mode'] = mode if isinstance(mode, str) else None
        result['complete'] = result['mode'] in NOTE_WARNINGS and all(
            (folder/name).is_file() and not (folder/name).is_symlink()
            for name in _CONTENT_FILES
        )
        manifest=folder/ARTIFACT_MANIFEST
        marker=folder/'pending.json'
        requires_manifest=False
        if marker.is_symlink(): return dict(result,complete=False)
        if marker.is_file():
            inventory = load(marker)
            if not isinstance(inventory, dict) or inventory.get('version') != 1:
                return dict(result, complete=False)
            present = inventory.get('present')
            if not isinstance(present, list) or any(name not in _BUNDLE_FILES for name in present):
                return dict(result, complete=False)
            requires_manifest=ARTIFACT_MANIFEST in present
        if result['complete'] and (requires_manifest or manifest.exists() or manifest.is_symlink()):
            verify_bundle_manifest(folder)
    except (OSError, ValueError, TypeError, AttributeError):
        result['complete']=False
    return result


def list_report_revisions(directory):
    history = Path(directory)/REVISION_DIRECTORY
    if history.is_symlink() or not history.is_dir():
        return []
    result = []
    for folder in sorted(history.iterdir(), reverse=True):
        item = report_revision_info(folder)
        if item is not None:
            result.append(item)
    return result


def restore_report_revision(directory, revision):
    directory = Path(directory)
    history = directory/REVISION_DIRECTORY
    if Path(revision).name != revision or revision in ('', '.', '..'):
        raise ValueError('Geçersiz rapor sürümü.')
    source = history/revision
    with report_publish_lock(directory):
        recover_pending_reports(directory)
        info = None if history.is_symlink() else report_revision_info(source)
        if not info or not info['complete']:
            raise ValueError('Önceki sürümün rapor dosyaları eksik.')
        with tempfile.TemporaryDirectory(prefix='.report-', dir=directory) as temporary:
            stage = Path(temporary)
            for name in _CONTENT_FILES:
                shutil.copy2(source/name, stage/name)
            if (source/ARTIFACT_MANIFEST).is_file():
                shutil.copy2(source/ARTIFACT_MANIFEST,stage/ARTIFACT_MANIFEST)
            publish_bundle(stage, directory)


def recover_pending_reports(directory):
    recovered = False
    for marker in directory.glob('.report-backup-*/pending.json'):
        if marker.is_symlink() or marker.parent.is_symlink():
            raise ValueError('Rapor kurtarma bilgisi doğrulanamadı.')
        pending = load(marker)
        if not isinstance(pending, dict) or pending.get('version') != 1:
            raise ValueError('Rapor kurtarma bilgisi doğrulanamadı.')
        restore_bundle(marker.parent, directory, pending.get('present'))
        marker.unlink()
        shutil.rmtree(marker.parent, ignore_errors=True)
        recovered = True
    return recovered


def write_bundle(directory, name, data, notes, mode, overview, *, expected_revision=_NO_REVISION_CHECK):
    """Render the full bundle before publishing any of its files."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.report-', dir=directory) as temporary:
        target = Path(temporary)
        transcript(target, data['rows'])
        render(target, name, data['rows'], notes, mode, overview)
        save(target/'transcript.json', data)
        with report_publish_lock(directory):
            recover_pending_reports(directory)
            if expected_revision is not _NO_REVISION_CHECK and report_revision(directory) != expected_revision:
                raise ValueError('Rapor işlem sırasında değişti. Güncel raporu açıp yeniden deneyin.')
            publish_bundle(target, directory)


def publish_bundle(target, directory):
    prepare_bundle_manifest(target)
    history = directory/REVISION_DIRECTORY
    if history.is_symlink() or (history.exists() and not history.is_dir()):
        raise ValueError('Rapor sürüm klasörü güvenli değil.')
    if any((directory/name).is_symlink() for name in _BUNDLE_FILES):
        raise ValueError('Rapor dosyası güvenli değil.')
    # Never overwrite an active bundle that fails its own integrity check.
    if (directory/ARTIFACT_MANIFEST).is_file():
        verify_bundle_manifest(directory)
    backup = Path(tempfile.mkdtemp(prefix='.report-backup-', dir=directory))
    marker = backup/'pending.json'
    present = []
    try:
        for filename in _BUNDLE_FILES:
            current = directory/filename
            if current.exists():
                shutil.copy2(current, backup/filename)
                present.append(filename)
        if ARTIFACT_MANIFEST in present:
            verify_bundle_manifest(backup)
        save(marker, {'version': 1, 'present': present})
        for filename in _BUNDLE_FILES:
            os.replace(target/filename, directory/filename)
        if 'transcript.json' in present and 'report.html' in present:
            history = directory/REVISION_DIRECTORY
            history.mkdir(exist_ok=True)
            timestamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
            os.replace(backup, history/f'{timestamp}-{backup.name.removeprefix(".report-backup-")}')
        else:
            marker.unlink()
    except (OSError, ValueError):
        try:
            if marker.is_file():
                restore_bundle(backup, directory, present)
                marker.unlink()
        except (OSError, ValueError) as recovery_error:
            raise OSError(f'Rapor geri yüklenemedi. Kurtarma dosyaları: {backup}') from recovery_error
        shutil.rmtree(backup, ignore_errors=True)
        raise
    shutil.rmtree(backup, ignore_errors=True)

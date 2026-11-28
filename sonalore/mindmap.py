"""A compact evidence map of existing notes, without additional model calls."""
from html import escape

# The map never implies causal connections between unrelated statements.
BRANCHES = ('topics','projects','decisions','actions','risks','questions')
COLORS = ('#2257a7','#6251a5','#08746a','#286a4e','#99541c','#9e3457')


def evidence_map(notes, labels, source, source_links, limit=4):
    groups = []
    for category, color in zip(BRANCHES, COLORS):
        supported = [(n, list(dict.fromkeys(i for i in n['refs'] if i in source)))
                     for n in notes.get(category, [])]
        supported = [(n, refs) for n, refs in supported if refs]
        if not supported:
            continue
        leaves = ''.join(
            f'<li><div class="map-leaf"><strong>{escape(n["title"])}</strong>'
            f'<div class="map-evidence">{source_links(refs)}</div></div></li>'
            for n, refs in supported[:limit])
        rest = (f'<a class="map-more" href="#section-{category}">+ {len(supported)-limit} not daha</a>'
                if len(supported) > limit else '')
        groups.append(
            f'<li class="map-branch" style="--branch:{color}"><div class="map-category">'
            f'<a href="#section-{category}">{escape(labels[category])}</a>'
            f'<span>{len(supported)}</span></div><ul class="map-leaves">{leaves}</ul>{rest}</li>')
    if not groups:
        return ''
    return ('<section id="mindmap"><div class="sectionhead"><h2>Zihin haritası</h2></div>'
            '<p class="meta">Mevcut kaynaklı notların konu dalları. Bağlantılar transkript bölümlerini açar; '
            'dallar neden-sonuç ilişkisi göstermez.</p>'
            '<div class="map-root"><strong>Bu kayıt</strong><span>Konu ve sonuç ağı</span></div>'
            '<ul class="map-branches">' + ''.join(groups) + '</ul></section>')


MAP_CSS = """
.map-root{display:flex;flex-direction:column;align-items:center;width:max-content;max-width:100%;
 margin:18px auto 0;padding:13px 28px;border-radius:12px;color:#fff;background:#17365c;text-align:center}
.map-root strong{font-size:18px}.map-root span{font-size:12px;color:#e0e9f7}
.map-branches,.map-leaves{list-style:none;padding:0;margin:0}
.map-branches{position:relative;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));
 gap:14px;padding-top:30px}
.map-branches::before{content:"";position:absolute;top:0;height:20px;left:50%;border-left:2px solid #c5d1e0}
.map-branch{position:relative;min-width:0;background:#fff;border:1px solid #dce3eb;border-radius:10px;padding:14px}
.map-branch::before{content:"";position:absolute;left:50%;top:-12px;height:12px;border-left:2px solid #c5d1e0}
.map-category{display:flex;align-items:center;justify-content:space-between;gap:8px;color:var(--branch);
 font-weight:750;padding-bottom:10px;border-bottom:2px solid var(--branch)}
.map-category a{color:inherit}.map-category span{font-size:12px}
.map-leaves{margin:8px 0 0 5px;padding-left:13px;border-left:1px solid #c5d1e0}
.map-leaves li{position:relative;padding:6px 0}
.map-leaves li::before{content:"";position:absolute;width:13px;top:24px;left:-13px;border-top:1px solid #c5d1e0}
.map-leaf{padding:8px 10px;background:#f4f6f9;border-radius:6px;overflow-wrap:anywhere;font-size:14px}
.map-evidence{display:flex;flex-wrap:wrap;gap:5px;margin-top:5px}
.map-more{display:inline-block;font-size:13px;margin:8px 0 0 18px}
@media print{.map-branch{break-inside:avoid}.map-root{color:#17212b;background:#fff;border:1px solid #dce3eb}.map-root span{color:#53616e}}
"""

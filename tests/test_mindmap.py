import tempfile
import unittest
from pathlib import Path
from html.parser import HTMLParser
from sonalore.mindmap import evidence_map
from sonalore.report import render, LABELS, REPORT_ORDER


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids=set(); self.links=[]; self.tags=[]
    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        values=dict(attrs)
        if 'id' in values: self.ids.add(values['id'])
        if 'href' in values: self.links.append(values['href'])


class MindMapTests(unittest.TestCase):
    def test_map_only_uses_supported_notes_and_bounds_size(self):
        notes={'topics':[{'title':f'Konu {i}','refs':['S1','S1','missing']} for i in range(7)],
               'actions':[{'title':'Kanıtsız','refs':['missing']}]}
        result=evidence_map(notes,LABELS,{'S1':{}},lambda refs:','.join(refs))
        self.assertEqual(result.count('class="map-leaf"'),4)
        self.assertIn('+ 3 not daha',result)
        self.assertNotIn('Kanıtsız',result)
        self.assertNotIn('missing',result)
        self.assertEqual(evidence_map({},LABELS,{},lambda refs:''),'')

    def test_report_links_escape_recording_content(self):
        rows=[dict(id='S00001',speaker='A',start=0,end=1,text='Atlas')]
        notes={f:[] for f in REPORT_ORDER}
        notes['topics']=[dict(title='<script>alert(1)</script>',text='Atlas',refs=['S00001'])]
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            render(p,'Toplantı',rows,notes,'extractive',notes)
            output=(p/'report.html').read_text(encoding='utf-8')
            parser=Links(); parser.feed(output)
            self.assertIn('mindmap',parser.ids)
            self.assertIn('#mindmap',parser.links)
            self.assertGreaterEqual(parser.links.count('#S00001'),2)
            self.assertTrue(all(x[1:] in parser.ids for x in parser.links if x.startswith('#')))
            self.assertNotIn('script',parser.tags)

import tempfile
import unittest
from pathlib import Path
from sonalore.core import save,load
from sonalore.report import render,template_report,REPORT_ORDER


class ReportViewTests(unittest.TestCase):
    def test_versioned_layout_preserves_original_report(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            rows=[dict(id='S1',speaker='Ayşe',start=0,end=1,text='Atlas projesi')]
            notes={f:[] for f in REPORT_ORDER}
            for f in ('topics','decisions','actions','details'):
                notes[f]=[dict(title=f,text='Atlas',refs=['S1'])]
            save(p/'transcript.json',dict(rows=rows))
            render(p,'Atlas',rows,notes,'extractive',notes)
            original={name:(p/name).read_bytes() for name in ('report.html','overview.md','summary.md','notes.json')}
            meeting=template_report(p,'Atlas','meeting')
            lecture=template_report(p,'Atlas','lecture')
            self.assertNotEqual(meeting,lecture)
            self.assertEqual(template_report(p,'Atlas','meeting'),meeting)
            m=meeting.read_text(encoding='utf-8'); l=lecture.read_text(encoding='utf-8')
            self.assertLess(m.index('id="section-decisions"'),m.index('id="section-topics"'))
            self.assertLess(l.index('id="section-topics"'),l.index('id="section-decisions"'))
            self.assertIn('yeni AI özeti değildir',m)
            self.assertIn('href="#S1"',l)
            for name,content in original.items(): self.assertEqual((p/name).read_bytes(),content)
            stored=load(p/'notes.json'); stored['sections']['topics'][0]['title']='Yeni konu'; save(p/'notes.json',stored)
            updated=template_report(p,'Atlas','lecture')
            self.assertNotEqual(updated,lecture)
            self.assertTrue(lecture.is_file())
            with self.assertRaises(ValueError): template_report(p,'Atlas','../unsafe')

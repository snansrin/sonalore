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


    def test_ai_template_is_separate_and_uses_original_evidence(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from sonalore.report import ai_template_report
        from sonalore.summary import Analyst
        from sonalore.report_profiles import PROFILE_INSTRUCTIONS
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            rows=[dict(id='S1',speaker='A',start=0,end=1,text='Atlas hazır',original_text='Atlaş hazır',edited=True)]
            notes={f:[] for f in REPORT_ORDER}
            notes['topics']=[dict(title='Atlas',text='Atlas hazır',refs=['S1'])]
            save(p/'transcript.json',dict(rows=rows)); render(p,'Atlas',rows,notes,'extractive',notes)
            base=(p/'report.html').read_bytes(); original=(p/'notes.json').read_bytes()
            analyst=Analyst(SimpleNamespace(llm='local',report_language='Turkish',chunk_bytes=2000),p/'cache')
            with patch.object(analyst,'call',return_value=notes) as call:
                ai=ai_template_report(p,'Atlas','lecture',analyst)
                self.assertIn(PROFILE_INSTRUCTIONS['lecture'],call.call_args.args[2])
                self.assertEqual(call.call_args.args[0],[dict(id='S1',speaker='A',text='Atlas hazır')])
                self.assertEqual(call.call_args.args[1],{'S1'})
                self.assertEqual(ai_template_report(p,'Atlas','lecture',analyst),ai)
            self.assertIn('şablona özel yerel AI',(ai.read_text(encoding='utf-8')))
            self.assertIn('href="#S1"',ai.read_text(encoding='utf-8'))
            self.assertEqual((p/'report.html').read_bytes(),base)
            self.assertEqual((p/'notes.json').read_bytes(),original)
            with patch.object(analyst,'call',side_effect=ValueError('model unavailable')):
                with self.assertRaises(ValueError): ai_template_report(p,'Atlas','meeting',analyst)
            self.assertEqual(len(list(p.glob('report-ai-*.html'))),1)
            analyst.a.llm=None
            with self.assertRaises(ValueError): ai_template_report(p,'Atlas','lecture',analyst)

    def test_cli_ai_profile_keeps_prior_report(self):
        from unittest.mock import patch
        from sonalore.cli import main
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); out=p/'result.json'
            rows=[dict(id='S1',speaker='A',start=0,end=1,text='Atlas')]
            notes={f:[] for f in REPORT_ORDER}; notes['topics']=[dict(title='Atlas',text='Atlas',refs=['S1'])]
            save(p/'transcript.json',dict(rows=rows))
            with patch('sonalore.summary.Analyst.call',return_value=notes):
                self.assertEqual(main(['template-ai',str(p),'meeting',str(out),'--llm','local','--out',str(p/'out'),'--cache',str(p/'cache')]),0)
            self.assertTrue(Path(load(out)['path']).is_file())
            self.assertFalse((p/'notes.json').exists())

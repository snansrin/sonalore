import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from sonalore.core import load, save, group_words
from sonalore.speakers import samples, relabel, labeled
from sonalore.summary import Analyst
from sonalore.review import evidence_search, set_task, task_states, task_id, playback_command
from sonalore.cli import main

class ReviewTests(unittest.TestCase):
    def test_samples(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); wav=p/'test.wav'
            with wave.open(str(wav),'wb') as f:
                f.setparams((1,2,16000,0,'NONE','not compressed')); f.writeframes(b'\x01\x00'*16000*12)
            turns=[dict(start=0,end=10,speaker='A'),dict(start=10,end=11,speaker='B')]
            index=samples(wav,turns,p)
            self.assertEqual(set(index),{'A','B'})
            with wave.open(str(p/'samples'/index['A'][0]['file']),'rb') as f: self.assertEqual(f.getnframes(),16000*8)
            self.assertEqual(load(p/'samples/index.json'),index)
    def test_names_roundtrip_and_report(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); data=dict(rows=[dict(id='S1',speaker='A',start=0,end=1,text='Atlas projesi yapılmalı',confidence=.4)])
            save(p/'transcript.json',data)
            analyst=Analyst(SimpleNamespace(llm=None,report_language='Turkish'),p/'cache')
            relabel(p,{'A':'Ayşe <örnek>'},analyst)
            self.assertEqual(load(p/'transcript.json')['rows'][0]['speaker_id'],'A')
            self.assertIn('Ayşe <örnek>',(p/'transcript.srt').read_text(encoding='utf-8'))
            html=(p/'report.html').read_text(encoding='utf-8'); self.assertIn('Ayşe &lt;örnek&gt;',html); self.assertNotIn('Ayşe <örnek>',html); self.assertIn('Dinleyerek kontrol edin',html)
            self.assertIn('Ayşe',(p/'summary.md').read_text(encoding='utf-8'))
            relabel(p,{'A':'Deniz'},analyst); self.assertEqual(load(p/'transcript.json')['rows'][0]['speaker'],'Deniz')
            relabel(p,{},analyst); self.assertEqual(load(p/'transcript.json')['rows'][0]['speaker'],'A')
    def test_tasks_and_retrieval(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); rows=[dict(id='A',speaker='Ayşe',text='Atlas projesi'),dict(id='B',speaker='Deniz',text='Bütçe')]
            self.assertEqual([r['id'] for r in evidence_search(rows,'Atlas')],['A'])
            n=dict(refs=['A'],text='Atlas');set_task(p,n,'Tamamlandı');self.assertEqual(task_states(p)[task_id(n)],'Tamamlandı')
            with self.assertRaises(ValueError): set_task(p,n,'wrong')
            path=p/'ses #1.wav';path.touch()
            with patch('sonalore.review.shutil.which',return_value='ffplay'):
                cmd=playback_command(path,3,5); self.assertEqual(cmd[-1],str(path.resolve()));self.assertIn('-protocol_whitelist',cmd);self.assertIn('-t',cmd)
    def test_qa_and_confidence(self):
        rows=[dict(id='A',speaker='Ayşe',text='Atlas projesi')]
        analyst=Analyst(SimpleNamespace(llm='local',chunk_bytes=1000),Path('.'))
        with patch.object(analyst,'call',return_value={'details':[{'text':'Atlas','refs':['A']}]}) as call:
            self.assertEqual(analyst.answer('Atlas?',rows)[0]['refs'],['A']);self.assertEqual(call.call_args.args[1],{'A'})
        words=[dict(start=0,end=1,text=' test',probability=.4),dict(start=1,end=2,text=' evet',probability=.8)]
        self.assertAlmostEqual(group_words(words,[dict(start=0,end=2,speaker='A')])[0]['confidence'],.6)
    def test_ask_cli_extract(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); save(p/'t.json',dict(rows=[dict(id='S1',speaker='A',start=0,end=1,text='Atlas')])); (p/'q.txt').write_text('Atlas',encoding='utf-8')
            self.assertEqual(main(['ask-recording',str(p/'t.json'),str(p/'q.txt'),str(p/'a.json'),'--out',str(p/'out'),'--cache',str(p/'cache')]),0)
            self.assertEqual(load(p/'a.json')['rows'][0]['id'],'S1')

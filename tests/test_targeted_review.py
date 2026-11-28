import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from sonalore.targeted_review import candidates,suggest,attach
from sonalore.core import load
from sonalore.cli import main


class TargetedTests(unittest.TestCase):
    def test_budget_and_preservation(self):
        rows=[dict(start=i*5,end=i*5+4,text='Atlas hazır',speaker='A',confidence=.4+i*.01) for i in range(20)]
        self.assertEqual(candidates(rows,100),[0,1])
        self.assertEqual(candidates(rows,1000),list(range(8)))
        self.assertEqual(candidates([dict(rows[0],confidence=None)],100),[])
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); wav=p/'raw.wav'; clip=p/'clip.wav'
            with wave.open(str(wav),'wb') as out:
                out.setparams((1,2,16000,0,'NONE','not compressed'))
                out.writeframes(b'\0\0'*16000*10)
            reply=dict(rows=[dict(text='Atlas tamam',confidence=.91)])
            from unittest.mock import Mock
            engine=SimpleNamespace(transcribe=Mock(return_value=reply))
            result=suggest([rows[0]],wav,clip,engine,'tr',100)
            self.assertEqual(result['attempted'],1)
            self.assertEqual(engine.transcribe.call_args.kwargs,dict(quality='precision',language='tr',progress=False))
            with wave.open(str(clip),'rb') as f: self.assertEqual(f.getnframes(),64000)
            updated=attach([rows[0]],result)
            self.assertEqual(updated[0]['retry_suggestion']['text'],'Atlas tamam')
            self.assertEqual(updated[0]['text'],rows[0]['text'])
            self.assertNotIn('retry_suggestion',rows[0])
            engine.transcribe.return_value=dict(rows=[dict(text='Atlas tamam',confidence=.45)])
            self.assertEqual(suggest([rows[0]],wav,clip,engine,'tr',100)['suggestions'],[])

    def test_precision_pipeline_cache(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); wav=p/'raw.wav'
            with wave.open(str(wav),'wb') as out:
                out.setparams((1,2,16000,0,'NONE','not compressed'))
                out.writeframes(b'\0\0'*16000*5)
            raw=dict(language='tr',duration=5,words=[],rows=[dict(start=0,end=1,text='Atlaş hazır',speaker='UNKNOWN',confidence=.4)])
            retry=dict(rows=[dict(text='Atlas hazır',confidence=.92)])
            args=['run',str(wav),'--quality','precision','--out',str(p/'out'),'--cache',str(p/'cache')]
            with patch('sonalore.core.Engine.transcribe',side_effect=[raw,retry]) as engine:
                self.assertEqual(main(args),0)
                self.assertEqual(main(args),0)
                self.assertEqual(engine.call_count,2)
            data=load(next((p/'out').glob('*/transcript.json')))
            self.assertEqual(data['rows'][0]['text'],'Atlaş hazır')
            self.assertEqual(data['rows'][0]['retry_suggestion']['text'],'Atlas hazır')
            self.assertEqual(data['review_metrics']['suggestions'],1)


    def test_uncertain_words_are_not_asserted_as_errors(self):
        from sonalore.targeted_review import uncertain_words
        data=dict(rows=[dict(id='A',start=0,end=2,text='Atlas hazır'),dict(id='B',start=2,end=3,edited=True)],
                  words=[dict(start=0,end=.5,text=' Atlas',probability=.3),dict(start=.5,end=1,text=' hazır',probability=.9),
                         dict(start=2,end=3,text=' edited',probability=.1)])
        self.assertEqual(uncertain_words(data),{'A':['Atlas']})
        self.assertEqual(uncertain_words(dict(data,sources=[{}])),{})

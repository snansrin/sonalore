import tempfile
import unittest
from pathlib import Path
from sonalore.core import save
from sonalore.translation import (parse_glossary,read_glossary,remember_glossary,validate_translations,
                                  review_flags,translate_report)


class TranslatorTests(unittest.TestCase):
    def test_persistent_glossary_and_flags(self):
        with tempfile.TemporaryDirectory() as d:
            home=Path(d); remember_glossary(home,'tr','en','iş emri = work order')
            self.assertEqual(read_glossary(home,'tr','en'),'iş emri = work order')
            self.assertEqual(read_glossary(home,'tr','de'),'')
            self.assertEqual(parse_glossary('iş emri = work order'),{'iş emri':'work order'})
            self.assertEqual(review_flags('iş emri 42','work order 42',{'iş emri':'work order'}),[])
            self.assertEqual(len(review_flags('iş emri 42','ticket 41',{'iş emri':'work order'})),2)
            with self.assertRaises(ValueError): parse_glossary('no separator')

    def test_source_complete_and_non_destructive_report(self):
        class Fake:
            def __init__(self): self.calls=[]
            def translate(self,payload):
                self.calls.append(payload)
                return {'translations':[{'id':r['id'],'text':'work order 42 <script>'} for r in payload['rows']]}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); rows=[dict(id='S1',start=2,text='iş emri 42',speaker='A')]
            save(p/'transcript.json',dict(rows=rows)); before=(p/'transcript.json').read_bytes()
            fake=Fake()
            result=translate_report(p,'tr','en','Engineering',{'iş emri':'work order'},'local',p/'cache',fake)
            self.assertEqual(fake.calls[0]['domain'],'Engineering')
            self.assertEqual(fake.calls[0]['glossary'],{'iş emri':'work order'})
            self.assertIn('id="S1"',result.read_text(encoding='utf-8'))
            self.assertIn('&lt;script&gt;',result.read_text(encoding='utf-8'))
            self.assertEqual((p/'transcript.json').read_bytes(),before)
            self.assertEqual(translate_report(p,'tr','en','Engineering',{'iş emri':'work order'},'local',p/'cache',fake),result)
            self.assertEqual(len(fake.calls),1)
            fake.signature = 'updated-model-digest'
            updated = translate_report(p,'tr','en','Engineering',{'iş emri':'work order'},'local',p/'cache',fake)
            self.assertNotEqual(updated, result)
            self.assertEqual(len(fake.calls), 2)
            with self.assertRaises(ValueError): validate_translations({'translations':[]},rows)
            with self.assertRaises(ValueError): validate_translations({'translations':[{'id':'wrong','text':'x'}]},rows)
            with self.assertRaises(ValueError): translate_report(p,'tr','en','',{},'model-cloud',p/'cache',fake)

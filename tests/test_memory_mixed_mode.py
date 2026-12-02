import json
import tempfile
import unittest
from pathlib import Path
from sonalore.memory import search_ledger


class MixedMemoryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home=Path(self.temp.name)

    def report(self,name,mode,*,trash=False):
        directory=self.home/'reports'/name
        if trash:
            directory=self.home/'reports'/'.trash'/'report-test'/name
        directory.mkdir(parents=True)
        (directory/'report.html').write_text('synthetic',encoding='utf-8')
        rows=[dict(id='S1',start=10,text='Kontrol listesi hazırlanacak.',speaker='A'),
              dict(id='S2',start=20,text='Kontrol raporu incelenecek.',speaker='B')]
        sections=dict(actions=[dict(title='Görev',text=rows[0]['text'],refs=['S1'],owner=None,due=None),
                               dict(title='Kaynak alıntısı · AI sınırı',text=rows[1]['text'],refs=['S2'])],
                      decisions=[dict(title='Geçersiz',text='Kontrol tamamlandı.',refs=['missing'])])
        for filename,data in [('transcript.json',dict(rows=rows)),('notes.json',dict(mode=mode,sections=sections))]:
            (directory/filename).write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
        return directory

    def test_mixed_report_preserves_both_types(self):
        directory=self.report('Karma','mixed')
        hits=search_ledger(self.home,'kontrol')
        self.assertEqual(len(hits),2)
        self.assertEqual({h['mode'] for h in hits},{'mixed'})
        by_id={h['ident']:h for h in hits}
        self.assertEqual(by_id['S1']['kind'],'Görev adayı')
        self.assertEqual(by_id['S2']['kind'],'Görev adayı · Alıntı')
        self.assertEqual(by_id['S2']['refs'],['S2'])
        self.assertEqual(by_id['S2']['directory'],directory)
        self.assertEqual(by_id['S2']['evidence'],'Kontrol raporu incelenecek.')

    def test_extractive_notes_are_labelled(self):
        self.report('Alinti','extractive')
        hits=search_ledger(self.home,'kontrol')
        self.assertEqual(len(hits),2)
        self.assertTrue(all(h['kind'].endswith(' · Alıntı') for h in hits))

    def test_unknown_mode_and_trashed_report_are_excluded(self):
        self.report('Bilinmeyen','unknown')
        self.report('Silinmis','mixed',trash=True)
        self.report('AI','ollama')
        hits=search_ledger(self.home,'kontrol')
        self.assertEqual(len(hits),2)
        self.assertEqual({h['mode'] for h in hits},{'ollama'})

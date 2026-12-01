import tempfile
import unittest
from pathlib import Path
from threading import Event
from sonalore.core import save
from sonalore.related_memory import related_records


class RelatedMemoryTests(unittest.TestCase):
    def test_other_record_and_source_citations(self):
        with tempfile.TemporaryDirectory() as folder:
            home=Path(folder)
            def fixture(name,text,source):
                root=home/'reports'/name
                root.mkdir(parents=True)
                (root/'report.html').touch()
                save(root/'transcript.json',dict(source=source,rows=[dict(id='r1',start=2,text=text)]))
                save(root/'notes.json',dict(sections=dict(decisions=[dict(text=text,refs=['r1'])])))
                return root
            first=fixture('first','Proje bütçe raporu','a.wav')
            second=fixture('second','Proje bütçe onayı','b.wav')
            fixture('duplicate','Proje bütçe raporu','a.wav')
            fixture('unrelated','Bahçe sulama','c.wav')
            anchor=dict(directory=first,ident='r1',text='Proje bütçe raporu')
            results=related_records(home,anchor)
            self.assertTrue(results)
            self.assertTrue(all(r['directory']==second and r['ident']=='r1' for r in results))
            self.assertEqual(results[0]['shared'],['bütçe','proje'])
            event=Event()
            event.set()
            with self.assertRaises(InterruptedError):
                related_records(home,anchor,event)

    def test_no_shared_keywords(self):
        self.assertEqual(related_records(Path('.'),dict(text='ve bu bir')),[])

import tempfile
import unittest
from pathlib import Path
from sonalore.core import save
from sonalore.decision_history import record_review,load_history,resolve_review,history_path


class DecisionHistoryTests(unittest.TestCase):
    def test_revision_history_and_stale_source(self):
        with tempfile.TemporaryDirectory() as folder:
            home=Path(folder)
            def fixture(name,text):
                root=home/'reports'/name
                root.mkdir(parents=True)
                (root/'report.html').touch()
                save(root/'transcript.json',dict(source=name+'.wav',rows=[dict(id='r1',start=1,text=text)]))
                return dict(directory=root,ident='r1')
            a=fixture('first','Friday delivery')
            b=fixture('second','Monday delivery')
            self.assertTrue(record_review(home,a,b,'b_revises_a'))
            self.assertFalse(record_review(home,a,b,'b_revises_a'))
            self.assertTrue(record_review(home,a,b,'uncertain'))
            events=load_history(home)
            self.assertEqual(len(events),2)
            self.assertEqual(events[0]['relation'],'b_revises_a')
            self.assertNotIn('Friday delivery',history_path(home).read_text(encoding='utf-8'))
            self.assertEqual(resolve_review(home,events[0])[0]['text'],'Friday delivery')
            self.assertEqual(resolve_review(home,events[0])[0]['directory'],a['directory'])
            save(a['directory']/'transcript.json',dict(rows=[dict(id='r1',start=1,text='Edited')]))
            with self.assertRaises(ValueError):
                resolve_review(home,events[0])
            self.assertEqual(len(load_history(home)),2)

    def test_invalid_relation_and_corrupt_store_not_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            home=Path(folder)
            with self.assertRaises(ValueError):
                record_review(home,{}, {},'automatic')
            path=history_path(home)
            path.write_text('{}',encoding='utf-8')
            with self.assertRaises(ValueError):
                load_history(home)
            self.assertEqual(path.read_text(encoding='utf-8'),'{}')

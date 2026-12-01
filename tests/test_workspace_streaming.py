import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch
from sonalore.core import save
from sonalore.review import task_id,set_task
from sonalore.workspace_index import snapshot,action_index


class WorkspaceStreamingTests(unittest.TestCase):
    def test_action_index_keeps_first_identity(self):
        first=dict(text='Task',refs=['a','b'])
        second=dict(text='Task',refs=['b','a'])
        index=action_index(dict(actions=[first,second,{'text':'Bad','refs':[{}]}]))
        self.assertEqual(index,{('Task',frozenset(('a','b'))):task_id(first)})

    def fixture(self,home,count=300):
        directory=home/'reports'/'large'
        directory.mkdir(parents=True)
        (directory/'report.html').touch()
        rows=[dict(id=f'r{i}',start=i,end=i+1,text='Proje bütçesi',speaker='S1') for i in range(count)]
        actions=[dict(text=f'Görev {i}',refs=[row['id']]) for i,row in enumerate(rows)]
        save(directory/'transcript.json',dict(rows=rows))
        save(directory/'notes.json',dict(sections=dict(actions=actions)))
        return directory,actions

    def test_bounded_results_and_linear_identity_lookup(self):
        with tempfile.TemporaryDirectory() as folder:
            home=Path(folder)
            directory,actions=self.fixture(home)
            set_task(directory,actions[0],'Tamamlandı')
            with patch('sonalore.workspace_index.task_id',wraps=task_id) as identity:
                result=snapshot(home,'tasks',limit=5)
                self.assertEqual(identity.call_count,300)
            self.assertEqual(result['total'],300)
            self.assertEqual(len(result['hits']),5)
            self.assertEqual(snapshot(home,'tasks',task_status='Tamamlandı')['total'],1)
            result=snapshot(home,'memory','bütçe',limit=3)
            self.assertEqual(result['total'],600)
            self.assertEqual(len(result['hits']),3)

    def test_cancel_inside_single_recording(self):
        with tempfile.TemporaryDirectory() as folder:
            home=Path(folder)
            self.fixture(home)
            cancel=Event()
            from sonalore.workspace_index import terms
            def stop_after_query(value):
                if value!='bütçe':
                    cancel.set()
                return terms(value)
            with patch('sonalore.workspace_index.terms',side_effect=stop_after_query):
                with self.assertRaises(InterruptedError):
                    snapshot(home,'memory','bütçe',cancel=cancel)

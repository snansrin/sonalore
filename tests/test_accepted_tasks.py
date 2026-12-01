import tempfile
import unittest
from pathlib import Path
from sonalore.core import save,key
from sonalore.accepted_tasks import accept_tasks,load_accepted,task_sections
from sonalore.review import set_task,task_states,task_id


class AcceptedTasksTests(unittest.TestCase):
    def test_accept_deduplicate_and_preserve_report(self):
        with tempfile.TemporaryDirectory() as folder:
            directory=Path(folder)
            rows=[dict(id='r1',text='Alice send file Friday',start=0,speaker='S1')]
            save(directory/'transcript.json',dict(rows=rows))
            notes=dict(actions=[])
            save(directory/'notes.json',dict(sections=notes))
            original=(directory/'notes.json').read_bytes()
            task=dict(title='File',text='Send file',refs=['r1'],owner='Alice',due='Friday')
            self.assertEqual(accept_tasks(directory,key(rows),[task]),1)
            self.assertEqual(accept_tasks(directory,key(rows),[task]),0)
            actual=task_sections(directory,rows,notes)['actions'][0]
            set_task(directory,actual,'Tamamlandı')
            self.assertEqual(task_states(directory)[task_id(actual)],'Tamamlandı')
            self.assertEqual((directory/'notes.json').read_bytes(),original)
            self.assertEqual(len(task_sections(directory,rows,dict(actions=[task]))['actions']),1)

    def test_stale_revision_and_unknown_sources_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            directory=Path(folder)
            rows=[dict(id='r1',text='Send file')]
            save(directory/'transcript.json',dict(rows=rows))
            task=dict(title='File',text='Send file',refs=['r2'],owner=None,due=None)
            with self.assertRaises(ValueError):
                accept_tasks(directory,key(rows),[task])
            task['refs']=['r1']
            accept_tasks(directory,key(rows),[task])
            changed=[dict(id='r1',text='Changed')]
            with self.assertRaises(ValueError):
                load_accepted(directory,changed)
            self.assertEqual(task_sections(directory,changed,dict(actions=[]))['actions'],[])

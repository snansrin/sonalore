import tempfile
import unittest
from pathlib import Path
from datetime import date,timedelta
from sonalore.core import save
from sonalore.workspace_index import snapshot
from sonalore.task_planning import set_plan
from sonalore.review import set_task


class HomeDashboardTests(unittest.TestCase):
    def test_counts_and_agenda_are_archive_wide(self):
        with tempfile.TemporaryDirectory() as folder:
            home=Path(folder)
            for i in range(2):
                root=home/'reports'/f'report{i}'
                root.mkdir(parents=True)
                (root/'report.html').touch()
                rows=[dict(id='r1',start=1,end=2,text='Send report',speaker='S1')]
                note=dict(text='Send report',refs=['r1'])
                save(root/'transcript.json',dict(rows=rows))
                save(root/'notes.json',dict(sections=dict(actions=[note],decisions=[note])))
                set_plan(root,note,'Acil',(date.today()-timedelta(days=1)).isoformat())
                if i:
                    set_task(root,note,'Tamamlandı')
            result=snapshot(home,'home','nonmatching',limit=1)
            self.assertEqual(result['total'],0)
            self.assertEqual(result['counts']['tasks_pending'],1)
            self.assertEqual(result['counts']['tasks_completed'],1)
            self.assertEqual(result['counts']['tasks_overdue'],1)
            self.assertEqual(len(result['dashboard']['agenda']),1)
            self.assertEqual(len(result['dashboard']['decisions']),2)
            self.assertEqual(result['counts']['decision_reviews'],0)

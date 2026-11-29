import tempfile
import unittest
from pathlib import Path

from sonalore.core import save
from sonalore.workspace_index import snapshot
from sonalore.review import set_task


class WorkspaceIndexTests(unittest.TestCase):
    def fixture(self, home, title, speaker='SPEAKER_00'):
        directory=home/'reports'/title; directory.mkdir(parents=True)
        (directory/'report.html').touch()
        rows=[dict(id='S1',start=2,end=4,speaker='Ayşe',speaker_id=speaker,text='Ayşe raporu cuma gönderir.'),
              dict(id='S2',start=9,end=11,speaker='UNKNOWN',text='Proje bütçesi konuşuldu.')]
        save(directory/'transcript.json',dict(rows=rows,speaker_names={speaker:'Ayşe'}))
        action=dict(title='Rapor',text='Rapor gönderilecek',refs=['S1'],owner='Ayşe',due='cuma')
        notes=dict(actions=[action],projects=[dict(title='Proje',text='Bütçe',refs=['S2'])],decisions=[])
        save(directory/'notes.json',dict(mode='ollama',sections=notes))
        return directory,action

    def test_home_tasks_projects_and_record_local_people(self):
        with tempfile.TemporaryDirectory() as temp:
            home=Path(temp)
            directory,note=self.fixture(home,'one')
            self.fixture(home,'two')
            set_task(directory,note,'Tamamlandı')
            home_view=snapshot(home)
            self.assertEqual(home_view['counts']['records'],2)
            self.assertEqual(home_view['counts']['tasks'],2)
            tasks=snapshot(home,'tasks')
            self.assertEqual(tasks['total'],2)
            self.assertEqual({x['status'] for x in tasks['hits']},{'Açık','Tamamlandı'})
            self.assertEqual(snapshot(home,'people')['total'],2)
            self.assertEqual(snapshot(home,'projects')['total'],2)
            hits=snapshot(home,'memory','cuma')
            self.assertTrue(hits['hits'])
            self.assertTrue(all(x['ident']=='S1' for x in hits['hits']))

    def test_task_status_filter_is_applied_before_limit(self):
        with tempfile.TemporaryDirectory() as temp:
            home=Path(temp)
            directory,note=self.fixture(home,'one')
            self.fixture(home,'two')
            set_task(directory,note,'Tamamlandı')
            result=snapshot(home,'tasks',limit=1,task_status='Tamamlandı')
            self.assertEqual(result['total'],1)
            self.assertEqual(result['hits'][0]['status'],'Tamamlandı')
            self.assertEqual(result['counts']['tasks'],2)
            self.assertEqual(snapshot(home,'tasks',task_status='Devam ediyor')['total'],0)
            with self.assertRaises(ValueError):
                snapshot(home,'memory',task_status='Açık')

    def test_missing_notes_does_not_hide_recording(self):
        with tempfile.TemporaryDirectory() as temp:
            home=Path(temp); directory,_=self.fixture(home,'one')
            (directory/'notes.json').unlink()
            self.assertEqual(snapshot(home,'memory','bütçe')['total'],1)

    def test_limits_and_cancel(self):
        from threading import Event
        with tempfile.TemporaryDirectory() as temp:
            home=Path(temp); self.fixture(home,'one')
            self.assertEqual(len(snapshot(home,'memory',limit=1)['hits']),1)
            event=Event(); event.set()
            with self.assertRaises(InterruptedError): snapshot(home,'memory',cancel=event)

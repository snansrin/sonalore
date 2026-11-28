import tempfile
import unittest
from pathlib import Path
from sonalore.core import save,load
from sonalore.workspace import read_vocabulary_profiles, read_workspace, save_vocabulary_profile, write_workspace


class WorkspaceRecoveryTests(unittest.TestCase):
    def test_recovers_previous_valid_queue_after_corruption(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            source = home / 'meeting.wav'
            write_workspace(home, [source], {'model': 'small'}, failed={source})
            write_workspace(home, [], {})
            (home / 'workspace.json').write_text('{', encoding='utf-8')
            recovered = read_workspace(home)
            self.assertEqual(recovered['paths'], [source])
            self.assertEqual(recovered['failed'], {source})
            self.assertEqual(recovered['settings']['model'], 'small')


class WorkspaceTests(unittest.TestCase):
    def test_project_vocabulary_is_local_and_reusable(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            self.assertEqual(read_vocabulary_profiles(home), {})
            save_vocabulary_profile(home, ' Saha ', 'Göksu\nDikmen, Göksu')
            save_vocabulary_profile(home, 'Sürüm', 'CTranslate2')
            self.assertEqual(read_vocabulary_profiles(home), {'Saha': 'Göksu, Dikmen', 'Sürüm': 'CTranslate2'})
            with self.assertRaises(ValueError):
                save_vocabulary_profile(home, ' ', 'Geçerli terim')
            self.assertEqual(read_vocabulary_profiles(home)['Saha'], 'Göksu, Dikmen')

    def test_validation_and_no_credentials(self):
        with tempfile.TemporaryDirectory() as d:
            home=Path(d); path=home/'kayıt.wav'
            write_workspace(home,[path,path,Path('relative.wav')],{'model':'small','llm':'example-cloud','motion':False,'token':'secret','unknown':'x'},True)
            state=read_workspace(home)
            self.assertEqual(state['paths'],[path])
            self.assertEqual(state['settings'],{'model':'small','motion':False})
            self.assertTrue(state['dark'])
            self.assertNotIn('secret',str(load(home/'workspace.json')))
            save(home/'workspace.json',{'paths':[None,7,'relative.wav',str(path)],'settings':{'quality':[], 'offline':'yes'}})
            self.assertEqual(read_workspace(home)['settings'],{})
            self.assertEqual(read_workspace(home)['paths'],[path])
            (home/'workspace.json').write_text('{broken',encoding='utf-8')
            self.assertEqual(read_workspace(home),dict(paths=[],settings={},dark=False,failed=set(),audio_tracks={}))

    def test_failed_marks_are_kept_only_for_queued_files(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            bad, good = home/'bad.wav', home/'good.wav'
            write_workspace(home, [bad, good], {}, failed={bad, home/'gone.wav'})
            self.assertEqual(read_workspace(home)['failed'], {bad})
            save(home/'workspace.json', {'version': 1, 'paths': [str(good)]})
            self.assertEqual(read_workspace(home)['failed'], set())


    def test_audio_track_choice_is_scoped_to_queued_file(self):
        with tempfile.TemporaryDirectory() as d:
            home=Path(d); a=home/'a.wav'; b=home/'b.wav'
            choice=dict(index=1,signature=[12,100,2])
            write_workspace(home,[a],{},audio_tracks={a:choice,b:choice})
            self.assertEqual(read_workspace(home)['audio_tracks'],{a:choice})
            write_workspace(home,[a],{},audio_tracks={a:dict(index=True,signature=[1,2,3])})
            self.assertEqual(read_workspace(home)['audio_tracks'],{})

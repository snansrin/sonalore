import tempfile
import unittest
from pathlib import Path
from sonalore.waveform_draft import save_draft,load_draft,draft_state
from sonalore.waveform_project import save_project,load_project


class WaveformDraftTests(unittest.TestCase):
    def test_draft_roundtrip_and_manual_project_independence(self):
        with tempfile.TemporaryDirectory() as folder:
            home=Path(folder)
            source=home/'source.wav'
            source.write_bytes(b'fixture')
            stat=source.stat()
            sig=[stat.st_size,stat.st_mtime_ns,stat.st_ino]
            save_project(home,source,sig,0,[(0,1)])
            save_draft(home,source,sig,0,[(5,7),(1,2)],{'gain':3},120)
            draft=load_draft(home,source,sig,0)
            self.assertEqual(draft['parts'],[(5,7),(1,2)])
            self.assertEqual(draft['effects']['gain'],3)
            self.assertEqual(draft['crossfade'],120)
            self.assertEqual(load_project(home,source,sig,0),[(0,1)])
            with self.assertRaises(FileNotFoundError):
                load_draft(home,source,sig,1)
            source.write_bytes(b'changed source')
            with self.assertRaises(ValueError):
                load_draft(home,source,sig,0)

    def test_empty_and_invalid_drafts(self):
        self.assertEqual(draft_state([])['parts'],[])
        self.assertIsNone(draft_state([])['effects'])
        for args in ((None,), ([(2,1)],), ([(0,1)],{'gain':99},0),
                     ([(0,1)],{},501), ([(0,1)],None,100)):
            with self.assertRaises(ValueError):
                draft_state(*args)

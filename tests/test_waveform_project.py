import tempfile
import unittest
from pathlib import Path

from sonalore.core import save
from sonalore.waveform_project import save_project, load_project, project_identity, project_path


class WaveformProjectTests(unittest.TestCase):
    def test_round_trip_preserves_order_and_track(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            source = home/'audio.wav'
            source.write_bytes(b'local fixture')
            st = source.stat()
            sig = [st.st_size,st.st_mtime_ns,st.st_ino]
            parts = [(5,8),(1,2)]
            path = save_project(home,source,sig,0,parts)
            self.assertEqual(load_project(home,source,sig,0),[(5.,8.),(1.,2.)])
            self.assertEqual(path,project_path(home,project_identity(source,sig,0)))
            self.assertEqual(source.read_bytes(),b'local fixture')
            with self.assertRaises(FileNotFoundError):
                load_project(home,source,sig,1)
            source.write_bytes(b'replaced')
            with self.assertRaises(ValueError):
                load_project(home,source,sig,0)

    def test_invalid_project_never_returns_parts(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            source = home/'audio.wav'
            source.write_bytes(b'fixture')
            st = source.stat()
            sig = [st.st_size,st.st_mtime_ns,st.st_ino]
            identity = project_identity(source,sig,0)
            path = project_path(home,identity)
            for bad in ({'version':2,'identity':identity,'parts':[[0,1]]},
                        {'version':1,'identity':identity,'parts':[[1,0]]},
                        {'version':1,'identity':identity[:-1]+[1],'parts':[[0,1]]}):
                save(path,bad)
                with self.assertRaises(ValueError):
                    load_project(home,source,sig,0)
            path.write_bytes(b'x'*17000)
            with self.assertRaises(ValueError):
                load_project(home,source,sig,0)

import tempfile
import unittest
from pathlib import Path

from sonalore.waveform_marks import marker_file, read_markers, set_marker


class WaveformMarksTests(unittest.TestCase):
    def test_source_track_identity_and_persistence(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            source = home/'recording.wav'
            source.write_bytes(b'fixture')
            stat = source.stat()
            sig = [stat.st_size, stat.st_mtime_ns, stat.st_ino]
            path = marker_file(home, source, sig, 0)
            self.assertNotEqual(path, marker_file(home, source, sig, 1))
            self.assertEqual(read_markers(path), [])
            set_marker(path, 12.345, 'Karar')
            set_marker(path, 1, 'Başlangıç')
            self.assertEqual(read_markers(path), [{'ms':1000,'note':'Başlangıç'}, {'ms':12345,'note':'Karar'}])
            set_marker(path, 12.345, 'Yeni not')
            self.assertEqual(read_markers(path)[1]['note'], 'Yeni not')
            set_marker(path, 1, None)
            self.assertEqual(len(read_markers(path)), 1)
            source.write_bytes(b'changed file')
            with self.assertRaises(ValueError):
                marker_file(home, source, sig, 0)

    def test_invalid_note_and_corrupt_store_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'marks.json'
            with self.assertRaises(ValueError):
                set_marker(path, 1, 'bad\ntext')
            self.assertFalse(path.exists())
            path.write_text('broken')
            with self.assertRaises(ValueError):
                set_marker(path, 1, 'valid')
            self.assertEqual(path.read_text(), 'broken')

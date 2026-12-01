import tempfile
import unittest
from pathlib import Path
from sonalore.transcript_marks import source_marks,match_marks,marked_extract
from sonalore.waveform_marks import marker_file,set_marker


class TranscriptMarksTests(unittest.TestCase):
    def test_overlap_boundary_and_unmatched(self):
        rows={'a':dict(start=0,end=2),'b':dict(start=1,end=3),'c':dict(start=3,end=4)}
        marks=[dict(ms=1500,note='overlap'),dict(ms=3000,note='boundary'),dict(ms=5000,note='gap')]
        matches=match_marks(rows,marks)
        self.assertEqual(matches,{'a':[marks[0]],'b':[marks[0]],'c':[marks[1]]})
        self.assertEqual(marked_extract(rows,matches,marks),[(marks[0],['a','b']),(marks[1],['c']),(marks[2],[])])

    def test_verified_source_and_track(self):
        with tempfile.TemporaryDirectory() as folder:
            home=Path(folder)
            source=home/'source.wav'
            source.write_bytes(b'fixture')
            stat=source.stat()
            signature=[stat.st_size,stat.st_mtime_ns,stat.st_ino]
            set_marker(marker_file(home,source,signature,0),1,'Important')
            data={'source':str(source),'source_signature':signature}
            self.assertEqual(source_marks(home,data),[dict(ms=1000,note='Important')])
            self.assertEqual(source_marks(home,{'source':str(source)}),[])
            source.write_bytes(b'replaced source')
            with self.assertRaises(ValueError):
                source_marks(home,data)

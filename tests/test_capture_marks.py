import tempfile
import unittest
from pathlib import Path
from sonalore.capture_marks import add_capture_mark,publish_capture_marks,visible_capture_marks
from sonalore.waveform_marks import marker_file,read_markers,set_marker


class CaptureMarksTests(unittest.TestCase):
    def test_publish_and_preserve_existing_notes(self):
        with tempfile.TemporaryDirectory() as folder:
            home=Path(folder)
            source=home/'capture'/'toplanti.flac'
            source.parent.mkdir()
            source.write_bytes(b'initial')
            add_capture_mark(source,1.25,'Important')
            source.write_bytes(b'final audio')
            self.assertEqual(publish_capture_marks(home,source),1)
            st=source.stat()
            target=marker_file(home,source,[st.st_size,st.st_mtime_ns,st.st_ino],0)
            self.assertEqual(read_markers(target),[{'ms':1250,'note':'Important'}])
            set_marker(target,1.25,'Edited')
            publish_capture_marks(home,source)
            self.assertEqual(read_markers(target),[{'ms':1250,'note':'Edited'}])
            self.assertEqual(source.read_bytes(),b'final audio')

    def test_visible_mark_coordinates(self):
        rows=[dict(ms=1000,note='old'),dict(ms=5000,note='middle'),dict(ms=8000,note='now')]
        visible=visible_capture_marks(rows,8,120)
        self.assertEqual(visible,[(60.,rows[1]),(120.,rows[2])])

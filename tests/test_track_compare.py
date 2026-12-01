import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from sonalore.track_compare import compare_tracks


class TrackCompareTests(unittest.TestCase):
    def test_two_real_streams_have_distinct_levels(self):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'tracks.mkv'
            subprocess.run(['ffmpeg','-nostdin','-v','error','-f','lavfi','-i','sine=f=440:d=1',
                            '-f','lavfi','-i','sine=f=880:d=1','-filter_complex','[1:a]volume=0.1[b]',
                            '-map','0:a','-map','[b]','-c:a','pcm_s16le',str(source)],
                           check=True,capture_output=True,timeout=30)
            st=source.stat()
            sig=[st.st_size,st.st_mtime_ns,st.st_ino]
            result=compare_tracks(source,0,1,1,sig,threading.Event())
            self.assertEqual(result['total'],2)
            a,b=result['tracks']
            self.assertEqual((a[0]['ordinal'],b[0]['ordinal']),(0,1))
            self.assertGreater(max(a[1]['peaks']),5*max(b[1]['peaks']))

    def test_limit_and_cancel(self):
        cancel=threading.Event()
        with self.assertRaises(ValueError):
            compare_tracks(Path('x'),0,31,0,[1,2,3],cancel)
        tracks=[dict(ordinal=i) for i in range(9)]
        with patch('sonalore.track_compare.verify_playback_source'), \
             patch('sonalore.track_compare.probe_media',return_value={'tracks':tracks}), \
             patch('sonalore.track_compare.waveform',return_value={'peaks':[.1]}) as decode:
            result=compare_tracks(Path('x'),0,1,8,[1,2,3],cancel)
            self.assertEqual([t['ordinal'] for t,w in result['tracks']],[0,1,2,3,4,8])
            self.assertEqual(decode.call_count,6)
            cancel.set()
            self.assertIsNone(compare_tracks(Path('x'),0,1,8,[1,2,3],cancel))

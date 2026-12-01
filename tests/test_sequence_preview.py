import queue
import tempfile
import threading
import unittest
import wave
from pathlib import Path
from unittest.mock import patch
from sonalore.sequence_preview import build_preview, sequence_preview_worker


class SequencePreviewTests(unittest.TestCase):
    def test_preview_real_pcm_in_output_order(self):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'source.wav'
            target=Path(folder)/'preview.wav'
            with wave.open(str(source),'wb') as stream:
                stream.setparams((1,2,16000,0,'NONE','not compressed'))
                stream.writeframes(b'\x01\x00'*16000+b'\x02\x00'*16000)
            stat=source.stat()
            original=source.read_bytes()
            context=(source,[stat.st_size,stat.st_mtime_ns,stat.st_ino],0)
            duration=build_preview(context,[(1,2),(0,1)],target,threading.Event(),queue.Queue())
            self.assertEqual(duration,2)
            with wave.open(str(target),'rb') as stream:
                self.assertEqual(stream.getnframes(),32000)
                self.assertEqual(stream.readframes(32000),b'\x02\x00'*16000+b'\x01\x00'*16000)
            self.assertEqual(source.read_bytes(),original)

    def test_truncated_source_refuses_misaligned_preview(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch('sonalore.sequence_preview.verify_playback_source'), \
                 patch('sonalore.sequence_preview.interval_pcm',return_value=b'\0'*3200):
                with self.assertRaises(ValueError):
                    build_preview(('source',[1,2,3],0),[(0,1)],Path(folder)/'out.wav',
                                  threading.Event(),queue.Queue())

    def test_cancel_releases_shared_lock(self):
        lock=threading.Lock()
        lock.acquire()
        cancel=threading.Event()
        cancel.set()
        events=queue.Queue()
        with patch('sonalore.sequence_preview.build_preview') as build:
            sequence_preview_worker(None,[],0,80,cancel,events,lock)
            build.assert_not_called()
        self.assertFalse(lock.locked())
        self.assertEqual(events.get_nowait(),('done',None))

import queue
import threading
import unittest
from array import array
from unittest.mock import patch
from sonalore.stereo_preview import preview_samples, stereo_preview_worker
from sonalore.stereo_audio import adjust_stereo, RATE


class StereoPreviewTests(unittest.TestCase):
    def test_peak_guard_uses_full_window_and_preview_preserves_source(self):
        source=array('h',[1000,-2000]*(RATE*10)+[20000,-2000]*RATE)
        expected=array('h',source)
        settings=(12,0,{'solo':'left'})
        adjust_stereo(expected,*settings)
        result,levels=preview_samples(source,settings)
        self.assertEqual(result,expected[:RATE*20])
        self.assertEqual(source[0],1000)
        self.assertEqual(source[1],-2000)
        self.assertEqual(len(result),RATE*20)
        self.assertEqual(levels[1]['peak_dbfs'],-90.)
        dry,_=preview_samples(source)
        self.assertEqual(dry,source[:RATE*20])

    def test_pre_cancel_releases_lock_without_decoding(self):
        cancel=threading.Event()
        cancel.set()
        events=queue.Queue()
        lock=threading.Lock()
        lock.acquire()
        with patch('sonalore.stereo_preview.stereo_pcm') as decode:
            stereo_preview_worker(None,None,cancel,events,lock)
            decode.assert_not_called()
        self.assertFalse(lock.locked())
        self.assertEqual(events.get_nowait(),('done',None))

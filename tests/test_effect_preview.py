import queue
import threading
import unittest
from unittest.mock import patch
from pathlib import Path
from sonalore.effect_preview import preview_interval, preview_worker


class EffectPreviewTests(unittest.TestCase):
    def test_interval_bounded_and_valid(self):
        self.assertEqual(preview_interval(42,90),(42.,52.))
        self.assertEqual(preview_interval(42,44),(42.,44.))
        for start,end in [(5,4),(-1,4),(0,float('inf'))]:
            with self.assertRaises(ValueError):
                preview_interval(start,end)

    def test_cancelled_preview_does_not_decode_or_play(self):
        cancel = threading.Event()
        cancel.set()
        lock = threading.Lock()
        lock.acquire()
        events = queue.Queue()
        with patch('sonalore.effect_preview.interval_pcm') as pcm, \
             patch('sonalore.effect_preview.subprocess.Popen') as player:
            preview_worker((Path('local.wav'),5,30,2,[1,2,3],80),None,cancel,events,lock)
            pcm.assert_not_called()
            player.assert_not_called()
        self.assertFalse(lock.locked())
        self.assertEqual(list(events.queue)[-1],('done',None))

import unittest
from types import SimpleNamespace
from unittest.mock import patch
from sonalore.playback_visual import PlaybackVisual


class PlaybackVisualTests(unittest.TestCase):
    def test_progress_uses_source_time_and_speed(self):
        v = PlaybackVisual(SimpleNamespace(dark=False))
        with patch.object(v, 'launch'), patch('sonalore.playback_visual.time.monotonic', return_value=100):
            v.begin('test.wav', 10, 8, 0, 1.5)
        with patch('sonalore.playback_visual.time.monotonic', return_value=103):
            v.poll(True)
        self.assertAlmostEqual(v.position, 14.5)
        with patch('sonalore.playback_visual.time.monotonic', return_value=110):
            v.poll(False)
        self.assertEqual(v.position, 18)
        v.stop()
        self.assertEqual(v.state, 'idle')

    def test_stale_decode_is_not_displayed(self):
        v = PlaybackVisual(SimpleNamespace(dark=False))
        with patch.object(v, 'launch'):
            v.begin('old.wav', 0, None, 0, 1)
            old = v.generation
            v.begin('new.wav', 0, None, 0, 1)
            v.events.put((old, {'start': 0, 'end': 1, 'peaks': [.5]}))
            v.poll(False)
            self.assertIsNone(v.data)
            v.events.put((v.generation, {'start': 0, 'end': 2, 'peaks': [.2]}))
            v.poll(False)
            self.assertEqual(v.data['end'], 2)

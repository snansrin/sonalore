import unittest
from sonalore.speaker_timeline import visible_turns, speaker_color


class SpeakerTimelineTests(unittest.TestCase):
    def test_turns_clip_to_window_and_keep_overlap(self):
        rows = {'a': {'start': 1, 'end': 5}, 'b': {'start': 4, 'end': 9},
                'c': {'start': 9, 'end': 10}, 'd': {'start': 0, 'end': 2}}
        self.assertEqual(visible_turns(rows, 3, 8), [('a',3,5), ('b',4,8)])
        self.assertEqual(visible_turns(rows, 8, 8), [])

    def test_colors_are_stable_and_unknown_is_neutral(self):
        self.assertEqual(speaker_color('SPEAKER_01'), speaker_color('SPEAKER_01'))
        self.assertEqual(speaker_color('UNKNOWN'), '#80858f')

import unittest
from sonalore.speaker_levels import exclusive_spans, speaker_levels


class SpeakerLevelsTests(unittest.TestCase):
    def test_overlapping_labels_and_unknown_are_excluded(self):
        turns = [('A',0,4),('A',1,3),('B',2,6),('UNKNOWN',5,6)]
        self.assertEqual(exclusive_spans(turns,0,6),[('A',0,2),('B',4,5)])
        data=dict(start=0,end=6,peaks=[.5]*6,rms=[.25]*6)
        rows=speaker_levels(data,turns)
        self.assertEqual([(r['label'],r['seconds']) for r in rows],[('A',2.),('B',1.)])
        self.assertAlmostEqual(rows[0]['rms_dbfs'],-12.0412,places=3)
        self.assertAlmostEqual(rows[0]['suggested_gain_db'],-7.9588,places=3)

    def test_partial_bins_and_quiet_windows_do_not_produce_gain(self):
        data=dict(start=0,end=4,peaks=[.01,.01,.01,.01],rms=[.001]*4)
        rows=speaker_levels(data,[('A',.5,2.5),('B',2.5,4)])
        self.assertEqual([(r['label'],r['seconds']) for r in rows],[('A',1.),('B',1.)])
        self.assertTrue(all(r['suggested_gain_db'] is None for r in rows))
        self.assertEqual(speaker_levels(data,[('UNKNOWN',0,4)]),[])

    def test_adjacent_same_label_can_cover_bin(self):
        data=dict(start=0,end=1,peaks=[.9],rms=[.05])
        row=speaker_levels(data,[('A',0,.5),('A',.5,1)])[0]
        self.assertEqual(row['seconds'],1)
        self.assertLess(row['suggested_gain_db'],0)

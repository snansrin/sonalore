import math
import unittest
from sonalore.waveform import amplitude_bins
from sonalore.playback_levels import level_at


class PlaybackLevelsTests(unittest.TestCase):
    def test_pcm_peak_rms_are_distinct(self):
        peaks,rms = amplitude_bins([0,0,16384,-16384,0,0,0,0],2)
        self.assertEqual(peaks,[.5,0])
        self.assertAlmostEqual(rms[0],math.sqrt(.125))
        self.assertEqual(rms[1],0)
        data = dict(start=10,end=12,peaks=peaks,rms=rms)
        peak,average,span = level_at(data,10.5)
        self.assertAlmostEqual(peak,-6.0206,places=3)
        self.assertAlmostEqual(average,-9.0309,places=3)
        self.assertEqual(span,1)
        self.assertEqual(level_at(data,11.5),(-90.,-90.,1.))

    def test_outside_window_or_missing_data(self):
        data=dict(start=10,end=12,peaks=[.5],rms=[.25])
        for position in (9,12,float('nan')):
            self.assertIsNone(level_at(data,position))
        self.assertIsNone(level_at(dict(start=0,end=1,peaks=[.5]),.5))
        self.assertIsNone(level_at(None,0))

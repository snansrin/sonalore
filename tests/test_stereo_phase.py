import unittest
from array import array
from sonalore.stereo_phase import stereo_phase
from sonalore.stereo_preview import preview_samples


class StereoPhaseTests(unittest.TestCase):
    def test_identical_channels_and_opposite_polarity(self):
        identical=stereo_phase(array('h',[1000,1000,-1000,-1000]*8))
        self.assertEqual(identical['correlation'],1)
        self.assertAlmostEqual(identical['mono_delta_db'],0)
        self.assertEqual(identical['status'],'normal')
        opposite=stereo_phase(array('h',[1000,-1000,-1000,1000]*8))
        self.assertEqual(opposite['correlation'],-1)
        self.assertTrue(opposite['mono_cancelled'])
        self.assertEqual(opposite['mono_rms_dbfs'],-90)
        self.assertEqual(opposite['status'],'cancellation')

    def test_orthogonal_and_missing_channels(self):
        uncorrelated=stereo_phase(array('h',[1000,1000,-1000,1000,1000,-1000,-1000,-1000]))
        self.assertEqual(uncorrelated['correlation'],0)
        self.assertAlmostEqual(uncorrelated['mono_delta_db'],-3.0103,places=3)
        single=stereo_phase(array('h',[1000,0]*8))
        self.assertIsNone(single['correlation'])
        self.assertEqual(single['status'],'single')
        self.assertEqual(stereo_phase(array('h',[0,0]))['status'],'silent')

    def test_processed_preview_has_matching_phase(self):
        samples=array('h',[1000,-1000]*16)
        _,_,phase=preview_samples(samples,(0,0,{'solo':'left'}),include_phase=True)
        self.assertEqual(phase['status'],'single')
        self.assertFalse(phase['mono_cancelled'])
        self.assertEqual(samples[1],-1000)

    def test_invalid_sample_count(self):
        for samples in ([],[1]):
            with self.assertRaises(ValueError):
                stereo_phase(samples)

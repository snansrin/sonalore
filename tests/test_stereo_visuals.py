import math
import unittest
from array import array
from sonalore.stereo_visuals import stereo_visuals, MAX_POINTS, MAX_FRAMES
from sonalore.stereo_preview import preview_samples


class StereoVisualsTests(unittest.TestCase):
    def test_vectorscope_axes(self):
        identical=stereo_visuals(array('h',[1000,1000,-1000,-1000]*8))
        self.assertTrue(all(x==0 for x,y in identical['points']))
        opposite=stereo_visuals(array('h',[1000,-1000,-1000,1000]*8))
        self.assertTrue(all(y==0 for x,y in opposite['points']))
        self.assertIsNone(opposite['bands'])

    def test_real_tones_have_different_frequency_bands(self):
        samples=array('h')
        for i in range(16000):
            samples.extend((round(12000*math.sin(2*math.pi*375*i/16000)),
                            round(12000*math.sin(2*math.pi*3000*i/16000))))
        data=stereo_visuals(samples)
        self.assertLessEqual(len(data['points']),MAX_POINTS)
        self.assertLessEqual(data['frames'],MAX_FRAMES)
        self.assertEqual(max(range(7),key=lambda i:data['bands'][0][i]),2)
        self.assertEqual(max(range(7),key=lambda i:data['bands'][1][i]),5)
        _,_,processed=preview_samples(samples,(0,0,{'solo':'left'}),include_visuals=True)
        self.assertEqual(processed['bands'][1],[-90.]*7)

    def test_empty_or_incomplete_rejected(self):
        for samples in ([],[1]):
            with self.assertRaises(ValueError):
                stereo_visuals(samples)

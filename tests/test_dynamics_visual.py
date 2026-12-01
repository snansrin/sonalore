import struct
import unittest
from sonalore.dynamics_visual import compressor_point,pcm_metrics,profile_description


class DynamicsVisualTests(unittest.TestCase):
    def test_static_hard_knee_and_profiles(self):
        self.assertEqual(compressor_point('Kapalı',-18),-18)
        self.assertEqual(compressor_point('Hafif',-30),-28)
        self.assertEqual(compressor_point('Hafif',-18),-16)
        self.assertEqual(compressor_point('Hafif',-6),-10)
        self.assertIn('2:1',profile_description('Hafif',True))
        self.assertIn('−1,5 dBFS',profile_description('Hafif',True))
        with self.assertRaises(ValueError):
            compressor_point('bad',0)

    def test_measured_pcm_peak_and_rms(self):
        pcm=struct.pack('<4h',0,16384,-16384,0)
        result=pcm_metrics(pcm)
        self.assertEqual(result['samples'],4)
        self.assertAlmostEqual(result['peak_dbfs'],-6.0206,places=3)
        self.assertAlmostEqual(result['rms_dbfs'],-9.0309,places=3)
        self.assertEqual(pcm_metrics(bytes(20))['peak_dbfs'],-90)
        for bad in (b'',b'x',bytes(320004)):
            with self.assertRaises(ValueError):
                pcm_metrics(bad)

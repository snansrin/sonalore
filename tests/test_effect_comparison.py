import math
import struct
import unittest
from sonalore.effect_comparison import compare_pcm,spectrum_summary,MAX_BINS


class EffectComparisonTests(unittest.TestCase):
    def test_common_clock_and_amplitude(self):
        a=struct.pack('<3200h',*([8192,-8192]*1600))
        b=struct.pack('<3200h',*([16384,-16384]*1600))
        data=compare_pcm(a,b,12.5)
        self.assertEqual((data['start'],data['end']),(12.5,12.7))
        self.assertEqual(len(data['peaks'][0]),MAX_BINS)
        self.assertTrue(all(v==.25 for v in data['peaks'][0]))
        self.assertTrue(all(v==.5 for v in data['rms'][1]))
        self.assertAlmostEqual(data['after']['rms_dbfs']-data['before']['rms_dbfs'],6.0206,places=3)
        with self.assertRaises(ValueError):
            compare_pcm(a,b[:-2],0)

    def test_spectrum_uses_distributed_real_pcm_windows(self):
        rate=16000
        pcm=struct.pack('<16000h',*(round(8192*math.sin(2*math.pi*1500*i/rate)) for i in range(rate)))
        bands=spectrum_summary(pcm)
        self.assertEqual(max(range(7),key=bands.__getitem__),4)
        self.assertEqual(spectrum_summary(bytes(2048)),[-90.]*7)
        self.assertIsNone(spectrum_summary(bytes(20)))

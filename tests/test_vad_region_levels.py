import math
import struct
import unittest
from sonalore.vad_region_levels import measure_regions,listening_notes


class RegionLevelTests(unittest.TestCase):
    def test_overlapping_intervals_union_and_sample_weighting(self):
        pcm=struct.pack('<32000h',*([8192]*16000+[1024]*16000))
        result=measure_regions(pcm,42,[(42.25,43),(42,42.5)])
        self.assertEqual(result['speech']['samples'],16000)
        self.assertEqual(result['other']['samples'],16000)
        self.assertAlmostEqual(result['level_gap_db'],20*math.log10(8))
        self.assertEqual(result['speech']['percent'],50)

    def test_absent_group_and_short_support_do_not_invent_gap(self):
        result=measure_regions(bytes(32000),0,[])
        self.assertIsNone(result['speech']['rms_dbfs'])
        self.assertIsNone(result['level_gap_db'])
        self.assertIn('Yeterli konuşma',listening_notes(result)[0])
        result=measure_regions(bytes(32000),0,[(0,.1)])
        self.assertIsNone(result['level_gap_db'])
        for bad in (b'',b'x',bytes(1920006)):
            with self.assertRaises(ValueError):
                measure_regions(bad,0,[])

import struct
import unittest
from sonalore.preview_quality import analyze_quality,suggestions,quality_rows


def pcm(values):
    return struct.pack('<'+'h'*len(values),*values)


class AudioQualityTests(unittest.TestCase):
    def test_silence_and_full_scale_sample_weighting(self):
        q=analyze_quality(pcm([0]*800+[32767]*400))
        self.assertAlmostEqual(q['quiet_percent'],200/3)
        self.assertAlmostEqual(q['near_percent'],100/3)
        self.assertAlmostEqual(q['full_scale_percent'],100/3)
        self.assertEqual(q['active_windows'],1)
        self.assertIsNone(q['active_spread_db'])
        self.assertIn('limiter',' '.join(suggestions(q)))
        silent=analyze_quality(bytes(32000))
        self.assertEqual(silent['quiet_percent'],100)
        self.assertIn('çok düşük',' '.join(suggestions(silent)))
        self.assertEqual(quality_rows(q,silent)[-1][1],'—')

    def test_active_level_spread_excludes_silence(self):
        q=analyze_quality(pcm([0]*8000+[500]*8000+[8000]*8000))
        self.assertEqual(q['active_windows'],20)
        self.assertAlmostEqual(q['active_spread_db'],20*__import__('math').log10(16),places=4)
        self.assertIn('kompresör',' '.join(suggestions(q)))
        self.assertAlmostEqual(q['quiet_percent'],100/3)
        flat=analyze_quality(pcm([1000]*16000))
        self.assertEqual(flat['active_spread_db'],0)
        self.assertFalse(any('kompresör' in s for s in suggestions(flat)))

    def test_reject_unbounded_or_invalid_pcm(self):
        for value in (b'',b'x',bytes(320004)):
            with self.assertRaises(ValueError):
                analyze_quality(value)

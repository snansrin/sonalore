import unittest
from scripts.turkish_mix_quality import mix_pair,energy_turns,RATE


class TurkishMixQualityTests(unittest.TestCase):
    def test_fixture_has_exact_aligned_sources_and_overlap(self):
        import numpy as np
        a=np.tile([.1,-.1],5*RATE//2)
        b=np.tile([.2,.2,-.2,-.2],5*RATE//4)
        mix,x,y=mix_pair(a,b)
        self.assertEqual(len(mix),7*RATE)
        np.testing.assert_array_equal(mix,x+y)
        self.assertLessEqual(float(np.max(np.abs(mix))),.851)
        self.assertEqual(energy_turns([x,y]),[
            dict(start=0.,end=5.,speaker='SOURCE_A'),
            dict(start=2.,end=7.,speaker='SOURCE_B')])

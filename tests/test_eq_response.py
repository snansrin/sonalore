import math
import unittest
from sonalore.eq_response import response_db,curve_points
from sonalore.clip_effects import EQ_FREQUENCIES,EQ_PROFILES


class EQResponseTests(unittest.TestCase):
    def test_flat_and_center_gains(self):
        self.assertEqual(response_db([0]*5,EQ_FREQUENCIES),[0]*5)
        for i,frequency in enumerate(EQ_FREQUENCIES):
            eq=[0]*5
            eq[i]=6
            self.assertAlmostEqual(response_db(eq,[frequency])[0],6,places=8)
            eq[i]=-6
            self.assertAlmostEqual(response_db(eq,[frequency])[0],-6,places=8)

    def test_cascade_and_logarithmic_axis(self):
        low=[4,0,0,0,0]
        high=[0,0,0,0,-3]
        f=[100,300,1000,3000,6000]
        for a,b,c in zip(response_db(low,f),response_db(high,f),response_db([4,0,0,0,-3],f)):
            self.assertAlmostEqual(a+b,c)
        for profile in EQ_PROFILES.values():
            points=curve_points(profile)
            self.assertEqual(len(points),160)
            self.assertAlmostEqual(points[0][0],50)
            self.assertAlmostEqual(points[-1][0],7600)
            self.assertTrue(all(math.isfinite(db) for _,db in points))
        self.assertEqual(len(curve_points([0]*5,10000)),320)
        for bad in ([0]*4,[7]*5,[float('nan')]*5):
            with self.assertRaises(ValueError):
                response_db(bad,[1000])
        with self.assertRaises(ValueError):
            response_db([0]*5,[8000])

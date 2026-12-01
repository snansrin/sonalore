import unittest
from sonalore.silence_trim import silence_plan


class SilenceTrimTests(unittest.TestCase):
    def test_quiet_run_padding_and_complement(self):
        data=dict(start=10,end=14,peaks=[.5,.5,0,0,0,0,.5,.5],
                  rms=[.2,.2,0,0,0,0,.2,.2])
        cuts,keep=silence_plan(data)
        self.assertEqual(cuts,[(11.2,12.8)])
        self.assertEqual(keep,[(10,11.2),(12.8,14)])

    def test_transient_and_short_quiet_run_are_preserved(self):
        data=dict(start=0,end=2,peaks=[.5,0,.5,0],rms=[.2,0,.0001,0])
        self.assertEqual(silence_plan(data),([],[(0,2)]))

    def test_coarse_window_and_invalid_options_rejected(self):
        with self.assertRaises(ValueError):
            silence_plan(dict(start=0,end=30,peaks=[0],rms=[0]))
        with self.assertRaises(ValueError):
            silence_plan(None,threshold=-100)

    def test_unknown_bin_breaks_quiet_run(self):
        data=dict(start=0,end=2,peaks=[0,float('nan'),0,.5],rms=[0,0,0,.2])
        self.assertEqual(silence_plan(data),([],[(0,2)]))

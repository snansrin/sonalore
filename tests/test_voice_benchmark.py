import tempfile
import unittest
import wave
from pathlib import Path
from sonalore.voice_benchmark import sweep_turns,separation_scores
from sonalore.core import pcm_input


class VoiceBenchmarkTests(unittest.TestCase):
    def test_calibration_selects_lowest_der_without_changing_model(self):
        ref=[dict(start=0,end=1,speaker='A'),dict(start=1,end=2,speaker='B')]
        bad=[dict(start=0,end=2,speaker='X')]
        good=[dict(start=0,end=1,speaker='X'),dict(start=1,end=2,speaker='Y')]
        result=sweep_turns(ref,[(.8,bad),(.7,good),(.9,bad)])
        self.assertEqual(result[0]['threshold'],.7)
        self.assertEqual(result[0]['der'],0)
        self.assertEqual(result[1]['der'],.5)
        with self.assertRaises(ValueError): sweep_turns(ref,[(float('nan'),good)])

    def test_pcm_matches_original_conversion_across_block_boundary(self):
        import numpy as np
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'test.wav'
            original=np.resize(np.array([-32768,-200,0,200,32767],dtype='<i2'),16000*30+7)
            with wave.open(str(path),'wb') as w:
                w.setparams((1,2,16000,0,'NONE','not compressed'))
                w.writeframes(original.tobytes())
            actual=pcm_input(path)
            self.assertEqual(actual.dtype,np.float32)
            np.testing.assert_array_equal(actual,original.astype(np.float32)/32768.)

    def test_si_sdri_permutation_invariant_and_no_false_improvement(self):
        import numpy as np
        a=np.tile([1.,-1.,1.,-1.],100)
        b=np.tile([1.,1.,-1.,-1.],100)
        mix=a+b
        score=separation_scores(mix,[a,b],[b,a])
        self.assertAlmostEqual(score['mixture_si_sdr_db'],0)
        self.assertAlmostEqual(score['si_sdri_db'],100)
        self.assertAlmostEqual(separation_scores(mix,[a,b],[mix,mix])['si_sdri_db'],0)
        with self.assertRaises(ValueError): separation_scores(mix,[a,a*0],[a,b])
        with self.assertRaises(ValueError): separation_scores(mix,[a,b],[a,b[:-1]])

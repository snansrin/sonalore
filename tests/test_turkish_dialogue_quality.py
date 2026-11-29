import tempfile
import unittest
from pathlib import Path
from scripts.turkish_dialogue_quality import read_activity,select_windows,consistency_candidates


class TurkishDialogueQualityTests(unittest.TestCase):
    def test_reference_times_keep_overlapping_speakers_distinct(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'activity.csv'
            p.write_text('person,frame,t_sec,speaking\nA,0,0,1\nA,1,0.0625,1\nA,2,0.125,0\nB,1,0.0625,1\nB,2,0.125,1\n',encoding='utf-8')
            self.assertEqual(read_activity(p,'A','B',1),[
                dict(start=0.,end=.125,speaker='SOURCE_A'),
                dict(start=.0625,end=.1875,speaker='SOURCE_B')])

    def test_overlap_windows_never_share_samples(self):
        turns=[dict(start=0,end=20,speaker='SOURCE_A'),dict(start=3,end=18,speaker='SOURCE_B')]
        windows=select_windows(turns,20)
        self.assertTrue(windows)
        self.assertTrue(all(b-a>=8 for a,b in zip(windows,windows[1:])))

    def test_candidates_are_mixture_consistent_without_reference(self):
        import numpy as np
        mix=np.array([1.,-1.,.4,0])
        estimates=np.array([[.4,-.2,.1,.1],[.2,-.3,.2,0]])
        candidates=consistency_candidates(mix,estimates)
        np.testing.assert_array_equal(candidates['raw'],estimates)
        for name in ('consistent_equal','consistent_power'):
            np.testing.assert_allclose(candidates[name].sum(axis=0),mix,atol=1e-12)

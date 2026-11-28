import os
import random
import tempfile
import unittest
from pathlib import Path
from sonalore.quality import compare, distance, evaluate, diagnostics


class QualityTests(unittest.TestCase):
    def test_turkish_reference(self):
        self.assertEqual(compare('İSTANBUL, IŞIK!', 'istanbul ışık')['wer'],0)
        self.assertAlmostEqual(compare('Atlas projesi hazır', 'Atlas projesi değil')['wer'],1/3)
        self.assertEqual(compare('bir','bir iki üç')['wer'],2)
        with self.assertRaises(ValueError): compare('...','test')

    def test_distance_matches_reference_dp(self):
        rng=random.Random(21)
        def reference(a,b):
            prev=list(range(len(b)+1))
            for i,x in enumerate(a,1):
                cur=[i]
                for j,y in enumerate(b,1):
                    cur.append(min(prev[j]+1,cur[-1]+1,prev[j-1]+(x!=y)))
                prev=cur
            return prev[-1]
        for _ in range(200):
            a=[rng.randrange(5) for _ in range(rng.randrange(35))]
            b=[rng.randrange(5) for _ in range(rng.randrange(35))]
            self.assertEqual(distance(a,b),reference(a,b))

    def test_independent_reference_and_confidence(self):
        data={'language':'tr','rows':[{'text':'Atlas','original_text':'Atlaş','edited':True,'confidence':.4},{'text':'hazır'}]}
        scores=evaluate(data,'Atlas hazır')
        self.assertEqual(scores['reviewed']['wer'],0)
        self.assertEqual(scores['original']['wer'],.5)
        self.assertEqual(diagnostics(data),dict(segments=2,measured=1,low=1,edited=1,unknown=1))

    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name=='nt','desktop display needed')
    def test_quality_dialog(self):
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root
        from sonalore.core import save
        with tempfile.TemporaryDirectory() as d:
            home=Path(d); root=create_root()
            try:
                app=Studio(root,home); folder=home/'reports'/'test'; folder.mkdir(parents=True)
                save(folder/'transcript.json',{'rows':[{'text':'Atlas','confidence':.5}]})
                app.selected=folder
                window=app.show_quality(); root.update()
                self.assertTrue(window.winfo_ismapped())
                self.assertIn('Kalite',window.title())
                window.destroy()
            finally: root.destroy()

import tempfile
import unittest
from pathlib import Path
from sonalore.effect_presets import add_preset,read_presets,remove_preset,chain_labels,FILENAME
from sonalore.clip_effects import validate_effects


class EffectPresetTests(unittest.TestCase):
    def test_roundtrip_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            options=validate_effects(dict(eq=[-4,-2,1,4,1],limiter=True,dynamics='Hafif',fade_in=.2))
            add_preset(home,' Toplantı ',options)
            self.assertEqual(read_presets(home),{'Toplantı':options})
            with self.assertRaises(ValueError):
                add_preset(home,'toplantı',{})
            with self.assertRaises(ValueError):
                remove_preset(home,'Toplantı',validate_effects())
            self.assertEqual(read_presets(home),{'Toplantı':options})
            remove_preset(home,'Toplantı',options)
            self.assertEqual(read_presets(home),{})

    def test_invalid_store_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            path=home/FILENAME
            path.write_text('broken',encoding='utf-8')
            with self.assertRaises(ValueError):
                add_preset(home,'Test',{})
            self.assertEqual(path.read_text(encoding='utf-8'),'broken')

    def test_chain_reflects_fixed_processing_order(self):
        chain=chain_labels(dict(cleanup=True,eq=[1,0,0,0,0],peak=True,limiter=True))
        self.assertEqual([active for label,active in chain],[True,True,False,True,False,True])

import unittest
from sonalore.performance_presets import PRESETS,preset_settings


class PerformancePresetTests(unittest.TestCase):
    def test_economy_uses_light_cpu_model(self):
        self.assertEqual(preset_settings('Ekonomik'),dict(model='base',device='cpu',quality='Hızlı'))

    def test_automatic_profiles_keep_hardware_selection(self):
        for name,quality in [('Dengeli','Standart'),('Performans','Hızlı'),('Maksimum kalite','Hassas')]:
            self.assertEqual(preset_settings(name),dict(model='auto',device='cpu',quality=quality))

    def test_changes_only_three_settings(self):
        for name in PRESETS:
            self.assertEqual(set(preset_settings(name)),{'model','device','quality'})
        value=preset_settings('Ekonomik')
        value['model']='large-v3'
        self.assertEqual(preset_settings('Ekonomik')['model'],'base')

    def test_invalid_profile_rejected(self):
        with self.assertRaises(ValueError):
            preset_settings('unknown')

import unittest
from sonalore.performance_presets import PRESETS,preset_settings,recommend_profile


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


class RecommendationTests(unittest.TestCase):
    def test_gpu_fast_profile(self):
        name,detail=recommend_profile(dict(cached=['small','large-v3'],cuda=True,vram=11000,ram_available=8000))
        self.assertEqual(name,'Performans')
        self.assertIn('small / CUDA',detail)

    def test_cpu_economy_and_balanced(self):
        name,_=recommend_profile(dict(cached=['small','base'],ram_available=2500))
        self.assertEqual(name,'Ekonomik')
        name,_=recommend_profile(dict(cached=['small','base'],ram_available=8000))
        self.assertEqual(name,'Dengeli')

    def test_no_unverified_cpu_recommendation(self):
        for data in (dict(cached=['base']),dict(cached=['base'],ram_available=1000),dict(cached=[],ram_available=8000)):
            self.assertIsNone(recommend_profile(data)[0])

    def test_gpu_with_only_large_model(self):
        name,detail=recommend_profile(dict(cached=['large-v3'],cuda=True,vram=11000))
        self.assertEqual(name,'Dengeli')
        self.assertIn('large-v3 / CUDA',detail)

    def test_tiny_only_does_not_recommend_missing_base(self):
        name,detail=recommend_profile(dict(cached=['tiny'],ram_available=2000))
        self.assertEqual(name,'Dengeli')
        self.assertIn('tiny / CPU',detail)

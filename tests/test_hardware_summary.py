import unittest
from sonalore.performance_window import hardware_summary


class HardwareSummaryTests(unittest.TestCase):
    def test_cuda_profiles_use_cached_models(self):
        data=dict(cached=['small','large-v3-turbo','large-v3'],cuda=True,vram=11000,ram_available=16000)
        summary=hardware_summary(data)
        self.assertIn('11000 MiB boş VRAM',summary)
        self.assertIn('Hız: small / CUDA / float16',summary)
        self.assertIn('Standart: large-v3-turbo / CUDA / float16',summary)
        self.assertIn('Hassas: large-v3 / CUDA / float16',summary)

    def test_cpu_ram_limits_profiles(self):
        summary=hardware_summary(dict(cached=['medium','small','base'],cuda=False,vram=0,ram_available=2300))
        self.assertIn('2300 MiB',summary)
        self.assertIn('CUDA doğrulanmadı',summary)
        for label in ('Hız','Standart','Hassas'):
            self.assertIn(f'{label}: base / CPU / int8',summary)

    def test_empty_cache_and_unknown_ram(self):
        summary=hardware_summary(dict(cached=[],cuda=False,vram=0))
        self.assertIn('bilinmiyor',summary)
        self.assertIn('Yerel Whisper modelleri: yok',summary)
        self.assertEqual(summary.count('uygun hazır model bulunamadı'),3)

    def test_insufficient_ram_is_not_a_download_suggestion(self):
        summary=hardware_summary(dict(cached=['large-v3'],cuda=False,vram=0,ram_available=2048))
        self.assertEqual(summary.count('uygun hazır model bulunamadı'),3)

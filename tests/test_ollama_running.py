import unittest
from sonalore.ollama_running import running_models,running_summary,read_running_summary,MIB


class RunningTests(unittest.TestCase):
    def test_gpu_share_and_utc(self):
        rows=running_models({'models':[dict(name='qwen:latest',size=4000*MIB,size_vram=3000*MIB,expires_at='2026-12-02T04:20:00+03:00')]})
        summary=running_summary(rows)
        self.assertIn('4000 MiB',summary)
        self.assertIn('3000 MiB (%75)',summary)
        self.assertIn('2026-12-02 01:20 UTC',summary)
        self.assertIn('GPU işlem yükü değildir',summary)

    def test_unknown_and_bad_values(self):
        rows=running_models({'models':[dict(name='bad:cloud',size=1),dict(name='qwen',size=100,size_vram=101,expires_at='bad')]})
        self.assertEqual(len(rows),1)
        self.assertIsNone(rows[0]['vram'])
        self.assertIsNone(rows[0]['expires'])
        self.assertIn('VRAM: ?',running_summary(rows))

    def test_no_models_and_read_only_request(self):
        calls=[]
        def request(endpoint,timeout):
            calls.append((endpoint,timeout))
            return {'models':[]}
        self.assertIn('yerel model yok',read_running_summary(request))
        self.assertEqual(calls,[('/api/ps',5)])

    def test_bad_payload_and_duplicate(self):
        for payload in ({},None,{'models':[{}]*201},{'models':[dict(name='qwen'),dict(name='qwen')]}):
            with self.assertRaises(ValueError):
                running_models(payload)

    def test_display_bound(self):
        rows=running_models({'models':[dict(name=f'model{i}',size=MIB,size_vram=0) for i in range(8)]})
        self.assertIn('2 ek model',running_summary(rows))
        self.assertIn('MiB (%0)',running_summary(rows))

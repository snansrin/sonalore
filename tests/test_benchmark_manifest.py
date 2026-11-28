import csv
import io
import json
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch
from scripts import benchmark


class BenchmarkManifestTests(unittest.TestCase):
    def test_fixture_is_deterministic_and_has_exact_duration(self):
        with tempfile.TemporaryDirectory() as d:
            a,b=Path(d)/'a.wav',Path(d)/'b.wav'
            benchmark.synthetic_fixture(a); benchmark.synthetic_fixture(b)
            self.assertEqual(benchmark.sha256(a),benchmark.sha256(b))
            with wave.open(str(a),'rb') as audio:
                self.assertEqual((audio.getnframes(),audio.getframerate()),(48000,16000))

    def test_statistics_and_csv_cache_labels(self):
        def entry(n,hit):
            return dict(wall_seconds=n,asr_seconds=n/2,audio_seconds=2,
                        realtime_factor=n/2,asr_realtime_factor=n/4,asr_cache_hit=hit)
        pairs=[dict(uncached=entry(i,False),cached=entry(1,True)) for i in (1,2,9)]
        stats=benchmark.summarize(pairs)
        self.assertEqual(stats['uncached']['wall_seconds'],dict(p50=2,p95=9,n=3))
        rows=list(csv.DictReader(io.StringIO(benchmark.csv_output(pairs))))
        self.assertEqual(len(rows),6)
        self.assertEqual((rows[0]['cache_state'],rows[1]['asr_cache_hit']),('uncached','True'))

    def test_manifest_does_not_include_model_paths(self):
        with tempfile.TemporaryDirectory() as d:
            model=Path(d)/'private-model'; model.mkdir()
            (model/'model.bin').write_bytes(b'fixture')
            with patch('scripts.benchmark.safe_command',return_value=''):
                result=benchmark.manifest(model)
            self.assertNotIn(str(model),json.dumps(result))
            self.assertEqual(result['model_files']['model.bin']['bytes'],7)
            self.assertEqual(result['model_files']['model.bin']['sha256'],benchmark.sha256(model/'model.bin'))

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sonalore.benchmark_history import store_measurement,read_history,validate_measurement,DIRECTORY


class BenchmarkHistoryTests(unittest.TestCase):
    def fixture(self):
        run=dict(tokens=100,generation_ns=2000000000,prompt_tokens=30,load_ns=0,wall_seconds=2.1)
        return dict(version=1,model='qwen:3b',digest='local',context=2048,predict=128,
                    runs=[dict(run),dict(run)],hardware=dict(system='Linux',architecture='x86_64',
                    logical_cpus=8,ram_total=16*2**30,ram_available=None),response='not stored')

    def test_roundtrip_separate_files_no_text(self):
        with tempfile.TemporaryDirectory() as folder:
            home=Path(folder)
            first=store_measurement(home,self.fixture())
            store_measurement(home,self.fixture())
            rows,invalid=read_history(home)
            self.assertEqual(len(rows),2)
            self.assertEqual(invalid,0)
            self.assertEqual(rows[0]['model'],'qwen:3b')
            self.assertEqual(rows[0]['hardware']['logical_cpus'],8)
            self.assertNotIn('response',first)
            self.assertEqual(len(list((home/DIRECTORY).glob('*.json'))),2)

    def test_bad_results_and_history_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            home=Path(folder)
            bad=self.fixture()
            bad['runs'][1]['generation_ns']=0
            with self.assertRaises(ValueError):
                store_measurement(home,bad)
            self.assertEqual(read_history(home),([],0))
            store_measurement(home,self.fixture())
            with patch('sonalore.benchmark_history.MAX_HISTORY',1):
                with self.assertRaises(ValueError):
                    store_measurement(home,self.fixture())
            (home/DIRECTORY/('a'*32+'.json')).write_text('{}',encoding='utf-8')
            rows,invalid=read_history(home)
            self.assertEqual(len(rows),1)
            self.assertEqual(invalid,1)

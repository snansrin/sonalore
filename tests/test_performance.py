import unittest
import tempfile
from pathlib import Path
from threading import Event
from sonalore.core import save
from sonalore.performance import generation_measurement,report_metrics,performance_history,analysis_delta


class PerformanceTests(unittest.TestCase):
    def test_inference_and_cache_distinct(self):
        data=dict(duration=60,analysis_metrics=dict(asr_seconds=10,asr_cache_hit=False,model='small',device='cpu'),
                  llm_metrics=dict(timed_output_tokens=80,generation_ns=2000000000,output_tokens=100))
        self.assertEqual(report_metrics(data)['realtime'],6)
        self.assertEqual(report_metrics(data)['tokens_per_second'],40)
        data['analysis_metrics']['asr_cache_hit']=True
        self.assertIsNone(report_metrics(data)['realtime'])
        self.assertEqual(generation_measurement(dict(eval_count=5,eval_duration=0)),(0,0))
        self.assertEqual(generation_measurement(dict(eval_count=5,eval_duration=100)),(5,100))

    def test_archive_and_missing_metrics(self):
        with tempfile.TemporaryDirectory() as folder:
            home=Path(folder)
            for name,data in [('old',{}),('new',dict(analysis_metrics=dict(asr_seconds=2,asr_cache_hit=False),duration=6))]:
                root=home/'reports'/name
                root.mkdir(parents=True); (root/'report.html').touch()
                save(root/'transcript.json',data)
            rows,missing=performance_history(home)
            self.assertEqual(missing,1)
            self.assertEqual(rows[0]['realtime'],3)
            self.assertIsNone(rows[0]['tokens_per_second'])
            cancel=Event(); cancel.set()
            with self.assertRaises(InterruptedError):
                performance_history(home,cancel)

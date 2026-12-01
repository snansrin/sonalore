import threading
import unittest
from unittest.mock import patch
from sonalore.benchmark_gate import benchmark_busy,start_benchmark


class BenchmarkGateTests(unittest.TestCase):
    def test_exclusion_until_worker_exits(self):
        entered=threading.Event()
        finish=threading.Event()
        def work():
            entered.set()
            finish.wait(5)
        thread=start_benchmark(work)
        self.assertIsNotNone(thread)
        try:
            self.assertTrue(entered.wait(2))
            self.assertTrue(benchmark_busy())
            self.assertIsNone(start_benchmark(lambda:None))
        finally:
            finish.set()
            thread.join(5)
        self.assertFalse(benchmark_busy())
        next_thread=start_benchmark(lambda:None)
        self.assertIsNotNone(next_thread)
        next_thread.join(5)
        self.assertFalse(benchmark_busy())

    def test_thread_start_failure_releases_gate(self):
        with patch('sonalore.benchmark_gate.threading.Thread.start',side_effect=RuntimeError('start failed')):
            with self.assertRaises(RuntimeError):
                start_benchmark(lambda:None)
        self.assertFalse(benchmark_busy())

    def test_worker_error_releases_gate(self):
        def fail():
            raise ValueError('worker failed')
        with patch('threading.excepthook') as hook:
            thread=start_benchmark(fail)
            self.assertIsNotNone(thread)
            thread.join(5)
            self.assertTrue(hook.called)
        self.assertFalse(benchmark_busy())

    def test_arguments_forwarded(self):
        seen=[]
        thread=start_benchmark(lambda x,*,y:seen.append((x,y)),args=(1,),kwargs={'y':2})
        self.assertIsNotNone(thread)
        thread.join(5)
        self.assertEqual(seen,[(1,2)])

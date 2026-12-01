import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch
from sonalore.desktop import Studio


class DesktopBenchmarkGuardTests(unittest.TestCase):
    def test_analysis_start_blocked_before_queue_changes(self):
        studio=SimpleNamespace(job=None,recording_session=None,status=Mock(),paths=['example.wav'])
        with patch('sonalore.desktop.benchmark_busy',return_value=True):
            Studio.start(studio)
        self.assertEqual(studio.paths,['example.wav'])
        self.assertIsNone(studio.job)
        studio.status.set.assert_called_once()
        self.assertIn('Benchmark',studio.status.set.call_args.args[0])

    def test_retry_spawn_blocked_before_creating_job(self):
        studio=SimpleNamespace(job=None,active_paths=('example.wav',),paths=['example.wav'],status=Mock())
        with patch('sonalore.desktop.benchmark_busy',return_value=True), patch('sonalore.desktop.tempfile.TemporaryDirectory') as temp:
            Studio.spawn(studio,['example'],'unused','analysis')
            temp.assert_not_called()
        self.assertEqual(studio.paths,['example.wav'])
        self.assertEqual(studio.active_paths,())
        self.assertIsNone(studio.job)

    def test_exit_blocked_while_benchmark_worker_running(self):
        studio=SimpleNamespace(job=None,recording_session=None,root=Mock(),save_workspace=Mock())
        with patch('sonalore.desktop.benchmark_busy',return_value=True), patch('sonalore.desktop.messagebox.showinfo') as info:
            Studio.close(studio)
        info.assert_called_once()
        studio.root.destroy.assert_not_called()
        studio.save_workspace.assert_not_called()

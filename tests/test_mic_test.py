import threading
import queue
import unittest
from unittest.mock import patch
from sonalore.mic_test import test_command,calibration_hint,mic_test_worker


class MicTestTests(unittest.TestCase):
    def test_command_only_outputs_pcm_pipe(self):
        args=test_command('ffmpeg','device & name')
        self.assertIn('audio=device & name',args)
        self.assertEqual(args[-1],'pipe:1')
        self.assertNotIn('flac',args)
        with self.assertRaises(ValueError):
            test_command('ffmpeg','bad\0name')

    def test_calibration_thresholds(self):
        self.assertIn('yeterli',calibration_hint(None))
        self.assertIn('sınıra',calibration_hint(dict(measured_seconds=3,peak_dbfs=0,rms_dbfs=-20)))
        self.assertIn('düşük',calibration_hint(dict(measured_seconds=3,peak_dbfs=-30,rms_dbfs=-50)))
        self.assertIn('boşluğu',calibration_hint(dict(measured_seconds=3,peak_dbfs=-2,rms_dbfs=-20)))
        self.assertIn('belirgin',calibration_hint(dict(measured_seconds=3,peak_dbfs=-10,rms_dbfs=-22)))

    def test_precancel_never_opens_microphone(self):
        cancel=threading.Event()
        cancel.set()
        events=queue.Queue()
        with patch('sonalore.mic_test.subprocess.Popen') as spawn:
            mic_test_worker('device',cancel,events)
            spawn.assert_not_called()
        self.assertEqual(events.get_nowait(),('done',None))

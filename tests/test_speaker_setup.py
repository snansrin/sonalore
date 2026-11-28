import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sonalore.speaker_setup import complete_snapshot,cached_snapshot,MODEL
from sonalore.core import auto_diarization_ready


class SpeakerSetupTests(unittest.TestCase):
    def test_cached_model_usable_without_token(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/'config.yaml').write_text('test')
            self.assertFalse(complete_snapshot(p))
            for name in ('embedding','segmentation','plda'):
                (p/name).mkdir(); (p/name/'model.bin').write_bytes(b'x')
            self.assertTrue(complete_snapshot(p))
            with patch('sonalore.core.package',return_value='4.0'), patch('sonalore.speaker_setup.cached_snapshot',return_value=p):
                self.assertTrue(auto_diarization_ready(MODEL,True))
                self.assertTrue(auto_diarization_ready(MODEL,False))
            with patch('sonalore.core.package',return_value='not-installed'):
                self.assertFalse(auto_diarization_ready(MODEL,True))

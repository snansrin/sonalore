import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from sonalore import open_speakers
from sonalore.core import auto_diarization_ready


class OpenSpeakerTests(unittest.TestCase):
    def test_anonymous_turns_clamped_and_consistent(self):
        data=[SimpleNamespace(start=-1,end=.5,speaker=7),SimpleNamespace(start=.5,end=1.1,speaker=9),
              SimpleNamespace(start=1.1,end=5,speaker=7)]
        model=SimpleNamespace(process=lambda _:SimpleNamespace(sort_by_start_time=lambda:data))
        result=open_speakers.turns(model,[0]*32000)
        self.assertEqual([r['speaker'] for r in result],['SPEAKER_00','SPEAKER_01','SPEAKER_00'])
        self.assertEqual((result[0]['start'],result[-1]['end']),(0,2))

    def test_no_token_for_ready_model(self):
        with patch('sonalore.open_speakers.ready',return_value=True):
            self.assertTrue(auto_diarization_ready(open_speakers.MODEL,True))
            self.assertTrue(auto_diarization_ready(open_speakers.MODEL,False))
        with patch('sonalore.open_speakers.ready',return_value=False):
            self.assertFalse(auto_diarization_ready(open_speakers.MODEL,False))

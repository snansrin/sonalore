import unittest
from unittest.mock import patch
from pathlib import Path
from sonalore.voice_activity import normalize_segments, analyze_vad


class VoiceActivityTests(unittest.TestCase):
    def test_source_time_mapping_and_merge(self):
        chunks=[dict(start=0,end=16000),dict(start=15000,end=24000),dict(start=25000,end=40000)]
        self.assertEqual(normalize_segments(chunks,42,32000),[(42,43.5)])

    def test_bounded_analysis_and_signature_check(self):
        with patch('sonalore.voice_activity.verify_playback_source') as verify, \
             patch('sonalore.voice_activity.interval_pcm',return_value=b'\0'*32000) as pcm, \
             patch('sonalore.voice_activity.detect_segments',return_value=[(5,6)]) as detector:
            result=analyze_vad(Path('sample.wav'),5,8,2,[1,2,3])
            self.assertEqual(result,dict(start=5,end=6,speech=[(5,6)]))
            self.assertEqual(verify.call_count,2)
            pcm.assert_called_once_with(Path('sample.wav'),5,8,audio_index=2,rate=16000,timeout=30)
            detector.assert_called_once()
            with self.assertRaises(ValueError):
                analyze_vad(Path('sample.wav'),0,61,0,[1,2,3])

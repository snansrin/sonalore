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
            self.assertEqual((result['start'],result['end'],result['speech']),(5,6,[(5,6)]))
            self.assertEqual(result['region_levels']['speech']['samples'],16000)
            self.assertIsNone(result['region_levels']['other']['rms_dbfs'])
            self.assertEqual(verify.call_count,3)
            pcm.assert_called_once_with(Path('sample.wav'),5,8,audio_index=2,rate=16000,timeout=30)
            detector.assert_called_once()
            with self.assertRaises(ValueError):
                analyze_vad(Path('sample.wav'),0,61,0,[1,2,3])

    def test_speech_parts_keep_padding_and_join_short_gaps(self):
        from sonalore.voice_activity import speech_parts
        data=dict(start=10,end=20,speech=[(10.1,11),(11.4,12),(19.8,20)])
        parts=speech_parts(data)
        self.assertEqual(len(parts),2)
        self.assertAlmostEqual(parts[0][0],10)
        self.assertAlmostEqual(parts[0][1],12.15)
        self.assertAlmostEqual(parts[1][0],19.65)
        self.assertEqual(parts[1][1],20)
        self.assertEqual(speech_parts(dict(start=0,end=1,speech=[])),[])

    def test_speech_navigation(self):
        from sonalore.voice_activity import speech_target
        data=dict(start=10,end=20,speech=[(11,12),(14,15),(18,19)])
        self.assertEqual(speech_target(data,11,1),14)
        self.assertEqual(speech_target(data,14.5,-1),14)
        self.assertEqual(speech_target(data,14,-1),11)
        self.assertIsNone(speech_target(data,18,1))
        self.assertIsNone(speech_target(None,0,1))

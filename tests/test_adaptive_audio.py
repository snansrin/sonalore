import math
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch
from sonalore.audio_quality import inspect_pcm,adaptive_audio,same_pcm_length
from sonalore.core import load
from sonalore.cli import main


def fixture(path,levels):
    with wave.open(str(path),'wb') as f:
        f.setparams((1,2,16000,0,'NONE','not compressed'))
        for amplitude in levels:
            f.writeframes(struct.pack('<320h',*(round(amplitude*math.sin(2*math.pi*400*i/16000)) for i in range(320))))


class AdaptiveTests(unittest.TestCase):
    def test_conservative_decision_and_real_filter_length(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); src=p/'raw.wav'; out=p/'filtered.wav'
            fixture(src,[0]*100)
            self.assertEqual(inspect_pcm(src)['profile'],'original')
            fixture(src,[12000]*100)
            self.assertEqual(inspect_pcm(src)['profile'],'original')
            fixture(src,[500]*50+[8000]*50)
            before=src.read_bytes()
            self.assertEqual(inspect_pcm(src)['profile'],'mild')
            chosen,stats=adaptive_audio(src,out)
            self.assertEqual(chosen,out,stats)
            self.assertTrue(same_pcm_length(src,out))
            self.assertEqual(src.read_bytes(),before)
            with patch('sonalore.audio_quality.normalize',side_effect=OSError('filter unavailable')):
                chosen,stats=adaptive_audio(src,out)
                self.assertEqual(chosen,src)
                self.assertEqual(stats['reason'],'filter_fallback')

    def test_adaptive_cache_preserves_measurement(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); src=p/'raw.wav'; fixture(src,[500]*50+[8000]*50)
            result=dict(language='tr',duration=2,words=[],rows=[dict(start=0,end=1,text='Atlas',speaker='UNKNOWN')])
            args=['run',str(src),'--adaptive-cleanup','--out',str(p/'out'),'--cache',str(p/'cache')]
            with patch('sonalore.core.Engine.transcribe',return_value=result) as model:
                self.assertEqual(main(args),0)
                path=next((p/'out').glob('*/transcript.json'))
                first=load(path)
                self.assertEqual(first['audio_quality']['profile'],'mild')
                self.assertFalse(first['analysis_metrics']['asr_cache_hit'])
                self.assertEqual(main(args),0)
                self.assertEqual(model.call_count,1)
                second=load(path)
                self.assertEqual(first['audio_quality'],second['audio_quality'])
                self.assertTrue(second['analysis_metrics']['asr_cache_hit'])

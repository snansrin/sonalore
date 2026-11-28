import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from sonalore.core import load
from sonalore.isolation import separate,interval,validate_pair,RATE


class IsolationTests(unittest.TestCase):
    def test_real_clip_two_model_channels_and_source_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); src=p/'source.wav'; output=p/'separate'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=400:duration=3',str(src)],check=True,capture_output=True)
            original=src.read_bytes()
            def fake(pcm):
                self.assertEqual(len(pcm),RATE*2)
                return [pcm,b'\0'*len(pcm)]
            separate(src,1,2,output,p,runner=fake)
            for i in (1,2):
                with wave.open(str(output/f'kanal-{i}.wav'),'rb') as stream:
                    self.assertEqual((stream.getnframes(),stream.getframerate(),stream.getnchannels()),(RATE,RATE,1))
            self.assertEqual(src.read_bytes(),original)
            meta=load(output/'source.json')
            self.assertTrue(meta['experimental']); self.assertEqual((meta['start'],meta['end']),(1,2))
            with self.assertRaises(ValueError): separate(src,1,2,output,p,runner=fake)

    def test_invalid_interval_and_wrong_channels(self):
        for a,b in ((0,13),(2,1),(0,.5),(float('nan'),2)):
            with self.assertRaises(ValueError): interval(a,b)
        with self.assertRaises(ValueError): validate_pair([b'a',b'bb'],2)

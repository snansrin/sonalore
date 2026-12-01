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


    def test_optional_power_method_preserves_pcm_length_and_common_gain(self):
        import numpy as np
        from sonalore.isolation import postprocess_pair,consistency_candidates
        mix=np.array([8000,-6000,4000,-3000],dtype='<i2')
        a=np.array([2000,-1000,500,-400],dtype='<i2')
        b=np.array([1000,-1000,1500,-500],dtype='<i2')
        pcm=mix.tobytes(); pair=[a.tobytes(),b.tobytes()]
        self.assertEqual(postprocess_pair(pcm,pair,'raw'),pair)
        exported=postprocess_pair(pcm,pair,'consistent_power')
        self.assertEqual([len(x) for x in exported],[len(pcm)]*2)
        combined=sum(np.frombuffer(x,dtype='<i2').astype(np.int32) for x in exported)
        np.testing.assert_allclose(combined,mix,atol=1)
        expected=consistency_candidates(mix.astype(float)/32768,[a.astype(float)/32768,b.astype(float)/32768])['consistent_power']
        np.testing.assert_allclose(np.array([np.frombuffer(x,dtype='<i2') for x in exported])/32768,expected,atol=1/32768)
        with self.assertRaises(ValueError): postprocess_pair(pcm,pair,'invalid')
        with self.assertRaises(ValueError): postprocess_pair(pcm,[a.tobytes(),bytes(len(pcm))],'consistent_power')

    def test_power_export_records_method_and_keeps_original_file(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); src=p/'source.wav'; output=p/'separate'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=400:duration=3',str(src)],check=True,capture_output=True)
            original=src.read_bytes()
            separate(src,1,2,output,p,runner=lambda pcm:[pcm,pcm],method='consistent_power')
            self.assertEqual(load(output/'source.json')['method'],'consistent_power')
            self.assertEqual(src.read_bytes(),original)
            for i in (1,2):
                with wave.open(str(output/f'kanal-{i}.wav'),'rb') as stream:
                    self.assertEqual(stream.getnframes(),RATE)

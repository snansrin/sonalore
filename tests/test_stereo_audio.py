import struct
import tempfile
import unittest
import wave
from array import array
from pathlib import Path
from sonalore.stereo_audio import stereo_pcm, channel_levels, adjust_stereo, export_stereo
from sonalore.recorder import flac_sample_count


class StereoAudioTests(unittest.TestCase):
    def test_two_channels_preserved_and_adjusted_independently(self):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'stereo.wav'
            target=Path(folder)/'out.flac'
            with wave.open(str(source),'wb') as stream:
                stream.setparams((2,2,16000,0,'NONE','not compressed'))
                stream.writeframes(struct.pack('<32000h',*([1000,-4000]*16000)))
            before=source.read_bytes()
            st=source.stat()
            sig=[st.st_size,st.st_mtime_ns,st.st_ino]
            samples=stereo_pcm(source,0,1,0,sig)
            levels=channel_levels(samples)
            self.assertGreater(levels[1]['peak_dbfs'],levels[0]['peak_dbfs'])
            export_stereo(source,target,0,1,0,sig,6,-6)
            self.assertEqual(flac_sample_count(target),16000)
            st=target.stat()
            result=stereo_pcm(target,0,1,0,[st.st_size,st.st_mtime_ns,st.st_ino])
            self.assertAlmostEqual(result[1000],1995,delta=2)
            self.assertAlmostEqual(result[1001],-2005,delta=2)
            self.assertEqual(source.read_bytes(),before)
            with self.assertRaises(ValueError):
                export_stereo(source,target,0,1,0,sig,0,0)

    def test_peak_guard_and_invalid_gain(self):
        samples=array('h',[20000,1000]*10)
        applied=adjust_stereo(samples,12,0)
        self.assertLess(applied[0],12)
        self.assertEqual(max(samples[::2]),28835)
        self.assertEqual(list(samples[1::2]),[1000]*10)
        with self.assertRaises(ValueError):
            adjust_stereo(samples,float('nan'),0)

    def test_solo_mute_and_balance_are_independent(self):
        for mix,expected in [
            ({'solo':'left'},[1000,0]),
            ({'solo':'right'},[0,-2000]),
            ({'mute_left':True},[0,-2000]),
            ({'balance':50},[500,-2000]),
            ({'balance':-50},[1000,-1000]),
            ({'solo':'left','mute_left':True},[0,0])]:
            samples=array('h',[1000,-2000]*4)
            adjust_stereo(samples,0,0,mix)
            self.assertEqual(list(samples),expected*4)

    def test_mix_validation(self):
        from sonalore.stereo_audio import validate_mix
        for bad in ({'balance':101},{'balance':float('nan')},{'solo':'other'},
                    {'mute_left':1},{'unexpected':True}):
            with self.assertRaises(ValueError):
                validate_mix(bad)

    def test_mix_export_preserves_stereo_with_silent_channel(self):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'source.wav'
            output=Path(folder)/'solo.flac'
            with wave.open(str(source),'wb') as stream:
                stream.setparams((2,2,16000,0,'NONE','not compressed'))
                stream.writeframes(struct.pack('<32000h',*([1000,-2000]*16000)))
            st=source.stat()
            export_stereo(source,output,0,1,0,[st.st_size,st.st_mtime_ns,st.st_ino],0,0,mix={'solo':'right'})
            st=output.stat()
            pcm=stereo_pcm(output,0,1,0,[st.st_size,st.st_mtime_ns,st.st_ino])
            self.assertEqual(len(pcm),32000)
            self.assertEqual(max(abs(n) for n in pcm[::2]),0)
            self.assertEqual(pcm[1001],-2000)

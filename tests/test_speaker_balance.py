import math
import struct
import tempfile
import unittest
import wave
from array import array
from pathlib import Path

from sonalore.speaker_balance import adjust_pcm, gain_plan, validate_plan, export_speaker_balance
from sonalore.media_clock import interval_pcm
from sonalore.recorder import flac_sample_count


class SpeakerBalanceTests(unittest.TestCase):
    def test_plan_excludes_overlap(self):
        data=dict(start=0,end=4)
        rows=[dict(label='A',suggested_gain_db=6),dict(label='B',suggested_gain_db=-3)]
        self.assertEqual(gain_plan(data,[('A',0,3),('B',2,4)],rows),
                         [('A',0,2,6)[1:],('B',3,4,-3)[1:]])

    def test_gain_ramps_and_unchanged_samples(self):
        pcm=array('h',[1000]*48000)
        adjust_pcm(pcm,0,[(1,2,6)])
        self.assertEqual(pcm[0],1000)
        self.assertEqual(pcm[16000],1000)
        self.assertAlmostEqual(pcm[24000],1995,delta=1)
        self.assertEqual(pcm[31999],1000)
        self.assertEqual(pcm[32000],1000)
        self.assertEqual(len(pcm),48000)

    def test_export_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'source.wav'
            target=Path(folder)/'balanced.flac'
            with wave.open(str(source),'wb') as f:
                f.setparams((1,2,16000,0,'NONE','not compressed'))
                f.writeframes(struct.pack('<32000h',*([1000]*32000)))
            before=source.read_bytes()
            st=source.stat()
            sig=[st.st_size,st.st_mtime_ns,st.st_ino]
            export_speaker_balance(source,target,0,2,[(0,1,6)],0,sig)
            self.assertEqual(flac_sample_count(target),32000)
            pcm=struct.unpack('<32000h',interval_pcm(target,0,2))
            self.assertAlmostEqual(pcm[8000],1995,delta=1)
            self.assertEqual(pcm[24000],1000)
            self.assertEqual(source.read_bytes(),before)
            with self.assertRaises(ValueError):
                export_speaker_balance(source,target,0,2,[(0,1,6)],0,sig)

    def test_invalid_plan(self):
        for bad in ([(0,2,13)],[(0,2,1),(1,3,2)],[(0,4,1)],[(0,1,float('nan'))]):
            with self.assertRaises(ValueError):
                validate_plan(0,3,bad)

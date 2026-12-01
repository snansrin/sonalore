import math
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from sonalore.waveform import waveform, playback_waveform


class WaveformTests(unittest.TestCase):
    def test_real_ffmpeg_peak_and_interval(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'ses #1.wav'
            with wave.open(str(path),'wb') as f:
                f.setparams((1,2,8000,0,'NONE','not compressed'))
                f.writeframes(b'\0\0'*8000)
                f.writeframes(struct.pack('<8000h',*(round(16000*math.sin(i*2*math.pi*400/8000)) for i in range(8000))))
            original=path.read_bytes()
            result=waveform(path,0,2)
            self.assertEqual(result['start'],0)
            self.assertAlmostEqual(result['end'],2,places=2)
            self.assertEqual(len(result['peaks']),160)
            self.assertLess(max(result['peaks'][:70]),.01)
            self.assertGreater(max(result['peaks'][90:]),.4)
            selected=waveform(path,1,2)
            self.assertAlmostEqual(selected['end'],2,places=2)
            self.assertGreater(min(selected['peaks']),.4)
            overview=playback_waveform(path,0)
            self.assertEqual(len(overview['peaks']),240)
            self.assertLess(max(overview['peaks'][:100]),.01)
            self.assertGreater(max(overview['peaks'][140:]),.4)
            self.assertAlmostEqual(overview['end'],2,places=2)
            clipped=playback_waveform(path,1,.5)
            self.assertAlmostEqual(clipped['end'],1.5,places=2)
            self.assertEqual(path.read_bytes(),original)
            with self.assertRaises(ValueError): waveform(path,2,1)

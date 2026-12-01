import math
import struct
import tempfile
import unittest
import wave
from pathlib import Path

from sonalore.spectrogram import spectrum_matrix, analyze_spectrogram, intensity_color
from sonalore.signal_meter import RATE, FFT_SIZE


def tone(hz, frames):
    return struct.pack('<'+'h'*(FFT_SIZE*frames), *(round(16000*math.sin(2*math.pi*hz*i/RATE))
                                                      for i in range(FFT_SIZE*frames)))


class SpectrogramTests(unittest.TestCase):
    def test_frequency_changes_over_time(self):
        columns=spectrum_matrix(tone(625,8)+tone(3125,8))
        self.assertEqual(len(columns),16)
        self.assertEqual(len(columns[0]),32)
        self.assertEqual(max(range(32),key=columns[0].__getitem__),2)
        self.assertEqual(max(range(32),key=columns[-1].__getitem__),12)
        self.assertEqual(spectrum_matrix(bytes(1024))[0],(-90.,)*32)

    def test_columns_are_bounded_and_partial_frames_work(self):
        self.assertEqual(len(spectrum_matrix(bytes(1024*100))),96)
        self.assertEqual(len(spectrum_matrix(bytes(14))),1)
        with self.assertRaises(ValueError):
            spectrum_matrix(b'')
        self.assertNotEqual(intensity_color(-90),intensity_color(0))

    def test_real_source_interval_and_unchanged_media(self):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'sample.wav'
            with wave.open(str(source),'wb') as stream:
                stream.setparams((1,2,RATE,0,'NONE','not compressed'))
                stream.writeframes(tone(625,32)+tone(3125,32))
            original=source.read_bytes()
            stat=source.stat()
            sig=[stat.st_size,stat.st_mtime_ns,stat.st_ino]
            result=analyze_spectrogram(source,1.1,1.5,0,sig)
            self.assertAlmostEqual(result['start'],1.1)
            self.assertAlmostEqual(result['end'],1.5,places=3)
            self.assertEqual(max(range(32),key=result['columns'][0].__getitem__),12)
            self.assertEqual(source.read_bytes(),original)
            with self.assertRaises(ValueError):
                analyze_spectrogram(source,0,31,0,sig)

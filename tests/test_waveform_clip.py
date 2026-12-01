import math
import struct
import tempfile
import unittest
import wave
from pathlib import Path

from sonalore.recorder import flac_sample_count
from sonalore.waveform_clip import export_waveform_clip


class WaveformClipTests(unittest.TestCase):
    def test_real_flac_export_preserves_source_and_existing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder)/'input.wav'
            destination = Path(folder)/'selected.flac'
            with wave.open(str(source), 'wb') as f:
                f.setparams((1,2,8000,0,'NONE','not compressed'))
                f.writeframes(struct.pack('<16000h', *(round(12000*math.sin(i*.2)) for i in range(16000))))
            original = source.read_bytes()
            stat = source.stat()
            signature = [stat.st_size, stat.st_mtime_ns, stat.st_ino]
            export_waveform_clip(source, destination, .5, 1.25, 0, signature)
            self.assertEqual(flac_sample_count(destination), 12000)
            self.assertEqual(source.read_bytes(), original)
            prior = destination.read_bytes()
            with self.assertRaises(ValueError):
                export_waveform_clip(source, destination, 0, .5, 0, signature)
            self.assertEqual(destination.read_bytes(), prior)
            with self.assertRaises(ValueError):
                export_waveform_clip(source, Path(folder)/'wrong.wav', 0, .5, 0, signature)
            source.write_bytes(b'changed')
            missing = Path(folder)/'changed.flac'
            with self.assertRaises(ValueError):
                export_waveform_clip(source, missing, 0, .5, 0, signature)
            self.assertFalse(missing.exists())

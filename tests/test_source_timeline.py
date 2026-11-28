import shutil
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path

from sonalore.core import normalize


@unittest.skipUnless(shutil.which('ffmpeg'), 'FFmpeg required')
class SourceTimelineTests(unittest.TestCase):
    def test_audio_start_offset_is_retained(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'offset.mkv'
            output = source.with_suffix('.wav')
            subprocess.run([
                'ffmpeg', '-nostdin', '-v', 'error',
                '-f', 'lavfi', '-i', 'color=s=64x64:d=5',
                '-itsoffset', '2', '-f', 'lavfi', '-i', 'sine=duration=3',
                '-c:v', 'ffv1', '-c:a', 'pcm_s16le', str(source),
            ], check=True, timeout=20)
            normalize(source, output)
            with wave.open(str(output), 'rb') as audio:
                self.assertEqual(audio.getnframes(), 80000)
                self.assertFalse(any(audio.readframes(30400)))
                audio.setpos(32800)
                self.assertTrue(any(audio.readframes(1600)))

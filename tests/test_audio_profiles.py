import contextlib
import io
import os
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from sonalore.cli import main
from sonalore.core import asr_options, normalize
from sonalore.desktop import command


class AudioProfilesTests(unittest.TestCase):
    def test_profiles_preserve_timing_and_language(self):
        self.assertLess(asr_options('fast')['beam_size'], asr_options('standard')['beam_size'])
        self.assertLess(asr_options('standard')['beam_size'], asr_options('precision')['beam_size'])
        args = command(['kayit.wav'], 'small', 'TÜRKÇE (TR)', 'cpu', quality='Hızlı', cleanup=True, auto_diarize=True)
        self.assertIn('--cleanup', args)
        self.assertIn('--auto-diarize', args)
        self.assertEqual(args[args.index('--language')+1], 'tr')
        self.assertEqual(args[args.index('--quality')+1], 'fast')

    def test_cleanup_preserves_duration_and_separates_asr_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root/'kayit.wav'
            with wave.open(str(source), 'wb') as wav:
                wav.setparams((1, 2, 8000, 0, 'NONE', 'not compressed'))
                wav.writeframes(b'\x01\x01'*12345)
            output = root/'clean.wav'
            normalize(source, output, cleanup=True)
            with wave.open(str(output), 'rb') as wav:
                self.assertEqual((wav.getframerate(), wav.getnframes()), (16000, 24690))
            asr = dict(rows=[dict(start=0, end=1, speaker='UNKNOWN', text='Plan onaylandı.')], words=[])
            args = ['run', str(source), '--out', str(root/'reports'), '--cache', str(root/'cache')]
            with patch('sonalore.core.Engine.transcribe', return_value=asr) as transcribe, contextlib.redirect_stdout(io.StringIO()):
                for option in ([], ['--cleanup'], ['--cleanup'], ['--quality', 'fast']):
                    self.assertEqual(main(args + option), 0)
                self.assertEqual(transcribe.call_count, 3)
            self.assertEqual(len(list((root/'reports').glob('*/report.html'))), 3)

    def test_cleanup_does_not_shift_or_discard_end_of_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, output = root/'impulse.wav', root/'clean.wav'
            with wave.open(str(source), 'wb') as wav:
                wav.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
                wav.writeframes(b'\0\0'*15900 + struct.pack('<h', 16000) + b'\0\0'*99)
            normalize(source, output, cleanup=True)
            with wave.open(str(output), 'rb') as wav:
                data = struct.unpack('<16000h', wav.readframes(16000))
            self.assertLessEqual(abs(max(range(len(data)), key=lambda i: abs(data[i])) - 15900), 2)

    def test_auto_speaker_failure_preserves_transcript_and_allows_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root/'kayit.wav'
            with wave.open(str(source), 'wb') as wav:
                wav.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
                wav.writeframes(b'\0\0'*16000)
            asr = dict(rows=[dict(start=0, end=1, speaker='UNKNOWN', text='Merhaba.')], words=[])
            turns = [dict(start=0, end=1, speaker='SPEAKER_00')]
            args = ['run', str(source), '--auto-diarize', '--out', str(root/'out'), '--cache', str(root/'cache')]
            log = io.StringIO()
            with (patch('sonalore.cli.auto_diarization_ready', return_value=True),
                  patch('sonalore.core.Engine.transcribe', return_value=asr) as transcribe,
                  patch('sonalore.core.Engine.diarize', side_effect=[RuntimeError('private'), turns]) as diarize,
                  contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(log)):
                for _ in range(3):
                    self.assertEqual(main(args), 0)
                self.assertEqual(transcribe.call_count, 1)
                self.assertEqual(diarize.call_count, 2)
            reports = [p.read_text(encoding='utf-8') for p in (root/'out').glob('*/report.html')]
            self.assertEqual(len(reports), 2)
            self.assertTrue(all('Merhaba.' in report for report in reports))
            self.assertTrue(any('SPEAKER_00' in report for report in reports))
            self.assertIn('UYARI:', log.getvalue())
            self.assertNotIn('private', log.getvalue())

    def test_auto_speaker_availability_respects_offline_mode(self):
        from sonalore.core import auto_diarization_ready
        with patch.dict(os.environ, {'HF_TOKEN': 'synthetic'}), patch('sonalore.core.package', return_value='4.0'):
            self.assertTrue(auto_diarization_ready('example/model', offline=False))
            self.assertFalse(auto_diarization_ready('example/model', offline=True))
            with tempfile.TemporaryDirectory() as tmp:
                self.assertTrue(auto_diarization_ready(tmp, offline=True))

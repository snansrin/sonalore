import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sonalore.desktop import command, report_index
from sonalore.progress import stage
from sonalore.core import pcm_input
import wave

class DesktopTests(unittest.TestCase):
    def test_pcm_input(self):
        try:
            import numpy
        except ImportError:
            self.skipTest("Optional ASR dependency numpy")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "ses.wav"
            with wave.open(str(p), "wb") as f:
                f.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                f.writeframes(b"\x00\x00\x00\x40\x00\x80")
            self.assertEqual(pcm_input(p).tolist(), [0.0, 0.5, -1.0])
    def test_command(self):
        p = Path('kayıt #1 (1).m4a').resolve()
        args = command([p], 'small', 'tr', 'cpu', 'qwen2.5:7b', True, True)
        self.assertIn(str(p), args)
        self.assertIn('--speaker-tracks', args)
        self.assertIn('qwen2.5:7b', args)
        self.assertNotIn('--speaker-tracks', command([p], 'small', 'tr', 'cpu', tracks=True))
    def test_index(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); p = root/'reports'/'test'; p.mkdir(parents=True)
            self.assertEqual(report_index(root), [])
            (p/'report.html').touch(); self.assertEqual(report_index(root), [p])
    def test_cancel(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {'SONALORE_CANCEL_FILE': str(Path(d)/'cancel')}):
            stage('test'); (Path(d)/'cancel').touch()
            with self.assertRaises(KeyboardInterrupt): stage('test')
    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name == 'nt', 'desktop display needed')
    def test_window(self):
        import tkinter as tk
        from sonalore.desktop import Studio
        with tempfile.TemporaryDirectory() as d:
            root=tk.Tk()
            try:
                app=Studio(root, Path(d)); root.update(); self.assertEqual(len(app.views),4)
                app.add([Path(d)/'a.wav']); self.assertEqual(len(app.paths),1)
                app.replace('Transkript','Merhaba dünya'); self.assertIn('Merhaba',app.views['Transkript'].get('1.0','end'))
            finally: root.destroy()

import tempfile
import unittest
from pathlib import Path
from sonalore.core import save
from sonalore.memory import search_memory
from sonalore.archive import move_to_trash
from sonalore.recorder import parse_devices,capture_command


class MemoryRecordingTests(unittest.TestCase):
    def test_memory_current_source_and_trash(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp); report=home/'reports'/'atlas'; report.mkdir(parents=True)
            (report/'report.html').touch()
            save(report/'transcript.json',{'rows':[dict(id='S1',start=10,text='IŞIK Atlas projesi',speaker='A')]})
            hits=search_memory(home,'ışık Atlas')
            self.assertEqual((hits[0]['ident'],hits[0]['time'],hits[0]['directory']),('S1','00:00:10',report))
            save(report/'transcript.json',{'rows':[dict(id='S1',start=10,text='Yeni konu')]})
            self.assertEqual(search_memory(home,'Atlas'),[])
            self.assertTrue(search_memory(home,'yeni'))
            move_to_trash(home,report)
            self.assertEqual(search_memory(home,'yeni'),[])

    def test_dshow_audio_only_and_exact_device_argument(self):
        raw='[dshow @ 000] "USB Kamera" (video)\n[dshow @ 000] "Mikrofon #1" (audio)\n[dshow @ 000]   Alternative name "@device_test"\n[dshow @ 000] "Mikrofon #2" (audio)'
        self.assertEqual(parse_devices(raw),[('Mikrofon #1','@device_test'),('Mikrofon #2','Mikrofon #2')])
        cmd=capture_command('ffmpeg','Mikrofon #1',Path('kayıt 1.flac'))
        self.assertEqual(cmd[cmd.index('-i')+1],'audio=Mikrofon #1')
        self.assertIn('-n',cmd); self.assertIn('flac',cmd)
        with self.assertRaises(ValueError): capture_command('ffmpeg','',Path('x.flac'))


    def test_finished_recording_has_real_flac_samples(self):
        import subprocess
        from types import SimpleNamespace
        from sonalore.recorder import Recording
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'toplanti.flac'
            subprocess.run(['ffmpeg','-nostdin','-v','error','-f','lavfi','-i','sine=frequency=400:duration=0.3','-c:a','flac',str(path)],check=True,capture_output=True)
            r=Recording.__new__(Recording)
            r.path=path; r.stop_at=0
            r.process=SimpleNamespace(poll=lambda:0)
            self.assertTrue(r.usable())
            r.stop_at=None
            self.assertFalse(r.usable())
            r.stop_at=0
            path.write_bytes(b'not a FLAC')
            self.assertFalse(r.usable())


    def test_capture_recovery_only_marked_finalized_flac_and_preserves_audio(self):
        import subprocess
        from sonalore.recorder import capture_pending, mark_capture_queued, CAPTURE_PENDING
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            folder=home/'recordings'/'interrupted'
            folder.mkdir(parents=True)
            path=folder/'toplanti.flac'
            save(folder/CAPTURE_PENDING,{'version':1,'filename':'toplanti.flac'})
            self.assertEqual(capture_pending(home),[(path,False)])
            path.write_bytes(b'incomplete')
            self.assertEqual(capture_pending(home),[(path,False)])
            path.unlink()
            subprocess.run(['ffmpeg','-nostdin','-v','error','-f','lavfi','-i',
                            'sine=frequency=400:duration=0.3','-c:a','flac',str(path)],
                            check=True,capture_output=True)
            original=path.read_bytes()
            self.assertEqual(capture_pending(home),[(path,True)])
            other=home/'recordings'/'unrelated'
            other.mkdir()
            (other/'toplanti.flac').write_bytes(original)
            save(other/CAPTURE_PENDING,{'version':1,'filename':'../outside.flac'})
            self.assertEqual(capture_pending(home),[(path,True)])
            self.assertTrue(mark_capture_queued(path))
            self.assertEqual(capture_pending(home),[])
            self.assertEqual(path.read_bytes(),original)

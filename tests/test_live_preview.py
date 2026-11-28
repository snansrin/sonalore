import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from sonalore.live_preview import frame,read_frame,infer,RATE,SECONDS
from sonalore.recorder import capture_command,Recording


class LivePreviewTests(unittest.TestCase):
    def test_framing_gaps_keep_source_time(self):
        data=b'\0\0'*RATE
        stream=io.BytesIO(frame(1,data)+frame(3,data))
        class Fake:
            def transcribe(self,pcm,**kwargs):
                self.assertions=(len(pcm),kwargs)
                return [SimpleNamespace(text='Atlas')],None
        model=Fake(); events=[]
        infer(stream,events.append,'tr',model,converter=lambda data:[0]*(len(data)//2))
        self.assertEqual([e['start'] for e in events[1:]],[SECONDS,3*SECONDS])
        self.assertEqual(model.assertions[0],RATE)
        self.assertEqual(model.assertions[1]['language'],'tr')
        self.assertIsNone(read_frame(io.BytesIO(b'')))
        with self.assertRaises(ValueError): read_frame(io.BytesIO(b'bad'))

    def test_ffmpeg_dual_output_preserves_flac_and_preview(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'meeting.flac'
            cmd=capture_command('ffmpeg','test',path,True)
            index=cmd.index('-f')
            cmd[index:index+4]=['-f','lavfi','-i','sine=frequency=400:duration=1']
            result=subprocess.run(cmd,check=True,capture_output=True,timeout=20)
            self.assertEqual(len(result.stdout),RATE*2)
            r=Recording.__new__(Recording); r.path=path; r.stop_at=0
            r.process=SimpleNamespace(poll=lambda:0)
            self.assertTrue(r.usable())
            self.assertNotIn('pipe:1',capture_command('ffmpeg','test',path))


    def test_meter_measures_real_pcm_even_without_preview_model(self):
        import struct
        import time
        from sonalore.live_preview import LivePreview,pcm_levels,METER_BYTES
        silence=b'\0'*METER_BYTES
        loud=struct.pack('<h',16384)*(METER_BYTES//2)
        self.assertEqual(pcm_levels(silence),(0.,0.))
        self.assertEqual(pcm_levels(loud),(.5,.5))
        reader=LivePreview(io.BytesIO(silence+loud),'tr',enabled=False)
        deadline=time.monotonic()+2
        while len(reader.snapshot())<2 and time.monotonic()<deadline: time.sleep(.01)
        self.assertEqual(reader.snapshot(),[(0.,0.),(.5,.5)])
        self.assertIsNone(reader.process)
        reader.close()
        self.assertIn('pipe:1',capture_command('ffmpeg','test',Path('a.flac'),meter=True))

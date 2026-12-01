import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from sonalore.live_preview import frame,read_frame,infer,RATE,SECONDS
from sonalore.recorder import capture_command,Recording


class LivePreviewTests(unittest.TestCase):
    def test_low_disk_blocks_capture_and_stops_active_capture(self):
        with tempfile.TemporaryDirectory() as directory, \
                patch('sonalore.recorder.sys.platform', 'win32'), \
                patch('sonalore.recorder.shutil.which', return_value='ffmpeg'), \
                patch('sonalore.recorder.shutil.disk_usage', return_value=SimpleNamespace(free=0)), \
                patch('sonalore.recorder.subprocess.Popen') as spawn:
            with self.assertRaisesRegex(ValueError, '32 MiB'):
                Recording(directory, 'test')
            spawn.assert_not_called()
            recording = Recording.__new__(Recording)
            recording.path = Path(directory)/'recording.flac'
            recording.stop_at = None
            recording.next_disk_check = 0
            recording.process = SimpleNamespace(poll=lambda: None, stdin=io.BytesIO())
            self.assertIsNone(recording.poll())
            self.assertTrue(recording.low_disk)
            self.assertEqual(recording.process.stdin.getvalue(), b'q\n')

    def test_capture_reader_queues_partial_final_frame(self):
        import queue
        import threading
        from collections import deque
        from sonalore.live_preview import LivePreview, CHUNK

        reader = LivePreview.__new__(LivePreview)
        tail = bytes(RATE)
        reader.stream = io.BytesIO(bytes(CHUNK) + tail)
        reader.process = SimpleNamespace(poll=lambda: None)
        reader.pending = queue.Queue()
        reader.closed = threading.Event()
        reader.input_finished = threading.Event()
        reader.levels = deque()
        reader.level_lock = threading.Lock()
        reader.sample_count = 0
        reader.drain()
        self.assertEqual(reader.pending.get_nowait(), (0, bytes(CHUNK)))
        self.assertEqual(reader.pending.get_nowait(), (1, tail))
        self.assertTrue(reader.input_finished.is_set())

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
        self.assertAlmostEqual(reader.meter_snapshot()[0],.1)
        self.assertIsNone(reader.process)
        reader.close()
        self.assertIn('pipe:1',capture_command('ffmpeg','test',Path('a.flac'),meter=True))

    def test_waveform_has_fixed_time_scale_and_preserves_loudness(self):
        from sonalore.record_window import wave_geometry
        self.assertEqual(wave_geometry(120, 48, []), [])
        self.assertEqual(wave_geometry(120, 48, [(0,0), (.5,.25), (1,.5)]),
                         [(117.5,0,0),(118.5,10,5),(119.5,20,10)])

    def test_measured_time_does_not_reset_when_history_rolls_over(self):
        import time
        from sonalore.live_preview import LivePreview,METER_HZ,METER_SECONDS,METER_BYTES
        count=METER_HZ*(METER_SECONDS+1)
        reader=LivePreview(io.BytesIO(b'\0'*(count*METER_BYTES)),'tr',enabled=False)
        deadline=time.monotonic()+2
        while reader.meter_snapshot()[0]<METER_SECONDS+1 and time.monotonic()<deadline:
            time.sleep(.01)
        seconds,levels=reader.meter_snapshot()
        self.assertEqual(seconds,METER_SECONDS+1)
        self.assertEqual(levels,[(0.,0.)]*(METER_SECONDS*METER_HZ))
        reader.close()

    def test_quality_summary_covers_all_pcm_not_only_rolling_window(self):
        import struct
        from sonalore.live_preview import LivePreview, METER_BYTES
        frames=140
        silence=bytes(METER_BYTES)
        loud=struct.pack('<h',16384)*(METER_BYTES//2)
        reader=LivePreview(io.BytesIO(silence*20+loud*(frames-20)),'tr',enabled=False)
        self.assertTrue(reader.input_finished.wait(5))
        summary=reader.quality_snapshot()
        self.assertEqual(summary['measured_seconds'],7.)
        self.assertAlmostEqual(summary['low_signal_percent'],100/7,delta=.01)
        self.assertTrue(summary['meter_complete'])
        self.assertEqual(len(reader.snapshot()),120)
        reader.close()

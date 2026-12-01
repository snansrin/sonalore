import unittest
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from sonalore.playback_visual import PlaybackVisual


class PlaybackVisualTests(unittest.TestCase):
    def test_progress_uses_source_time_and_speed(self):
        v = PlaybackVisual(SimpleNamespace(dark=False))
        with patch.object(v, 'launch'), patch('sonalore.playback_visual.Path.stat', return_value=SimpleNamespace(st_size=1,st_mtime_ns=2,st_ino=3)), patch('sonalore.playback_visual.Path.resolve', lambda p: p), patch('sonalore.playback_visual.time.monotonic', return_value=100):
            v.begin('test.wav', 10, 8, 0, 1.5)
        with patch('sonalore.playback_visual.time.monotonic', return_value=103):
            v.poll(True)
        self.assertAlmostEqual(v.position, 14.5)
        with patch('sonalore.playback_visual.time.monotonic', return_value=110):
            v.poll(False)
        self.assertEqual(v.position, 18)
        v.stop()
        self.assertEqual(v.state, 'idle')

    def test_stale_decode_is_not_displayed(self):
        v = PlaybackVisual(SimpleNamespace(dark=False))
        with patch.object(v, 'launch'), patch('sonalore.playback_visual.Path.stat', return_value=SimpleNamespace(st_size=1,st_mtime_ns=2,st_ino=3)), patch('sonalore.playback_visual.Path.resolve', lambda p: p):
            v.begin('old.wav', 0, None, 0, 1)
            old = v.generation
            v.begin('new.wav', 0, None, 0, 1)
            v.events.put((old, {'start': 0, 'end': 1, 'peaks': [.5]}))
            v.poll(False)
            self.assertIsNone(v.data)
            v.events.put((v.generation, {'start': 0, 'end': 2, 'peaks': [.2]}))
            v.poll(False)
            self.assertEqual(v.data['end'], 2)

    def test_seek_preserves_clip_limit_and_pause(self):
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'test.wav'
            path.write_bytes(b'local fixture')
            app = SimpleNamespace(dark=False, restart_playback=Mock(return_value=True),
                                  terminate_player=Mock(), playback_state=Mock(),
                                  play_speed=Mock(), stop_player=Mock())
            app.play_speed.get.return_value = '1.0'
            v = PlaybackVisual(app)
            with patch.object(v, 'launch'), patch('sonalore.playback_visual.time.monotonic', return_value=100):
                v.begin(path, 10, 20, 2, 1)
            v.data = {'start': 10, 'end': 30, 'peaks': [.4]}
            v.seek(15)
            app.restart_playback.assert_called_once_with(path.resolve(),15,15,2)
            with patch('sonalore.playback_visual.time.monotonic', return_value=v.started+2):
                v.toggle_pause()
            self.assertTrue(v.paused)
            self.assertAlmostEqual(v.position,17)
            app.terminate_player.assert_called_once()
            v.seek(20)
            self.assertEqual(v.position,20)
            self.assertEqual(app.restart_playback.call_count,1)
            v.toggle_pause()
            app.restart_playback.assert_called_with(path.resolve(),20,10,2)
            self.assertFalse(v.paused)
            path.write_bytes(b'changed source')
            v.seek(21)
            app.stop_player.assert_called_once()
            self.assertEqual(app.restart_playback.call_count,2)

    def test_long_playback_advances_preview_without_restarting_audio(self):
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'long.wav'
            path.write_bytes(b'local fixture')
            app = SimpleNamespace(dark=False, restart_playback=Mock())
            v = PlaybackVisual(app)
            with patch.object(v, 'launch'), patch('sonalore.playback_visual.time.monotonic', return_value=100):
                v.begin(path, 0, None, 1, 1)
            v.data = {'start': 0, 'end': 1800, 'source_end': 3700, 'peaks': [.4]}
            with patch.object(v, 'launch') as launch, patch('sonalore.playback_visual.time.monotonic', return_value=1901):
                v.poll(True)
                launch.assert_called_once()
            self.assertEqual(v.position, 1801)
            self.assertEqual(v.pending[2:5], (1801, 1899, 1))
            self.assertIsNone(v.data)
            self.assertEqual(v.state, 'loading')
            app.restart_playback.assert_not_called()
            v.data = {'start': 1801, 'end': 3700, 'source_end': 3700, 'peaks': [.3]}
            v.position = 3700
            self.assertFalse(v.advance_preview())

    def test_zoom_redecodes_without_restarting_playback(self):
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'test.wav'
            path.write_bytes(b'local fixture')
            v = PlaybackVisual(SimpleNamespace(dark=False, restart_playback=Mock()))
            with patch.object(v, 'launch'):
                v.begin(path, 10, 100, 2, 1)
                v.position = 50
                v.data = {'start': 10, 'end': 110, 'source_end': 200, 'peaks': [.2]}
                v.zoom(30)
                self.assertEqual(v.pending[2:5], (42.5, 30, 2))
                self.assertEqual(v.zoom_seconds, 30)
                v.data = {'start': 42.5, 'end': 72.5, 'source_end': 200, 'peaks': [.3]}
                v.zoom(None)
                self.assertEqual(v.pending[2:5], (10, 100, 2))
                self.assertIsNone(v.zoom_seconds)
            v.app.restart_playback.assert_not_called()

    def test_transcript_highlights_overlap_and_excludes_end(self):
        from sonalore.transcript_editor import playing_rows
        rows = {'a': {'start': 0, 'end': 3}, 'b': {'start': 2, 'end': 5}}
        self.assertEqual(playing_rows(rows, 2.5), {'a', 'b'})
        self.assertEqual(playing_rows(rows, 3), {'b'})
        self.assertEqual(playing_rows(rows, 5), set())

    def test_controller_does_not_keep_studio_alive(self):
        import weakref

        class App:
            dark = False

        app = App()
        ref = weakref.ref(app)
        visual = PlaybackVisual(app)
        app.playback_visual = visual
        del app
        self.assertIsNone(ref())

    def test_detach_releases_view_references(self):
        class View:
            pass
        v = PlaybackVisual(SimpleNamespace(dark=False))
        view = View()
        view.caption = object()
        view.on_position = object()
        v.views.add(view)
        v.detach_view(SimpleNamespace(widget=view))
        self.assertEqual(len(v.views), 0)
        self.assertFalse(hasattr(view, 'caption'))
        self.assertFalse(hasattr(view, 'on_position'))

    def test_selection_uses_real_interval_and_handles_reverse_drag(self):
        from sonalore.playback_visual import selected_interval
        data = {'start': 10, 'end': 30}
        self.assertEqual(selected_interval(data, .75, .25), (15, 25))
        self.assertEqual(selected_interval(data, -1, 2), (10, 30))
        self.assertIsNone(selected_interval(data, .5, .5))
        self.assertIsNone(selected_interval(None, 0, 1))

    def test_loop_restarts_only_on_natural_exit_and_preserves_track(self):
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'loop.wav'
            path.write_bytes(b'fixture')
            app = SimpleNamespace(dark=False, restart_playback=Mock(return_value=True),
                                  play_speed=Mock(), stop_player=Mock())
            app.play_speed.get.return_value = '1.0'
            v = PlaybackVisual(app)
            with patch.object(v, 'launch'), patch('sonalore.playback_visual.time.monotonic', return_value=100):
                v.begin(path, 5, 3, 2, 1)
            v.loop_range, v.loop_count = (5,8), 1
            with patch('sonalore.playback_visual.time.monotonic', return_value=103):
                self.assertTrue(v.playback_finished(0))
            app.restart_playback.assert_called_once_with(path.resolve(),5,3,2)
            self.assertEqual(v.loop_count,2)
            self.assertEqual(v.position,5)
            self.assertFalse(v.playback_finished(1))
            self.assertIsNone(v.loop_range)
            self.assertEqual(app.restart_playback.call_count,1)
            v.stop()
            self.assertFalse(v.playback_finished(0))

    def test_loop_does_not_spin_on_premature_exit(self):
        v = PlaybackVisual(SimpleNamespace(dark=False))
        v.loop_range, v.loop_count = (0,5), 1
        v.active, v.duration, v.started = True, 5, 100
        with patch('sonalore.playback_visual.time.monotonic', return_value=100.1):
            self.assertFalse(v.playback_finished(0))
        self.assertIsNone(v.loop_range)

    def test_time_ruler_ticks_stay_in_source_interval(self):
        from sonalore.playback_visual import timeline_ticks
        self.assertEqual(timeline_ticks(43, 73, 510), [45,50,55,60,65,70])
        self.assertEqual([round(x,2) for x in timeline_ticks(1.25, 1.75, 340)], [1.4,1.6])
        self.assertEqual(timeline_ticks(2, 2, 300), [])

    def test_keyboard_edges_delegate_to_clamped_seek(self):
        v = PlaybackVisual(SimpleNamespace(dark=False))
        v.data = {'start': 12, 'end': 42}
        with patch.object(v,'seek') as seek:
            self.assertEqual(v.seek_edge(False), 'break')
            seek.assert_called_with(12)
            self.assertEqual(v.seek_edge(True), 'break')
            seek.assert_called_with(42)

    def test_preview_preserves_parts_when_source_is_unchanged(self):
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'clip.wav'
            path.write_bytes(b'fixture')
            app = SimpleNamespace(dark=False)
            v = PlaybackVisual(app)
            with patch.object(v,'launch'):
                v.begin(path,0,None,0,1)
                v.parts = [(1,2),(4,6)]
                def play(source,start,duration,*,audio_index):
                    v.stop()
                    v.begin(source,start,duration,audio_index,1)
                app.play = Mock(side_effect=play)
                v.preview_part((4,6),v.part_identity())
                app.play.assert_called_once_with(path.resolve(),4,2,audio_index=0)
                self.assertEqual(v.parts,[(1,2),(4,6)])

    def test_move_parts_keeps_original_list_and_respects_edges(self):
        from sonalore.parts_dialog import move_part
        original = [(0,1),(2,3),(4,5)]
        self.assertEqual(move_part(original,1,-1), ([(2,3),(0,1),(4,5)],0))
        self.assertEqual(move_part(original,0,-1), (original,0))
        self.assertEqual(move_part(original,2,1), (original,2))
        self.assertEqual(original,[(0,1),(2,3),(4,5)])


    def test_precise_source_time_and_pointer_mapping(self):
        from sonalore.playback_visual import parse_source_time,pointer_time
        self.assertEqual(parse_source_time('01:02:03.125'),3723.125)
        self.assertEqual(parse_source_time('85,5'),85.5)
        for value in ('-1','1:60:00','nan','1e9','00:00:99',''):
            with self.assertRaises(ValueError):
                parse_source_time(value)
        data=dict(start=40,end=70)
        self.assertEqual(pointer_time(data,50,100),55)
        self.assertEqual(pointer_time(data,200,100),70)
        self.assertIsNone(pointer_time(None,50,100))

    def test_short_zoom_preserves_source_and_audio_process(self):
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'test.wav'
            path.write_bytes(b'fixture')
            app=SimpleNamespace(dark=False,restart_playback=Mock())
            v=PlaybackVisual(app)
            with patch.object(v,'launch'):
                v.begin(path,10,100,0,1)
                v.position=109
                v.data=dict(start=10,end=110,source_end=110,peaks=[.2])
                v.zoom(5)
                self.assertEqual(v.pending[2:5],(105,5,0))
                self.assertEqual(v.zoom_seconds,5)
            app.restart_playback.assert_not_called()

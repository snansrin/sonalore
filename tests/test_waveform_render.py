import unittest
from unittest.mock import Mock
from sonalore.playback_visual import update_bars, update_overlays


def canvas_stub():
    canvas = Mock(spec=['winfo_width','winfo_height','delete','configure','create_line',
                        'create_rectangle','create_polygon','coords','itemconfigure',
                        'tag_raise','tag_lower'])
    canvas.winfo_width.return_value = 240
    canvas.winfo_height.return_value = 64
    canvas.create_line.side_effect = iter(range(1,1000))
    return canvas


class WaveformRenderTests(unittest.TestCase):
    def test_progress_reuses_items_and_recolors_only_crossed_bars(self):
        canvas = canvas_stub()
        peaks = [.5]*240
        update_bars(canvas,peaks,False,0)
        self.assertEqual(canvas.create_line.call_count,242)
        canvas.reset_mock()
        update_bars(canvas,peaks,False,1/240)
        canvas.delete.assert_not_called()
        canvas.create_line.assert_not_called()
        self.assertEqual(canvas.itemconfigure.call_count,2) # one bar and playhead
        canvas.reset_mock()
        update_bars(canvas,peaks,False,0)
        canvas.create_line.assert_not_called()
        self.assertEqual(canvas.itemconfigure.call_count,2)
        canvas.winfo_width.return_value = 360
        update_bars(canvas,peaks,False,0)
        canvas.delete.assert_called_once_with('wave-bars')
        self.assertEqual(canvas.create_line.call_count,242)

    def test_overlay_is_not_recreated_on_progress(self):
        canvas = canvas_stub()
        data = dict(start=0,end=10)
        marks = [{'ms':5000,'note':'mark'}]
        update_overlays(canvas,data,(2,3),marks,False)
        self.assertEqual(canvas.create_rectangle.call_count,1)
        self.assertEqual(canvas.create_polygon.call_count,1)
        canvas.reset_mock()
        update_overlays(canvas,data,(2,3),marks,False)
        canvas.delete.assert_not_called()
        canvas.create_rectangle.assert_not_called()
        update_overlays(canvas,data,(2,4),marks,False)
        canvas.delete.assert_called_once_with('wave-overlay')
        canvas.create_rectangle.assert_called_once()

    def test_theme_and_new_peaks_rebuild(self):
        canvas = canvas_stub()
        peaks = [.2,.4]
        update_bars(canvas,peaks,False,.5)
        canvas.reset_mock()
        update_bars(canvas,peaks,True,.5)
        canvas.delete.assert_called_once_with('wave-bars')
        canvas.reset_mock()
        update_bars(canvas,[.8,.9],True,.5)
        canvas.delete.assert_called_once_with('wave-bars')

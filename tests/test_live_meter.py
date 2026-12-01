import io
import unittest
from sonalore.live_meter import meter_values,waterfall_cells,HISTORY_FRAMES,heat_color
from sonalore.live_preview import LivePreview,METER_BYTES


class LiveMeterTests(unittest.TestCase):
    def test_peak_hold_and_rms(self):
        values=meter_values([(1,.2),(.1,.01)])
        self.assertEqual(values['hold'],0)
        self.assertAlmostEqual(values['peak'],-20)
        self.assertAlmostEqual(values['rms'],-40)
        self.assertFalse(values['near_limit'])
        self.assertIsNone(meter_values([]))

    def test_waterfall_bounded_right_aligned(self):
        cells=waterfall_cells([(-90,)*7, (0,)*7])
        self.assertEqual(len(cells),14)
        self.assertAlmostEqual(cells[0][0],(HISTORY_FRAMES-2)/HISTORY_FRAMES)
        self.assertEqual(cells[-1][-1],1)
        self.assertEqual(len(waterfall_cells([(0,)*7]*(HISTORY_FRAMES+20))),HISTORY_FRAMES*7)
        self.assertNotEqual(heat_color(0,True),heat_color(1,True))

    def test_real_pcm_history_without_asr(self):
        preview=LivePreview(io.BytesIO(b'\x01\x00'*(METER_BYTES//2)*12),'auto',enabled=False)
        self.assertTrue(preview.input_finished.wait(5))
        history=preview.spectrum_history_snapshot()
        self.assertEqual(len(history),3)
        self.assertTrue(all(len(row)==7 for row in history))
        self.assertEqual(preview.quality_snapshot()['measured_seconds'],.6)

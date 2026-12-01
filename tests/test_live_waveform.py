import unittest
from sonalore.live_waveform import timeline_ticks,plot_bars,display_amplitude


class LiveWaveformTests(unittest.TestCase):
    def test_ticks_use_absolute_source_clock(self):
        ticks=timeline_ticks(6.5,600)
        self.assertEqual([t for x,t in ticks],list(range(1,7)))
        for (x,t) in ticks:
            self.assertAlmostEqual(x,600*(t-.5)/6)
        self.assertEqual([t for x,t in timeline_ticks(2.2,600)],[0,1,2])
        self.assertEqual(timeline_ticks(float('nan'),600),[])

    def test_peak_rms_and_display_scale(self):
        normal=plot_bars(600,108,[(.25,.04),(.99,.5)])
        linear=plot_bars(600,108,[(.25,.04),(.99,.5)],True)
        self.assertAlmostEqual(normal[0][0],592.5)
        self.assertAlmostEqual(normal[0][1],25)
        self.assertAlmostEqual(normal[0][2],10)
        self.assertAlmostEqual(linear[0][1],12.5)
        self.assertFalse(normal[0][3])
        self.assertTrue(normal[1][3])
        self.assertEqual(len(plot_bars(600,108,[(0,0)]*1000)),120)
        self.assertEqual(display_amplitude(1,50),50)

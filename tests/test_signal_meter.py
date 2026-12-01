import math
import struct
import unittest
from sonalore.signal_meter import pcm_spectrum, dbfs, signal_status, FFT_SIZE, RATE


class SignalMeterTests(unittest.TestCase):
    def test_tone_lands_in_real_frequency_band(self):
        for frequency,expected in [(312.5,2),(750,3),(1500,4),(3000,5),(6000,6)]:
            samples=[round(16384*math.sin(2*math.pi*frequency*i/RATE)) for i in range(FFT_SIZE)]
            bands=pcm_spectrum(struct.pack('<512h',*samples))
            self.assertEqual(max(range(len(bands)),key=bands.__getitem__),expected)
            self.assertAlmostEqual(bands[expected],-6.02,delta=.2)

    def test_silence_and_levels(self):
        self.assertEqual(pcm_spectrum(bytes(FFT_SIZE*2)),(-90.,)*7)
        self.assertEqual(pcm_spectrum(b'abc'),())
        self.assertAlmostEqual(dbfs(.5),-6.0206,places=3)
        self.assertEqual(dbfs(0),-90)
        self.assertEqual(signal_status(.99,.2),'Tepe sınıra yakın')
        self.assertEqual(signal_status(0,0),'Çok düşük sinyal')

    def test_recording_stats_are_sample_weighted_and_bounded(self):
        from sonalore.signal_meter import RecordingStats
        stats=RecordingStats()
        self.assertIsNone(stats.summary())
        stats.add(0,0,800)
        stats.add(.5,.5,800)
        stats.add(1.,.5,400)
        summary=stats.summary(True)
        self.assertEqual(summary['measured_seconds'],.125)
        self.assertEqual(summary['low_signal_percent'],40.)
        self.assertEqual(summary['near_limit_percent'],20.)
        self.assertEqual(summary['peak_dbfs'],0.)
        self.assertAlmostEqual(summary['rms_dbfs'],10*math.log10(.15),delta=.01)
        self.assertTrue(summary['meter_complete'])
        self.assertFalse(stats.summary()['meter_complete'])

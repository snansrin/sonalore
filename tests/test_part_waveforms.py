import unittest
import queue
import threading
from unittest.mock import patch
from sonalore.part_waveforms import visible_peaks, reorder_part, load_part_peaks


class PartWaveformsTests(unittest.TestCase):
    def test_trimmed_peaks_remain_on_source_clock(self):
        cache={(10,14):dict(start=10,end=14,peaks=[.1,.2,.3,.4])}
        self.assertEqual(visible_peaks(cache,(11,13)),[(.25,.2),(.75,.3)])
        self.assertEqual(visible_peaks(cache,(9,10)),[])

    def test_drag_reorders_without_mutating_input(self):
        parts=[(0,1),(3,5),(9,10)]
        self.assertEqual(reorder_part(parts,0,2),[(3,5),(9,10),(0,1)])
        self.assertEqual(reorder_part(parts,2,0),[(9,10),(0,1),(3,5)])
        self.assertEqual(parts,[(0,1),(3,5),(9,10)])

    def test_worker_deduplicates_and_checks_source(self):
        events=queue.Queue()
        with patch('sonalore.part_waveforms.verify_playback_source') as verify, \
             patch('sonalore.part_waveforms.playback_waveform',return_value={'peaks':[.5]}) as decode:
            load_part_peaks(('source',[1,2,3],2),[(0,1),(0,1)],threading.Event(),events)
            decode.assert_called_once_with('source',0,1,audio_index=2)
            self.assertEqual(verify.call_count,2)
            self.assertEqual(events.get_nowait(),((0,1),{'peaks':[.5]}))
            self.assertEqual(events.get_nowait(),(None,None))

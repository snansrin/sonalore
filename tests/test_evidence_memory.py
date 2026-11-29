import tempfile
import unittest
from pathlib import Path

from sonalore.core import save
from sonalore.speaker_evidence import attribution, clean_turns, overlap_windows
from sonalore.memory_ledger import ledger_entries
from sonalore.memory import search_ledger
from sonalore.summary import FIELDS, valid_notes, notes_schema
from sonalore.report import render


def turn(a, b, label):
    return dict(start=a, end=b, speaker=label)


class SpeakerEvidenceTests(unittest.TestCase):
    def test_repeated_same_speaker_not_mistaken_for_overlap(self):
        turns = [turn(0, 2, 'A'), turn(.1, 1.8, 'A')]
        evidence = attribution(0, 2, turns)
        self.assertEqual(evidence['speaker'], 'A')
        self.assertEqual(evidence['speaker_overlap'], 0)

    def test_overlapping_and_sequential_boundaries_are_distinguished(self):
        overlap = attribution(0, 2, [turn(0, 2, 'A'), turn(1, 2, 'B')])
        self.assertEqual(overlap['speaker_status'], 'overlap')
        self.assertEqual(overlap['speaker'], 'UNKNOWN')
        self.assertEqual(overlap['speaker_overlap'], .5)
        boundary = attribution(0, 2, [turn(0, 1, 'A'), turn(1, 2, 'B')])
        self.assertEqual(boundary['speaker_status'], 'boundary')
        self.assertEqual(boundary['speaker_overlap'], 0)

    def test_insufficient_coverage_and_silence(self):
        for turns in ([], [turn(0, .2, 'A')]):
            self.assertEqual(attribution(0, 2, turns)['speaker_status'], 'unassigned')

    def test_reference_samples_exclude_overlap(self):
        self.assertEqual(clean_turns([turn(0, 4, 'A'), turn(1, 3, 'B')]),
                         [turn(0, 1, 'A'), turn(3, 4, 'A')])

    def test_overlap_isolation_windows_stay_within_source(self):
        windows = overlap_windows([turn(0, 30, 'A'), turn(.5, 29.9, 'B')], 30)
        self.assertEqual(len(windows), 3)
        self.assertTrue(all(0 <= x['start'] < x['end'] <= 30 and 1 <= x['end']-x['start'] <= 12 for x in windows))
        self.assertEqual(overlap_windows([turn(0, 1, 'A'), turn(.8, 1, 'B')], 1)[0]['start'], 0)


class MemoryLedgerTests(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(id='S1', start=2, end=4, speaker='A', text='Ayşe raporu cuma gönderecek.'),
                     dict(id='S2', start=9, end=11, speaker='UNKNOWN', speaker_status='overlap', text='Bütçe konusu <script>')]
        self.notes = {f: [] for f in FIELDS}
        self.notes['actions'] = [dict(title='Rapor', text='Rapor gönderilecek', refs=['S1'],
                                      owner='Ayşe', due='cuma')]
        self.notes['decisions'] = [dict(title='Bütçe', text='Bütçe görüşüldü', refs=['S2'])]

    def test_invalid_refs_excluded_and_entries_ordered(self):
        self.notes['risks'] = [dict(title='Hayali', text='Olmayan not', refs=['S1', 'missing'])]
        entries = ledger_entries(self.rows, self.notes)
        self.assertEqual([x['ident'] for x in entries], ['S1', 'S2'])
        self.assertEqual(entries[0]['evidence'], self.rows[0]['text'])

    def test_search_notes_and_follow_original_source(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            directory = home/'reports'/'meeting'
            directory.mkdir(parents=True)
            (directory/'report.html').touch()
            save(directory/'transcript.json', {'rows': self.rows})
            save(directory/'notes.json', {'mode': 'ollama', 'sections': self.notes})
            hits = search_ledger(home, 'Ayşe')
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0]['kind'], 'Görev adayı')
            self.assertEqual(hits[0]['ident'], 'S1')
            self.assertEqual(hits[0]['directory'], directory)

    def test_report_has_ledger_and_visible_overlap_warning_and_escapes(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            render(directory, 'Toplantı', self.rows, self.notes, 'ollama', self.notes)
            html = (directory/'report.html').read_text(encoding='utf-8')
            self.assertIn('Hafıza zaman çizelgesi', html)
            self.assertIn('Üst üste konuşma', html)
            self.assertIn('href="#S1"', html)
            self.assertNotIn('<script>', html)
            self.assertIn('&lt;script&gt;', html)

    def test_ai_action_owner_and_due_must_occur_in_cited_rows(self):
        raw = {'actions': [dict(title='Rapor', text='Gönder', refs=['S1'], owner='Ayşe', due='pazartesi')]}
        checked = valid_notes(raw, {'S1'}, source={'S1': self.rows[0]})
        self.assertEqual(checked['actions'][0]['owner'], 'Ayşe')
        self.assertIsNone(checked['actions'][0]['due'])
        self.assertIn('due', notes_schema()['properties']['actions']['items']['required'])


if __name__ == '__main__':
    unittest.main()

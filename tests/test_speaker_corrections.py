import tempfile
import unittest
from pathlib import Path
from sonalore.corrections import speaker_corrected,preserve_corrections,corrected
from sonalore.core import save


class SpeakerCorrectionTests(unittest.TestCase):
    def sample(self):
        return dict(rows=[dict(id='S1',start=0,end=1,text='Bir',speaker='A',speaker_status='assigned',
                               speaker_candidates=['A'],speaker_overlap=0),
                          dict(id='S2',start=1,end=2,text='İki',speaker='A')],
                    speaker_turns=[dict(start=0,end=2,speaker='A')])

    def test_split_local_cluster_without_touching_source_or_other_row(self):
        raw=self.sample()
        data=speaker_corrected(raw,{'S2':'SPEAKER_MANUAL_01'})
        self.assertEqual(data['rows'][1]['speaker_status'],'reviewed')
        self.assertEqual(data['rows'][1]['speaker_original'],{'speaker':'A'})
        self.assertEqual(data['rows'][0],raw['rows'][0])
        self.assertEqual(data['speaker_turns'],raw['speaker_turns'])
        self.assertEqual(speaker_corrected(data,{'S2':'A'}),raw)
        with self.assertRaises(ValueError): speaker_corrected(raw,{'S1':'fabricated name'})
        with self.assertRaises(ValueError): speaker_corrected(raw,{'bad':'A'})

    def test_preserve_manual_assignment_and_text_on_identical_rerun(self):
        raw=self.sample()
        edited=speaker_corrected(corrected(raw,{'S2':'İkinci'}),{'S2':'SPEAKER_MANUAL_01'})
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            save(folder/'transcript.json',edited)
            result=preserve_corrections(folder,raw)
            self.assertEqual(result,edited)
            changed=self.sample(); changed['rows'][1]['start']=1.1
            with self.assertRaises(ValueError): preserve_corrections(folder,changed)
            changed=self.sample(); changed['rows'][1]['speaker']='B'
            with self.assertRaises(ValueError): preserve_corrections(folder,changed)

    def test_unknown_is_available_and_original_overlap_is_preserved(self):
        raw=self.sample()
        raw['rows'][0].update(speaker_overlap=.4,speaker_status='overlap',speaker_candidates=['A','B'])
        data=speaker_corrected(raw,{'S1':'UNKNOWN'})
        self.assertEqual(data['rows'][0]['speaker'],'UNKNOWN')
        self.assertEqual(data['rows'][0]['speaker_original']['speaker_overlap'],.4)
        self.assertEqual(data['rows'][0]['speaker_status'],'unassigned')
        self.assertEqual(speaker_corrected(data,{'S1':'A'}),raw)

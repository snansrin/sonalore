import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch
from sonalore.summary import Analyst,FIELDS


def empty():
    return {field:[] for field in FIELDS}


def rows():
    return [dict(id='S1',speaker='A',text='Bütçe 500 TL.'),dict(id='S2',speaker='B',text='Teslimat görüşüldü.')]


class EmptySummaryTests(unittest.TestCase):
    def analyst(self):
        analyst=Analyst(SimpleNamespace(llm='local',chunk_bytes=120),None)
        analyst.evidence_stage=Mock()
        return analyst

    def test_empty_summary_preserves_exact_source(self):
        analyst=self.analyst()
        analyst.call=Mock(side_effect=lambda *a,**k:empty())
        notes,mode=analyst.summarize(rows())
        self.assertEqual(mode,'extractive')
        self.assertEqual([n['text'] for n in notes['details']],[r['text'] for r in rows()])
        self.assertEqual([n['refs'] for n in notes['details']],[['S1'],['S2']])
        self.assertTrue(all(n['title'].startswith('Kaynak alıntısı ·') for n in notes['details']))

    def test_mixed_report_preserves_good_ai_notes(self):
        analyst=self.analyst()
        good=empty()
        good['details']=[dict(title='Teslimat',text='Teslimat görüşüldü.',refs=['S2'])]
        analyst.call=Mock(side_effect=[empty(),good])
        notes,mode=analyst.summarize(rows())
        self.assertEqual(mode,'mixed')
        self.assertEqual([n['text'] for n in notes['details']],['Bütçe 500 TL.','Teslimat görüşüldü.'])
        self.assertEqual(notes['details'][1]['title'],'Teslimat')

    def test_strict_profile_rejects_empty_output(self):
        analyst=self.analyst()
        analyst.call=Mock(return_value=empty())
        with self.assertRaisesRegex(ValueError,'mevcut rapor korunuyor'):
            analyst.summarize_parts(rows(),'profile instruction')

    def test_question_answer_remains_empty_if_no_evidence(self):
        analyst=self.analyst()
        analyst.call=Mock(return_value=empty())
        self.assertEqual(analyst.answer('Başka bir konu?',rows()),[])

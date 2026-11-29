import unittest
from sonalore.core import group_segments
from sonalore.speaker_score import score_turns
from sonalore.recall import recall_overview
from sonalore.summary import FIELDS,merge
from sonalore.hardware import choose


class QualityProgramTests(unittest.TestCase):
    def test_partial_word_alignment_preserves_unaligned_text(self):
        data=dict(rows=[dict(start=0,end=2,text='Bir iki'),dict(start=3,end=4,text='Eksik kelime')],
                  words_complete=False,words=[dict(start=0,end=.8,text=' Bir',probability=.9),
                    dict(start=1,end=1.8,text=' iki',probability=.9),dict(start=3,end=3.6,text=' Eksik',probability=.9)])
        turns=[dict(start=0,end=1,speaker='A'),dict(start=1,end=2,speaker='B'),dict(start=3,end=4,speaker='A')]
        result=group_segments(data,turns)
        self.assertEqual([r['text'] for r in result],['Bir','iki','Eksik kelime'])
        self.assertEqual([r['speaker'] for r in result],['A','B','A'])
        self.assertEqual(data['rows'][1]['text'],'Eksik kelime')

    def test_speaker_der_is_invariant_to_names_and_detects_merge(self):
        ref=[dict(start=0,end=1,speaker='A'),dict(start=1,end=2,speaker='B')]
        hyp=[dict(start=0,end=1,speaker='Y'),dict(start=1,end=2,speaker='X')]
        self.assertEqual(score_turns(ref,hyp)['der'],0)
        self.assertAlmostEqual(score_turns(ref,[dict(start=0,end=2,speaker='X')])['der'],.5)
        self.assertEqual(score_turns(ref,[])['der'],1)
        self.assertEqual(score_turns(ref,hyp+[dict(start=2,end=3,speaker='X')])['false_alarm_seconds'],1)

    def test_overlap_scored_as_speaker_time(self):
        ref=[dict(start=0,end=2,speaker='A'),dict(start=1,end=2,speaker='B')]
        hyp=[dict(start=0,end=2,speaker='X')]
        result=score_turns(ref,hyp)
        self.assertEqual(result['reference_speaker_seconds'],3)
        self.assertEqual(result['miss_seconds'],1)
        self.assertAlmostEqual(result['der'],1/3)

    def test_recall_reaches_end_and_rejects_unknown_sources(self):
        rows=[dict(id=f'S{i}') for i in range(100)]
        notes={f:[] for f in FIELDS}
        notes['topics']=[dict(title='Başlık',text='İlk aynı konu',refs=[f'S{i}']) for i in range(6)]
        notes['topics']+= [dict(title='Sonuç',text='Son bölüm bütçe kararı',refs=['S99']),
                           dict(title='Fake',text='desteksiz',refs=['bad'])]
        chosen=recall_overview(notes,rows)['topics']
        self.assertTrue(any('S99' in n['refs'] for n in chosen))
        self.assertFalse(any('bad' in n['refs'] for n in chosen))
        self.assertEqual(len(chosen),5)

    def test_conflicting_task_owners_and_due_dates_stay_separate(self):
        def part(owner,due,ref):
            p={f:[] for f in FIELDS}
            p['actions']=[dict(title='Görev',text='Raporu gönder',owner=owner,due=due,refs=[ref])]
            return p
        result=merge([part('A','Pazartesi','S1'),part('B','Salı','S2'),part('A','Pazartesi','S3')])
        self.assertEqual(len(result['actions']),2)
        self.assertEqual(result['actions'][0]['refs'],['S1','S3'])

    def test_precision_prefers_existing_medium_without_download(self):
        self.assertEqual(choose(['small','medium'],quality='precision',offline=True)['model'],'medium')
        self.assertEqual(choose(['small','medium'],quality='standard',offline=True)['model'],'small')


    def test_synthesis_payload_and_optional_model_are_source_bounded(self):
        import tempfile,json
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import patch
        from sonalore.recall import synthesis_payload
        from sonalore.summary import Analyst,OutputLimit
        from sonalore.report import render
        from sonalore.core import load
        rows=[dict(id=f'S{i}',speaker='A',text=f'Konuşma {i}',start=i,end=i+1) for i in range(8)]
        notes={f:[] for f in FIELDS}
        notes['topics']=[dict(title='Başlık',text='İlk konu',refs=['S0']),
                         dict(title='Son',text='Son konu',refs=['S7'])]
        payload=synthesis_payload(notes,rows,1000)
        self.assertEqual({r['id'] for r in payload['evidence']},{'S0','S7'})
        self.assertLessEqual(len(json.dumps(payload,ensure_ascii=False).encode()),1000)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            analyst=Analyst(SimpleNamespace(llm='local',chunk_bytes=1000),root/'cache')
            with patch.object(analyst,'call',return_value={'topics':[notes['topics'][1]]}) as call:
                overview=analyst.overview(notes,rows,'ollama')
            self.assertEqual(call.call_args.args[1],{'S0','S7'})
            render(root,'Kayıt',rows,notes,'ollama',overview)
            self.assertEqual(load(root/'notes.json')['main_idea'],[notes['topics'][1]])
            self.assertIn('Ana fikir · seçili kaynaklardan yerel AI sentezi',(root/'report.html').read_text(encoding='utf-8'))
            with patch.object(analyst,'call',side_effect=OutputLimit('length')):
                fallback=analyst.overview(notes,rows,'ollama')
            self.assertNotIn('_main_idea',fallback)
            self.assertEqual(len(fallback['topics']),2)

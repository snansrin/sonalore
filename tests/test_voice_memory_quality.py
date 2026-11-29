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


    def test_voice_comparison_flags_similar_clusters_without_changing_labels(self):
        from sonalore.voice_review import compare_groups,sample_spans
        groups={'A':[[1,0],[.99,.01]],'B':[[.98,.02],[.97,.03]],
                'C':[[0,1],[.01,.99]],'insufficient':[[1,0]]}
        review=compare_groups(groups)
        self.assertEqual(review['compared_speakers'],3)
        self.assertEqual((review['pairs'][0]['first'],review['pairs'][0]['second']),('A','B'))
        self.assertTrue(review['pairs'][0]['review'])
        self.assertFalse(review['calibrated'])
        self.assertNotIn('embeddings',review)
        self.assertEqual(len(groups['A']),2)
        spans=sample_spans([dict(start=0,end=10,speaker='A'),dict(start=8,end=12,speaker='B')])
        self.assertEqual(spans,{'A':[(0,6),(6,8)],'B':[(10,12)]})

    def test_voice_review_uses_pcm_and_local_embedding_stream_without_persisting_vectors(self):
        import tempfile,wave
        from pathlib import Path
        from unittest.mock import patch
        from types import SimpleNamespace
        from sonalore.voice_review import review_recording
        # CI has no model weights; use the existing numpy dependency only when present.
        try:
            import numpy
        except ImportError:
            self.skipTest('numpy not installed in dependency-free CI')
        with tempfile.TemporaryDirectory() as tmp:
            wav=Path(tmp)/'sample.wav'
            with wave.open(str(wav),'wb') as out:
                out.setparams((1,2,16000,0,'NONE','not compressed'))
                out.writeframes(b'\0\0'*(16000*10))
            class Extractor:
                def create_stream(self):
                    return SimpleNamespace(accept_waveform=lambda rate,samples:None,input_finished=lambda:None)
                def is_ready(self,stream): return True
                def compute(self,stream): return [1.,0.]
            turns=[dict(start=0,end=2,speaker='A'),dict(start=2,end=4,speaker='B'),
                   dict(start=5,end=7,speaker='A'),dict(start=7,end=9,speaker='B')]
            result=review_recording(wav,turns,Extractor())
            self.assertTrue(result['pairs'][0]['review'])
            self.assertEqual(list(Path(tmp).iterdir()),[wav])


    def test_synthesis_never_strips_required_references(self):
        from sonalore.recall import synthesis_payload
        rows=[dict(id='S1',speaker='A',text='ilk'),dict(id='S2',speaker='UNKNOWN',text='uzun '*300,speaker_status='overlap')]
        notes={f:[] for f in FIELDS}
        notes['topics']=[dict(title='Birleşik',text='iki kaynaklı iddia',refs=['S1','S2'])]
        small=synthesis_payload(notes,rows,500)
        self.assertEqual(small,{'notes':[],'evidence':[]})
        full=synthesis_payload(notes,rows,4000)
        self.assertEqual(full['notes'][0]['refs'],['S1','S2'])
        self.assertEqual(full['evidence'][1]['speaker_status'],'overlap')

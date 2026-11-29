import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from sonalore.summary import Analyst, OutputLimit, FIELDS, extract
from sonalore.report import render, NOTE_WARNINGS
from sonalore.core import load


class SummaryLimitsTests(unittest.TestCase):
    def make(self,root,chunk=10000):
        return Analyst(SimpleNamespace(llm='local',chunk_bytes=chunk,report_language='Turkish'),root/'cache')

    def rows(self):
        return [dict(id=f'S{i}',speaker='A',text=f'Bölüm {i}',start=i,end=i+1) for i in range(8)]

    def test_truncated_group_is_split_without_losing_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            analyst=self.make(Path(tmp))
            rows=self.rows()
            def fake(group,allowed):
                self.assertEqual(allowed,{r['id'] for r in group})
                if len(group)>2: raise OutputLimit('length')
                return extract(group)
            with patch.object(analyst,'call',side_effect=fake) as call:
                notes,mode=analyst.summarize(rows)
            self.assertEqual(call.call_count,7)
            self.assertEqual(mode,'ollama')
            self.assertEqual({i for n in notes['details'] for i in n['refs']},{r['id'] for r in rows})

    def test_irreducible_truncation_preserves_transcript_and_labels_mixed_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            analyst=self.make(root)
            rows=self.rows()
            def fake(group,allowed):
                if 'S7' in allowed: raise OutputLimit('length')
                return extract(group)
            with patch.object(analyst,'call',side_effect=fake):
                notes,mode=analyst.summarize(rows)
            self.assertEqual(mode,'mixed')
            self.assertEqual({i for n in notes['details'] for i in n['refs']},{r['id'] for r in rows})
            self.assertTrue(any(n['refs']==['S7'] and 'AI sınırı' in n['title'] for n in notes['details']))
            render(root,'Test',rows,notes,mode,analyst.overview(notes))
            self.assertEqual(load(root/'notes.json')['mode'],'mixed')
            self.assertIn(NOTE_WARNINGS['mixed'],(root/'report.html').read_text(encoding='utf-8'))

    def test_retry_budget_and_other_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            analyst=self.make(Path(tmp))
            rows=[dict(id=f'S{i}',speaker='A',text=str(i)) for i in range(60)]
            with patch.object(analyst,'call',side_effect=OutputLimit('length')) as call:
                notes,mode=analyst.summarize(rows)
            self.assertLessEqual(call.call_count,15)
            self.assertEqual(mode,'extractive')
            self.assertEqual(len({i for n in notes['details'] for i in n['refs']}),60)
            with patch.object(analyst,'call',side_effect=ValueError('model unavailable')):
                with self.assertRaisesRegex(ValueError,'model unavailable'):
                    analyst.summarize(rows)
            with patch.object(analyst,'call',side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    analyst.summarize(rows)
            with patch.object(analyst,'call',side_effect=OutputLimit('length')):
                with self.assertRaises(OutputLimit):
                    analyst.summarize_profile(rows,'meeting')

    def test_single_oversized_row_is_preserved_without_overbudget_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            analyst=self.make(Path(tmp),500)
            rows=[dict(id='S1',speaker='A',text='uzun metin '*300)]
            with patch.object(analyst,'call') as call:
                notes,mode=analyst.summarize(rows)
            call.assert_not_called()
            self.assertEqual(mode,'extractive')
            self.assertEqual(notes['details'][0]['text'],rows[0]['text'].strip())

    def test_actual_length_response_is_not_cached_and_good_response_is_reused(self):
        import io
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            analyst=self.make(root)
            analyst.a.context=16384
            analyst.a.predict=2048
            analyst.model_digest='sha256:test'
            group=[dict(id='S1',speaker='A',text='Atlas')]
            truncated=dict(done_reason='length',message=dict(content='{"details":['),
                           prompt_eval_count=100,eval_count=2048)
            valid=dict(done_reason='stop',message=dict(content=json.dumps(extract(group))),
                       prompt_eval_count=100,eval_count=50)
            with patch('sonalore.summary.build_opener') as opener:
                opener.return_value.open.side_effect=[
                    io.BytesIO(json.dumps(truncated).encode()),
                    io.BytesIO(json.dumps(valid).encode())]
                with self.assertRaises(OutputLimit):
                    analyst.call(group,{'S1'})
                self.assertFalse(list((root/'cache').rglob('*.json')))
                result=analyst.call(group,{'S1'})
                self.assertEqual(result['details'][0]['refs'],['S1'])
                self.assertEqual(analyst.call(group,{'S1'}),result)
                self.assertEqual(opener.return_value.open.call_count,2)
                self.assertEqual(analyst.calls,2)
                self.assertEqual(analyst.output_tokens,2098)


    def test_question_reviews_all_groups_and_keeps_successful_answers(self):
        with tempfile.TemporaryDirectory() as tmp:
            analyst=self.make(Path(tmp),500)
            rows=[dict(id=f'S{i}',speaker='A',text='Atlas '*45) for i in range(4)]
            def fake(data,allowed,instruction):
                self.assertEqual(data['question'],'Atlas?')
                self.assertEqual(allowed,{r['id'] for r in data['evidence']})
                return {'details':[dict(text='Atlas bulundu',refs=list(allowed))]}
            with patch.object(analyst,'call',side_effect=fake) as call:
                answer=analyst.answer('Atlas?',rows)
            self.assertEqual(call.call_count,4)
            self.assertEqual(set(answer[0]['refs']),{'S0','S1','S2','S3'})
            self.assertEqual(analyst.answer_limited,0)

    def test_question_truncation_splits_and_discloses_remaining_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            analyst=self.make(Path(tmp))
            rows=self.rows()
            def fake(data,allowed,instruction):
                if len(allowed)>2 or 'S7' in allowed:
                    raise OutputLimit('length')
                return {'details':[dict(text=r['text'],refs=[r['id']]) for r in data['evidence']]}
            with patch.object(analyst,'call',side_effect=fake):
                answer=analyst.answer('Bölüm?',rows)
            self.assertEqual({r for item in answer for r in item['refs']},{f'S{i}' for i in range(7)})
            self.assertEqual(analyst.answer_limited,1)
            with patch.object(analyst,'call',side_effect=ValueError('model unavailable')):
                with self.assertRaisesRegex(ValueError,'model unavailable'):
                    analyst.answer('Bölüm?',rows)


    def test_summary_progress_tracks_real_source_rows_across_retries(self):
        with tempfile.TemporaryDirectory() as tmp:
            analyst=self.make(Path(tmp))
            def fake(group,allowed):
                if len(group)>2:
                    raise OutputLimit('length')
                return extract(group)
            with patch.object(analyst,'call',side_effect=fake), patch('sonalore.summary.stage') as stage:
                analyst.summarize(self.rows())
            pct=[call.args[1] for call in stage.call_args_list]
            self.assertEqual(pct[0],0)
            self.assertEqual(pct[-1],100)
            self.assertEqual(pct,sorted(pct))
            self.assertEqual(set(pct),{0,25,50,75,100})
            self.assertIsNone(analyst._evidence_progress)

    def test_cancel_after_successful_group_does_not_publish_partial_report(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            analyst=self.make(root,500)
            rows=[dict(id=f'S{i}',speaker='A',text='Atlas '*45) for i in range(4)]
            cancel=root/'cancel'
            def fake(group,allowed):
                cancel.touch()
                return extract(group)
            with patch.dict(os.environ,{'SONALORE_CANCEL_FILE':str(cancel)}), patch.object(analyst,'call',side_effect=fake) as call:
                with self.assertRaises(KeyboardInterrupt):
                    analyst.summarize(rows)
            self.assertEqual(call.call_count,1)
            self.assertIsNone(analyst._evidence_progress)

    def test_question_progress_includes_limited_group_without_fake_answer(self):
        with tempfile.TemporaryDirectory() as tmp:
            analyst=self.make(Path(tmp))
            def fake(data,allowed,instruction):
                if 'S7' in allowed:
                    raise OutputLimit('length')
                return {'details':[dict(text=r['text'],refs=[r['id']]) for r in data['evidence']]}
            with patch.object(analyst,'call',side_effect=fake),patch('sonalore.summary.stage') as stage:
                result=analyst.answer('Bölüm?',self.rows())
            pct=[call.args[1] for call in stage.call_args_list]
            self.assertEqual(pct,sorted(pct))
            self.assertEqual(pct[-1],100)
            self.assertEqual(analyst.answer_limited,1)
            self.assertEqual({r for n in result for r in n['refs']},{f'S{i}' for i in range(7)})


    def test_cancel_while_local_response_is_blocked_does_not_cache_partial_result(self):
        import os
        import io
        import json
        import threading
        import time
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            analyst=self.make(root)
            analyst.a.context=16384
            analyst.a.predict=2048
            analyst.model_digest='sha256:test'
            group=[dict(id='S1',speaker='A',text='Atlas')]
            cancel=root/'cancel'
            entered=threading.Event()
            release=threading.Event()
            returned=threading.Event()
            def blocked(*args,**kwargs):
                entered.set()
                release.wait(5)
                returned.set()
                return io.BytesIO(json.dumps(dict(done_reason='stop',
                    message=dict(content=json.dumps(extract(group))))).encode())
            def cancel_after_request():
                if entered.wait(3):
                    cancel.touch()
            trigger=threading.Thread(target=cancel_after_request,daemon=True)
            trigger.start()
            started=time.monotonic()
            try:
                with patch.dict(os.environ,{'SONALORE_CANCEL_FILE':str(cancel)}), \
                     patch('sonalore.summary.build_opener') as opener:
                    opener.return_value.open.side_effect=blocked
                    with self.assertRaises(KeyboardInterrupt):
                        analyst.call(group,{'S1'})
                    self.assertTrue(entered.is_set())
                    self.assertFalse(returned.is_set())
                    self.assertLess(time.monotonic()-started,3)
                    self.assertFalse(list((root/'cache').rglob('*.json')))
                    self.assertEqual(analyst.calls,0)
            finally:
                release.set()
                trigger.join(3)
                self.assertTrue(returned.wait(3))
            self.assertFalse(list((root/'cache').rglob('*.json')))

    def test_response_wait_propagates_errors(self):
        import os
        from sonalore.progress import wait_for_response
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'SONALORE_CANCEL_FILE':str(Path(tmp)/'cancel')}):
            self.assertEqual(wait_for_response(lambda:42),42)
            def broken():
                raise OSError('local connection failed')
            with self.assertRaisesRegex(OSError,'local connection failed'):
                wait_for_response(broken)


    def test_cancel_exits_cli_with_real_blocked_loopback_connection(self):
        import os
        import subprocess
        import sys
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        entered=threading.Event()
        release=threading.Event()
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path=='/health':
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b'ok')
                    return
                entered.set()
                release.wait(15)
                try:
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b'late response')
                except OSError:
                    pass
            def log_message(self,*args):
                pass
        with tempfile.TemporaryDirectory() as tmp:
            cancel=Path(tmp)/'cancel'
            server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            url=f'http://127.0.0.1:{server.server_port}'
            script=(
                "import sys; from urllib.request import build_opener,ProxyHandler; "
                "from sonalore.progress import wait_for_response; "
                "opener=build_opener(ProxyHandler({})); "
                "exec('def fetch():\\n with opener.open(sys.argv[1],timeout=20) as r: return r.read()'); "
                "exec('try:\\n wait_for_response(fetch)\\nexcept KeyboardInterrupt:\\n sys.exit(130)')"
            )
            child=None
            try:
                child=subprocess.Popen([sys.executable,'-c',script,url+'/blocked'],
                    env=dict(os.environ,SONALORE_CANCEL_FILE=str(cancel)),
                    stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                self.assertTrue(entered.wait(8),'CLI did not reach local server')
                cancel.touch()
                out,err=child.communicate(timeout=5)
                self.assertEqual(child.returncode,130,err.decode(errors='replace'))
                self.assertFalse(release.is_set())
                from urllib.request import build_opener,ProxyHandler
                with build_opener(ProxyHandler({})).open(url+'/health',timeout=3) as response:
                    self.assertEqual(response.read(),b'ok')
            finally:
                release.set()
                if child is not None and child.poll() is None:
                    child.kill()
                    child.communicate(timeout=5)
                server.shutdown()
                server.server_close()
                thread.join(3)

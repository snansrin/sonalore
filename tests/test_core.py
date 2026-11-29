import json
import io
import os
import subprocess
import tempfile
import unittest
import wave
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace
from sonalore.core import cached, cached_with_status, discover, group_words, key, normalize, save, tracks
from sonalore.summary import Analyst, valid_notes, extract, chunks
from sonalore.cli import main
from sonalore.report import recover_report, report_publish_lock, restore_report_revision, list_report_revisions, write_bundle
from sonalore.review import verify_playback_source

class Tests(unittest.TestCase):
    def test_report_history_preserves_previous_snapshot_outside_search(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root/'report'
            first = dict(rows=[dict(id='S1', start=0, end=1, speaker='A', text='Eski sürüm')])
            second = dict(rows=[dict(first['rows'][0], text='Güncel sürüm')])
            for data in (first, second):
                notes = extract(data['rows'])
                write_bundle(target, 'meeting', data, notes, 'extractive', notes)
            archived, = list((target/'.revisions').glob('*/transcript.json'))
            self.assertEqual(json.loads(archived.read_text(encoding='utf-8')), first)
            self.assertEqual(json.loads((target/'transcript.json').read_text(encoding='utf-8')), second)
            with patch('builtins.print') as output:
                self.assertEqual(main(['search', 'Eski', '--out', str(root)]), 0)
                output.assert_not_called()
            restore_report_revision(target, archived.parent.name)
            self.assertEqual(json.loads((target/'transcript.json').read_text(encoding='utf-8')), first)
            snapshots = [json.loads(path.read_text(encoding='utf-8'))
                         for path in (target/'.revisions').glob('*/transcript.json')]
            self.assertIn(second, snapshots)

    def test_report_history_identifies_incomplete_and_corrupt_versions(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)/'report'
            row = dict(id='S1', start=0, end=1, speaker='A', text='Eski')
            for text in ('Eski', 'Güncel'):
                data = dict(rows=[dict(row, text=text)])
                notes = extract(data['rows'])
                write_bundle(target, 'meeting', data, notes, 'extractive', notes)
            original = (target/'transcript.json').read_bytes()
            history = target/'.revisions'
            valid, = list_report_revisions(target)
            self.assertTrue(valid['complete'])
            self.assertEqual((valid['rows'], valid['mode']), (1, 'extractive'))
            incomplete = history/'incomplete'; incomplete.mkdir()
            (incomplete/'report.html').write_text('old', encoding='utf-8')
            (incomplete/'transcript.json').write_text('{', encoding='utf-8')
            entries = {item['name']:item for item in list_report_revisions(target)}
            self.assertFalse(entries['incomplete']['complete'])
            with self.assertRaises(ValueError):
                restore_report_revision(target, 'incomplete')
            self.assertEqual((target/'transcript.json').read_bytes(), original)
            (history/valid['name']/'notes.json').write_text('[]', encoding='utf-8')
            entries = {item['name']:item for item in list_report_revisions(target)}
            self.assertFalse(entries[valid['name']]['complete'])
            with self.assertRaises(ValueError):
                restore_report_revision(target, valid['name'])
            self.assertEqual((target/'transcript.json').read_bytes(), original)


    def test_revision_artifact_hashes_reject_tampering_and_allow_legacy(self):
        from sonalore.report import ARTIFACT_MANIFEST, verify_bundle_manifest
        with tempfile.TemporaryDirectory() as directory:
            target=Path(directory)/'report'
            row=dict(id='S1',start=0,end=1,speaker='A',text='Eski')
            for text in ('Eski','Güncel'):
                data=dict(rows=[dict(row,text=text)]); notes=extract(data['rows'])
                write_bundle(target,'meeting',data,notes,'extractive',notes)
                verify_bundle_manifest(target)
            valid,=list_report_revisions(target)
            snapshot=target/'.revisions'/valid['name']
            verify_bundle_manifest(snapshot)
            before=(target/'transcript.json').read_bytes()
            # A structurally valid HTML edit must not pass as an intact revision.
            with (snapshot/'report.html').open('a',encoding='utf-8') as stream:
                stream.write('tampered')
            self.assertFalse(list_report_revisions(target)[0]['complete'])
            with self.assertRaises(ValueError): restore_report_revision(target,valid['name'])
            self.assertEqual((target/'transcript.json').read_bytes(),before)
            # A known modern snapshot with a missing manifest is also rejected.
            (snapshot/ARTIFACT_MANIFEST).unlink()
            self.assertFalse(list_report_revisions(target)[0]['complete'])
            with self.assertRaises(ValueError): restore_report_revision(target,valid['name'])
            # Simulate a genuine legacy snapshot: full content, no manifest in its inventory.
            legacy=target/'.revisions'/'legacy'; legacy.mkdir()
            from sonalore.report import _CONTENT_FILES
            import shutil
            for name in _CONTENT_FILES: shutil.copy2(target/name,legacy/name)
            save(legacy/'pending.json',dict(version=1,present=list(_CONTENT_FILES)))
            self.assertTrue(next(x for x in list_report_revisions(target) if x['name']=='legacy')['complete'])
            restore_report_revision(target,'legacy')
            verify_bundle_manifest(target)

    def test_corrupt_recovery_snapshot_cannot_replace_active_report(self):
        from sonalore.report import ARTIFACT_MANIFEST, _BUNDLE_FILES
        import shutil
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            data = dict(rows=[dict(id='S1', start=0, end=1, speaker='A', text='Güncel')])
            notes = extract(data['rows'])
            write_bundle(target, 'meeting', data, notes, 'extractive', notes)
            before = {name: (target/name).read_bytes() for name in _BUNDLE_FILES}
            backup = target/'.report-backup-damaged'
            backup.mkdir()
            for name in _BUNDLE_FILES:
                shutil.copy2(target/name, backup/name)
            save(backup/'pending.json', {'version': 1, 'present': list(_BUNDLE_FILES)})
            (backup/'overview.md').write_text('damaged', encoding='utf-8')
            with self.assertRaises(ValueError):
                recover_report(target)
            self.assertTrue((backup/'pending.json').is_file())
            self.assertEqual(before, {name: (target/name).read_bytes() for name in _BUNDLE_FILES})

    def test_corrupt_active_report_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            data = dict(rows=[dict(id='S1', start=0, end=1, speaker='A', text='Güncel')])
            notes = extract(data['rows'])
            write_bundle(target, 'meeting', data, notes, 'extractive', notes)
            (target/'report.html').write_text('damaged', encoding='utf-8')
            original = (target/'transcript.json').read_bytes()
            with self.assertRaises(ValueError):
                write_bundle(target, 'meeting', data, notes, 'extractive', notes)
            self.assertEqual((target/'transcript.json').read_bytes(), original)
            self.assertEqual((target/'report.html').read_text(encoding='utf-8'), 'damaged')

    def test_recovers_interrupted_report_publication(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            backup = root/'.report-backup-test'
            backup.mkdir()
            (backup/'report.html').write_text('previous', encoding='utf-8')
            save(backup/'pending.json', {'version': 1, 'present': ['report.html']})
            (root/'report.html').write_text('partially published', encoding='utf-8')
            (root/'transcript.txt').write_text('new file', encoding='utf-8')
            self.assertTrue(recover_report(root))
            self.assertEqual((root/'report.html').read_text(encoding='utf-8'), 'previous')
            self.assertFalse((root/'transcript.txt').exists())
            self.assertFalse(recover_report(root))

    def test_notes_cache_includes_resolved_local_model_digest(self):
        with tempfile.TemporaryDirectory() as directory:
            args = SimpleNamespace(llm='local', report_language='Turkish', context=2048, predict=256)
            versions = iter(('first', 'first', 'second'))
            requests = []

            def respond(request, timeout):
                url = request if isinstance(request, str) else request.full_url
                if url.endswith('/show'):
                    data = {'model_info': {'general.architecture': 'qwen2'}}
                elif url.endswith('/tags'):
                    data = {'models': [{'name': 'local:latest', 'digest': next(versions)}]}
                else:
                    requests.append(url)
                    data = {'message': {'content': '{}'}}
                return io.BytesIO(json.dumps(data).encode())

            with patch('sonalore.summary.build_opener', return_value=SimpleNamespace(open=respond)):
                for _ in range(3):
                    Analyst(args, Path(directory)).call([], set())
            self.assertEqual(len(requests), 2)

    def test_export_source_clip_uses_selected_time_window(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root/'recording.wav'
            with wave.open(str(source), 'wb') as audio:
                audio.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
                audio.writeframes(b'\0\0'*16000 + b'\0\x40'*16000)
            metadata, destination = root/'transcript.json', root/'excerpt.flac'
            save(metadata, dict(source=str(source), rows=[dict(id='S1', start=1, end=1.25)]))
            self.assertEqual(main(['export-clip', str(metadata), 'S1', str(destination)]), 0)
            clip = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', str(destination),
                                            '-f', 's16le', '-'])
            self.assertEqual(len(clip), 8000)
            self.assertEqual(clip, b'\0\x40'*4000)

    def test_stale_transcript_draft_does_not_publish(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = {'rows': [{'id': 'S1', 'start': 0, 'end': 1, 'speaker': 'A', 'text': 'Yeni metin'}]}
            report = root/'transcript.json'
            draft = root/'transcript-edits.pending.json'
            save(report, data)
            save(draft, {'version': 1, 'base_revision': key({}), 'changes': {'S1': 'Eski düzenleme'}})
            self.assertEqual(main(['edit-transcript', str(root), str(draft),
                                   '--out', str(root/'out'), '--cache', str(root/'cache')]), 1)
            self.assertEqual(json.loads(report.read_text(encoding='utf-8')), data)
            self.assertTrue(draft.is_file())

    def test_cancel_normalization_retains_previous_target(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cancel = root/'cancel'
            target = root/'audio.wav'
            target.write_bytes(b'original')

            def wait_for_output(timeout=None):
                if timeout is not None:
                    cancel.touch()
                    raise subprocess.TimeoutExpired('ffmpeg', timeout)
                return None, b''

            with patch.dict(os.environ, {'SONALORE_CANCEL_FILE': str(cancel)}), \
                    patch('sonalore.core.subprocess.Popen') as popen:
                process = popen.return_value.__enter__.return_value
                process.communicate.side_effect = wait_for_output
                with self.assertRaises(KeyboardInterrupt):
                    normalize(root/'source.wav', target)
                process.kill.assert_called_once()
            self.assertEqual(target.read_bytes(), b'original')
            self.assertFalse(list(root.glob('.normalize-*')))

    def test_replaced_recording_is_rejected_before_playback(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)/'recording.wav'
            source.write_bytes(b'old')
            info = source.stat()
            signature = [info.st_size, info.st_mtime_ns, info.st_ino]
            verify_playback_source(source, signature)
            source.write_bytes(b'new recording')
            with self.assertRaises(ValueError):
                verify_playback_source(source, signature)

    def test_publish_failure_restores_old_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'transcript.txt').write_text('old', encoding='utf-8')
            data = {'rows': [{'id': 'S1', 'start': 0, 'end': 1, 'speaker': 'A', 'text': 'new'}]}
            replace = os.replace

            def fail_publish(source, destination):
                if destination == root/'transcript.vtt':
                    raise PermissionError('locked output')
                replace(source, destination)

            with patch('sonalore.report.os.replace', side_effect=fail_publish):
                with self.assertRaises(PermissionError):
                    notes = extract(data['rows'])
                    write_bundle(root, 'recording', data, notes, 'extractive', notes)
            self.assertEqual((root/'transcript.txt').read_text(encoding='utf-8'), 'old')
            self.assertEqual(sorted(p.name for p in root.iterdir()), ['.publish.lock', 'transcript.txt'])

    def test_report_publish_rejects_busy_lock_and_stale_revision(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            previous = dict(rows=[dict(id='S1', start=0, end=1, speaker='A', text='Güncel')])
            data = dict(rows=[dict(previous['rows'][0], text='Eski taslak')])
            save(root/'transcript.json', previous)
            notes = extract(data['rows'])
            with report_publish_lock(root):
                with self.assertRaisesRegex(ValueError, 'başka bir işlem'):
                    write_bundle(root, 'recording', data, notes, 'extractive', notes)
            with self.assertRaisesRegex(ValueError, 'işlem sırasında değişti'):
                write_bundle(root, 'recording', data, notes, 'extractive', notes,
                             expected_revision=key({}))
            self.assertEqual(json.loads((root/'transcript.json').read_text(encoding='utf-8')), previous)

    def test_failed_report_render_preserves_published_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'transcript.json').write_text('old', encoding='utf-8')
            data = {'rows': [{'start': 0, 'end': 1, 'speaker': 'A', 'text': 'new'}]}
            with patch('sonalore.report.render', side_effect=OSError('disk full')):
                with self.assertRaises(OSError):
                    write_bundle(root, 'recording', data, {}, 'extractive', {})
            self.assertEqual((root/'transcript.json').read_text(encoding='utf-8'), 'old')
            self.assertEqual(sorted(p.name for p in root.iterdir()), ['transcript.json'])

    def test_discover(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); (p/'a WAV.wav').touch(); (p/'b.mp4').touch(); (p/'list.txt').write_text('a WAV.wav\nb.mp4\n')
            self.assertEqual(len(discover([str(p)], [p/'list.txt'])),2)
            with self.assertRaises(ValueError): discover([str(p/'missing')])
    def test_cache(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(cached(Path(d),'x',[1],lambda:3),3)
            self.assertEqual(cached(Path(d),'x',[1],lambda:9),3)
            next((Path(d)/'x').glob('*.json')).write_text('{', encoding='utf-8')
            self.assertEqual(cached_with_status(Path(d),'x',[1],lambda:9),(9, False))
            self.assertEqual(cached_with_status(Path(d),'x',[1],lambda:3),(9, True))

    def test_speaker_assignment_with_overlap_and_out_of_order_words(self):
        words = [dict(start=start,end=start+1,text=text)
                 for start,text in [(0,'A'), (2,' B'), (1,' C'), (8,' D')]]
        turns = [dict(start=2,end=4,speaker='Z'), dict(start=0,end=3,speaker='A')]
        rows = group_words(words, turns)
        self.assertEqual([row['speaker'] for row in rows], ['A', 'UNKNOWN', 'A', 'UNKNOWN'])
        self.assertEqual(rows[1]['speaker_status'], 'overlap')
        self.assertEqual(rows[1]['speaker_candidates'], ['A', 'Z'])
    def test_zero_duration_word_does_not_abort_speaker_grouping(self):
        from sonalore.speaker_evidence import attribution
        # Whisper can emit punctuation or words with identical timestamps.
        words = [dict(start=1.0,end=1.0,text='Merhaba',probability=.8),
                 dict(start=1.0,end=1.0,text='!',probability=.9),
                 dict(start=1.1,end=1.5,text=' Dünya',probability=.7)]
        rows = group_words(words, [])
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['text'],'Merhaba! Dünya')
        self.assertEqual(rows[0]['speaker_status'],'unassigned')
        self.assertEqual(rows[0]['speaker_overlap'],0.0)
        self.assertAlmostEqual(rows[0]['confidence'],.8)
        # No measurable interval must never invent an assigned speaker.
        evidence=attribution(1.0,1.0,[dict(start=0,end=2,speaker='A')])
        self.assertEqual(evidence['speaker'],'UNKNOWN')
        self.assertEqual(evidence['speaker_overlap'],0.0)
        self.assertEqual(evidence['speaker_candidates'],[])

    def test_speakers(self):
        w=[dict(start=0,end=1,text=' Merhaba'),dict(start=1,end=2,text=' Selam')]
        t=[dict(start=0,end=1,speaker='A'),dict(start=1,end=2,speaker='B')]
        self.assertEqual([r['speaker'] for r in group_words(w,t)],['A','B'])
    def test_refs(self):
        n=valid_notes({'actions':[{'title':'x','text':'y','refs':['wrong']},{'text':'z','refs':['S1','wrong']}]},{'S1'})
        self.assertEqual(n['actions'][0]['refs'],['S1']); self.assertIsNone(n['actions'][0]['owner'])
    def test_chunk(self):
        self.assertEqual(len(list(chunks([{'text':'a'*400}]*3,500))),3)
    def test_real_ffmpeg_and_tracks(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); src=p/'src.wav'; dst=p/'norm.wav'
            with wave.open(str(src),'wb') as f:
                f.setparams((1,2,8000,0,'NONE','not compressed')); f.writeframes(b'\x01\x01'*8000)
            normalize(src,dst)
            with wave.open(str(dst),'rb') as f: self.assertEqual(f.getframerate(),16000)
            tracks(dst,[dict(start=.2,end=.5,speaker='A')],p/'tracks')
            with wave.open(str(p/'tracks/speaker-01.wav'),'rb') as f:
                self.assertEqual(f.getnframes(),16000); self.assertEqual(f.readframes(100),b'\0'*200)
    def test_identical_sources_in_different_folders_keep_separate_reports(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sources = [root/name/'meeting.wav' for name in ('first', 'second')]
            for source in sources:
                source.parent.mkdir()
                source.write_bytes(b'identical')
            result = dict(language='tr', duration=1, words=[], rows=[
                dict(start=0, end=1, speaker='UNKNOWN', text='Toplantı')
            ])
            with patch('sonalore.cli.normalize'), \
                    patch('sonalore.core.Engine.transcribe', return_value=result) as engine:
                args = ['run', *map(str, sources), '--out', str(root/'out'),
                        '--cache', str(root/'cache')]
                self.assertEqual(main(args), 0)
                engine.assert_called_once()
            reports = list((root/'out').glob('meeting-*/transcript.json'))
            self.assertEqual(len(reports), 2)
            self.assertEqual({json.loads(p.read_text(encoding='utf-8'))['source'] for p in reports},
                             {str(source.resolve()) for source in sources})
            identities={json.loads(p.read_text(encoding='utf-8'))['recording_id'] for p in reports}
            self.assertEqual(len(identities),2)
            with patch('sonalore.cli.normalize'), patch('sonalore.core.Engine.transcribe',return_value=result):
                self.assertEqual(main(args+['--quality','fast']),0)
            new_reports=list((root/'out').glob('meeting-*/transcript.json'))
            self.assertEqual(len(new_reports),4)
            self.assertEqual({json.loads(p.read_text(encoding='utf-8'))['recording_id'] for p in new_reports},identities)

    def test_batch_cached_pipeline(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            for name, sample in [('one.wav', b'\x01\x01'), ('two.wav', b'\x02\x02')]:
                with wave.open(str(p/name),'wb') as f:
                    f.setparams((1,2,8000,0,'NONE','not compressed')); f.writeframes(sample*8000)
            result={'language':'tr','duration':1,'words':[], 'rows':[dict(start=0,end=1,speaker='UNKNOWN',text='Proje yapılmalı')]}
            with patch('sonalore.core.Engine.transcribe',return_value=result) as model:
                args=['run',str(p/'one.wav'),str(p/'two.wav'),'--out',str(p/'out'),'--cache',str(p/'cache')]
                self.assertEqual(main(args),0); self.assertEqual(model.call_count,2)
                path=next((p/'out').glob('one-*/transcript.json'))
                self.assertFalse(json.loads(path.read_text(encoding='utf-8'))['analysis_metrics']['asr_cache_hit'])
                self.assertEqual(main(args),0); self.assertEqual(model.call_count,2)
                timing=json.loads(path.read_text(encoding='utf-8'))['analysis_metrics']
                self.assertTrue(timing['asr_cache_hit']); self.assertGreaterEqual(timing['asr_seconds'],0)
            batch=next((p/'out').glob('batch-*'))
            data=json.loads((batch/'batch-transcript.json').read_text())
            self.assertEqual([r['id'] for r in data['rows']],['F001-S00001','F002-S00001'])
            self.assertIn('F002-S00001',(batch/'report.html').read_text())

    def test_changed_source_during_normalization_is_not_cached(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'moving.wav'
            source.write_bytes(b'first')

            def normalize_changed(path, target, cleanup):
                path.write_bytes(b'changed source')

            with patch('sonalore.cli.normalize', side_effect=normalize_changed), \
                    patch('sonalore.core.Engine.transcribe') as transcribe:
                self.assertEqual(main(['run', str(source), '--out', str(root/'out'),
                                       '--cache', str(root/'cache')]), 1)
                transcribe.assert_not_called()
            self.assertFalse(list((root/'cache').rglob('*.json')))
            self.assertFalse(list((root/'out').rglob('report.html')))

    def test_doctor(self):
        with patch('sonalore.cli.shutil.which', side_effect=lambda name: name if name == 'ffmpeg' else None), \
                patch('sonalore.cli.package', return_value='1.2.0'), patch('builtins.print') as output:
            self.assertEqual(main(['doctor']), 0)
            output.assert_any_call('İSTEĞE BAĞLI EKSİK: FFplay · kaynaktan dinleme')
            output.assert_any_call('İSTEĞE BAĞLI EKSİK: FFprobe · medya bilgileri')
        with patch('sonalore.cli.shutil.which', return_value='/ffmpeg'), patch('sonalore.cli.package', return_value='1.2.0'):
            self.assertEqual(main(['doctor']), 0)
        with patch('sonalore.cli.shutil.which', return_value=None), patch('sonalore.cli.package', return_value='not-installed'):
            self.assertEqual(main(['doctor']), 1)

    def test_search_validation(self):
        self.assertEqual(main(['search', '']), 1)
        self.assertEqual(main(['search', 'x', '--limit', '0']), 1)

    def test_notes_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); src=p/'transcript.json'; src.write_text(json.dumps({'rows':[{'start':0,'end':1,'speaker':'A','text':'Proje yapılmalı <script>alert(1)</script>'}]}))
            self.assertEqual(main(['notes',str(src),'--out',str(p/'out')]),0)
            report=next((p/'out').rglob('report.html')).read_text(); self.assertNotIn('<script>',report); self.assertIn('S00001',report)
            self.assertEqual(main(['search','Proje','--out',str(p/'out')]),0)

if __name__=='__main__': unittest.main()

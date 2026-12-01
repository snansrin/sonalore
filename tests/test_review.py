import csv
import io
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from sonalore.core import load, save, group_words
from sonalore.speakers import samples, relabel, labeled
from sonalore.summary import Analyst
from sonalore.review import (
    bookmark_for, bookmarks, citation_sources, evidence_search, set_bookmark,
    set_task, task_states, task_id, tasks_csv, playback_command, playback_start, recording_playback_source,
)
from sonalore.cli import main

class ReviewTests(unittest.TestCase):
    def test_reviewed_samples_do_not_reuse_old_speaker_or_overlap(self):
        from sonalore.speakers import reviewed_samples
        from sonalore.corrections import speaker_corrected
        rows=[dict(id='S1',start=0,end=4,speaker='A',text='bir',speaker_status='assigned'),
              dict(id='S2',start=5,end=7,speaker='A',text='iki',speaker_status='assigned'),
              dict(id='S3',start=8,end=10,speaker='UNKNOWN',text='üç',speaker_status='overlap',speaker_overlap=.6)]
        data=speaker_corrected(dict(rows=rows),{'S1':'SPEAKER_MANUAL_01','S3':'A'})
        result=reviewed_samples(data['rows'])
        self.assertEqual([r['id'] for r in result['A']],['S2'])
        self.assertEqual([r['id'] for r in result['SPEAKER_MANUAL_01']],['S1'])
        self.assertEqual(rows[0]['speaker'],'A')

    def test_source_filter_uses_full_turkish_text_and_exact_speaker(self):
        from sonalore.review import filter_citation_ids
        citations={'S1':(dict(speaker='A',text='İş planı'),None),
                   'S2':(dict(speaker='B',text='İŞ PLANI'),None),
                   'S3':(dict(speaker='B',text='Sonuç'),None)}
        self.assertEqual(filter_citation_ids(citations,'iş PLANİ'),('S1','S2'))
        self.assertEqual(filter_citation_ids(citations,'iş','B'),('S2',))
        self.assertEqual(filter_citation_ids(citations,'S3'),('S3',))
        self.assertEqual(filter_citation_ids(citations,'olmayan'),())

    def test_explicit_playback_start_and_source_validation(self):
        self.assertEqual(playback_start('01:02'),62)
        self.assertEqual(playback_start('01:02:03'),3723)
        for invalid in ('-1:00','00:60','00:60:00','NaN','1.5',''):
            with self.assertRaises(ValueError):
                playback_start(invalid)
        with self.assertRaises(ValueError):
            playback_start('00:10',10)
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/'iki iz.wav'
            source.write_bytes(b'original')
            stat=source.stat()
            data=dict(source=str(source),audio_index=1,
                      source_signature=[stat.st_size,stat.st_mtime_ns,stat.st_ino])
            self.assertEqual(recording_playback_source(data),(source,1))
            source.write_bytes(b'replaced data')
            with self.assertRaises(ValueError):
                recording_playback_source(data)

    @unittest.skipUnless(__import__('os').environ.get('DISPLAY') or __import__('os').name=='nt','desktop display needed')
    def test_recording_panel_uses_verified_selected_media_and_explicit_time(self):
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root
        with tempfile.TemporaryDirectory() as d:
            home=Path(d)
            folder=home/'reports'/'record'; folder.mkdir(parents=True)
            (folder/'report.html').touch()
            source=home/'toplantı.wav'; source.write_bytes(b'original')
            stat=source.stat()
            data=dict(source=str(source),audio_index=1,duration=120,
                      source_signature=[stat.st_size,stat.st_mtime_ns,stat.st_ino],
                      rows=[dict(id='S1',start=0,end=1,speaker='A',text='Atlas')])
            save(folder/'transcript.json',data)
            root=create_root()
            try:
                app=Studio(root,home)
                app.refresh(select=folder)
                root.update()
                self.assertTrue(app.playback_available)
                self.assertFalse(app.playback_button.instate(['disabled']))
                root.geometry('820x580')
                root.update()
                app.show_report_search()
                root.update()
                self.assertTrue(app.report_search.winfo_ismapped())
                self.assertTrue(app.tabs.winfo_ismapped())
                self.assertFalse(app.playback_panel.winfo_ismapped())
                popup=app.open_recording_player()
                root.update()
                self.assertTrue(popup.winfo_ismapped())
                from tkinter import ttk
                transport=popup.winfo_children()[0].winfo_children()[1]
                play_button=next(w for w in transport.winfo_children() if isinstance(w,ttk.Button) and w.cget('text')=='Dinle')
                app.playback_start.set('00:00:42')
                with patch.object(app,'play') as play:
                    play_button.invoke()
                    play.assert_called_once_with(source,42,audio_index=1)
                source.write_bytes(b'changed source')
                with patch.object(app,'play') as play, patch('sonalore.desktop.messagebox.showinfo'):
                    play_button.invoke()
                    play.assert_not_called()
                app.filter.set('eşleşmeyen')
                root.update()
                self.assertFalse(app.playback_panel.winfo_ismapped())
                self.assertIsNone(app.playback_window)
                self.assertEqual(app.playback_start.get(),'00:00:00')
            finally:
                root.destroy()

    def test_tasks_csv_preserves_status_and_neutralizes_formula_cells(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            task = dict(text='  =1+1', owner='Ayşe, Deniz', due='2026-12-01', refs=['S00001'])
            project = dict(text='Göksu', refs=['S00002'])
            save(directory/'notes.json', dict(sections=dict(actions=[task], projects=[project])))
            set_task(directory, task, 'Tamamlandı')
            exported = tasks_csv(directory)
            self.assertTrue(exported.startswith('\ufeff'))
            rows = list(csv.reader(io.StringIO(exported[1:])))
            self.assertEqual(rows[1], ['Görev', "'  =1+1", 'Ayşe, Deniz', '2026-12-01',
                                       'Tamamlandı', 'S00001'])
            self.assertEqual(rows[2], ['Proje', 'Göksu', '', '', 'Açık', 'S00002'])

    def test_bookmark_survives_text_edits_and_rejects_different_timestamps(self):
        with tempfile.TemporaryDirectory() as d:
            directory = Path(d)
            row = dict(id='S00001', start=2, end=5, text='Atlaş')
            self.assertEqual(bookmarks(directory), {})
            set_bookmark(directory, row, '  Kararı doğrula  ')
            self.assertEqual(bookmark_for(bookmarks(directory), dict(row, text='Atlas')), 'Kararı doğrula')
            self.assertIsNone(bookmark_for(bookmarks(directory), dict(row, end=6)))
            set_bookmark(directory, row, None)
            self.assertEqual(bookmarks(directory), {})

    def test_batch_citations_keep_their_original_recording(self):
        data = dict(rows=[dict(id='F001-S00001', start=2, end=5),
                          dict(id='F002-S00001', start=2, end=5),
                          dict(id='F003-S00001', start=2, end=5)],
                    sources=[dict(prefix='F001-', source='bir.wav'),
                             dict(prefix='F002-', source='iki.wav')])
        targets = citation_sources(data)
        self.assertEqual(targets['F002-S00001'][1], 'iki.wav')
        self.assertEqual(targets['F001-S00001'][1], 'bir.wav')
        self.assertIsNone(targets['F003-S00001'][1])

    def test_search_skips_trashed_reports(self):
        import contextlib
        import io
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            save(root/'.trash'/'report-S'/'private'/'transcript.json',
                 {'rows': [dict(start=0, speaker='A', text='Atlas özel')]})
            save(root/'active'/'transcript.json',
                 {'rows': [dict(start=0, speaker='A', text='Atlas açık')]})
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(main(['search', 'Atlas', '--out', str(root)]), 0)
            self.assertIn('active', output.getvalue())
            self.assertNotIn('private', output.getvalue())

    def test_edit_keeps_batch_when_another_report_is_trashed(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            active = root/'active'
            save(active/'transcript.json', dict(rows=[
                dict(id='S00001', start=0, end=2, speaker='A', text='Atlaş')
            ]))
            batch = root/'batch-old'
            save(batch/'sources.json', [
                dict(source='active.wav', report=str(active/'report.html')),
                dict(source='archived.wav', report=str(root/'archived'/'report.html')),
            ])
            (batch/'report.html').write_text('original batch', encoding='utf-8')
            changes = root/'edits.json'
            save(changes, {'S00001': 'Atlas'})
            self.assertEqual(main(['edit-transcript', str(active), str(changes),
                                   '--out', str(root), '--cache', str(root/'cache')]), 0)
            self.assertEqual(load(active/'transcript.json')['rows'][0]['text'], 'Atlas')
            self.assertEqual((batch/'report.html').read_text(encoding='utf-8'), 'original batch')

    def test_samples(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); wav=p/'test.wav'
            with wave.open(str(wav),'wb') as f:
                f.setparams((1,2,16000,0,'NONE','not compressed')); f.writeframes(b'\x01\x00'*16000*12)
            turns=[dict(start=0,end=10,speaker='A'),dict(start=10,end=11,speaker='B')]
            index=samples(wav,turns,p)
            self.assertEqual(set(index),{'A','B'})
            with wave.open(str(p/'samples'/index['A'][0]['file']),'rb') as f: self.assertEqual(f.getnframes(),16000*8)
            self.assertEqual(load(p/'samples/index.json'),index)
    def test_names_roundtrip_and_report(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); data=dict(rows=[dict(id='S1',speaker='A',start=0,end=1,text='Atlas projesi yapılmalı',confidence=.4)])
            save(p/'transcript.json',data)
            analyst=Analyst(SimpleNamespace(llm=None,report_language='Turkish'),p/'cache')
            relabel(p,{'A':'Ayşe <örnek>'},analyst)
            self.assertEqual(load(p/'transcript.json')['rows'][0]['speaker_id'],'A')
            self.assertIn('Ayşe <örnek>',(p/'transcript.srt').read_text(encoding='utf-8'))
            html=(p/'report.html').read_text(encoding='utf-8'); self.assertIn('Ayşe &lt;örnek&gt;',html); self.assertNotIn('Ayşe <örnek>',html); self.assertIn('Dinleyerek kontrol edin',html)
            self.assertIn('Ayşe',(p/'summary.md').read_text(encoding='utf-8'))
            relabel(p,{'A':'Deniz'},analyst); self.assertEqual(load(p/'transcript.json')['rows'][0]['speaker'],'Deniz')
            relabel(p,{},analyst); self.assertEqual(load(p/'transcript.json')['rows'][0]['speaker'],'A')
    def test_tasks_and_retrieval(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); rows=[dict(id='A',speaker='Ayşe',text='Atlas projesi'),dict(id='B',speaker='Deniz',text='Bütçe')]
            self.assertEqual([r['id'] for r in evidence_search(rows,'Atlas')],['A'])
            n=dict(refs=['A'],text='Atlas');set_task(p,n,'Tamamlandı');self.assertEqual(task_states(p)[task_id(n)],'Tamamlandı')
            with self.assertRaises(ValueError): set_task(p,n,'wrong')
            path=p/'ses #1.wav';path.touch()
            with patch('sonalore.review.shutil.which',return_value='ffplay'):
                cmd=playback_command(path,3,5); self.assertEqual(cmd[-1],str(path.resolve()));self.assertIn('-protocol_whitelist',cmd);self.assertIn('-t',cmd)
                fast=playback_command(path,3,5,speed=1.5,volume=42)
                self.assertEqual(fast[fast.index('-af')+1],'atempo=1.5')
                self.assertEqual(fast[fast.index('-volume')+1],'42')
                self.assertEqual(fast[fast.index('-ss')+1],'3.0')
                self.assertEqual(fast[fast.index('-t')+1],'5.0')
                for speed in (0,float('nan'),3):
                    with self.assertRaises(ValueError): playback_command(path,speed=speed)
    def test_qa_and_confidence(self):
        rows=[dict(id='A',speaker='Ayşe',text='Atlas projesi')]
        analyst=Analyst(SimpleNamespace(llm='local',chunk_bytes=1000),Path('.'))
        with patch.object(analyst,'call',return_value={'details':[{'text':'Atlas','refs':['A']}]}) as call:
            self.assertEqual(analyst.answer('Atlas?',rows)[0]['refs'],['A']);self.assertEqual(call.call_args.args[1],{'A'})
        words=[dict(start=0,end=1,text=' test',probability=.4),dict(start=1,end=2,text=' evet',probability=.8)]
        self.assertAlmostEqual(group_words(words,[dict(start=0,end=2,speaker='A')])[0]['confidence'],.6)
    def test_ask_cli_extract(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); save(p/'t.json',dict(rows=[dict(id='S1',speaker='A',start=0,end=1,text='Atlas')])); (p/'q.txt').write_text('Atlas',encoding='utf-8')
            self.assertEqual(main(['ask-recording',str(p/'t.json'),str(p/'q.txt'),str(p/'a.json'),'--out',str(p/'out'),'--cache',str(p/'cache')]),0)
            self.assertEqual(load(p/'a.json')['rows'][0]['id'],'S1')

    def test_transcript_correction_roundtrip(self):
        from sonalore.corrections import corrected, preserve_corrections, revise
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            raw=dict(rows=[dict(id='S1',speaker='Ayşe',speaker_id='A',start=1,end=3,text='Atlaş projesi',confidence=.4)], words=[{'text':'Atlaş'}])
            save(p/'transcript.json',raw)
            save(p/'task-status.json',{'old':'Tamamlandı'})
            analyst=Analyst(SimpleNamespace(llm=None,report_language='Turkish'),p/'cache')
            with patch.object(analyst,'summarize',side_effect=ValueError('model error')):
                with self.assertRaises(ValueError): revise(p,{'S1':'Atlas projesi'},analyst)
            self.assertEqual(load(p/'transcript.json'),raw)
            result=revise(p,{'S1':'Atlas projesi'},analyst)
            r=result['rows'][0]
            self.assertEqual((r['id'],r['speaker'],r['start'],r['end']),('S1','Ayşe',1,3))
            self.assertEqual(r['original_text'],'Atlaş projesi'); self.assertTrue(r['edited'])
            self.assertEqual(result['words'],raw['words'])
            self.assertIn('Atlas projesi',(p/'transcript.srt').read_text(encoding='utf-8'))
            self.assertIn('Düzeltilmiş',(p/'report.html').read_text(encoding='utf-8'))
            self.assertIn('Atlas projesi',(p/'summary.md').read_text(encoding='utf-8'))
            self.assertEqual(load(p/'task-status.json'),{'old':'Tamamlandı'})
            self.assertEqual(preserve_corrections(p,raw)['rows'][0]['text'],'Atlas projesi')
            with self.assertRaises(ValueError): preserve_corrections(p,dict(rows=[dict(raw['rows'][0],start=2)]))
            self.assertFalse(revise(p,{'S1':'Atlaş projesi'},analyst)['rows'][0]['edited'])
            with self.assertRaises(ValueError): corrected(raw,{'S2':'wrong'})
            with self.assertRaises(ValueError): corrected(raw,{'S1':' '})

    @unittest.skipUnless(__import__('os').environ.get('DISPLAY') or __import__('os').name=='nt','desktop display needed')
    def test_transcript_editor_gui(self):
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); root=create_root()
            try:
                app=Studio(root,p)
                folder=p/'reports'/'record'; folder.mkdir(parents=True)
                data=dict(rows=[dict(id='S1',speaker='Ayşe',start=0,end=1,text='Atlaş',confidence=.4),dict(id='S2',speaker='Deniz',start=1,end=2,text='Merhaba',confidence=.9)])
                save(folder/'transcript.json',data)
                app.selected=folder
                from sonalore.core import key
                # Rebinding only affects the playback view, not the stored revision.
                with patch('sonalore.desktop.resolve_source',return_value=dict(data,source=str(p/'rebound.wav'))):
                    edit=app.timeline()
                root.update()
                self.assertEqual(edit.base_revision,key(data))
                self.assertEqual(edit.current,'S1')
                self.assertEqual(edit.waveform.interval,(0,1))
                edit.text.delete('1.0','end'); edit.text.insert('1.0','Atlas')
                edit.table.selection_set('S2'); edit.select()
                self.assertEqual(edit.pending,{'S1':'Atlas'})
                self.assertEqual(load(folder/'transcript-edits.pending.json')['changes'],{'S1':'Atlas'})
                self.assertEqual(load(folder/'transcript.json'),data)
                self.assertEqual(edit.waveform.interval,(1,2))
                edit.low.set(True); edit.refresh(); root.update()
                self.assertEqual(edit.table.get_children(),('S1',))
                with patch.object(app,'spawn') as spawn:
                    edit.apply()
                    spawn.assert_called_once()
                    self.assertIn('edit-transcript',spawn.call_args.args[0])
                self.assertEqual(load(folder/'transcript-edits.pending.json')['changes'],{'S1':'Atlas'})
                reopened=app.timeline(); root.update()
                self.assertEqual(reopened.pending,{'S1':'Atlas'})
                self.assertEqual(reopened.text.get('1.0','end-1c'),'Atlas')
                reopened.text.delete('1.0','end')
                reopened.text.insert('1.0','Atlas projesi')
                reopened.autosave()
                self.assertEqual(load(folder/'transcript-edits.pending.json')['changes'],{'S1':'Atlas projesi'})
                with patch('sonalore.transcript_editor.messagebox.askyesnocancel',return_value=True):
                    reopened.close()
                again=app.timeline(); root.update()
                self.assertEqual(again.pending,{'S1':'Atlas projesi'})
                with patch('sonalore.transcript_editor.messagebox.askyesnocancel',return_value=False):
                    again.close()
                self.assertFalse((folder/'transcript-edits.pending.json').exists())
                self.assertEqual(load(folder/'transcript.json'),data)
            finally: root.destroy()

    @unittest.skipUnless(__import__('os').environ.get('DISPLAY') or __import__('os').name=='nt','desktop display needed')
    def test_speaker_dialog_uses_current_source_not_stale_scores_or_clips(self):
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root
        from sonalore.corrections import speaker_corrected
        from tkinter import ttk
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp); root=create_root()
            try:
                app=Studio(root,home)
                folder=home/'reports'/'record'; folder.mkdir(parents=True)
                raw=dict(source=str(home/'source.wav'),rows=[
                    dict(id='S1',speaker='A',start=0,end=4,text='Bir',speaker_status='assigned'),
                    dict(id='S2',speaker='A',start=5,end=7,text='İki',speaker_status='assigned'),
                    dict(id='S3',speaker='B',start=8,end=10,text='Üç',speaker_status='assigned')],
                    voice_review={'pairs':[dict(first='A',second='B',similarity=.99,review=True)]})
                data=speaker_corrected(raw,{'S1':'B'})
                save(folder/'samples'/'index.json',{'A':[dict(file='old.wav',start=0,end=4)]})
                app.selected=folder
                with patch.object(app,'selected_data',return_value=data):
                    window=app.speaker_dialog()
                root.update()
                def children(w):
                    return [x for c in w.winfo_children() for x in [c,*children(c)]]
                widgets=children(window)
                labels=[w.cget('text') for w in widgets if isinstance(w,ttk.Label)]
                self.assertFalse(any('0.99' in label for label in labels))
                self.assertTrue(any('güncel etiketleri temsil etmez' in label for label in labels))
                buttons=[w for w in widgets if isinstance(w,ttk.Button)]
                self.assertFalse(any(w.cget('text')=='Örnek 1' for w in buttons))
                with patch.object(app,'play_source_sample') as play:
                    for w in buttons:
                        if w.cget('text').startswith('Güncel örnek '): w.invoke()
                    self.assertEqual({c.args[2]['id']:c.args[2]['speaker_id'] if 'speaker_id' in c.args[2] else c.args[2]['speaker'] for c in play.call_args_list},
                                     {'S1':'B','S2':'A','S3':'B'})
                window.destroy()
            finally: root.destroy()

    @unittest.skipUnless(__import__('os').environ.get('DISPLAY') or __import__('os').name=='nt','desktop display needed')
    def test_segment_speaker_draft_reopens_and_is_revision_scoped(self):
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp); root=create_root()
            try:
                app=Studio(root,home)
                folder=home/'reports'/'record'; folder.mkdir(parents=True)
                data=dict(rows=[dict(id='S1',speaker='A',start=0,end=1,text='Bir'),
                                dict(id='S2',speaker='A',start=1,end=2,text='İki')])
                save(folder/'transcript.json',data)
                app.selected=folder
                editor=app.timeline(); root.update()
                with patch('sonalore.transcript_editor.messagebox.askyesno',return_value=True):
                    editor.new_speaker()
                self.assertEqual(editor.speaker_pending,{'S1':'SPEAKER_MANUAL_01'})
                self.assertEqual(load(folder/'transcript-edits.pending.json')['version'],2)
                self.assertEqual(load(folder/'transcript.json'),data)
                with patch('sonalore.transcript_editor.messagebox.askyesnocancel',return_value=True):
                    editor.close()
                editor=app.timeline(); root.update()
                self.assertEqual(editor.current_label('S1'),'SPEAKER_MANUAL_01')
                self.assertEqual(editor.current_label('S2'),'A')
                with patch.object(app,'spawn') as spawn:
                    editor.apply()
                spawn.assert_called_once()
                self.assertEqual(load(folder/'transcript-edits.pending.json')['speaker_changes'],{'S1':'SPEAKER_MANUAL_01'})
            finally: root.destroy()

    @unittest.skipUnless(__import__('os').environ.get('DISPLAY') or __import__('os').name=='nt','desktop display needed')
    def test_summary_citation_opens_exact_editor_row_and_bookmark_can_be_found(self):
        from sonalore.desktop import Studio
        from sonalore.report import render
        from sonalore.ui_theme import create_root
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            source = home/'toplantı.wav'
            source.touch()
            directory = home/'reports'/'toplantı'
            rows = [dict(id='S00001', start=0, end=1, text='Merhaba', speaker='A'),
                    dict(id='S00002', start=4, end=6, text='Atlas projesi yapılmalı.', speaker='B')]
            save(directory/'transcript.json', dict(source=str(source), rows=rows))
            analyst = Analyst(SimpleNamespace(llm=None, report_language='Turkish'), home/'cache')
            notes, mode = analyst.summarize(rows)
            render(directory, 'Toplantı', rows, notes, mode, analyst.overview(notes))
            root = create_root()
            try:
                app = Studio(root, home)
                app.archive.selection_set(0)
                app.show_report()
                view = app.views['Tam özet']
                refs = view.tag_ranges('source:S00002')
                self.assertTrue(refs)
                with patch.object(app, 'open_citation') as open_citation:
                    picker = app.show_citations()
                    frame = picker.winfo_children()[0]
                    body = frame.winfo_children()[1]
                    items = body.winfo_children()[0]
                    self.assertIn('00:00:04', items.get(1))
                    items.selection_clear(0, 'end')
                    items.selection_set(1)
                    frame.winfo_children()[2].invoke()
                    open_citation.assert_called_once_with('S00002')
                app.tabs.select(1)
                view.see(refs[0])
                root.update()
                x, y, _, _ = view.bbox(refs[0])
                with patch.object(app, 'open_citation') as open_citation:
                    self.assertEqual(app.click_citation(SimpleNamespace(widget=view, x=x+1, y=y+1)), 'break')
                    open_citation.assert_called_once_with('S00002')
                with patch.object(app, 'play') as play:
                    editor = app.open_citation('S00002')
                    play.assert_called_once_with(str(source), 4, 2, audio_index=0)
                self.assertEqual(editor.current, 'S00002')
                with patch('sonalore.transcript_editor.simpledialog.askstring', return_value='Kontrol et'):
                    editor.edit_bookmark()
                editor.marked.set(True)
                editor.refresh()
                self.assertEqual(editor.table.get_children(), ('S00002',))
                editor.window.destroy()
                reopened = app.timeline(focus_id='S00002')
                self.assertEqual(reopened.bookmark_text.get(), 'Kontrol et')
                reopened.remove_bookmark()
                self.assertEqual(bookmarks(directory), {})
                reopened.window.destroy()
            finally:
                root.destroy()

import json
import os
import sys
import time
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sonalore.desktop import command, report_index, report_metadata
from sonalore.progress import stage
from sonalore.core import pcm_input
import wave

class DesktopTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name == 'nt', 'desktop display needed')
    def test_header_uses_only_original_quill_drawing_and_live_archive_state(self):
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root, BRAND_LIGHT, BRAND_DARK
        from sonalore.core import save
        with tempfile.TemporaryDirectory() as d:
            root = create_root()
            try:
                home = Path(d)
                app = Studio(root, home)
                root.update()
                self.assertLess(app.brand_logo_label.winfo_rootx(), app.brand_wordmark.winfo_rootx())
                self.assertEqual(app.navigation.rail.pack_info()['side'],'top')
                source = app.brand_source
                mask = [(x, y) for y in range(source.height()) for x in range(source.width())
                        if not source.transparency_get(x, y)
                        and source.get(x, y)[0] > source.get(x, y)[2] + 16
                        and source.get(x, y)[1] > source.get(x, y)[2] + 8]
                self.assertGreater(len(mask), 40)
                self.assertLess(len(mask), 500)
                for y in range(source.height()):
                    for x in range(source.width()):
                        self.assertEqual(app.brand_logo.transparency_get(x, y), (x,y) not in mask)
                x,y = mask[0]
                self.assertEqual(app.brand_logo.get(x,y),tuple(int(BRAND_LIGHT[i:i+2],16) for i in (1,3,5)))
                app.toggle_theme()
                self.assertEqual(app.brand_logo.get(x,y),tuple(int(BRAND_DARK[i:i+2],16) for i in (1,3,5)))
                self.assertEqual(app.archive_count.get(), '0 kayıt')
                self.assertTrue(all(b.instate(['disabled']) for b in app.review_buttons.values()))
                report=home/'reports'/'Toplantı'
                report.mkdir(parents=True)
                (report/'report.html').touch()
                save(report/'transcript.json',{'rows':[{'id':'S1','start':0,'end':1,'speaker':'A','text':'Deneme'}]})
                save(report/'notes.json',{'mode':'extractive','sections':{
                    'decisions':[{'text':'Karar','refs':['S1']}],
                    'actions':[{'text':'Görev','refs':['S1']}],
                }})
                app.refresh(select=report)
                root.update()
                self.assertTrue(app.candidate_strip.winfo_ismapped())
                self.assertEqual(app.decision_button.cget('text'),'1 karar adayı')
                self.assertEqual(app.task_summary_button.cget('text'),'1 görev adayı')
                self.assertEqual(app.archive_count.get(),'1 kayıt')
                self.assertEqual(app.inspector_count.get(),'1 kaynak bölümü')
                app.inspector_sources.selection_set(0)
                app.select_inspector_source()
                self.assertEqual(app.inspector_excerpt.get(),'Deneme')
                with patch.object(app,'open_citation') as opened:
                    app.open_inspector_source()
                    opened.assert_called_once_with('S1')
                self.assertTrue(all(not b.instate(['disabled']) for b in app.review_buttons.values()))
                app.filter.set('eşleşmeyen')
                root.update()
                self.assertFalse(app.candidate_strip.winfo_ismapped())
                self.assertEqual(app.archive_count.get(),'0 / 1')
                self.assertTrue(all(b.instate(['disabled']) for b in app.review_buttons.values()))
            finally:
                root.destroy()

    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name=='nt','desktop display needed')
    def test_source_inspector_filters_entire_record_and_resets_selection(self):
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root
        from sonalore.core import save
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            folder=home/'reports'/'Uzun toplantı'; folder.mkdir(parents=True)
            (folder/'report.html').touch()
            rows=[dict(id=f'S{i}',start=i,end=i+1,speaker='A' if i<160 else 'B',
                       text='İnceleme hedefi' if i==170 else 'Toplantı') for i in range(181)]
            save(folder/'transcript.json',dict(rows=rows))
            root=create_root()
            try:
                app=Studio(root,home); app.refresh(select=folder); root.update()
                self.assertEqual(app.inspector_range.get(),'1–80 / 181')
                app.turn_inspector_page(2)
                self.assertEqual(app.inspector_range.get(),'161–181 / 181')
                app.inspector_sources.selection_set(10)
                app.select_inspector_source()
                with patch.object(app,'open_citation') as open_source:
                    app.open_inspector_source()
                    open_source.assert_called_once_with('S170')
                app.inspector_query.set('inceleme HEDEFİ')
                app.inspector_speaker.set('B')
                app.filter_inspector()
                self.assertEqual(app.inspector_visible_ids,('S170',))
                self.assertTrue(app.inspector_open.instate(['disabled']))
                self.assertEqual(app.inspector_count.get(),'1 / 181 kaynak')
                app.inspector_speaker.set('A')
                app.filter_inspector()
                self.assertEqual(app.inspector_range.get(),'0 / 0')
                self.assertTrue(app.inspector_next.instate(['disabled']))
                app.filter.set('eşleşmeyen')
                root.update()
                self.assertEqual(app.inspector_query.get(),'')
                self.assertEqual(app.inspector_speaker.get(),'Tümü')
                self.assertEqual(app.inspector_visible_ids,())
            finally:
                root.destroy()

    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name=='nt','desktop display needed')
    def test_capture_recovery_keeps_marker_until_queue_persists(self):
        from sonalore.desktop import Studio
        from sonalore.record_window import open_capture_recovery
        from sonalore.recorder import CAPTURE_PENDING
        from sonalore.core import save
        from sonalore.ui_theme import create_root
        from tkinter import ttk
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            folder=home/'recordings'/'unfinished'; folder.mkdir(parents=True)
            path=folder/'toplanti.flac'
            subprocess.run(['ffmpeg','-nostdin','-v','error','-f','lavfi','-i','sine=duration=0.2',
                            '-c:a','flac',str(path)],check=True,capture_output=True)
            marker=folder/CAPTURE_PENDING
            save(marker,{'version':1,'filename':path.name})
            root=create_root()
            try:
                app=Studio(root,home)
                win=open_capture_recovery(app)
                root.update()
                body=win.winfo_children()[0]
                items=next(w for w in body.winfo_children() if isinstance(w,ttk.Treeview))
                items.selection_set('0'); root.update()
                actions=body.winfo_children()[-1]
                button=next(w for w in actions.winfo_children() if w.cget('text')=='Kuyruğa ekle')
                self.assertFalse(button.instate(['disabled']))
                with patch.object(app,'save_workspace',return_value=False) as persist:
                    button.invoke()
                    persist.assert_called_once()
                self.assertTrue(marker.exists())
                self.assertEqual(app.paths,[path.resolve()])
                button.invoke()
                self.assertFalse(marker.exists())
                self.assertEqual(app.paths,[path.resolve()])
                self.assertTrue(path.is_file())
                win.destroy()
            finally:
                root.destroy()

    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name=='nt','desktop display needed')
    def test_question_cancel_is_visible_and_cleans_temporary_files(self):
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            root=create_root()
            try:
                app=Studio(root,home)
                app.question_temp=tempfile.TemporaryDirectory()
                question_dir=Path(app.question_temp.name)
                app.answer_path=question_dir/'answer.json'
                script=(
                    "import os,time,sys; from pathlib import Path; "
                    "p=Path(os.environ['SONALORE_CANCEL_FILE']); "
                    "print('@progress 20 Kaynak inceleniyor',flush=True); "
                    "exec('while not p.exists(): time.sleep(.02)'); "
                    "print('@progress 50 Geciken ilerleme',flush=True); "
                    "time.sleep(.35); sys.exit(130)"
                )
                app.spawn([sys.executable,'-u','-c',script],home,'question')
                root.update()
                self.assertTrue(app.cancel_button.winfo_manager())
                app.cancel()
                self.assertTrue((Path(app.job.name)/'cancel').is_file())
                deadline=time.monotonic()+10
                while app.job and time.monotonic()<deadline:
                    root.update()
                    if app.job:
                        self.assertIn('İptal istendi',app.status.get())
                    time.sleep(.02)
                self.assertIsNone(app.job)
                self.assertEqual(app.status.get(),'İptal edildi')
                self.assertFalse(question_dir.exists())
                self.assertFalse(app.cancel_button.winfo_manager())
            finally:
                root.destroy()

    def test_report_header_uses_real_duration_and_batch_count(self):
        rows = [dict(end=8),dict(end=11)]
        self.assertEqual(report_metadata(dict(rows=rows,duration=80), {'mode':'ollama'}),
                         '00:01:20 · 2 konuşma bölümü · Yerel özet')
        self.assertEqual(report_metadata(dict(rows=rows), {}),
                         '00:00:11 · 2 konuşma bölümü')
        self.assertEqual(report_metadata(dict(rows=rows,sources=[{},{}]), {'mode':'extractive'}, True),
                         '2 kayıt · 2 konuşma bölümü · Alıntı notları')

    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name == 'nt', 'desktop display needed')
    def test_report_history_disables_incomplete_restore(self):
        import tkinter as tk
        from tkinter import ttk
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root
        from sonalore.report import write_bundle
        from sonalore.summary import extract
        with tempfile.TemporaryDirectory() as d:
            home=Path(d).resolve()
            p=home/'reports'/'history'
            for text in ('Eski', 'Güncel'):
                data=dict(rows=[dict(id='S1', start=0, end=1, speaker='A', text=text)])
                notes=extract(data['rows'])
                write_bundle(p,'history',data,notes,'extractive',notes)
            bad=p/'.revisions'/'zz-incomplete'; bad.mkdir()
            (bad/'report.html').write_text('incomplete',encoding='utf-8')
            root=create_root()
            try:
                app=Studio(root,home); app.selected=p
                window=app.show_report_history(); root.update()
                frame,=window.winfo_children()
                items=next(w for w in frame.winfo_children() if isinstance(w,tk.Listbox))
                controls=next(w for w in frame.winfo_children() if isinstance(w,ttk.Frame))
                restore=next(w for w in controls.winfo_children() if w.cget('text')=='Bu sürümü geri yükle')
                self.assertTrue(restore.instate(['disabled']))
                items.selection_clear(0,'end'); items.selection_set(1)
                items.event_generate('<<ListboxSelect>>'); root.update()
                self.assertFalse(restore.instate(['disabled']))
            finally: root.destroy()


    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name == 'nt', 'desktop display needed')
    def test_small_settings_scroll_and_full_title(self):
        import tkinter as tk
        from tkinter import ttk
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root
        with tempfile.TemporaryDirectory() as d:
            root=create_root()
            try:
                app=Studio(root,Path(d))
                root.geometry('820x580')
                root.update()
                app.toggle_advanced()
                app.settings_window.geometry('380x210')
                root.update()
                canvas=app.settings_canvas
                last=next(w for w in app.advanced.winfo_children()
                          if isinstance(w,ttk.Combobox) and w.cget('textvariable')==str(app.speaker_count))
                self.assertGreater(canvas.bbox('all')[3],canvas.winfo_height())
                canvas.yview_moveto(0)
                root.update()
                last.event_generate('<FocusIn>')
                root.update()
                self.assertGreater(canvas.yview()[0],0)
                app.toggle_advanced()
                title='Çok uzun toplantı kaydı başlığı ' * 8
                app.title.set(title)
                root.update()
                self.assertGreater(app.title_label.winfo_pixels(str(app.title_label.cget('wraplength'))),20)
                self.assertEqual(int(str(app.title_label.cget('height'))),2)
                self.assertEqual(str(app.title_label.cget('takefocus')),'1')
                with patch('sonalore.desktop.messagebox.showinfo') as info:
                    app.show_full_title()
                    self.assertEqual(info.call_args.args[1],title)
                self.assertTrue(app.report_button.winfo_ismapped())
            finally:
                root.destroy()


    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name == 'nt', 'desktop display needed')
    def test_audio_track_picker_and_queue_profile(self):
        import time
        from tkinter import ttk
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root
        from sonalore.workspace import read_workspace
        with tempfile.TemporaryDirectory() as d:
            home=Path(d); source=home/'source.wav'; source.write_bytes(b'fixture')
            root=create_root()
            try:
                app=Studio(root,home); app.add([source]); app.diarize.set(False)
                clock=dict(tracks=[dict(ordinal=0,default=False,language='tur',codec='pcm',channels=1),
                                   dict(ordinal=1,default=True,language='eng',codec='pcm',channels=2)])
                with patch('sonalore.desktop.probe_media',return_value=clock):
                    win=app.choose_audio_track()
                    root.update()
                    frame,=win.winfo_children()
                    choice=next(w for w in frame.winfo_children() if isinstance(w,ttk.Combobox))
                    end=time.monotonic()+3
                    while choice.instate(['disabled']) and time.monotonic()<end:
                        root.update(); time.sleep(.02)
                    self.assertFalse(choice.instate(['disabled']))
                    choice.current(1)
                    controls=next(w for w in frame.winfo_children() if isinstance(w,ttk.Frame))
                    confirm=next(w for w in controls.winfo_children() if w.cget('text')=='Bu izi kullan')
                    confirm.invoke(); root.update()
                self.assertEqual(app.audio_tracks[source.resolve()]['index'],1)
                self.assertEqual(read_workspace(home)['audio_tracks'][source.resolve()]['index'],1)
                with patch.object(app,'spawn') as spawn:
                    app.start()
                    args=spawn.call_args.args[0]
                    self.assertEqual(args[args.index('--audio-index')+1],'1')
                source.write_bytes(b'changed')
                with patch.object(app,'spawn') as spawn, patch('sonalore.desktop.messagebox.showinfo'):
                    app.start(); spawn.assert_not_called()
            finally:
                root.destroy()

    def test_pcm_input(self):
        try:
            import numpy
        except ImportError:
            self.skipTest("Optional ASR dependency numpy")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "ses.wav"
            with wave.open(str(p), "wb") as f:
                f.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                f.writeframes(b"\x00\x00\x00\x40\x00\x80")
            self.assertEqual(pcm_input(p).tolist(), [0.0, 0.5, -1.0])
    def test_command(self):
        p = Path('kayıt #1 (1).m4a').resolve()
        args = command([p], 'small', 'tr', 'cpu', 'qwen2.5:7b', True, True)
        self.assertIn(str(p), args)
        self.assertIn('--speaker-tracks', args)
        counted=command([p],'small','tr','cpu',auto_diarize=True,speakers=3)
        self.assertEqual(counted[counted.index('--speakers')+1],'3')
        self.assertIn('--auto-diarize',counted)
        selected=command([p],'small','tr','cpu',audio_index=1)
        self.assertEqual(selected[selected.index('--audio-index')+1],'1')
        self.assertIn('--adaptive-cleanup',command([p],'small','tr','cpu',adaptive_cleanup=True))
        self.assertIn('--cleanup',command([p],'small','tr','cpu',cleanup=True))
        self.assertIn('qwen2.5:7b', args)
        self.assertNotIn('--speaker-tracks', command([p], 'small', 'tr', 'cpu', tracks=True))

    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name == 'nt', 'desktop display needed')
    def test_project_profile_can_be_saved_and_applied_to_analysis(self):
        import tkinter as tk
        from tkinter import ttk
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root
        from sonalore.workspace import read_workspace
        with tempfile.TemporaryDirectory() as d:
            home = Path(d).resolve()
            root = create_root()
            try:
                app = Studio(root, home)
                app.add([home/'kayit.wav'])
                app.diarize.set(False)
                app.toggle_advanced()
                self.assertIn('Terim profilleri', app.vocabulary_button.cget('text'))
                window = app.open_vocabulary_profiles()
                frame, = window.winfo_children()
                combo = next(w for w in frame.winfo_children() if isinstance(w, ttk.Combobox))
                terms = next(w for w in frame.winfo_children() if isinstance(w, tk.Text))
                footer = frame.winfo_children()[-1]
                combo.set('Saha')
                terms.insert('1.0', 'Göksu\nDikmen')
                footer.winfo_children()[0].invoke()
                footer.winfo_children()[1].invoke()
                self.assertEqual(read_workspace(home)['settings']['vocabulary'], 'Göksu, Dikmen')
                with patch.object(app, 'spawn') as spawn:
                    app.start()
                    args = spawn.call_args.args[0]
                self.assertEqual(args[args.index('--vocabulary')+1], 'Göksu, Dikmen')
            finally:
                root.destroy()
    def test_display_language_codes(self):
        from sonalore.help_guide import LANGUAGES, QUALITIES
        for label, code in LANGUAGES.items():
            self.assertEqual(label, label.upper())
            for quality, expected in QUALITIES.items():
                args = command(['test.wav'], 'small', label, 'cpu', quality=quality)
                self.assertEqual(args[args.index('--language')+1], code)
                self.assertEqual(args[args.index('--quality')+1], expected)

    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name == 'nt', 'desktop display needed')
    def test_help_window(self):
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root
        with tempfile.TemporaryDirectory() as d:
            root = create_root()
            try:
                app = Studio(root, Path(d)); root.update()
                self.assertEqual(app.language.get(), 'TÜRKÇE (TR)')
                self.assertEqual(app.quality.get(), 'Standart')
                self.assertEqual(app.brand_logo.width(), 32)
                self.assertTrue(app.diarize.get())
                self.assertTrue(app.cleanup.get())
                app.help_button.invoke(); root.update()
                window = app.help_window
                self.assertTrue(window.winfo_ismapped())
                self.assertIs(app.show_help(), window)
                body = app.help_text.get('1.0', 'end')
                for term in ('Ollama', 'Konuşmacı kurulumu', 'Çevrimdışı ASR', 'CUDA', 'Özel kelimeler', 'Standart'):
                    self.assertIn(term, body)
                self.assertEqual(app.help_text.cget('state'), 'disabled')
                window.destroy(); root.update()
                app.toggle_theme(); app.show_help(); root.update()
                self.assertEqual(app.help_text.cget('bg'), '#17212b')
                self.assertIsNone(app.job)
            finally: root.destroy()

    @unittest.skipUnless(os.name == 'nt', 'Windows shell identity only')
    def test_windows_application_identity(self):
        import ctypes
        from ctypes import wintypes
        from sonalore.ui_theme import APP_ID, APP_ICON, create_root
        self.assertTrue(APP_ICON.is_file())
        root = create_root()
        try:
            root.update()
            shell = ctypes.windll.shell32
            getter = shell.GetCurrentProcessExplicitAppUserModelID
            getter.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
            getter.restype = ctypes.c_long
            value = ctypes.c_void_p()
            self.assertEqual(getter(ctypes.byref(value)), 0)
            try:
                self.assertEqual(ctypes.wstring_at(value), APP_ID)
            finally:
                free = ctypes.windll.ole32.CoTaskMemFree
                free.argtypes = [ctypes.c_void_p]; free.restype = None
                free(value)
            user = ctypes.windll.user32
            ancestor = user.GetAncestor
            ancestor.argtypes = [wintypes.HWND, wintypes.UINT]
            ancestor.restype = wintypes.HWND
            hwnd = ancestor(root.winfo_id(), 2)
            self.assertTrue(hwnd)
            send = user.SendMessageW
            send.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            send.restype = ctypes.c_ssize_t
            self.assertEqual(set(root._sonalore_native_icons), {0, 1})
            for kind, (handle, _) in root._sonalore_native_icons.items():
                self.assertEqual(send(hwnd, 0x007F, kind, 0), handle, 'Window must expose SonaLore ICO, not a generic icon')
        finally:
            root.destroy()

    def test_index(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); p = root/'reports'/'test'; p.mkdir(parents=True)
            self.assertEqual(report_index(root), [])
            (p/'report.html').touch(); self.assertEqual(report_index(root), [p])
    def test_cancel(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {'SONALORE_CANCEL_FILE': str(Path(d)/'cancel')}):
            stage('test'); (Path(d)/'cancel').touch()
            with self.assertRaises(KeyboardInterrupt): stage('test')
    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name == 'nt', 'desktop display needed')
    def test_window(self):
        import tkinter as tk
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root
        with tempfile.TemporaryDirectory() as d:
            root=create_root()
            try:
                app=Studio(root, Path(d)); root.update(); self.assertEqual(len(app.views),4)
                app.add([Path(d)/'a.wav']); self.assertEqual(len(app.paths),1)
                app.replace('Transkript','Merhaba dünya'); self.assertIn('Merhaba',app.views['Transkript'].get('1.0','end'))
            finally: root.destroy()

    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name == 'nt', 'desktop display needed')
    def test_desktop_workflow(self):
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            root = create_root()
            try:
                app = Studio(root, home); root.update()
                self.assertGreater(app.views['Tek bakışta'].winfo_width(), 100)
                self.assertFalse(app.advanced.winfo_ismapped())
                self.assertFalse(app.cancel_button.winfo_ismapped())
                self.assertEqual(app.start_button.cget('text'),'Dosya seç')
                with patch.object(app,'add_files') as choose:
                    app.start_button.invoke(); choose.assert_called_once()
                self.assertIn('Standart',app.setting_hint.get())
                from tkinter import ttk
                self.assertIsInstance(app.start_button,ttk.Button)
                self.assertTrue(any('rounded' in e for e in app.motion_buttons.style.element_names()))
                app.quality.set('Hassas'); self.assertIn('Hassas',app.setting_hint.get())
                app.quality.set('Standart')
                app.motion.set(False)
                app.start_button.event_generate('<Enter>'); root.update()
                self.assertEqual(app.start_button.motion_step,6)
                self.assertEqual(app.start_button.cget('style'),'Sona016.TButton')
                app.start_button.event_generate('<Leave>'); root.update()
                self.assertEqual(app.start_button.motion_step,0)
                self.assertEqual(app.start_button.cget('style'),'Sona010.TButton')
                app.motion.set(True)
                app.start_button.event_generate('<Enter>'); root.update()
                self.assertGreater(app.start_button.motion_step,0)
                self.assertLess(app.start_button.motion_step,6)
                deadline=time.monotonic()+1
                while app.start_button.motion_step<6 and time.monotonic()<deadline:
                    root.update(); time.sleep(.015)
                self.assertEqual(app.start_button.motion_step,6)
                app.start_button.event_generate('<Leave>'); root.update()
                app.toggle_theme(); root.update()
                self.assertTrue(app.start_button.cget('style').startswith('Sona11'))
                app.toggle_theme(); root.update()
                root.geometry('820x580')
                root.update()
                report_height = app.tabs.winfo_height()
                app.toggle_advanced(); root.update()
                self.assertTrue(app.advanced.winfo_ismapped())
                self.assertTrue(app.tabs.winfo_ismapped())
                self.assertEqual(app.tabs.winfo_height(), report_height)
                app.toggle_advanced(); root.update(); self.assertFalse(app.advanced.winfo_ismapped())
                app.add([home/'kayıt #1 (1).m4a', home/'ikinci.wav']); app.add([home/'ikinci.wav'])
                self.assertEqual(len(app.paths), 2)
                self.assertEqual(app.queue_hint.get(),'2 öğe analize hazır')
                self.assertEqual(app.start_button.cget('text'),'Analizi başlat')
                with patch.object(app,'start') as start:
                    app.start_button.invoke(); start.assert_called_once()
                app.files.selection_set(1); app.remove(); self.assertEqual(len(app.paths), 1)
                self.assertEqual(app.queue_hint.get(),'1 öğe analize hazır')
                # Actual child process, synthetic transcript only. No model download or user data.
                sample = Path(__file__).resolve().parents[1] / 'examples' / 'transcript.json'
                app.spawn([sys.executable, '-u', '-m', 'sonalore', 'notes', str(sample), '--out', str(home/'reports'), '--cache', str(home/'cache')], cwd=sample.parent.parent, kind='analysis')
                deadline = time.monotonic() + 20
                while app.job and time.monotonic() < deadline:
                    root.update(); time.sleep(.02)
                self.assertIsNone(app.job, 'Desktop worker did not finish')
                self.assertEqual(app.status.get(), 'Tamamlandı')
                self.assertEqual(len(app.reports), 1)
                self.assertIsNotNone(app.selected)
                self.assertIn('konuşma bölümü', app.report_meta.get())
                destination = home/'export.html'
                with patch('sonalore.desktop.filedialog.asksaveasfilename', return_value=str(destination)):
                    app.export_report('report.html')
                self.assertEqual(destination.read_text(encoding='utf-8'),
                                 (app.selected/'report.html').read_text(encoding='utf-8'))
                app.tabs.select(2); app.find.set('Atlas'); app.search_text(); root.update()
                self.assertTrue(app.views['Transkript'].tag_ranges('match'))
                self.assertFalse(app.report_search.winfo_ismapped())
                app.show_report_search()
                root.update()
                self.assertTrue(app.report_search.winfo_ismapped())
                app.copy_text(); self.assertIn('Atlas', root.clipboard_get())
                original = app.selected
                app.toggle_sidebar(); root.update()
                self.assertFalse(app.sidebar.winfo_ismapped())
                self.assertTrue(app.tabs.winfo_ismapped())
                app.toggle_sidebar(); root.update()
                self.assertTrue(app.sidebar.winfo_ismapped())
                self.assertEqual(app.archive_path(), original)
                with patch('sonalore.desktop.simpledialog.askstring', return_value='Atlas ekip toplantısı'):
                    app.rename_button.invoke()
                self.assertEqual(app.title.get(), 'Atlas ekip toplantısı')
                with patch('sonalore.desktop.report_index') as scan, \
                        patch('sonalore.desktop.archive_title') as read_title, \
                        patch.object(app, 'show_report') as reload:
                    app.filter.set('EKİP')
                    scan.assert_not_called()
                    read_title.assert_not_called()
                    reload.assert_not_called()
                self.assertEqual(app.reports, [original])
                with patch('sonalore.desktop.messagebox.askyesno', side_effect=[False, True]):
                    app.remove_button.invoke()
                    self.assertEqual(app.selected, original)
                    app.remove_button.invoke()
                self.assertFalse(original.exists())
                self.assertIsNone(app.selected)
                app.trash_button.invoke()
                self.assertEqual(app.report_meta.get(), '')
                self.assertEqual(app.archive.get(0), 'Atlas ekip toplantısı')
                app.archive.selection_set(0); app.show_report()
                app.remove_button.invoke()
                self.assertEqual(app.selected, original)
                self.assertEqual(app.title.get(), 'Atlas ekip toplantısı')
                self.assertTrue((original/'report.html').exists())
            finally:
                root.destroy()


    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name == 'nt', 'desktop display needed')
    def test_workspace_reopens_queue_and_preferences(self):
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root
        from sonalore.core import load
        with tempfile.TemporaryDirectory() as d:
            home=Path(d).resolve(); path=home/'kayıt.wav'; path.touch()
            root=create_root()
            try:
                app=Studio(root,home); root.update()
                app.add([path]); app.language.set('İNGİLİZCE (EN)')
                app.quality.set('Hassas'); app.token.set('never-save-this')
                app.toggle_theme(); self.assertTrue(app.save_workspace())
                state=load(home/'workspace.json')
                self.assertNotIn('never-save-this',str(state))
            finally: root.destroy()
            root=create_root()
            try:
                app=Studio(root,home); root.update()
                self.assertEqual(app.paths,[path])
                self.assertEqual(app.language.get(),'İNGİLİZCE (EN)')
                self.assertEqual(app.quality.get(),'Hassas')
                self.assertTrue(app.dark)
                self.assertEqual(app.token.get(),'')
                self.assertEqual(app.start_button.cget('text'),'Analizi başlat')
                with patch.object(app,'spawn') as spawn, patch('sonalore.desktop.open_speakers.ready',return_value=False), patch('sonalore.desktop.messagebox.askyesno',return_value=True):
                    app.start(); spawn.assert_called_once()
                    self.assertEqual(spawn.call_args.kwargs['kind'],'speaker-model')
                    self.assertTrue(app.resume_speaker_analysis)
                with patch.object(app,'spawn') as spawn, patch('sonalore.desktop.open_speakers.ready',return_value=True):
                    app.start(); spawn.assert_called_once()
                    self.assertEqual(spawn.call_args.kwargs['kind'],'analysis')
                second=home/'yeni.wav'; second.touch(); app.add([second])
                app.complete_queue()
                self.assertEqual(app.paths,[second])
                self.assertEqual(load(home/'workspace.json')['paths'],[str(second)])
            finally: root.destroy()

    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name == 'nt', 'desktop display needed')
    def test_partial_queue_with_real_child_and_selected_retry(self):
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root
        from sonalore.workspace import read_workspace
        with tempfile.TemporaryDirectory() as d:
            home = Path(d).resolve()
            folder = home/'medya'; folder.mkdir()
            good, bad, missing = folder/'iyi.wav', folder/'bozuk.wav', home/'kayip.wav'
            with wave.open(str(good), 'wb') as out:
                out.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
                out.writeframes(b'\0\0'*16000)
            bad.write_text('broken', encoding='utf-8')
            script = (
                'import sys; from unittest.mock import patch; from sonalore.cli import main; '
                'result=dict(rows=[dict(start=0,end=1,speaker="UNKNOWN",text="Atlas")],words=[]); '
                'mock=patch("sonalore.core.Engine.transcribe",return_value=result); mock.start(); '
                'sys.exit(main(sys.argv[1:]))'
            )
            root = create_root()
            try:
                app = Studio(root, home)
                app.add([folder, missing])
                app.model.set('small')
                app.cleanup.set(False)
                app.diarize.set(False)
                spawn = app.spawn

                def stub_model(args, cwd, kind):
                    spawn([sys.executable, '-u', '-c', script, *args[4:],
                           '--out', str(home/'reports'), '--cache', str(home/'cache')],
                          cwd=Path(__file__).resolve().parents[1], kind=kind)

                with patch.object(app, 'spawn', side_effect=stub_model):
                    app.start()
                    deadline = time.monotonic()+10
                    while app.job and time.monotonic()<deadline:
                        root.update(); time.sleep(.02)
                    self.assertIsNone(app.job)
                self.assertEqual(set(app.paths), {bad, missing})
                self.assertEqual(read_workspace(home)['failed'], {bad, missing})
                self.assertIn('1 kayıt arşive eklendi', app.status.get())
                self.assertEqual(len(app.reports), 1)
                self.assertIn('Hata · bozuk.wav', app.files.get(0, 'end'))
                app.files.selection_set(app.paths.index(bad))
                app.update_queue_hint()
                self.assertEqual(app.queue_selected.cget('text'), 'Yeniden dene')
                bad.write_bytes(good.read_bytes())
                with patch.object(app, 'spawn', side_effect=stub_model) as run:
                    app.queue_selected.invoke()
                    args = run.call_args.args[0]
                    self.assertIn(str(bad), args)
                    self.assertNotIn(str(good), args)
                    self.assertNotIn(str(missing), args)
                    deadline = time.monotonic()+10
                    while app.job and time.monotonic()<deadline:
                        root.update(); time.sleep(.02)
                    self.assertIsNone(app.job)
                self.assertEqual(app.paths, [missing])
                self.assertEqual(read_workspace(home)['failed'], {missing})
                self.assertEqual(len(app.reports), 2)
            finally:
                root.destroy()

    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name == 'nt', 'desktop display needed')
    def test_queue_keeps_unfinished_items_after_cancel(self):
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root
        from sonalore.workspace import read_workspace
        with tempfile.TemporaryDirectory() as d:
            home = Path(d).resolve()
            done, waiting = home/'done.wav', home/'waiting.wav'
            root = create_root()
            try:
                app = Studio(root, home)
                app.add([done, waiting])
                app.active_paths = (done, waiting)
                app.job = tempfile.TemporaryDirectory()
                app.kind = 'analysis'
                app.job_args = ['--studio-queue']
                app.speaker_warning = False
                app.events.put(('line', '@queue '+json.dumps(dict(event='done', path=str(done)))))
                app.events.put(('done', 130))
                deadline = time.monotonic()+4
                while app.job and time.monotonic()<deadline:
                    root.update(); time.sleep(.02)
                self.assertIsNone(app.job)
                self.assertEqual(app.paths, [waiting])
                self.assertEqual(read_workspace(home)['paths'], [waiting])
                self.assertIn('İptal edildi', app.status.get())
            finally: root.destroy()

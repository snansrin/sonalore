import os
import gc
import threading
import queue
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk
from types import SimpleNamespace
from unittest.mock import patch
from sonalore.ui_theme import create_root
from sonalore.memory_window import open_memory
from sonalore.record_window import open_recorder
from sonalore.core import save


def widgets(root):
    for child in root.winfo_children():
        yield child
        yield from widgets(child)


def button(root,text):
    return next(w for w in widgets(root) if isinstance(w,(ttk.Button,ttk.Checkbutton)) and w.cget('text')==text)


def wait(root,predicate):
    end=time.monotonic()+4
    while time.monotonic()<end:
        root.update()
        if predicate(): return
        time.sleep(.02)
    raise AssertionError('UI state did not become ready')


@unittest.skipUnless(os.environ.get('DISPLAY') or os.name=='nt','desktop display needed')
class NewWindowTests(unittest.TestCase):
    def setUp(self):
        # These tests create successive Tcl interpreters; collect discarded UI
        # cycles on their owning thread before starting any background worker.
        gc.collect()

    def tearDown(self):
        gc.collect()

    def test_memory_graph_uses_completed_query_and_real_source(self):
        with tempfile.TemporaryDirectory() as d:
            home=Path(d); p=home/'reports'/'Atlas'; p.mkdir(parents=True)
            (p/'report.html').touch()
            save(p/'transcript.json',dict(rows=[dict(id='S1',start=0,text='Atlas bakım planı')]))
            root=create_root()
            try:
                app=SimpleNamespace(root=root,home=home,family='Arial',dark=False,job=None)
                window=open_memory(app); root.update()
                entry=next(w for w in widgets(window) if isinstance(w,ttk.Entry))
                table=next(w for w in widgets(window) if isinstance(w,ttk.Treeview))
                entry.insert(0,'Atlas')
                button(window,'Hafızada ara').invoke()
                wait(root,lambda:bool(table.get_children()))
                self.assertIn('Atlas',table.item(table.get_children()[0],'values')[0])
                entry.delete(0,'end'); entry.insert(0,'Başka sorgu')
                button(window,'Görsel bilgi ağı').invoke(); root.update()
                graph=next(w for w in window.winfo_children() if isinstance(w,tk.Toplevel))
                canvas=next(w for w in widgets(graph) if isinstance(w,tk.Canvas))
                self.assertTrue(canvas.find_withtag('node0'))
                texts=[canvas.itemcget(i,'text') for i in canvas.find_all() if canvas.type(i)=='text']
                self.assertIn('Atlas',texts)
                self.assertNotIn('Başka sorgu',texts)
                graph.event_generate('<Escape>'); root.update()
            finally: root.destroy()

    def test_memory_direct_destroy_cancels_background_search(self):
        started, finished = threading.Event(), threading.Event()
        root = create_root()
        def search(home, text, *, cancel, progress):
            started.set()
            if cancel.wait(3):
                finished.set()
            raise InterruptedError()
        try:
            app = SimpleNamespace(root=root, home=Path('.'), family='Arial', dark=False, job=None)
            with patch('sonalore.memory_window.search_semantic', side_effect=search):
                window = open_memory(app)
                button(window, 'Anlamsal arama').invoke()
                entry = next(w for w in widgets(window) if isinstance(w, ttk.Entry))
                entry.insert(0, 'synthetic')
                button(window, 'Hafızada ara').invoke()
                self.assertTrue(started.wait(2))
                window.destroy()
                self.assertTrue(finished.wait(2))
        finally:
            root.destroy()

    def test_recording_preview_toggle_and_discovery(self):
        root=create_root()
        try:
            app=SimpleNamespace(root=root,job=None,family='Arial')
            with patch('sonalore.record_window.microphones',return_value=[('Test microphone','dev')]):
                window=open_recorder(app)
                start=button(window,'Kaydı başlat')
                wait(root,lambda:not start.instate(['disabled']))
                preview=next(w for w in widgets(window) if isinstance(w,tk.Text))
                self.assertFalse(preview.winfo_ismapped())
                button(window,'Canlı metin önizlemesi (isteğe bağlı)').invoke(); root.update()
                self.assertTrue(preview.winfo_ismapped())
                button(window,'Canlı metin önizlemesi (isteğe bağlı)').invoke(); root.update()
                self.assertFalse(preview.winfo_ismapped())
                button(window,'Kapat').invoke(); root.update()
            self.assertFalse(window.winfo_exists())
        finally: root.destroy()


    def test_recording_can_be_embedded_in_main_body(self):
        root=create_root()
        try:
            body=tk.Frame(root); body.pack(fill='both',expand=True)
            app=SimpleNamespace(root=root,job=None,family='Arial',dark=False)
            with patch('sonalore.record_window.microphones',return_value=[('Test microphone','dev')]):
                panel=open_recorder(app,body)
                wait(root,lambda:not button(panel,'Kaydı başlat').instate(['disabled']))
                self.assertIs(panel.master,body)
                self.assertFalse(isinstance(panel,tk.Toplevel))
                canvas=next(w for w in widgets(panel) if isinstance(w,tk.Canvas))
                self.assertEqual(canvas.find_withtag('audio'),())
                button(panel,'Kapat').invoke(); root.update()
                self.assertIsNone(app.recorder_panel)
        finally: root.destroy()

    def test_studio_recording_keeps_reports_visible_and_queues_saved_audio(self):
        from sonalore.desktop import Studio
        with tempfile.TemporaryDirectory() as d:
            home=Path(d)
            root=create_root()
            recorder=None
            class Capture:
                stop_at=None
                path=home/'toplanti.flac'
                log=home/'capture.log'
                process=SimpleNamespace(stdin=None)
                preview=SimpleNamespace(events=queue.Queue(), meter_snapshot=lambda:(2.5, [(0,0),(.7,.3)]),close=lambda:None)
                def __init__(self,*args,**kwargs):
                    self.path.touch()
                def stop(self):
                    self.stop_at=0
                def poll(self):
                    return None if self.stop_at is None else 0
                def usable(self):
                    return True
            try:
                app=Studio(root,home)
                with patch('sonalore.record_window.microphones',return_value=[('Test microphone','dev')]), patch('sonalore.record_window.Recording',Capture):
                    recorder=app.record_meeting()
                    self.assertIs(app.record_meeting(),recorder)
                    start=button(recorder,'Kaydı başlat')
                    wait(root,lambda:not start.instate(['disabled']))
                    self.assertTrue(app.tabs.winfo_ismapped())
                    self.assertIsNone(root.grab_current())
                    self.assertFalse(app.analysis_area.winfo_ismapped())
                    start.invoke()
                    canvas=next(w for w in widgets(recorder) if isinstance(w,tk.Canvas))
                    wait(root,lambda:bool(canvas.find_withtag('audio')))
                    self.assertTrue(button(recorder,'Kapat').instate(['disabled']))
                    self.assertTrue(app.tabs.winfo_ismapped())
                    spectrum=button(recorder,'Frekans spektrumu')
                    waterfall=button(recorder,'12 sn frekans geçmişi')
                    self.assertIs(spectrum.master,waterfall.master)
                    self.assertLessEqual(int(canvas.cget('height')),104)
                    app.toggle_theme()
                    self.assertTrue(canvas.find_withtag('audio'))
                    button(recorder,'Kaydı bitir').invoke()
                    wait(root,lambda:app.recording_session is None)
                    self.assertEqual(app.paths,[Capture.path.resolve()])
                    with patch.object(app,'play') as play:
                        button(recorder,'Dinle').invoke()
                        play.assert_called_once_with(Capture.path)
                    button(recorder,'Analize dön').invoke()
                    root.update()
                    self.assertIsNone(app.recorder_panel)
                    self.assertTrue(app.analysis_area.winfo_ismapped())
            finally:
                root.destroy()


    def test_player_tools_are_grouped_and_keep_controller_actions(self):
        from sonalore.playback_visual import PlaybackVisual,TOOL_GROUPS
        root=create_root()
        try:
            app=SimpleNamespace(root=root,dark=False)
            visual=PlaybackVisual(app)
            frame=visual.attach(root)
            root.update()
            view=next(iter(visual.views))
            self.assertFalse(view.advanced.winfo_ismapped())
            visual.toggle_tools(view)
            root.update()
            for category in TOOL_GROUPS:
                view.tool_choice.set(category)
                visual.show_tool_group(view)
                root.update()
                self.assertEqual([name for name,panel in view.tool_panels.items() if panel.winfo_ismapped()],[category])
            self.assertTrue(view.stereo_button.winfo_ismapped())
            self.assertFalse(view.clip_button.winfo_ismapped())
            self.assertTrue(view.stereo_button.instate(['disabled']))
            visual.toggle_tools(view)
            root.update()
            self.assertFalse(view.advanced.winfo_ismapped())
            frame.destroy()
            self.assertFalse(visual.views)
        finally:
            root.destroy()


    def test_stereo_mixer_channel_cards_and_collapsed_spatial_controls(self):
        from sonalore.stereo_window import open_stereo
        from array import array
        root=create_root()
        try:
            with patch('sonalore.stereo_window.stereo_pcm',return_value=array('h',[1000,-500]*800)):
                open_stereo(root,Path('synthetic.wav'),0,.05,0,[1,2,3],threading.Lock(),lambda *args:None)
                win=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel))
                wait(root,lambda:button(win,'Stereo FLAC aktar').instate(['!disabled']))
                scales=[w for w in widgets(win) if isinstance(w,ttk.Scale)]
                self.assertEqual(len(scales),3)
                advanced=button(win,'Gelişmiş stereo genişlik / Mid–Side')
                spins=[w for w in widgets(win) if isinstance(w,ttk.Spinbox)]
                self.assertEqual(len(spins),3)
                self.assertFalse(any(w.winfo_ismapped() for w in spins))
                advanced.invoke(); root.update()
                self.assertTrue(all(w.winfo_ismapped() for w in spins))
                scales[0].set(5)
                button(win,'Mikseri sıfırla').invoke()
                self.assertAlmostEqual(scales[0].get(),0)
                self.assertAlmostEqual(scales[1].get(),0)
                win.destroy()
        finally:
            root.destroy()

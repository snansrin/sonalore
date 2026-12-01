import os
import tempfile
import time
import unittest
from pathlib import Path
from sonalore.workspace_ui import compact_navigation,toolbar_columns
from sonalore.core import save


class WorkspaceLayoutTests(unittest.TestCase):
    def test_compact_navigation_uses_logical_pixels(self):
        self.assertTrue(compact_navigation(820))
        self.assertFalse(compact_navigation(1160))
        self.assertTrue(compact_navigation(1230, 1.5))
        self.assertFalse(compact_navigation(1740, 1.5))
        self.assertEqual(toolbar_columns(600),2)
        self.assertEqual(toolbar_columns(800),4)
        self.assertEqual(toolbar_columns(900,1.5),2)

    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name=='nt','desktop display needed')
    def test_workspace_metrics_and_compact_navigation(self):
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root, DARK, WHITE
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            folder=home/'reports'/'Toplantı'
            folder.mkdir(parents=True)
            (folder/'report.html').touch()
            save(folder/'transcript.json',{'rows':[{'id':'S1','start':0,'end':1,'speaker':'A','text':'Bütçe görüşüldü.'}]})
            root=create_root()
            try:
                app=Studio(root,home)
                root.geometry('820x580')
                root.update()
                nav=app.navigation
                nav.switch('home')
                deadline=time.monotonic()+5
                while nav.metric_values['records'].get()=='—' and time.monotonic()<deadline:
                    root.update()
                    time.sleep(.02)
                self.assertEqual(nav.metric_values['records'].get(),'1')
                self.assertEqual(nav.metric_values['segments'].get(),'1')
                self.assertFalse(nav.semantic_button.winfo_ismapped())
                self.assertTrue(all(w.winfo_ismapped() for w in nav.nav.values()))
                self.assertEqual(nav.rail.pack_info()['side'],'top')
                self.assertEqual(nav.metric_strip.grid_slaves(row=0,column=0)[0].cget('style'),'WorkspaceMetric.records.TFrame')
                self.assertTrue(nav.new_record.winfo_ismapped())
                self.assertTrue(nav.tools_menu.winfo_ismapped())
                nav.arrange_home(2)
                self.assertEqual(nav.home_buttons[-1].grid_info()['row'],1)
                with patch.object(app,'add_files') as add:
                    nav.add_media.invoke()
                    add.assert_called_once()
                self.assertEqual(nav.view,'records')
                nav.switch('memory')
                deadline=time.monotonic()+5
                while not nav.results and time.monotonic()<deadline:
                    root.update()
                    time.sleep(.02)
                self.assertTrue(nav.semantic_button.winfo_ismapped())
                self.assertTrue(nav.results)
                nav.query.set('unsubmitted')
                with patch('sonalore.workspace_ui.open_graph') as graph:
                    nav.show_graph()
                    self.assertEqual(graph.call_args.args[2],'Arşiv')
                app.toggle_theme()
                self.assertEqual(nav.detail.cget('bg'),DARK[WHITE])
                nav.switch('records')
                root.update()
                self.assertTrue(app.workspace_panes.winfo_ismapped())
            finally:
                root.destroy()

    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name=='nt','desktop display needed')
    def test_archive_worker_does_not_retain_destroyed_tk_widgets(self):
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            root=create_root()
            try:
                app=Studio(root,Path(tmp))
                with patch('sonalore.workspace_ui.threading.Thread') as thread:
                    app.navigation.switch('home')
                    worker=thread.call_args.kwargs['target']
                self.assertNotIn('self',worker.__code__.co_freevars)
                events=app.navigation.events
            finally:
                root.destroy()
            # A delayed worker must safely finish even after the GUI is gone.
            with patch('sonalore.workspace_ui.snapshot',return_value={'hits':[]}):
                worker()
            self.assertEqual(events.get_nowait()[1],{'hits':[]})

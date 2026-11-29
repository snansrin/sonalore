import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sonalore.backup_window import execute


class BackupWindowTests(unittest.TestCase):
    def test_backup_actions_use_real_local_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); home=root/'home'; home.mkdir()
            (home/'workspace.json').write_text('{}',encoding='utf-8')
            archive=root/'backup.zip'
            self.assertEqual(execute('create',home,archive)['files'],1)
            self.assertEqual(execute('verify',home,archive)['files'],1)
            self.assertEqual(execute('restore',home,archive,root/'restored')['files'],1)
            self.assertEqual((root/'restored'/'workspace.json').read_text(),'{}')

    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name=='nt','desktop display needed')
    def test_backup_dialog_is_modal_and_contains_explicit_actions(self):
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root
        from tkinter import ttk
        with tempfile.TemporaryDirectory() as tmp:
            root=create_root()
            try:
                app=Studio(root,Path(tmp))
                win=app.show_backup(); root.update()
                self.assertEqual(win.grab_current(),win)
                def all_children(w):
                    return [x for child in w.winfo_children() for x in [child,*all_children(child)]]
                buttons=[w for w in all_children(win) if isinstance(w,ttk.Button)]
                self.assertIn('Yedek oluştur',[w.cget('text') for w in buttons])
                with patch('sonalore.backup_window.filedialog.asksaveasfilename',return_value=''):
                    next(w for w in buttons if w.cget('text')=='Yedek oluştur').invoke()
                self.assertFalse(app.job)
                win.destroy()
            finally:
                root.destroy()

import os
import tempfile
import unittest
from pathlib import Path
from sonalore.core import save,load
from sonalore.summary_audit import AuditSession


class AuditSessionTests(unittest.TestCase):
    def make(self,folder):
        data=dict(rows=[dict(id='S1',text='Raporu gönderelim mi?',speaker='A',start=0,end=1)])
        notes=dict(mode='ollama',sections={'decisions':[dict(title='Karar',text='Rapor gönderilecek',refs=['S1'])],
                                         'topics':[dict(title='Eksik',text='Bilinmeyen kaynak',refs=['BAD'])]})
        save(folder/'transcript.json',data);save(folder/'notes.json',notes)
        return data,notes

    def test_human_marks_are_revision_scoped_and_original_report_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);data,notes=self.make(folder)
            audit=AuditSession(folder)
            self.assertEqual(audit.metrics()['reviewed_claims'],0)
            claims={r['category']:r for r in audit.claims}
            self.assertTrue(claims['topics']['invalid_references'])
            metrics=audit.mark(claims['decisions']['id'],'contradicted',True)
            self.assertEqual((metrics['reviewed_claims'],metrics['decision_errors']),(1,1))
            self.assertEqual(AuditSession(folder).metrics(),metrics)
            self.assertEqual(load(folder/'notes.json'),notes)
            self.assertEqual(load(folder/'transcript.json'),data)
            with self.assertRaises(ValueError): audit.mark(claims['topics']['id'],'supported',True)
            notes['sections']['decisions'][0]['text']='Değişmiş iddia'
            save(folder/'notes.json',notes)
            with self.assertRaises(ValueError): audit.mark(claims['decisions']['id'],'supported')
            self.assertTrue(audit.path.is_file())
            self.assertEqual(AuditSession(folder).metrics()['reviewed_claims'],0)

    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name=='nt','desktop display needed')
    def test_native_audit_marks_real_local_claim(self):
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root
        from tkinter import ttk
        with tempfile.TemporaryDirectory() as tmp:
            root=create_root()
            try:
                home=Path(tmp);app=Studio(root,home)
                folder=home/'reports'/'record';folder.mkdir(parents=True)
                self.make(folder);app.selected=folder
                win=app.show_summary_audit();root.update()
                self.assertEqual(win.grab_current(),win)
                def children(w):
                    return [x for child in w.winfo_children() for x in [child,*children(child)]]
                button=next(w for w in children(win) if isinstance(w,ttk.Button) and w.cget('text')=='Çelişiyor')
                button.invoke();root.update()
                self.assertEqual(AuditSession(folder).metrics()['contradicted'],1)
                win.destroy()
            finally: root.destroy()

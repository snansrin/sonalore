import tempfile
import unittest
from pathlib import Path
from sonalore.waveform_project import save_project
from sonalore.waveform_draft import save_draft
from sonalore.project_catalog import list_projects,filter_projects,reopen_project


class ProjectCatalogTests(unittest.TestCase):
    def test_catalog_search_and_reopen_verified_source(self):
        with tempfile.TemporaryDirectory() as folder:
            home=Path(folder)
            source=home/'meeting.wav'
            source.write_bytes(b'fixture')
            st=source.stat()
            sig=[st.st_size,st.st_mtime_ns,st.st_ino]
            save_project(home,source,sig,0,[(0,1)])
            save_draft(home,source,sig,1,[(2,3)],{'gain':2},50)
            rows,skipped,limited=list_projects(home)
            self.assertEqual(len(rows),2)
            self.assertEqual(skipped,0)
            self.assertFalse(limited)
            row=filter_projects(rows,'MEETING taslak')[0]
            identity,state=reopen_project(home,row)
            self.assertEqual(identity[2],1)
            self.assertEqual(state['effects']['gain'],2)
            self.assertEqual(state['crossfade'],50)
            source.write_bytes(b'changed')
            with self.assertRaises(ValueError):
                reopen_project(home,row)

    def test_corrupt_metadata_is_skipped(self):
        with tempfile.TemporaryDirectory() as folder:
            home=Path(folder)
            root=home/'waveform-drafts'
            root.mkdir()
            (root/('a'*64+'.json')).write_text('{}')
            rows,skipped,limited=list_projects(home)
            self.assertEqual(rows,[])
            self.assertEqual(skipped,1)

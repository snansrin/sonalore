import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile
from sonalore.backup import create,verify,restore,MANIFEST


class BackupTests(unittest.TestCase):
    def test_round_trip_preserves_bytes_and_excludes_caches(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); home=root/'home'; home.mkdir()
            for name,content in [('reports/a/report.html',b'report'),('reports/a/.revisions/r/notes.json',b'{}'),
                                 ('recordings/a/toplanti.flac',b'audio'),('workspace.json',b'{}'),
                                 ('cache/secret.json',b'cache'),('speaker-onnx-v1/embedding.onnx',b'model')]:
                p=home/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(content)
            path=root/'backup.zip'
            result=create(home,path)
            self.assertEqual(result['files'],4)
            self.assertEqual(verify(path),result)
            target=root/'restored'
            self.assertEqual(restore(path,target),result)
            for name in ('reports/a/report.html','reports/a/.revisions/r/notes.json','recordings/a/toplanti.flac','workspace.json'):
                self.assertEqual((target/name).read_bytes(),(home/name).read_bytes())
            self.assertFalse((target/'cache').exists())
            self.assertFalse((target/'speaker-onnx-v1').exists())
            with self.assertRaises(ValueError): create(home,path)
            with self.assertRaises(ValueError): restore(path,target)

    def test_tampered_backup_never_publishes_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); path=root/'bad.zip'
            with ZipFile(path,'w') as archive:
                archive.writestr('workspace.json','bad')
                archive.writestr(MANIFEST,json.dumps({'version':1,'files':{'workspace.json':{'bytes':3,'sha256':'0'*64}}}))
            with self.assertRaises(ValueError): restore(path,root/'restored')
            self.assertFalse((root/'restored').exists())

    def test_rejects_traversal_and_pending_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); path=root/'bad.zip'
            with ZipFile(path,'w') as archive:
                archive.writestr('reports/../outside','x')
                archive.writestr(MANIFEST,json.dumps({'version':1,'files':{'reports/../outside':{'bytes':1,'sha256':'0'*64}}}))
            with self.assertRaises(ValueError): restore(path,root/'restored')
            self.assertFalse((root/'outside').exists())
            home=root/'home'; pending=home/'reports'/'a'/'.report-backup-active'
            pending.mkdir(parents=True)
            with self.assertRaises(ValueError): create(home,root/'backup.zip')
            self.assertFalse((root/'backup.zip').exists())

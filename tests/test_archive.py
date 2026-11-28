import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sonalore.archive import archive_title, move_to_trash, report_index, restore, set_title


class ArchiveTests(unittest.TestCase):
    def test_rename_trash_and_restore_keep_report_contents(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            source = home/'toplanti.wav'
            source.write_bytes(b'original')
            report = home/'reports'/'toplanti-a1b2c3d4e5f6-12345678'
            report.mkdir(parents=True)
            assets = {'report.html': b'<p>Rapor</p>', 'transcript.json': b'{"edited": true}',
                      'task-status.json': b'{"task": "done"}'}
            for name, value in assets.items():
                (report/name).write_bytes(value)
            self.assertEqual(archive_title(report), 'toplanti')
            set_title(home, report, '  Ekip toplantısı  ')
            self.assertEqual(archive_title(report), 'Ekip toplantısı')
            with self.assertRaises(ValueError):
                set_title(home, report, ' ')

            removed = move_to_trash(home, report)
            self.assertEqual(report_index(home), [])
            self.assertEqual(report_index(home, trashed=True), [removed])
            self.assertEqual(source.read_bytes(), b'original')
            self.assertEqual(restore(home, removed), report)
            self.assertEqual(report_index(home, trashed=True), [])
            self.assertEqual(archive_title(report), 'Ekip toplantısı')
            for name, value in assets.items():
                self.assertEqual((report/name).read_bytes(), value)

    def test_legacy_report_and_restore_name_collision(self):
        with tempfile.TemporaryDirectory() as folder, patch('sonalore.archive.sys.platform', 'win32'):
            home = Path(folder)/'SonaLoreData'
            report = home.with_name('SonaLore')/'reports'/'batch-old'
            report.mkdir(parents=True)
            (report/'report.html').write_bytes(b'old')
            removed = move_to_trash(home, report)
            report.mkdir()
            (report/'report.html').write_bytes(b'new')
            with self.assertRaises(FileExistsError):
                restore(home, removed)
            self.assertEqual((report/'report.html').read_bytes(), b'new')
            self.assertEqual((removed/'report.html').read_bytes(), b'old')
            with self.assertRaises(ValueError):
                move_to_trash(home, report.parent)

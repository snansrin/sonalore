import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts.launch import update, fingerprint, sync, exclusive


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], stderr=subprocess.PIPE, text=True).strip()


class StudioLaunchTests(unittest.TestCase):
    def test_opening_studio_does_not_fetch_unverified_main(self):
        from scripts import launch
        with patch.object(launch, 'exclusive'), patch.object(launch, 'update') as update, \
                patch.object(launch, 'sync'), patch.object(launch.subprocess, 'call', return_value=0), \
                patch.dict(launch.os.environ, {'SONALORE_AUTO_UPDATE': '1'}):
            self.assertEqual(launch.main(['desktop']), 0)
            update.assert_not_called()
            self.assertEqual(launch.main(['--update-only']), 0)
            update.assert_called_once_with(launch.ROOT)


class LauncherTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / 'source'
        self.source.mkdir()
        git(self.source, 'init', '-b', 'main')
        git(self.source, 'config', 'user.name', 'Test')
        git(self.source, 'config', 'user.email', 'test@example.invalid')
        self.commit('first')
        self.client = self.root / 'client'
        git(self.root, 'clone', str(self.source), str(self.client))
        git(self.client, 'config', 'user.name', 'Test')
        git(self.client, 'config', 'user.email', 'test@example.invalid')

    def commit(self, content):
        (self.source / 'code.txt').write_text(content)
        git(self.source, 'add', 'code.txt')
        git(self.source, 'commit', '-m', content)

    def test_fast_forward_preserves_cache(self):
        cache = self.client / 'models'; cache.mkdir(); (cache / 'weight').write_text('keep')
        self.commit('second')
        self.assertIn('Güncellendi', update(self.client, str(self.source)))
        self.assertEqual((self.client / 'code.txt').read_text(), 'second')
        self.assertEqual((cache / 'weight').read_text(), 'keep')
        self.assertIn('güncel', update(self.client, str(self.source)))

    def test_dirty_and_diverged(self):
        self.commit('second')
        (self.client / 'code.txt').write_text('local')
        self.assertIn('yerel değişiklikler', update(self.client, str(self.source)))
        git(self.client, 'add', 'code.txt'); git(self.client, 'commit', '-m', 'local')
        self.assertIn('geçmişi farklı', update(self.client, str(self.source)))
        self.assertEqual((self.client / 'code.txt').read_text(), 'local')

    def test_unavailable_remote(self):
        missing = str(self.root / 'missing')
        git(self.client, 'remote', 'set-url', 'origin', missing)
        self.assertIn('alınamadı', update(self.client, missing))
        self.assertEqual((self.client / 'code.txt').read_text(), 'first')

    def test_fingerprint(self):
        original = fingerprint(self.client, 'asr')
        (self.client / 'code.txt').write_text('edit')
        self.assertEqual(original, fingerprint(self.client, 'asr'))
        (self.client / 'pyproject.toml').write_text('new metadata')
        self.assertNotEqual(original, fingerprint(self.client, 'asr'))
        self.assertNotEqual(fingerprint(self.client, 'asr'), fingerprint(self.client, 'asr,speakers'))

    def test_reuse_environment(self):
        import os
        python = self.client / '.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
        python.parent.mkdir(parents=True); python.touch()
        with patch('scripts.launch.subprocess.run') as run:
            self.assertEqual(sync(self.client), python)
            self.assertEqual(run.call_count, 1)
            sync(self.client)
            self.assertEqual(run.call_count, 1)
            sync(self.client, speakers=True)
            self.assertEqual(run.call_count, 2)
            sync(self.client)
            self.assertEqual(run.call_count, 2)

    def test_lock(self):
        with exclusive(self.client):
            with self.assertRaises(OSError):
                with exclusive(self.client):
                    pass
        with exclusive(self.client):
            pass


if __name__ == '__main__':
    unittest.main()

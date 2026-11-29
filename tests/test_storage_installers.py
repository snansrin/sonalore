import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from sonalore.storage import inventory, prune_cache, clear_memory_index, size_tree
from scripts.install_bundle import verified_wheel, install
from scripts.build_installers import build


class StorageTests(unittest.TestCase):
    def test_disabled_pip_cache_still_reports_existing_downloads(self):
        from subprocess import CompletedProcess
        from sonalore.storage import pip_cache_path
        with tempfile.TemporaryDirectory() as temp:
            result = CompletedProcess([], 1, '', 'pip cache commands can not function since cache is disabled.')
            with patch.dict(os.environ, {'PIP_CACHE_DIR':temp}), \
                    patch('sonalore.storage.subprocess.run', return_value=result):
                self.assertEqual(pip_cache_path(), Path(temp))

    def test_lru_prune_only_recognized_cache_and_dry_run(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            cache = home/'cache'/'asr'
            cache.mkdir(parents=True)
            old, new = cache/('a'*64+'.json'), cache/('b'*64+'.json')
            old.write_bytes(b'a'*20)
            new.write_bytes(b'b'*20)
            os.utime(old,(1,1))
            unknown = cache/'personal.json'
            unknown.write_bytes(b'keep')
            report = home/'reports'/'meeting'/'transcript.json'
            report.parent.mkdir(parents=True)
            report.write_bytes(b'report')
            preview = prune_cache(home, limit=20)
            self.assertEqual(preview['reclaimable_bytes'],20)
            self.assertTrue(old.exists())
            applied = prune_cache(home, limit=20, dry_run=False)
            self.assertEqual(applied['after_bytes'],20)
            self.assertFalse(old.exists())
            self.assertTrue(new.exists())
            self.assertTrue(unknown.exists())
            self.assertTrue(report.exists())

    def test_ignore_links_and_hardlinks(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            home = root/'home'
            folder = home/'cache'/'asr'
            folder.mkdir(parents=True)
            external = root/'external.json'
            external.write_bytes(b'untouched')
            try:
                (folder/('a'*64+'.json')).symlink_to(external)
            except (OSError,NotImplementedError):
                pass
            try:
                os.link(external, folder/('b'*64+'.json'))
            except (OSError,NotImplementedError):
                pass
            prune_cache(home, limit=0, dry_run=False)
            self.assertEqual(external.read_bytes(),b'untouched')

    def test_memory_index_preview_and_delete(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            p = home/'memory-vectors.json'
            p.write_bytes(b'12345')
            self.assertEqual(clear_memory_index(home),5)
            self.assertTrue(p.exists())
            self.assertEqual(clear_memory_index(home,dry_run=False),5)
            self.assertFalse(p.exists())

    def test_pip_cache_is_reported_separately(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); home = root/'data'; home.mkdir()
            cache = root/'pip'; cache.mkdir(); (cache/'wheel').write_bytes(b'abc')
            with patch('sonalore.storage.pip_cache_path', return_value=cache):
                result = inventory(home)
            self.assertEqual(result['categories']['shared_pip_cache']['bytes'], 3)
            self.assertEqual(result['data_bytes'], 0)

    def test_inventory_keeps_shared_models_separate(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            home = root/'sonalore'; home.mkdir()
            models = root/'ollama'; models.mkdir()
            (models/'blob').write_bytes(b'model')
            (home/'workspace.json').write_bytes(b'config')
            with patch.dict(os.environ,{'OLLAMA_MODELS':str(models),'HF_HUB_CACHE':str(root/'hf')}):
                data = inventory(home)
            self.assertEqual(data['data_bytes'],6)
            self.assertEqual(data['categories']['shared_ollama']['bytes'],5)
            self.assertEqual(size_tree(models),5)
            self.assertGreater(data['disk_free'],0)


class InstallerTests(unittest.TestCase):
    def fixture_wheel(self,folder,version,dependencies=''):
        path=folder/f'sonalore-{version}-py3-none-any.whl'
        with ZipFile(path,'w') as z:
            z.writestr(f'sonalore-{version}.dist-info/METADATA',
                       f'Name: sonalore\nVersion: {version}\nRequires-Python: >=3.10\n'+dependencies)
        return path

    def test_auto_update_uses_verified_wheel_and_preserves_runtime(self):
        from scripts import install_bundle as updater
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            old=self.fixture_wheel(root,'0.3.10')
            new=self.fixture_wheel(root,'0.3.11')
            digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
            before={'wheel':old.name,'sha256':digest(old)}
            updater.cache_wheel(root,old,digest(old))
            updater.write(root/'installed.json',json.dumps(before))
            with patch.object(updater,'automatic_updates_enabled',return_value=True), \
                 patch.object(updater,'release_candidate',return_value=(new.name,new.read_bytes(),digest(new))), \
                 patch.object(updater,'install_app_only') as apply:
                updater.auto_update(root,root/'python')
                apply.assert_called_once_with(root/'python',root/'update-wheels'/new.name)
            self.assertEqual(updater.read_json(root/'installed.json')['wheel'],new.name)
            self.assertFalse((root/'update-pending.json').exists())
            self.assertEqual([p.name for p in (root/'update-wheels').iterdir()],[new.name])

    def test_failed_auto_update_rolls_back_to_previous_wheel(self):
        from scripts import install_bundle as updater
        import subprocess
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            old=self.fixture_wheel(root,'0.3.10')
            new=self.fixture_wheel(root,'0.3.11')
            digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
            before={'wheel':old.name,'sha256':digest(old)}
            updater.cache_wheel(root,old,digest(old))
            updater.write(root/'installed.json',json.dumps(before))
            with patch.object(updater,'automatic_updates_enabled',return_value=True), \
                 patch.object(updater,'release_candidate',return_value=(new.name,new.read_bytes(),digest(new))), \
                 patch.object(updater,'install_app_only',side_effect=[subprocess.CalledProcessError(1,'pip'),None]) as apply:
                updater.check_for_update(root,root/'python')
                self.assertEqual(apply.call_count,2)
                self.assertEqual(apply.call_args.args[1].name,old.name)
            self.assertEqual(updater.read_json(root/'installed.json'),before)
            self.assertFalse((root/'update-pending.json').exists())

    def test_recovery_after_interruption_does_not_need_network(self):
        from scripts import install_bundle as updater
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            old=self.fixture_wheel(root,'0.3.10')
            digest=hashlib.sha256(old.read_bytes()).hexdigest()
            previous={'wheel':old.name,'sha256':digest}
            updater.cache_wheel(root,old,digest)
            updater.write(root/'update-pending.json',json.dumps(previous))
            with patch.object(updater,'install_app_only') as apply, patch.object(updater,'release_candidate') as release:
                self.assertIn('geri alındı',updater.auto_update(root,root/'python'))
                apply.assert_called_once()
                release.assert_not_called()
            self.assertEqual(updater.read_json(root/'installed.json'),previous)
            self.assertFalse((root/'update-pending.json').exists())

    def test_update_redirect_allowlist(self):
        from scripts.install_bundle import allowed_update_url
        self.assertTrue(allowed_update_url('https://github.com/snansrin/sonalore/releases'))
        self.assertTrue(allowed_update_url('https://release-assets.githubusercontent.com/object'))
        for url in ('http://github.com/a','https://github.com.evil.example/a',
                    'https://evil.example/a','https://name@github.com/a','https://github.com:444/a'):
            self.assertFalse(allowed_update_url(url))

    def test_offline_launch_never_queries_release(self):
        from scripts import install_bundle as updater
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            with patch.dict(os.environ,{'SONALORE_AUTO_UPDATE':'0'}), \
                 patch.object(updater,'release_candidate') as release:
                updater.auto_update(root,root/'python')
                release.assert_not_called()

    def test_release_rejects_tampering_and_ignores_drafts_and_older_versions(self):
        from scripts import install_bundle as updater
        name='sonalore-0.3.11-py3-none-any.whl'
        base='https://github.com/snansrin/sonalore/releases/download/v0.3.11/'
        wheel=b'tested wheel'
        manifest=json.dumps({'schema_version':1,'project':'sonalore','version':'0.3.11',
            'tag':'v0.3.11','commit':'a'*40,'artifacts':[{'filename':name,'bytes':len(wheel),
            'sha256':hashlib.sha256(wheel).hexdigest()}]}).encode()
        assets=[dict(name=n,size=len(data),state='uploaded',browser_download_url=base+n)
                for n,data in [('release-manifest.json',manifest),(name,wheel)]]
        releases=json.dumps([{'draft':True,'tag_name':'v9.9.9'},
            {'draft':False,'tag_name':'v0.3.9'},
            {'draft':False,'tag_name':'v0.3.11','target_commitish':'a'*40,'assets':assets}]).encode()
        def fetch(url,limit):
            return releases if 'api.github.com' in url else manifest if url.endswith('.json') else wheel
        with patch.object(updater,'public_bytes',side_effect=fetch):
            self.assertEqual(updater.release_candidate('0.3.10')[0],name)
            self.assertIsNone(updater.release_candidate('0.3.11'))
        wheel=b'bad'
        with patch.object(updater,'public_bytes',side_effect=fetch):
            with self.assertRaises(ValueError):
                updater.release_candidate('0.3.10')

    def test_success_message_survives_legacy_console_encoding(self):
        import subprocess
        import sys
        # Reproduce redirected Windows output using an ASCII-only stream on all OSes.
        # Exercise the actual main() completion path without downloading dependencies.
        code = """
from pathlib import Path
from unittest.mock import patch
from scripts import install_bundle as installer
with patch.object(installer, 'verified_wheel'), patch.object(installer, 'install',
        return_value=(Path('Türkçe/başlatıcı'), Path('python'))):
    raise SystemExit(installer.main(['--yes', '--no-launch']))
"""
        result = subprocess.run([sys.executable, '-c', code],
                                env=dict(os.environ, PYTHONIOENCODING='ascii:strict'),
                                capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b'Kurulum tamamland', result.stdout)

    def test_wheel_validation_and_tamper_rejection(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            wheel = root/'sonalore-0.3.8-py3-none-any.whl'
            wheel.write_bytes(b'wheel')
            (root/'bundle.json').write_text(json.dumps(dict(filename=wheel.name,bytes=5,sha256=hashlib.sha256(b'wheel').hexdigest())))
            self.assertEqual(verified_wheel(root)[0],wheel)
            wheel.write_bytes(b'wrong')
            with self.assertRaises(ValueError):
                verified_wheel(root)

    def test_bundle_contains_no_repository_or_runtime(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); dist = root/'dist'; dist.mkdir()
            wheel = dist/'sonalore-0.3.8-py3-none-any.whl'
            wheel.write_bytes(b'wheel fixture')
            out = build(dist,root/'out')
            for platform,script in [('windows','Setup.cmd'),('linux','setup.sh')]:
                archive = out/f'SonaLore-0.3.8-{platform}.zip'
                with ZipFile(archive) as z:
                    names = z.namelist()
                    self.assertIn(script,names)
                    self.assertIn(wheel.name,names)
                    self.assertIn('bundle.json',names)
                    self.assertTrue(all('/' not in n for n in names))
                    self.assertEqual(json.loads(z.read('bundle.json'))['sha256'],hashlib.sha256(wheel.read_bytes()).hexdigest())
                self.assertTrue(archive.with_suffix('.zip.sha256').is_file())

    def test_same_package_reuses_installed_runtime(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bundle = root/'bundle'; bundle.mkdir()
            wheel = bundle/'sonalore-0.3.8-py3-none-any.whl'
            wheel.write_bytes(b'wheel')
            (bundle/'bundle.json').write_text(json.dumps(dict(filename=wheel.name,bytes=5,sha256=hashlib.sha256(b'wheel').hexdigest())))
            home = root/'app'
            python = home/'runtime'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
            python.parent.mkdir(parents=True); python.touch()
            with patch('scripts.install_bundle.run') as run, patch('scripts.install_bundle.create_launcher',return_value=home/'launcher'):
                install(bundle,home)
                calls = run.call_count
                self.assertGreater(calls,0)
                install(bundle,home)
                self.assertEqual(run.call_count,calls)


if __name__ == '__main__':
    unittest.main()

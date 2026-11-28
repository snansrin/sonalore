import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sonalore.cli import parser
from sonalore.privacy import configure, data_home, private_home, local_model_name, check_model_info


class PrivacyTests(unittest.TestCase):
    def test_user_storage(self):
        with patch('sonalore.privacy.sys.platform', 'win32'), patch.dict(os.environ, {'LOCALAPPDATA': 'C:/Users/Test/AppData/Local'}):
            self.assertEqual(data_home(), Path('C:/Users/Test/AppData/Local/SonaLoreData'))
            args = parser().parse_args(['run', 'sample.wav'])
            self.assertEqual(args.out, data_home() / 'reports')
            self.assertEqual(args.cache, data_home() / 'cache')
            self.assertEqual(parser().parse_args(['search', 'x']).out, args.out)

    def test_telemetry_disabled(self):
        with patch.dict(os.environ, {'PYANNOTE_METRICS_ENABLED':'1'}):
            configure()
            self.assertEqual(os.environ['PYANNOTE_METRICS_ENABLED'], '0')
            self.assertEqual(os.environ['HF_HUB_DISABLE_TELEMETRY'], '1')

    def test_local_model(self):
        local_model_name('qwen2.5:7b')
        for name in ['gpt-oss:120b-cloud', 'model:cloud', 'https://other/model']:
            with self.assertRaises(ValueError): local_model_name(name)
        check_model_info({'model_info': {'general.architecture': 'qwen2'}})
        for info in [{}, {'remote_host':'https://example.invalid', 'model_info':{'general.architecture':'qwen2'}}, {'remote_model':'cloud'}]:
            with self.assertRaises(ValueError): check_model_info(info)

    @unittest.skipUnless(os.name == 'posix', 'POSIX permissions')
    def test_private_directory(self):
        with tempfile.TemporaryDirectory() as d, patch('sonalore.privacy.data_home', return_value=Path(d) / 'private'):
            root = private_home()
            self.assertEqual(root.stat().st_mode & 0o777, 0o700)
            root.chmod(0o755)
            with self.assertRaises(ValueError): private_home()

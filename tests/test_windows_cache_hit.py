"""Regression: cache hits must survive unsupported Windows timestamp updates."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sonalore.core import cached_with_status, key, save


class WindowsCacheHitTests(unittest.TestCase):
    def test_unsupported_no_follow_utime_reuses_valid_cache(self):
        with tempfile.TemporaryDirectory() as folder:
            home=Path(folder)
            root=home/'cache'
            config=['two-hour-recording']
            path=root/'asr'/(key(config)+'.json')
            expected={'segments':[{'text':'Synthetic cached transcript'}]}
            save(path,expected)
            with patch('sonalore.privacy.data_home',return_value=home), \
                 patch('sonalore.core.os.utime',side_effect=NotImplementedError('utime: follow_symlinks unavailable on this platform')) as touch, \
                 patch('sonalore.storage.maintain_default_cache') as maintain:
                result,hit=cached_with_status(root,'asr',config,lambda:self.fail('Valid cache must not be recomputed'))
            self.assertTrue(hit)
            self.assertEqual(result,expected)
            touch.assert_called_once_with(path,None,follow_symlinks=False)
            maintain.assert_not_called()
            self.assertTrue(path.is_file())

    def test_permission_error_also_preserves_cache(self):
        with tempfile.TemporaryDirectory() as folder:
            home=Path(folder)
            root=home/'cache'
            config=['permission']
            path=root/'asr'/(key(config)+'.json')
            save(path,{'ok':True})
            with patch('sonalore.privacy.data_home',return_value=home), \
                 patch('sonalore.core.os.utime',side_effect=PermissionError('denied')):
                self.assertEqual(cached_with_status(root,'asr',config,lambda:self.fail('No recompute')),({'ok':True},True))

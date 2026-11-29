import hashlib
import io
import json
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from scripts import activate_downloads as downloads


class PublicDownloadTests(TestCase):
    def verify(self, windows, linux, commit):
        repo = 'owner/project'
        base = f'https://github.com/{repo}/releases/download/v0.3.9/'
        payloads = {'release-manifest.json': json.dumps({'tag':'v0.3.9', 'commit':'a'*40,
                    'artifacts':[{'filename':'sonalore-0.3.9-py3-none-any.whl', 'bytes':5,
                                  'sha256':hashlib.sha256(b'wheel').hexdigest()}]}).encode()}
        for platform, data in [('windows', windows), ('linux', linux)]:
            name = f'SonaLore-0.3.9-{platform}.zip'
            payloads[name] = data
            payloads[name+'.sha256'] = (hashlib.sha256(data).hexdigest()+'  '+name+'\n').encode()
        assets = [dict(name=name, state='uploaded', size=len(data), browser_download_url=base+name)
                  for name, data in payloads.items()]
        release = dict(draft=False, tag_name='v0.3.9', assets=assets)
        with patch.object(downloads, 'gh', return_value=release), \
                patch.object(downloads, 'fetch_public', side_effect=lambda url, limit: payloads[url[len(base):]]):
            return downloads.verify_release(repo, '0.3.9', commit)

    def bundle(self, launcher, wheel=b'wheel'):
        data = io.BytesIO()
        with ZipFile(data, 'w') as archive:
            archive.writestr(launcher, b'launcher')
            archive.writestr('sonalore-0.3.9-py3-none-any.whl', wheel)
        return data.getvalue()

    def test_verified_preview_and_matching_wheel(self):
        links = self.verify(self.bundle('Setup.cmd'), self.bundle('setup.sh'), 'a'*40)
        self.assertEqual(set(links), {'windows','linux'})

    def test_wrong_commit_non_zip_wrong_wheel_or_launcher_fail(self):
        linux = self.bundle('setup.sh')
        for win, commit in [(self.bundle('Setup.cmd'), 'b'*40), (b'invalid ZIP','a'*40),
                            (self.bundle('Setup.cmd', b'other'),'a'*40), (linux,'a'*40)]:
            with self.subTest(commit=commit), self.assertRaises(ValueError):
                self.verify(win, linux, commit)

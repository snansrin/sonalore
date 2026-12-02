import hashlib
import io
import json
import unittest
from unittest.mock import patch
from zipfile import ZipFile
from scripts.activate_downloads import verify_release

REPO='example/sonalore'
VERSION='0.3.37'
COMMIT='a'*40
BASE=f'https://github.com/{REPO}/releases/download/v{VERSION}/'
WHEEL=f'sonalore-{VERSION}-py3-none-any.whl'


def fixture():
    wheel=b'synthetic wheel bytes'
    assets={WHEEL:wheel}
    manifest=dict(commit=COMMIT,tag='v'+VERSION,artifacts=[dict(filename=WHEEL,bytes=len(wheel),sha256=hashlib.sha256(wheel).hexdigest())])
    assets['release-manifest.json']=json.dumps(manifest).encode()
    for platform,launcher in [('windows','Setup.cmd'),('linux','setup.sh')]:
        name=f'SonaLore-{VERSION}-{platform}.zip'
        out=io.BytesIO()
        with ZipFile(out,'w') as z:
            z.writestr(launcher,'synthetic')
            z.writestr(WHEEL,wheel)
        assets[name]=out.getvalue()
        assets[name+'.sha256']=(hashlib.sha256(assets[name]).hexdigest()+'  '+name+'\n').encode()
    return assets


class PublicWheelTests(unittest.TestCase):
    def verify(self,assets):
        release=dict(draft=False,tag_name='v'+VERSION,assets=[dict(name=n,state='uploaded',size=len(b),browser_download_url=BASE+n) for n,b in assets.items()])
        with patch('scripts.activate_downloads.gh',return_value=release), patch('scripts.activate_downloads.fetch_public',side_effect=lambda url,limit:assets[url.removeprefix(BASE)]):
            return verify_release(REPO,VERSION,COMMIT)

    def test_consistent_assets(self):
        self.assertEqual(set(self.verify(fixture())),{'windows','linux'})

    def test_missing_public_wheel(self):
        assets=fixture(); del assets[WHEEL]
        with self.assertRaisesRegex(ValueError,'Missing or unexpected release asset'):
            self.verify(assets)

    def test_same_size_corrupted_public_wheel(self):
        assets=fixture(); assets[WHEEL]=b'x'*len(assets[WHEEL])
        with self.assertRaisesRegex(ValueError,'Public update wheel differs'):
            self.verify(assets)

    def test_wrong_size_public_wheel(self):
        assets=fixture(); assets[WHEEL]+=b'x'
        with self.assertRaisesRegex(ValueError,'Public update wheel differs'):
            self.verify(assets)

"""Enable README download links only after the public release files are verified."""
import argparse
import base64
import hashlib
import io
import json
import re
import subprocess
from urllib.request import urlopen
import time
from zipfile import BadZipFile, ZipFile


def gh(*args, data=None):
    return json.loads(subprocess.check_output(['gh', 'api', *args],
        input=None if data is None else json.dumps(data).encode(), timeout=90))


def fetch_public(url, limit):
    for attempt in range(5):
        try:
            with urlopen(url, timeout=60) as response:
                if response.status != 200:
                    raise ValueError('Unexpected HTTP response')
                data = response.read(limit + 1)
                if len(data) > limit:
                    raise ValueError('Release asset exceeds size limit')
                return data
        except OSError:
            if attempt == 4:
                raise
            time.sleep(3 * (attempt + 1))


def verify_release(repo, version, commit):
    tag = 'v' + version
    release = gh(f'repos/{repo}/releases/tags/{tag}')
    if release['draft'] or release['tag_name'] != tag:
        raise ValueError('Release is not public')
    assets = {a['name']: a for a in release['assets'] if a['state'] == 'uploaded' and a['size'] > 0}
    base = f'https://github.com/{repo}/releases/download/{tag}/'
    def download(name, limit):
        url = base + name
        asset = assets.get(name)
        if not asset or asset['browser_download_url'] != url or asset['size'] > limit:
            raise ValueError('Missing or unexpected release asset: ' + name)
        data = fetch_public(url, limit)
        if len(data) != asset['size']:
            raise ValueError('Incomplete release asset: ' + name)
        return data
    manifest = json.loads(download('release-manifest.json', 65536))
    if manifest.get('commit') != commit or manifest.get('tag') != tag:
        raise ValueError('Release manifest does not match the tested commit and tag')
    artifacts = manifest.get('artifacts', [])
    wheel_name = f'sonalore-{version}-py3-none-any.whl'
    if len(artifacts) != 1 or artifacts[0].get('filename') != wheel_name:
        raise ValueError('Unexpected release wheel')
    public_wheel = download(wheel_name, 50 * 1024**2)
    if len(public_wheel) != artifacts[0]['bytes'] or hashlib.sha256(public_wheel).hexdigest() != artifacts[0]['sha256']:
        raise ValueError('Public update wheel differs from release manifest')
    links = {}
    for platform in ('windows', 'linux'):
        name = f'SonaLore-{version}-{platform}.zip'
        checksum = name + '.sha256'
        payload = download(name, 50 * 1024**2)
        if download(checksum, 4096).decode('ascii').split() != [hashlib.sha256(payload).hexdigest(), name]:
            raise ValueError('Public download checksum mismatch')
        try:
            with ZipFile(io.BytesIO(payload)) as archive:
                launcher = 'Setup.cmd' if platform == 'windows' else 'setup.sh'
                names = archive.namelist()
                if (len(set(names)) != len(names) or launcher not in names or wheel_name not in names or
                        sum(entry.file_size for entry in archive.infolist()) > 64 * 1024**2 or archive.testzip()):
                    raise ValueError('Invalid installer contents')
                wheel = archive.read(wheel_name)
        except BadZipFile as exc:
            raise ValueError('Invalid installer ZIP') from exc
        if len(wheel) != artifacts[0]['bytes'] or hashlib.sha256(wheel).hexdigest() != artifacts[0]['sha256']:
            raise ValueError('Installer wheel differs from release manifest')
        links[platform] = base + name
    return links


def render(repo, version, links):
    return f'''<!-- release-downloads:v{version} -->
<p align="center">
  <a href="{links['windows']}"><img src="docs/assets/download-windows.svg" width="340" alt="Windows indir"></a>
  <a href="{links['linux']}"><img src="docs/assets/download-linux.svg" width="340" alt="Linux indir"></a>
</p>

<p align="center"><strong>v{version} · Windows ve Linux ön sürümü</strong></p>
<p align="center"><a href="https://github.com/{repo}/releases/tag/v{version}">Sürüm ve SHA-256 doğrulama dosyaları</a> · <a href="SUPPORT.md">Destek ve sorun giderme</a></p>
<!-- /release-downloads -->'''


def activate(repo, version, commit):
    links = verify_release(repo, version, commit)
    path = f'repos/{repo}/contents/README.md'
    current = gh(path + '?ref=main')
    text = base64.b64decode(current['content']).decode('utf-8')
    pattern = re.escape(f'<!-- release-downloads:v{version} -->') + r'.*?' + re.escape('<!-- /release-downloads -->')
    updated, count = re.subn(pattern, lambda _: render(repo, version, links), text, flags=re.S)
    if count != 1:
        print('README release marker changed; not overwriting')
        return
    if updated == text:
        print('Public download links are already enabled')
        return
    if gh(f'repos/{repo}/git/ref/heads/main')['object']['sha'] != commit:
        raise ValueError('Main has advanced; skipping README update')
    gh(path, '--method', 'PUT', '--input', '-', data={
        'message': f'docs: activate verified v{version} download links',
        'content': base64.b64encode(updated.encode()).decode(),
        'sha': current['sha'], 'branch': 'main'})
    print('Verified public package downloads and enabled README links')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repo')
    parser.add_argument('version')
    parser.add_argument('commit')
    args = parser.parse_args()
    activate(args.repo, args.version, args.commit)

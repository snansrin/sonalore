"""Enable README download links only after the public release files are verified."""
import argparse
import base64
import hashlib
import json
import re
import subprocess
from urllib.request import urlopen
import time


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


def verify_release(repo, version):
    tag = 'v' + version
    release = gh(f'repos/{repo}/releases/tags/{tag}')
    if release['draft'] or release['tag_name'] != tag:
        raise ValueError('Release is not public')
    assets = {a['name']: a for a in release['assets'] if a['state'] == 'uploaded' and a['size'] > 0}
    links = {}
    for platform in ('windows', 'linux'):
        name = f'SonaLore-{version}-{platform}.zip'
        checksum = name + '.sha256'
        urls = [f'https://github.com/{repo}/releases/download/{tag}/{n}' for n in (name, checksum)]
        for n, url in zip((name, checksum), urls):
            if assets[n]['browser_download_url'] != url:
                raise ValueError('Unexpected download URL')
        payload = fetch_public(urls[0], 50 * 1024**2)
        digest = fetch_public(urls[1], 4096).decode('ascii').split()[0]
        if len(payload) != assets[name]['size'] or hashlib.sha256(payload).hexdigest() != digest:
            raise ValueError('Public download checksum mismatch')
        links[platform] = urls[0]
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


def activate(repo, version):
    links = verify_release(repo, version)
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
    gh(path, '--method', 'PUT', '--input', '-', data={
        'message': f'docs: activate verified v{version} download links',
        'content': base64.b64encode(updated.encode()).decode(),
        'sha': current['sha'], 'branch': 'main'})
    print('Verified public package downloads and enabled README links')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repo')
    parser.add_argument('version')
    args = parser.parse_args()
    activate(args.repo, args.version)

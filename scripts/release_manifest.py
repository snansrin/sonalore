"""Create a verification manifest for a version-tagged Sonalore wheel."""
import argparse
import hashlib
import json
import re
import tomllib
from email import message_from_bytes
from pathlib import Path
from zipfile import ZipFile


def manifest(folder, tag, commit):
    project = tomllib.loads(Path('pyproject.toml').read_text(encoding='utf-8'))['project']
    version = project['version']
    if tag != f'v{version}':
        raise ValueError(f'Yayın etiketi v{version} olmalı.')
    if not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise ValueError('Tam Git commit kimliği gerekli.')
    wheels = list(folder.glob('*.whl'))
    if len(wheels) != 1:
        raise ValueError('Tam olarak bir wheel paketi gerekli.')
    wheel = wheels[0]
    with ZipFile(wheel) as archive:
        metadata_path = next((name for name in archive.namelist()
                              if name.endswith('.dist-info/METADATA')), None)
        if metadata_path is None:
            raise ValueError('Wheel paket üst verisi bulunamadı.')
        metadata = message_from_bytes(archive.read(metadata_path))
        if (metadata['Name'], metadata['Version']) != (project['name'], version):
            raise ValueError('Wheel adı veya sürümü proje tanımıyla eşleşmiyor.')
    with wheel.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(schema_version=1, project=project['name'], version=version, tag=tag, commit=commit,
                artifacts=[dict(filename=wheel.name, bytes=wheel.stat().st_size, sha256=digest)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('tag')
    parser.add_argument('commit')
    args = parser.parse_args()
    try:
        data = manifest(args.folder, args.tag, args.commit)
    except (OSError, ValueError) as error:
        parser.exit(1, f'Yayın paketi doğrulanamadı: {error}\n')
    (args.folder/'release-manifest.json').write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()

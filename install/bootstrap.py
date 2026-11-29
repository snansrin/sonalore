"""Install verified pinned SonaLore source without retaining a Git clone."""
import argparse, hashlib, json, subprocess, sys, tempfile
from pathlib import Path, PurePosixPath
from urllib.request import urlopen
from zipfile import ZipFile

BUNDLE=Path(__file__).resolve().parent

def extract(archive, manifest, target):
    with ZipFile(archive) as z:
        roots=[n[:-len('pyproject.toml')] for n in z.namelist()
               if n.count('/')==1 and n.endswith('/pyproject.toml')]
        if len(roots)!=1:
            raise ValueError('Invalid source archive')
        for item in manifest['files']:
            name=item['path']
            path=PurePosixPath(name)
            if path.is_absolute() or '..' in path.parts or '\\' in name:
                raise ValueError('Invalid path')
            info=z.getinfo(roots[0]+name)
            if info.file_size!=item['size']:
                raise ValueError('Size mismatch: '+name)
            data=z.read(info)
            digest=hashlib.sha1(('blob %d\0'%len(data)).encode('ascii')+data).hexdigest()
            if digest!=item['sha']:
                raise ValueError('Source verification failed: '+name)
            out=target.joinpath(*path.parts)
            out.parent.mkdir(parents=True,exist_ok=True)
            out.write_bytes(data)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--yes',action='store_true')
    p.add_argument('--no-launch',action='store_true')
    a=p.parse_args()
    if not (3,10)<=sys.version_info[:2]<=(3,12):
        p.exit(1,'Python 3.10–3.12 gerekli.\n')
    try:
        import tkinter
        import venv
        m=json.loads((BUNDLE/'source-manifest.json').read_text(encoding='utf-8'))
        commit=m['commit']
        if len(commit)!=40 or any(c not in '0123456789abcdef' for c in commit):
            raise ValueError('Invalid commit')
        print('SonaLore Studio '+m['version']+' kaynak ön sürümü')
        print('Sabit kaynak ve Python paketleri indirilecek; Git klonlanmaz. Model kurulumu ayrı onay ister.')
        if not a.yes and input('Kurulum başlasın mı? [e/H] ').strip().casefold() not in ('e','evet','y','yes'):
            return 0
        with tempfile.TemporaryDirectory(prefix='sonalore-setup-') as tmp:
            root=Path(tmp)
            src=root/'src'; src.mkdir()
            dist=root/'bundle'; dist.mkdir()
            archive=root/'source.zip'
            with urlopen('https://codeload.github.com/snansrin/sonalore/zip/'+commit,timeout=90) as response:
                data=response.read(12*1024**2+1)
            if len(data)>12*1024**2:
                raise ValueError('Archive too large')
            archive.write_bytes(data)
            extract(archive,m,src)
            archive.unlink()
            print('Kaynak bütünlüğü doğrulandı. Kurulum paketi hazırlanıyor.',flush=True)
            subprocess.run([sys.executable,'-m','pip','--disable-pip-version-check','wheel','--no-cache-dir',
                            '--no-deps','--wheel-dir',str(dist),str(src)],cwd=root,check=True)
            wheels=list(dist.glob('sonalore-*.whl'))
            if len(wheels)!=1 or not wheels[0].name.startswith('sonalore-'+m['version']+'-'):
                raise ValueError('Wheel version mismatch')
            wheel=wheels[0]
            (dist/'bundle.json').write_text(json.dumps(dict(filename=wheel.name,bytes=wheel.stat().st_size,
                 sha256=hashlib.sha256(wheel.read_bytes()).hexdigest())),encoding='utf-8')
            (dist/'install_bundle.py').write_bytes((src/'scripts/install_bundle.py').read_bytes())
            (dist/'SonaLore-quill-v5.ico').write_bytes((src/'SonaLore-quill-v5.ico').read_bytes())
            command=[sys.executable,str(dist/'install_bundle.py'),'--yes']
            if a.no_launch: command.append('--no-launch')
            subprocess.run(command,cwd=dist,check=True)
        print('Geçici kurulum dosyaları temizlendi.')
        return 0
    except (OSError,ValueError,KeyError,ImportError,EOFError,subprocess.SubprocessError) as e:
        p.exit(1,'Kurulum tamamlanamadı: '+str(e)+'\n')

if __name__=='__main__':
    raise SystemExit(main())

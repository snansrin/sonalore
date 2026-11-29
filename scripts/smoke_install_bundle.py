"""Exercise the actual extracted release ZIP in a fresh isolated environment."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile
if __package__:
    from .install_bundle import long_path
else:
    from install_bundle import long_path


def run_smoke(bundle, version):
    bundle = bundle.resolve()
    expected = bundle.with_suffix('.zip.sha256').read_text(encoding='ascii').split()[0]
    assert hashlib.sha256(bundle.read_bytes()).hexdigest() == expected, 'ZIP checksum mismatch'
    parent = Path(tempfile.gettempdir())
    with tempfile.TemporaryDirectory(dir=long_path(parent), prefix='sonalore-install-smoke-') as temp:
        # cmd.exe needs a normal working directory. The cleanup and size scan
        # must also reach deeply nested dependency files on older Windows hosts.
        root = parent / Path(temp).name
        extracted = root/'extracted'
        extracted.mkdir()
        with ZipFile(bundle) as archive:
            assert all('/' not in n and '\\' not in n and n not in ('.','..') for n in archive.namelist())
            archive.extractall(extracted)
        env = dict(os.environ, LOCALAPPDATA=str(root/'local'), XDG_DATA_HOME=str(root/'data'),
                   HF_HUB_OFFLINE='1', PYTHONNOUSERSITE='1', SONALORE_NO_SHORTCUT='1')
        env.pop('PYTHONPATH', None)
        def run(args, cwd=extracted):
            subprocess.run([str(x) for x in args], cwd=cwd, env=env, check=True, timeout=900)
        # Exercise user-facing scripts, not only installer functions.
        if os.name == 'nt':
            run(['cmd.exe','/d','/c','Setup.cmd','--yes','--no-launch'])
            app = root/'local'/'SonaLoreApp'
            python = app/'runtime'/'Scripts'/'python.exe'
        else:
            run(['sh','setup.sh','--yes','--no-launch'])
            app = root/'data'/'sonalore-app'
            python = app/'runtime'/'bin'/'python'
        marker = app/'installed.json'
        before = marker.stat().st_mtime_ns
        info=json.loads(marker.read_text())
        assert info['wheel'].startswith('sonalore-'+version+'-')
        cached=app/'update-wheels'/info['wheel']
        assert hashlib.sha256(cached.read_bytes()).hexdigest()==info['sha256']
        assert not (app/'update-pending.json').exists()
        # Verify imports and a real Tk workspace from installed files, without model downloads.
        code = """from importlib.metadata import version
from importlib.resources import files
import sonalore
import faster_whisper
from sonalore.desktop import Studio
from sonalore.ui_theme import create_root
from sonalore.privacy import private_home
assert version('sonalore') == sonalore.__version__ == EXPECTED
assert files('sonalore').joinpath('logo.png').read_bytes().startswith(b'\\x89PNG\\r\\n\\x1a\\n')
root = create_root()
root.withdraw()
try:
    app = Studio(root, private_home())
    assert app.navigation.view == 'records'
    app.navigation.switch('memory')
    root.update_idletasks()
    root.update()
finally:
    root.destroy()
""".replace('EXPECTED',repr(version))
        run([python,'-I','-c',code],cwd=app)
        def runtime_bytes():
            return sum(p.stat().st_size for p in Path(long_path(app/'runtime')).rglob('*') if p.is_file() and not p.is_symlink())
        first_size = runtime_bytes()
        first_python = python.stat()
        run([sys.executable,extracted/'install_bundle.py','--yes','--no-launch'])
        assert marker.stat().st_mtime_ns == before, 'Identical install did not reuse runtime'
        assert os.path.samestat(first_python, python.stat()), 'Runtime interpreter was replaced'
        second_size = runtime_bytes()
        assert second_size == first_size, 'Identical install changed runtime size'
        assert list(app.rglob('pyvenv.cfg')) == [app/'runtime'/'pyvenv.cfg']
        print('Runtime logical bytes before and after identical install:', first_size, second_size)
        assert not (app/'.git').exists()
        print('Verified actual extracted installer and installed Studio', bundle.name)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('bundle',type=Path)
    p.add_argument('version')
    a=p.parse_args()
    run_smoke(a.bundle,a.version)

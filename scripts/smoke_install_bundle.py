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


def run_smoke(bundle, version):
    bundle = bundle.resolve()
    expected = bundle.with_suffix('.zip.sha256').read_text(encoding='ascii').split()[0]
    assert hashlib.sha256(bundle.read_bytes()).hexdigest() == expected, 'ZIP checksum mismatch'
    with tempfile.TemporaryDirectory(prefix='sonalore-install-smoke-') as temp:
        root = Path(temp)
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
        assert json.loads(marker.read_text())['wheel'].startswith('sonalore-'+version+'-')
        # Verify imports and a real Tk workspace from installed files, without model downloads.
        code = """from importlib.metadata import version
import sonalore
import faster_whisper
from sonalore.desktop import Studio
from sonalore.ui_theme import create_root
from sonalore.privacy import private_home
assert version('sonalore') == sonalore.__version__ == EXPECTED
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
        run([sys.executable,extracted/'install_bundle.py','--yes','--no-launch'])
        assert marker.stat().st_mtime_ns == before, 'Identical install did not reuse runtime'
        assert not (app/'.git').exists()
        print('Verified actual extracted installer and installed Studio', bundle.name)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('bundle',type=Path)
    p.add_argument('version')
    a=p.parse_args()
    run_smoke(a.bundle,a.version)

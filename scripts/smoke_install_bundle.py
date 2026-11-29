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


def run_smoke(bundle, version, previous_bundle=None, manifest_path=None):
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
        if previous_bundle is not None:
            exercise_upgrade(previous_bundle, manifest_path, extracted, root, app, python,
                             first_python, env, run, runtime_bytes, version)

def exercise_upgrade(previous_bundle, manifest_path, extracted, root, app, python,
                     first_python, env, run, runtime_bytes, version):
    """Run the previous published launcher against the exact tested candidate.
    Only HTTP responses are simulated; actual pip install, health checks,
    rollback journal and retained runtime are exercised on both platforms.
    """
    previous_bundle=previous_bundle.resolve()
    assert hashlib.sha256(previous_bundle.read_bytes()).hexdigest()==previous_bundle.with_suffix(
        '.zip.sha256').read_text(encoding='ascii').split()[0]
    old= root/'previous'
    old.mkdir()
    with ZipFile(previous_bundle) as archive:
        assert all('/' not in n and chr(92) not in n and n not in ('.','..') for n in archive.namelist())
        archive.extractall(old)
    # Reinstall the previously released package using its actual installer.
    run([sys.executable,old/'install_bundle.py','--yes','--no-launch'])
    old_marker=json.loads((app/'installed.json').read_text())
    assert old_marker['wheel']!=f'sonalore-{version}-py3-none-any.whl'
    assert os.path.samestat(first_python,python.stat())
    # Verify data survives; no production archive or model is accessed.
    data= root/'local'/'SonaLoreData' if os.name=='nt' else root/'data'/'sonalore'
    data.mkdir(mode=0o700,parents=True,exist_ok=True)
    sentinel=data/'upgrade-qa-sentinel.txt'
    sentinel.write_text('keep user data',encoding='utf-8')
    candidate=extracted/f'sonalore-{version}-py3-none-any.whl'
    manifest=manifest_path.resolve()
    # Run the exact old launch_studio.py under its own installed interpreter.
    # Fixture responses mimic official GitHub Release asset metadata, not a fake pip.
    harness = """import importlib.util,json,os,sys
from pathlib import Path
from unittest.mock import patch
root,wheel,manifest=map(Path,sys.argv[1:])
spec=importlib.util.spec_from_file_location('published_launcher',root/'launch_studio.py')
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
raw=manifest.read_bytes()
meta=json.loads(raw)
payload=wheel.read_bytes()
base=f'https://github.com/snansrin/sonalore/releases/download/{meta["tag"]}/'
assets={wheel.name:payload,'release-manifest.json':raw}
release=[dict(draft=False,tag_name=meta['tag'],target_commitish=meta['commit'],
    assets=[dict(name=name,state='uploaded',size=len(data),browser_download_url=base+name)
            for name,data in assets.items()])]
def fetch(url,limit,timeout=5):
    if url.startswith('https://api.github.com/repos/snansrin/sonalore/releases?'):
        return json.dumps(release).encode()
    return assets[url.removeprefix(base)]
os.environ['HF_HUB_OFFLINE']='0'
os.environ['SONALORE_AUTO_UPDATE']='1'
with module.exclusive(root), patch.object(module,'public_bytes',side_effect=fetch):
    notice=module.auto_update(root,Path(sys.executable))
    assert notice and meta['version'] in notice,notice
"""
    run([python,'-I','-c',harness,app,candidate,manifest],cwd=app)
    current=json.loads((app/'installed.json').read_text())
    assert current['wheel']==candidate.name
    assert current['sha256']==hashlib.sha256(candidate.read_bytes()).hexdigest()
    assert not (app/'update-pending.json').exists()
    assert {p.name for p in (app/'update-wheels').glob('*.whl')}=={candidate.name}
    assert sentinel.read_text(encoding='utf-8')=='keep user data'
    assert os.path.samestat(first_python,python.stat())
    assert list(app.rglob('pyvenv.cfg'))==[app/'runtime'/'pyvenv.cfg']
    assert not (app/'.git').exists()
    run([python,'-I','-c',
         'import sys,sonalore; assert sonalore.__version__==sys.argv[1]',version],cwd=app)
    print('Verified real automatic update:',old_marker['wheel'],'->',candidate.name,
          '; one runtime, preserved data, runtime bytes:',runtime_bytes())


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('bundle',type=Path)
    p.add_argument('version')
    p.add_argument('--previous-bundle',type=Path)
    p.add_argument('--manifest',type=Path)
    a=p.parse_args()
    if bool(a.previous_bundle)!=bool(a.manifest): p.error('previous bundle and manifest are both required')
    run_smoke(a.bundle,a.version,a.previous_bundle,a.manifest)

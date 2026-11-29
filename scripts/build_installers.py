"""Create small, platform-specific installer bundles from the tested wheel."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]


def build(folder, output):
    wheels = list(folder.glob('sonalore-*.whl'))
    if len(wheels) != 1:
        raise ValueError('Exactly one SonaLore wheel required.')
    wheel = wheels[0]
    manifest = {'filename': wheel.name, 'bytes': wheel.stat().st_size,
                'sha256': hashlib.sha256(wheel.read_bytes()).hexdigest()}
    output.mkdir(parents=True, exist_ok=True)
    version = wheel.name.split('-')[1]
    for platform in ('windows', 'linux'):
        archive = output/f'SonaLore-{version}-{platform}.zip'
        with ZipFile(archive,'w',compression=ZIP_DEFLATED) as z:
            z.write(wheel,wheel.name)
            z.write(ROOT/'scripts'/'install_bundle.py','install_bundle.py')
            z.write(ROOT/'LICENSE','LICENSE')
            z.writestr('bundle.json',json.dumps(manifest,indent=2))
            if platform=='windows':
                z.write(ROOT/'SonaLore-quill-v5.ico','SonaLore-quill-v5.ico')
                z.writestr('Setup.cmd',"@echo off\r\nsetlocal\r\ncd /d \"%~dp0\"\r\nwhere py >nul 2>nul\r\nif errorlevel 1 goto path_python\r\nfor %%V in (3.12 3.11 3.10) do (\r\n  py -%%V -c \"import tkinter, venv\" >nul 2>nul\r\n  if not errorlevel 1 (\r\n    py -%%V install_bundle.py %*\r\n    goto done\r\n  )\r\n)\r\n:path_python\r\nwhere python >nul 2>nul\r\nif errorlevel 1 goto missing\r\npython -c \"import sys,tkinter,venv; assert (3,10) <= sys.version_info[:2] <= (3,12)\" >nul 2>nul\r\nif errorlevel 1 goto missing\r\npython install_bundle.py %*\r\ngoto done\r\n:missing\r\necho Python 3.10-3.12 with Tk is required.\r\necho https://www.python.org/downloads/windows/\r\nwhere winget >nul 2>nul\r\nif errorlevel 1 goto failed\r\nchoice /C YN /M \"Install official Python 3.12 with WinGet\"\r\nif errorlevel 2 goto failed\r\nwinget install --id Python.Python.3.12 --exact --source winget --accept-package-agreements --accept-source-agreements\r\nif errorlevel 1 goto failed\r\necho Open Setup.cmd again after installation completes.\r\npause\r\nexit /b 0\r\n:failed\r\npause\r\nexit /b 1\r\n:done\r\nset \"code=%errorlevel%\"\r\nif /I not \"%~1\"==\"--yes\" pause\r\nexit /b %code%\r\n")
                instruction='Extract the ZIP. Double-click Setup.cmd. If a supported Python is missing, approve official Python 3.12 installation via WinGet or install it from python.org. Approve dependency installation. Use the desktop shortcut after setup.'
            else:
                z.writestr('setup.sh','#!/bin/sh\nset -eu\ncd "$(dirname "$0")"\nexec python3 install_bundle.py "$@"\n')
                instruction='Extract the ZIP. Install Python 3.10-3.12, venv, Tk and FFmpeg from your distro; then run sh setup.sh. Use the printed SonaLore.sh launcher.'
            z.writestr('INSTALL.txt',instruction+'\nGit is not needed. The extracted folder may be removed after installation. Models may need separate consent in Studio. Existing user data is not deleted.\n')
        with archive.open('rb') as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        archive.with_suffix('.zip.sha256').write_text(digest+'  '+archive.name+'\n',encoding='ascii')
    return output


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('wheel_folder',type=Path)
    p.add_argument('output',type=Path)
    args=p.parse_args()
    build(args.wheel_folder,args.output)


if __name__=='__main__':
    main()

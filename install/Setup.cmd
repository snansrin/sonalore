@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 goto path_python
for %%V in (3.12 3.11 3.10) do (
  py -%%V -c "import tkinter, venv" >nul 2>nul
  if not errorlevel 1 (
    py -%%V bootstrap.py %*
    goto done
  )
)
:path_python
where python >nul 2>nul
if errorlevel 1 goto missing
python -c "import sys,tkinter,venv; assert (3,10) <= sys.version_info[:2] <= (3,12)" >nul 2>nul
if errorlevel 1 goto missing
python bootstrap.py %*
goto done
:missing
echo Python 3.10-3.12 with Tk is required.
echo https://www.python.org/downloads/windows/
where winget >nul 2>nul
if errorlevel 1 goto failed
choice /C YN /M "Install official Python 3.12 with WinGet"
if errorlevel 2 goto failed
winget install --id Python.Python.3.12 --exact --source winget --accept-package-agreements --accept-source-agreements
if errorlevel 1 goto failed
echo Open Setup.cmd again after installation completes.
pause
exit /b 0
:failed
pause
exit /b 1
:done
set "code=%errorlevel%"
if /I not "%~1"=="--yes" pause
exit /b %code%

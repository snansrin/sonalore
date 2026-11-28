@echo off
cd /d "%~dp0"
call sonalore.cmd --update-only
if errorlevel 1 exit /b 1
powershell -NoProfile -Command "$w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'SonaLore Studio.lnk')); $s.TargetPath=(Join-Path (Get-Location) 'SonaLore.vbs'); $s.WorkingDirectory=(Get-Location).Path; $s.Save()"
if errorlevel 1 exit /b 1
start "" "%~dp0SonaLore.vbs"

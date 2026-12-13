@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%CD%\stop_veda.ps1" -Project "%CD%"
exit /b %errorlevel%

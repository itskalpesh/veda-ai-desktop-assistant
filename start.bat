@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "VEDA_PYTHON=%CD%\.venv\Scripts\python.exe"
if not exist "%CD%\.venv" mkdir "%CD%\.venv"
if not exist "%CD%\.venv\Temp" mkdir "%CD%\.venv\Temp"
set "TEMP=%CD%\.venv\Temp"
set "TMP=%CD%\.venv\Temp"

if not exist "%VEDA_PYTHON%" (
    echo Creating the project virtual environment...
    python -m venv "%CD%\.venv"
    if errorlevel 1 goto :setup_failed
)

if not exist "%VEDA_PYTHON%" (
    echo Could not find the virtual environment Python at:
    echo "%VEDA_PYTHON%"
    goto :setup_failed
)

"%VEDA_PYTHON%" -m pip --version >nul 2>&1
if errorlevel 1 (
    echo Repairing pip in the project virtual environment...
    "%VEDA_PYTHON%" -m ensurepip --upgrade
    if errorlevel 1 goto :setup_failed
)

"%VEDA_PYTHON%" -c "import importlib.util as u; from importlib.metadata import version; assert all(u.find_spec(m) for m in ['fastapi','uvicorn','multipart','pypdf','faster_whisper']); version('av'); version('piper-tts')" >nul 2>&1
if errorlevel 1 (
    echo Installing project dependencies from requirements.txt...
    "%VEDA_PYTHON%" -m pip install --disable-pip-version-check -r requirements.txt
    if errorlevel 1 goto :setup_failed
)

"%VEDA_PYTHON%" -c "import importlib.util as u; from importlib.metadata import version; assert all(u.find_spec(m) for m in ['fastapi','uvicorn','multipart','pypdf','faster_whisper']); version('av'); version('piper-tts')" >nul 2>&1
if errorlevel 1 (
    echo Dependency verification failed. Review the install error above.
    goto :setup_failed
)

echo Checking local inference runtime and model assets...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%CD%\setup_assets.ps1" -Project "%CD%" -Python "%VEDA_PYTHON%"
if errorlevel 1 echo Runtime/model download was unavailable. VEDA will still open; local inference needs these assets.

echo Setup is complete. Starting VEDA in the background...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%CD%\launch_veda.ps1" -Python "%VEDA_PYTHON%" -Project "%CD%"
exit /b 0

:setup_failed
echo VEDA setup could not complete.
echo Confirm Python 3.11 or newer is installed and internet access is available for package installation.
pause
exit /b 1

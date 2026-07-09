@echo off
rem Wordhord launcher — the 15-minute-stranger path.
rem Creates a venv on first run, installs deps, opens the app window.
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (
  set "PYLAUNCH=py -3"
) else (
  set "PYLAUNCH=python"
)

if not exist ".venv\Scripts\python.exe" (
  echo First run: creating a Python environment ^(one-time, ~a minute^)...
  %PYLAUNCH% -m venv .venv
  if errorlevel 1 (
    echo Could not create a Python environment. Install Python 3.10+ from python.org and run this again.
    pause
    exit /b 1
  )
  ".venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet
  if errorlevel 1 (
    echo Package install hit a problem. Check your internet connection and run this again.
    pause
    exit /b 1
  )
)

".venv\Scripts\python.exe" -m app.main %*
if errorlevel 1 pause
endlocal

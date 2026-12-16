@echo off
REM Gap + Weekly Trend - one-click start for Windows.
REM Creates a local Python environment the first time, then starts the app and opens the browser.
cd /d "%~dp0"
set "PY=py -3"
where py >nul 2>nul || set "PY=python"
if not exist ".venv\Scripts\python.exe" (
  echo Creating the Python environment ^(first run only^)...
  %PY% -m venv .venv || goto :error
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt || goto :error
".venv\Scripts\python.exe" app.py %*
if errorlevel 1 pause
goto :eof

:error
echo.
echo Setup failed. Python 3.10 or newer must be installed: https://www.python.org/downloads/
pause

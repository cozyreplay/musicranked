@echo off
rem Starts the MusicRanked server. The first run sets up a local virtual environment.
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" goto deps
echo Creating virtual environment...
where py >nul 2>nul
if errorlevel 1 (python -m venv .venv) else (py -3 -m venv .venv)
if errorlevel 1 goto nopython

:deps
".venv\Scripts\python.exe" -c "import flask, requests" >nul 2>nul
if not errorlevel 1 goto run
echo Installing dependencies...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed

:run
echo Starting MusicRanked at http://127.0.0.1:5000  (press Ctrl+C to stop)
rem Exit status 42 means an update was installed, so start again.
rem The brackets make Windows read this whole block before an update can change this file.
set MUSICRANKED_LAUNCHER=1
(
    ".venv\Scripts\python.exe" app.py
    if errorlevel 42 if not errorlevel 43 goto run
    if errorlevel 1 goto failed
    exit /b 0
)

:nopython
echo Could not create the virtual environment. Install Python 3.9+ from https://www.python.org/downloads/

:failed
rem Keep the window open so the error can be read
pause
exit /b 1

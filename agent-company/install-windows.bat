@echo off
rem One-time setup on Windows. Double-click this file, or run it from a terminal in this folder.
setlocal
cd /d "%~dp0"

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python is not installed. Get Python 3.10 or newer from https://www.python.org/downloads/
  echo and tick "Add python.exe to PATH" during install. Then run this file again.
  pause & exit /b 1
)
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" || (
  echo Python 3.10 or newer is needed. Install it from https://www.python.org/downloads/
  pause & exit /b 1
)

if not exist .venv (
  echo Creating virtual environment...
  %PY% -m venv .venv || (pause & exit /b 1)
)
echo Installing...
.venv\Scripts\python -m pip install --quiet --upgrade pip
.venv\Scripts\python -m pip install --quiet -e .[dev] || (pause & exit /b 1)

echo Running tests...
.venv\Scripts\python -m pytest -q || (echo Tests failed. Send the output above to whoever set this up. & pause & exit /b 1)

if not exist "%USERPROFILE%\agentco-53\company.txt" .venv\Scripts\agentco --home "%USERPROFILE%\agentco-53" init --company 53
if not exist "%USERPROFILE%\agentco-137\company.txt" .venv\Scripts\agentco --home "%USERPROFILE%\agentco-137" init --company 137

echo.
echo Done. Both companies are set up in MOCK mode (free, placeholder text):
echo   %USERPROFILE%\agentco-53
echo   %USERPROFILE%\agentco-137
echo Start one with start-53.bat or start-137.bat
pause

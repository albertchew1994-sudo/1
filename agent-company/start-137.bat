@echo off
rem Opens the 137-agent company dashboard at http://127.0.0.1:8737/
cd /d "%~dp0"
start "" http://127.0.0.1:8737/
.venv\Scripts\agentco --home "%USERPROFILE%\agentco-137" dashboard --port 8737
pause

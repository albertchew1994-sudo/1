@echo off
rem Opens the 53-agent company dashboard at http://127.0.0.1:8753/
cd /d "%~dp0"
start "" http://127.0.0.1:8753/
.venv\Scripts\agentco --home "%USERPROFILE%\agentco-53" dashboard --port 8753
pause

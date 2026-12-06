@echo off
cd /d "%~dp0"
echo Starting Anarish IoT - Amber Group AC R^&D Dashboard...
echo Open http://127.0.0.1:8080 in your browser.
python -m backend.server 8080 127.0.0.1
pause

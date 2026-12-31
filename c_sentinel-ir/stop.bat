@echo off
rem stop.bat [--wipe] - stop the stack; --wipe also deletes its data.
rem Author: Colile
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" scripts\manage.py stop %*
exit /b %errorlevel%

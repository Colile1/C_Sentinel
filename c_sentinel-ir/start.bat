@echo off
rem start.bat [--workflow] [--fresh] - start the stack. See scripts\manage.py.
rem Author: Colile
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Error: run setup.bat first.
    exit /b 1
)
".venv\Scripts\python.exe" scripts\manage.py start %*
exit /b %errorlevel%

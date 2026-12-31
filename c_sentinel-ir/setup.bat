@echo off
rem setup.bat - one-time setup. The work is in scripts\manage.py.
rem Author: Colile
setlocal
cd /d "%~dp0"
set "PY=py -3.11"
%PY% --version >nul 2>&1
if errorlevel 1 set "PY=python"
%PY% scripts\manage.py setup %*
exit /b %errorlevel%

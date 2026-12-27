@echo off
rem Double-click to install or update Freefall. No administrator rights and no PowerShell scripts needed.
setlocal
cd /d "%~dp0"
title Freefall
set "PY="
for %%v in (3.13 3.12 3.11 3.14) do if not defined PY py -%%v -c "" >nul 2>&1 && set "PY=py -%%v"
if not defined PY python -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1 && set "PY=python"
if not defined PY (
  echo Freefall needs Python 3.11 or newer: https://www.python.org/downloads/
  goto failed
)
%PY% packaging\install.py || goto failed
if not defined CI_NO_PAUSE start "" "%LOCALAPPDATA%\Programs\Freefall\.venv\Scripts\pythonw.exe" "%LOCALAPPDATA%\Programs\Freefall\packaging\freefall_app.py"
if not defined CI_NO_PAUSE timeout /t 8 >nul
exit /b 0
:failed
echo.
echo Something went wrong. The message above says what.
if not defined CI_NO_PAUSE pause
exit /b 1

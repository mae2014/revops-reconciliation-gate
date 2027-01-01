@echo off
rem Double-click installer for Windows: find a recent Python, then put Gate and its icon in this account.
setlocal
chcp 65001 <nul >nul
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONDONTWRITEBYTECODE=1
rem The checks read nothing (<nul): what the person types is for the journey only.
set "CHECK=import sys, pyexpat; sys.exit(sys.version_info < (3, 11))"

py -3 -c "%CHECK%" <nul >nul 2>&1
if not errorlevel 1 (
  py -3 -m local_app installer
  goto end
)
python -c "%CHECK%" <nul >nul 2>&1
if not errorlevel 1 (
  python -m local_app installer
  goto end
)
echo Il manque un programme gratuit : Python, version 3.11 ou plus recente.
echo 1. Telechargez-le sur https://www.python.org/downloads/
echo 2. Ouvrez le fichier telecharge et suivez les etapes.
echo 3. Double-cliquez de nouveau sur INSTALLER-WINDOWS.

:end
echo.
pause

@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>&1
if %errorlevel%==0 (
  py -3.13 --version >nul 2>&1
  if %errorlevel%==0 (
    py -3.13 run.py %*
    exit /b %errorlevel%
  )
  py -3 run.py %*
  exit /b %errorlevel%
)

where python >nul 2>&1
if %errorlevel%==0 (
  python run.py %*
  exit /b %errorlevel%
)

echo Python 3.11+ was not found in PATH. Install Python from https://www.python.org/downloads/
pause
exit /b 1

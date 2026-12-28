@echo off
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>&1
  if %errorlevel%==0 (
    ".venv\Scripts\python.exe" "%~dp0run.py" %*
    exit /b %errorlevel%
  )
)

where uv >nul 2>&1
if %errorlevel%==0 (
  uv run python "%~dp0run.py" %*
  exit /b %errorlevel%
)

where py >nul 2>&1
if %errorlevel%==0 (
  py -3.13 --version >nul 2>&1
  if %errorlevel%==0 (
    py -3.13 "%~dp0run.py" %*
    exit /b %errorlevel%
  )
  py -3.12 --version >nul 2>&1
  if %errorlevel%==0 (
    py -3.12 "%~dp0run.py" %*
    exit /b %errorlevel%
  )
  py -3 "%~dp0run.py" %*
  exit /b %errorlevel%
)

where python >nul 2>&1
if %errorlevel%==0 (
  python "%~dp0run.py" %*
  exit /b %errorlevel%
)

echo uv or Python 3.12+ was not found in PATH. Install uv from https://docs.astral.sh/uv/ or Python from https://www.python.org/downloads/
pause
exit /b 1

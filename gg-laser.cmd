@echo off
setlocal
set "GG_LASER_PYTHON=%~dp0.venv-windows\Scripts\python.exe"
if not exist "%GG_LASER_PYTHON%" set "GG_LASER_PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%GG_LASER_PYTHON%" (
  echo Run setup-windows.cmd first.
  exit /b 2
)
"%GG_LASER_PYTHON%" -X utf8 -B "%~dp0gg-laser" %*
exit /b %errorlevel%

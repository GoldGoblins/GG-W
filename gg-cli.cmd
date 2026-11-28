@echo off
setlocal
set "GG_CLI_LAUNCH_PYTHON=%~dp0.venv-windows\Scripts\python.exe"
if exist "%GG_CLI_LAUNCH_PYTHON%" goto launch
set "GG_CLI_LAUNCH_PYTHON=%~dp0.venv\Scripts\python.exe"
if exist "%GG_CLI_LAUNCH_PYTHON%" goto launch
set "GG_CLI_LAUNCH_DATA=%LOCALAPPDATA%"
if not defined GG_CLI_LAUNCH_DATA set "GG_CLI_LAUNCH_DATA=%USERPROFILE%\AppData\Local"
set "GG_CLI_LAUNCH_PYTHON=%GG_CLI_LAUNCH_DATA%\GoldGoblins\gg-terminal\venv\Scripts\python.exe"
if exist "%GG_CLI_LAUNCH_PYTHON%" goto launch
where py >nul 2>nul
if errorlevel 1 (
  echo GG CLI needs an installed Python environment. Run the Windows CLI installer first. 1>&2
  exit /b 2
)
py -3 -X utf8 -B "%~dp0gg-cli.py" %*
exit /b %errorlevel%
:launch
"%GG_CLI_LAUNCH_PYTHON%" -X utf8 -B "%~dp0gg-cli.py" %*
exit /b %errorlevel%

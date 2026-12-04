@echo off
rem Starts Inferra and opens it in your browser. It needs uv: https://docs.astral.sh/uv/getting-started/installation/
cd /d "%~dp0"
where uv >nul 2>nul
if errorlevel 1 (
  echo Inferra needs uv. Install it from https://docs.astral.sh/uv/getting-started/installation/ and start this again.
  pause
  exit /b 1
)
uv run inferra %*
if errorlevel 1 pause

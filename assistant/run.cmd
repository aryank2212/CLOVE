@echo off
rem Starts CLOVE on Windows. Logs: %USERPROFILE%\.local\state\clove\clove.log
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo CLOVE is not set up yet: run install.ps1 in the CLOVE folder first.
  exit /b 1
)
".venv\Scripts\python.exe" agent.py %*

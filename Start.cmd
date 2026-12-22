@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  call Setup.cmd
  if errorlevel 1 (
    echo Setup failed. See README.md for requirements.
    pause
    exit /b 1
  )
)
if not exist .venv\Scripts\python.exe exit /b 1
if exist bin\Release\Axis.Start.exe (
  bin\Release\Axis.Start.exe %*
) else (
  .venv\Scripts\python.exe app\server.py --open
)

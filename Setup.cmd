@echo off
cd /d "%~dp0"
where uv >nul 2>nul
if not errorlevel 1 (
  if not exist .venv\Scripts\python.exe uv venv --python 3.12 .venv
  uv pip install --python .venv\Scripts\python.exe -r requirements.txt
) else (
  if not exist .venv\Scripts\python.exe py -3.12 -m venv .venv
  .venv\Scripts\python.exe -m pip install -r requirements.txt
)
if errorlevel 1 exit /b 1
where dotnet >nul 2>nul
if not errorlevel 1 (
  if not exist bin\Release\Axis.Start.exe (
    dotnet build Axis.sln -c Release -p:Platform=x64
    if errorlevel 1 exit /b 1
  )
)
if not exist .cache\originals\slot.step (
  .venv\Scripts\python.exe -m tools.standards
  if errorlevel 1 exit /b 1
)
if not exist samples\AX-160.step .venv\Scripts\python.exe tools\specimen.py

@echo off
rem PocketLog launcher for Windows (run from a source checkout).
rem First run creates .venv and installs dependencies; later runs work offline.
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" goto :deps

echo Creating virtual environment in .venv ...
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 -m venv .venv
) else (
    python -m venv .venv
)
if not exist ".venv\Scripts\python.exe" (
    echo.
    echo Python 3.10 or newer is required. Install it from https://www.python.org/downloads/
    echo and tick "Add python.exe to PATH" during setup, then run this file again.
    pause
    exit /b 1
)

:deps
".venv\Scripts\python.exe" -c "import PySide6" >nul 2>nul
if %errorlevel%==0 goto :run
echo Installing dependencies from requirements.txt ...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo.
    echo Installing dependencies failed. Check your internet connection and try again.
    pause
    exit /b 1
)

:run
rem pythonw starts the app without leaving a console window open.
start "" ".venv\Scripts\pythonw.exe" -m pocketlog %*
endlocal

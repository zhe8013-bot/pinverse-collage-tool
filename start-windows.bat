@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  where py >nul 2>nul
  if errorlevel 1 (
    python -m venv .venv
  ) else (
    py -3.12 -m venv .venv
    if errorlevel 1 py -3.11 -m venv .venv
  )
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -c "import tkinter, PIL, numpy, scipy" >nul 2>nul
if errorlevel 1 (
  echo First run: installing Pillow, NumPy and SciPy. Internet is needed only for setup.
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto fail
  ".venv\Scripts\python.exe" -c "import tkinter, PIL, numpy, scipy" || goto fail
)
".venv\Scripts\python.exe" app.py
if errorlevel 1 goto fail
exit /b 0

:fail
echo.
echo Could not start. Install 64-bit Python 3.11 or 3.12 with Tcl/Tk enabled.
echo Then run this file again. See README.md for offline setup.
pause
exit /b 1

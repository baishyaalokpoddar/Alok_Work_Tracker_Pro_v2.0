@echo off
cd /d "%~dp0"
title Alok Work Tracker Pro - keep open while tracking
where py >nul 2>&1
if not errorlevel 1 (
 py -3 -c "import tkinter, sqlite3" >nul 2>&1
 if not errorlevel 1 goto launcher
)
python -c "import tkinter, sqlite3" >nul 2>&1
if errorlevel 1 goto missing
python tracker.py
goto finish
:launcher
py -3 tracker.py
:finish
if errorlevel 1 pause
exit /b
:missing
echo Python with Tk was not found. Install Python 3.11 or newer for Windows.
echo Include Tcl/Tk and the Python launcher, then reopen Start.cmd.
pause

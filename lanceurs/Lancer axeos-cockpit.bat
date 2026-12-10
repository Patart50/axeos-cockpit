@echo off
rem Double-clic : lance axeos-cockpit sans fenetre de console, la page s ouvre dans le navigateur.
cd /d "%~dp0.."
where pyw >nul 2>nul && (start "" pyw -3 axeos_cockpit.py --journal & exit /b)
where pythonw >nul 2>nul && (start "" pythonw axeos_cockpit.py --journal & exit /b)
echo Python 3.10 ou plus recent est requis : https://www.python.org/downloads/
pause

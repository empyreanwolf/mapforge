@echo off
rem Double-click to open the Tile Generator. First run installs Pillow and numpy.
cd /d "%~dp0"
python -m pip install -r requirements.txt --quiet
python -m mapforge gui
pause

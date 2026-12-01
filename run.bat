@echo off
cd /d "%~dp0"
python epg\build.py %*
echo.
pause

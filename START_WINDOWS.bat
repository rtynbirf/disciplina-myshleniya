@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 run.py --home .\data\runtime --port 8765
) else (
  python run.py --home .\data\runtime --port 8765
)
pause

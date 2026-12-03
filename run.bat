@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"

set "PY=%~dp0build\windows\QuestBuilder\runtime\python.exe"
if exist "%PY%" (
  "%PY%" -c "import sys; sys.path.insert(0, r'%ROOT%'); from quest_builder.app import main; raise SystemExit(main())"
  goto :eof
)

where py >nul 2>nul
if %errorlevel%==0 (
  py -3 run.py
  goto :eof
)

python run.py
if errorlevel 1 (
  echo.
  echo Не знайдено Python. Встановіть Python 3.11/3.12 або зберіть portable у build\windows\QuestBuilder\runtime
  pause
)

@echo off
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 -m venv .venv
) else (
  python -m venv .venv
)
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm --clean --windowed --name QuestBuilder --paths . --collect-all imageio_ffmpeg run.py
echo.
echo Готово: dist\QuestBuilder\QuestBuilder.exe
pause

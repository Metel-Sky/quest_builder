@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"

set "SRC=%cd%\quest_builder"
set "PORTABLE=%cd%\build\windows\QuestBuilder"
set "SITE=%PORTABLE%\runtime\Lib\site-packages\quest_builder"
set "DIST=%cd%\dist\portable\QuestBuilder"
set "PY=%PORTABLE%\runtime\python.exe"

if not exist "%PY%" (
  echo Немає portable runtime: %PORTABLE%\runtime
  exit /b 1
)
if not exist "%SRC%\__init__.py" (
  echo Немає вихідного пакету: %SRC%
  exit /b 1
)

echo Перевіряю PySide6 WebEngine...
"%PY%" -c "from PySide6.QtWebEngineWidgets import QWebEngineView" 1>nul 2>nul
if errorlevel 1 (
  echo Ставлю PySide6 Addons / залежності...
  "%PY%" -m pip install --upgrade "PySide6>=6.6,<6.10" "imageio-ffmpeg>=0.5" --no-warn-script-location
  if errorlevel 1 (
    echo Не вдалося встановити залежності. Спочатку: python -m ensurepip або get-pip.py у runtime.
    exit /b 1
  )
)

echo Оновлюю quest_builder у runtime...
if exist "%SITE%" rmdir /s /q "%SITE%"
mkdir "%SITE%" >nul
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$src = '%SRC%'; $dst = '%SITE%';" ^
  "Get-ChildItem -LiteralPath $src -Recurse -File | Where-Object { $_.Name -notlike '._*' -and $_.FullName -notmatch [regex]::Escape('\__pycache__\') } | ForEach-Object {" ^
  "  $rel = $_.FullName.Substring($src.Length).TrimStart('\');" ^
  "  $target = Join-Path $dst $rel;" ^
  "  $dir = Split-Path $target -Parent;" ^
  "  if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null };" ^
  "  Copy-Item -LiteralPath $_.FullName -Destination $target -Force" ^
  "}"
if errorlevel 1 exit /b 1

if exist "%cd%\examples" (
  if exist "%PORTABLE%\examples" rmdir /s /q "%PORTABLE%\examples"
  xcopy /e /i /q /y "%cd%\examples" "%PORTABLE%\examples" >nul
)

powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-ChildItem -LiteralPath '%PORTABLE%' -Recurse -Force -Filter '._*' -ErrorAction SilentlyContinue | Remove-Item -Force"

echo Копіюю у dist\portable...
if exist "%cd%\dist\portable" rmdir /s /q "%cd%\dist\portable"
mkdir "%cd%\dist\portable" >nul
xcopy /e /i /q /y "%PORTABLE%" "%DIST%" >nul

echo.
echo Готово: %DIST%
echo Запуск: %DIST%\QuestBuilder.bat
endlocal

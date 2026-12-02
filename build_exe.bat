@echo off
rem Build AEconv.exe (needs Python 3.11 with PyInstaller and Pillow).
rem Result: app\AEconv\AEconv.exe
cd /d "%~dp0"
py -3.11 -m PyInstaller --noconfirm --clean --windowed --name AEconv --icon assets\AEconv.ico ^
  --add-data "assets;assets" --add-data "profiles;profiles" ^
  --exclude-module numpy --exclude-module yaml --exclude-module charset_normalizer ^
  --distpath app --workpath build AEconv.pyw
copy /y tools\README_release.txt app\AEconv\README.txt >nul

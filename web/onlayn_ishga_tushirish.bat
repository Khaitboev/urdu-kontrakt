@echo off
chcp 65001 >nul
rem HEMIS va Billing'dan avtomatik yuklash oynasi. Birinchi marta kutubxona o'rnatiladi.
cd /d "%~dp0"
if not exist venv\Scripts\python.exe (
  echo Avval ishga_tushirish.bat ni ishga tushiring.
  pause
  exit /b 1
)
venv\Scripts\python -c "import playwright" 2>nul || venv\Scripts\pip install -r ..\integrations\onlayn\requirements.txt
venv\Scripts\python ..\integrations\onlayn\yuklash.py %*

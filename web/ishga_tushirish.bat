@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist venv (
  echo Birinchi ishga tushirish: kutubxonalar o'rnatilmoqda...
  python -m venv venv
)
rem Yangi versiyada qo'shilgan kutubxonalar ham o'rnatilsin (hammasi bor bo'lsa, tez o'tadi)
venv\Scripts\python -m pip install -q --disable-pip-version-check -r requirements.txt
start "" http://127.0.0.1:8000
venv\Scripts\python manage.py run %*
pause

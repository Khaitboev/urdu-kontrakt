@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Kontrakt bot
set PYTHONUTF8=1
echo ==================================================
echo   Kontrakt bot - avtomatik o'rnatish va ishga tushirish
echo ==================================================
echo.

rem ---------- Python ----------
set "PY="
python --version >nul 2>&1 && set "PY=python"
if not defined PY py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY goto nopython
for /f "delims=" %%v in ('%PY% --version') do echo Topildi: %%v

rem ---------- 1. Virtual muhit ----------
if exist "venv\Scripts\python.exe" goto venvok
echo.
echo [1/4] Virtual muhit yaratilmoqda...
%PY% -m venv venv
if errorlevel 1 goto failvenv
:venvok
set "VPY=venv\Scripts\python.exe"

rem ---------- 2. Kutubxonalar ----------
echo.
echo [2/4] Kutubxonalar o'rnatilmoqda (birinchi marta 1-3 daqiqa)...
"%VPY%" -m pip install --upgrade pip --quiet --disable-pip-version-check
"%VPY%" -m pip install -r requirements.txt --quiet --disable-pip-version-check
if errorlevel 1 goto failpip
rem Python 3.12.0-3.12.3 bilan mos aiogram versiyasini majburan o'rnatish
"%VPY%" -m pip install "aiogram>=3.20,<3.23" --quiet --disable-pip-version-check
if errorlevel 1 goto failpip
for /f "delims=" %%v in ('%VPY% -c "import aiogram;print(aiogram.__version__)"') do echo aiogram versiyasi: %%v
echo Kutubxonalar tayyor.

rem ---------- 3. Sozlamalar (.env) ----------
if exist ".env" goto envok
echo.
echo [3/4] Sozlamalar fayli (.env) yaratilmoqda
echo.
:asktoken
set "TOKEN="
set /p "TOKEN=@BotFather bergan tokenni qo'ying va Enter bosing: "
if "%TOKEN%"=="" goto asktoken
echo.
echo Telegram ID raqamingizni bilish uchun Telegram'da @userinfobot ga /start yozing.
echo Hozir bilmasangiz, Enter bosing - keyin .env faylida ADMIN_IDS= ga yozasiz.
set "ADMIN="
set /p "ADMIN=Telegram ID raqamingiz: "
> ".env" (
  echo BOT_TOKEN=%TOKEN%
  echo ADMIN_IDS=%ADMIN%
  echo ACADEMIC_YEAR=2026-2027
  echo DB_PATH=kontrakt.db
  echo DATA_SOURCE=site
  echo GOOGLE_CREDENTIALS=service_account.json
  echo GSHEETS_FOLDER_ID=1VjAwHYucvnwUH74SlQtdJJDhtwebHYq3
  echo SHARTNOMA_SHEET_ID=1xiOLWuQLbh8_IJxHprWfyXYh6q8q0ZvrLzLqsIp99sw
  echo SYNC_INTERVAL_MIN=5
)
echo .env yaratildi.
:envok

rem ---------- Google kaliti (sayt rejimida kerak emas) ----------
findstr /i /r /c:"^DATA_SOURCE=site" ".env" >nul && goto run
if exist "service_account.json.json" ren "service_account.json.json" "service_account.json"
if not exist "service_account.json" goto nokey
findstr /c:"service_account" "service_account.json" >nul || goto badkey

rem ---------- 4. Ishga tushirish ----------
:run
echo.
echo [4/4] Bot ishga tushmoqda. Birinchi sinxronlash 1-3 daqiqa oladi.
echo       BU OYNANI YOPMANG. To'xtatish uchun: Ctrl+C
echo.
"%VPY%" bot.py
echo.
echo Bot to'xtadi. Yuqoridagi xabarni o'qing yoki skrinshot qilib yuboring.
pause
exit /b 0

:nopython
echo [XATO] Python topilmadi.
echo python.org/downloads dan Python o'rnating va o'rnatishda "Add Python to PATH" belgisini qo'ying.
pause
exit /b 1
:failvenv
echo [XATO] Virtual muhit yaratilmadi. Yuqoridagi xabarni skrinshot qilib yuboring.
pause
exit /b 1
:failpip
echo [XATO] Kutubxonalar o'rnatilmadi. Internet ulanishini tekshiring yoki xabarni skrinshot qilib yuboring.
pause
exit /b 1
:nokey
echo [XATO] service_account.json topilmadi.
echo Google'dan yuklangan JSON kalitni shu papkaga service_account.json nomi bilan qo'ying:
echo   %CD%
pause
exit /b 1
:badkey
echo [XATO] service_account.json Google service account kaliti emasga o'xshaydi. Faylni qayta yuklab oling.
pause
exit /b 1

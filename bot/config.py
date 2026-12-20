import os
import sys

from dotenv import load_dotenv

load_dotenv()

# Umumiy yadro (hisob-kitob, rollar, baza, hisobotlar) repozitoriydagi backend/ papkasida
BACKEND_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from kontrakt.roles import ROLE_NAMES, UNIVERSITY_ROLES  # noqa: E402,F401
from kontrakt.settings import ACADEMIC_YEAR, DB_PATH, REPORT_YEAR  # noqa: E402,F401

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x.isdigit()}

# ---------------- Ma'lumot manbai ----------------
# "excel"  — ma'lumot botga Excel orqali yuklanadi (bot o'zi saqlaydi)
# "sheets" — talabalar, shartnomalar va to'lovlar Google Sheets'dan avtomatik o'qiladi (faqat o'qish)
# "site"   — ular UniContract sayti bazasidan (web/data/unicontract.db) o'qiladi (faqat o'qish)
DATA_SOURCE = os.getenv("DATA_SOURCE", "excel").strip().lower()
SITE_MODE = DATA_SOURCE == "site"
GOOGLE_MODE = DATA_SOURCE == "sheets"
# Tashqi manba (Sheets yoki sayt): bot ma'lumotni o'zi kiritmaydi, faqat o'qiydi
SHEETS_MODE = GOOGLE_MODE or SITE_MODE
_HERE = os.path.dirname(os.path.abspath(__file__))
SITE_DB_PATH = os.getenv("SITE_DB_PATH", os.path.join(_HERE, "..", "web", "data", "unicontract.db"))
SOURCE_FROM = "saytdan" if SITE_MODE else "Google Sheets'dan"

GOOGLE_CREDENTIALS = os.getenv("GOOGLE_CREDENTIALS", "service_account.json")
# Fakultet ishchi fayllari turgan papka («<Fakultet> 2026-2027» nomli Sheets fayllar)
GSHEETS_FOLDER_ID = os.getenv("GSHEETS_FOLDER_ID", "")
# Papka o'rniga aniq fayllar ro'yxati (ixtiyoriy): ID1,ID2,...
GSHEETS_FILE_IDS = [x for x in os.getenv("GSHEETS_FILE_IDS", "").replace(" ", "").split(",") if x]
# «Shartnoma 2026-2027» fayli (ixtiyoriy — shartnoma raqami va sanasini ko'rsatish uchun)
SHARTNOMA_SHEET_ID = os.getenv("SHARTNOMA_SHEET_ID", "")
SHARTNOMA_SHEET_NAME = os.getenv("SHARTNOMA_SHEET_NAME", "Shartnomalar")
SYNC_INTERVAL_MIN = int(os.getenv("SYNC_INTERVAL_MIN", "5" if SITE_MODE else "15"))
# Nomida shu so'zlar bo'lgan fayllar hisobga olinmaydi
SKIP_FILE_WORDS = ("namuna", "zaxira", "копия", "copy of", "jamlanma")

# Dekan o'rinbosarlariga PDF ko'rinishida beriladigan varaq (fakultet ishchi faylida)
SUMMARY_SHEET_NAME = os.getenv("SUMMARY_SHEET_NAME", "Umumiy ma'lumot")
# PDF qayta yaratilmasdan necha daqiqa saqlanadi (Google eksportini ortiqcha yuklamaslik uchun)
SUMMARY_PDF_CACHE_MIN = int(os.getenv("SUMMARY_PDF_CACHE_MIN", "10"))

# «Fakultetlar jamlanmasi 2026-2027» fayli (bo'sh bo'lsa papkadan nomi bo'yicha topiladi)
JAMLANMA_SHEET_ID = os.getenv("JAMLANMA_SHEET_ID", "")

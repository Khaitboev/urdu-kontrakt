import os

from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x.isdigit()}
ACADEMIC_YEAR = os.getenv("ACADEMIC_YEAR", "2026-2027")
DB_PATH = os.getenv("DB_PATH", "kontrakt.db")

ROLE_NAMES = {
    "student": "Talaba",
    "tutor": "Tyutor",
    "dean": "Dekan o'rinbosari",
    "dekan": "Dekan",
    "prorector": "Prorektor",
    "study_head": "O'quv ishlari boshqarmasi boshlig'i",
    "auditor": "Bosh auditor",
    "accountant": "Buxgalter",
    "admin": "Administrator",
}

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

# Hisobotlar qaysi yil bo'yicha: Sheets rejimida — barcha yillar jami (Jami varag'idagi
# «Qarzdorlik (kontrakt)» = «Jami shartnoma» − «Kontrakt to'lov» bilan bir xil)
REPORT_YEAR = ACADEMIC_YEAR   # barcha hisobotlar joriy o'quv yili (masalan 2026-2027) bo'yicha

# Dekan o'rinbosarlariga PDF ko'rinishida beriladigan varaq (fakultet ishchi faylida)
SUMMARY_SHEET_NAME = os.getenv("SUMMARY_SHEET_NAME", "Umumiy ma'lumot")
# PDF qayta yaratilmasdan necha daqiqa saqlanadi (Google eksportini ortiqcha yuklamaslik uchun)
SUMMARY_PDF_CACHE_MIN = int(os.getenv("SUMMARY_PDF_CACHE_MIN", "10"))

# Barcha fakultetlarni ko'radigan rahbariyat rollari (prorektor bilan bir xil huquq)
UNIVERSITY_ROLES = ("prorector", "study_head", "auditor")

# «Fakultetlar jamlanmasi 2026-2027» fayli (bo'sh bo'lsa papkadan nomi bo'yicha topiladi)
JAMLANMA_SHEET_ID = os.getenv("JAMLANMA_SHEET_ID", "")

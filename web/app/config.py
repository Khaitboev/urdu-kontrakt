"""Sozlamalar. Qiymatlarni muhit o'zgaruvchilari yoki web/.env orqali o'zgartirish mumkin."""
import os
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


def _load_env():
    if not ENV_FILE.exists():
        return
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env()

# Joriy o'quv yili boshlanish yili: 2026 → «2026–2027»
YEAR_START = int(os.environ.get("UNICONTRACT_YEAR_START", "2026"))
UNIVERSITY = os.environ.get("UNICONTRACT_UNIVERSITY", "Abu Rayhon Beruniy nomidagi Urganch davlat universiteti")
SESSION_HOURS = float(os.environ.get("UNICONTRACT_SESSION_HOURS", "12"))
# Ketma-ket shuncha noto'g'ri paroldan keyin login LOCK_MINUTES daqiqaga bloklanadi
LOGIN_MAX_FAILS = int(os.environ.get("UNICONTRACT_LOGIN_MAX_FAILS", "5"))
LOCK_MINUTES = float(os.environ.get("UNICONTRACT_LOCK_MINUTES", "15"))
# Bitta kompyuter (IP) dan har xil loginlarga urinish chegarasi
IP_MAX_FAILS = int(os.environ.get("UNICONTRACT_IP_MAX_FAILS", "20"))


def year_label(start: int) -> str:
    return f"{start}–{start + 1}"


CURRENT_YEAR = year_label(YEAR_START)
# Hisob-kitob jadvalidagi 4 ta avvalgi o'quv yili + joriy yil
ACADEMIC_YEARS = [year_label(YEAR_START - 4 + i) for i in range(5)]

PAYMENT_SOURCES = ["Bank", "Billing", "UzASBO", "Munis", "Boshqa"]
PAYMENT_KINDS = ["Kontrakt to‘lov", "Avvalgi yil qarzdorligi", "Kredit", "Boshqa"]
# Kontrakt qarzdorligiga qo'shilmaydigan to'lov shakllari (Sheets «Jami» formulasidagidek):
# ta'lim krediti alohida hisobda yuritiladi, «Boshqa» — kontraktga aloqasiz tushum
PAYMENT_KINDS_NOT_CONTRACT = ["Kredit", "Boshqa"]
PAYMENT_STATES = ["To‘g‘ri", "Noto‘g‘ri", "Tekshirilmagan"]
PAYMENT_PERIODS = ["Joriy yil", "Avvalgi yil"]
# Shu holatdagi to'lovlar hisob-kitobga qo'shilmaydi (Sheets'dagi qoida)
PAYMENT_EXCLUDED = "Noto‘g‘ri"
CHOICES = {
    "fund": ["Stipendiyasiz", "Stipendiyali"],
    "kind": ["Bazaviy shartnoma", "Tabaqalashtirilgan shartnoma"],
    "state": ["Tasdiqlangan", "Ko‘rib chiqilmoqda", "Bekor qilingan"],
    "external": ["Qabul qilindi", "Kutilmoqda", "Rad etildi"],
    "agreement": ["Asosiy shartnoma", "Qo‘shimcha kelishuv"],
}
MODES = ["Kunduzgi", "Kechki", "Sirtqi", "Masofaviy"]
LEVELS = ["Bakalavr", "Magistratura"]

"""UniContract sayti bazasi -> bot bazasi sinxronlash (DATA_SOURCE=site, faqat o'qish).

Sayt bazasi (web/data/unicontract.db) yagona manba: talabalar, shartnomalar va to'lovlar saytda
kiritiladi yoki import qilinadi, bot ularni har SYNC_INTERVAL_MIN daqiqada o'qiydi. Yozish sayt
bazasiga hech qachon qilinmaydi.

Ma'lumot Sheets sinxronlashdagi bilan bir xil ko'rinishga (FacultyData) keltiriladi va
sheets_sync.apply_sync orqali yoziladi, shuning uchun botning barcha hisobotlari, PDF ma'lumotnoma,
25/50/75/100 % ro'yxatlar va yangi to'lov xabarlari o'zgarishsiz ishlaydi.

Hisob saytdagi bilan bir xil:
  Jami shartnoma = avvalgi 4 yil + joriy yil;
  Jami to'langan = (avvalgi yillar − «avvalgi yil qoldig'i») + joriy yil to'lovlari;
  «Noto'g'ri» holatdagi to'lovlar o'tkazilmaydi; Kredit — alohida, Boshqa — kontraktga qo'shilmaydi.
Avvalgi yillarda to'langan qism botda bitta «Avvalgi yillar (sayt hisobi)» yozuvi sifatida ko'rinadi.
"""
import asyncio
import html
import json
import logging
import os
import re
import sqlite3
import sys
from pathlib import Path

import config
from sheets_sync import FacultyData, apply_sync

# Sayt kodi repozitoriyning web/ papkasida: hisob qoidalari undan olinadi (bitta joyda)
_WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
if _WEB not in sys.path:
    sys.path.insert(0, _WEB)
from app import calc  # noqa: E402

log = logging.getLogger(__name__)

OPENING_TX = "sayt-avvalgi-yillar"
ISO = re.compile(r"\d{4}-\d{2}-\d{2}")


def site_year(start):
    """Saytdagi yil yorlig'i «2026–2027» (en-dash) -> bot ko'rinishi «2026-2027»."""
    return f"{start}-{start + 1}"


def norm_status(s):
    return re.sub(r"[\'`‘’ʻʼ]", "", str(s or "")).strip().lower()


def norm_faculty(name):
    """Fakultet nomini solishtirish uchun: «Tarix va huquq fakulteti» == «tarix va huquq»."""
    s = re.sub(r"[\'`‘’ʻʼ\.]", "", str(name or "").lower())
    s = re.sub(r"\b(fakulteti|fakultet|факультети|факультет)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _kind(kind):
    k = norm_status(kind)
    if k.startswith("kredit"):
        return "kredit"
    if k.startswith("boshqa"):
        return "boshqa"
    return "kontrakt"


def _int(v):
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def open_site_db(path):
    """Sayt bazasini faqat o'qish uchun ochadi."""
    if not os.path.exists(path):
        raise FileNotFoundError(f"Sayt bazasi topilmadi: {path}")
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    try:
        con = sqlite3.connect(uri, uri=True, timeout=30)
        con.execute("SELECT 1 FROM students LIMIT 1")
    except sqlite3.OperationalError:
        # WAL rejimida -shm fayli yo'q bo'lsa «faqat o'qish» ochilmaydi — oddiy ulanish (faqat SELECT)
        con = sqlite3.connect(path, timeout=30)
    con.row_factory = sqlite3.Row
    return con


def read_site(con, year_start):
    """Sayt bazasidan -> (fakultetlar ro'yxati [FacultyData], shartnomalar {jshshir: [...]}, izohlar)"""
    cur_year = f"{year_start}–{year_start + 1}"
    prior_years = [site_year(year_start - 4 + i) for i in range(4)]
    bot_year = site_year(year_start)

    contracts = {r["student_id"]: r for r in con.execute("SELECT * FROM contracts WHERE year=?", (cur_year,))}
    pays = {}
    for p in con.execute("SELECT * FROM payments WHERE year=? ORDER BY date, id", (cur_year,)):
        pays.setdefault(p["student_id"], []).append(p)

    faculties, contracts_map = {}, {}
    no_pin = 0
    for s in con.execute("SELECT * FROM students ORDER BY faculty, id"):
        pin = re.sub(r"\D", "", s["pinfl"] or "")
        if len(pin) != 14:
            no_pin += 1
            continue
        fname = (s["faculty"] or "").strip() or "Fakultetsiz"
        fd = faculties.get(fname)
        if fd is None:
            fd = faculties[fname] = FacultyData(sheet_id="site:" + norm_faculty(fname), name=fname)
        c = contracts.get(s["id"])
        prior = [0, 0, 0, 0]
        if c is not None:
            try:
                prior = [_int(x) for x in json.loads(c["prior_years"] or "[]")][:4]
                prior += [0] * (4 - len(prior))
            except (ValueError, TypeError):
                pass
        amount = _int(c["amount"]) if c is not None else 0
        keys = c.keys() if c is not None else []
        credit_contract = _int(c["credit_contract"]) if "credit_contract" in keys else 0

        years = dict(zip(prior_years, prior))
        years[bot_year] = amount
        # Hisob — saytning yagona yadrosi (web/app/calc.py): bot ham saytdagi raqamlarni ko'rsatadi
        sums = calc.paid_sums(pays.get(s["id"], []))
        fig = calc.figures(c, sums["cur"], sums["old"]) if c is not None else None
        for p in pays.get(s["id"], []):
            if not calc.is_valid(p) or not ISO.fullmatch(p["date"] or ""):
                continue
            kind = _kind(p["kind"])
            fd.payments.append({
                "jshshir": pin, "date": p["date"], "amount": p["amount"], "kind": kind,
                "system": p["source"], "tx": f"{p['source']}:{p['txn']}",
                "purpose": p["purpose"] or "", "contract_no": c["number"] if c is not None else ""})
        # avvalgi yillarda to'langan (davr boshi qoldig'isiz) — bitta yozuv; davr boshi qoldig'i (2022 gacha)
        # Sheets'dagidek to'lov emas: alohida «Davr boshi» summasi (manfiy bo'lsa qarzni kamaytiradi)
        opening = fig["openingPaid"] if fig else 0
        if fig and fig["opening"]:
            years["Davr boshi"] = fig["opening"]
        if opening:
            fd.payments.append({
                "jshshir": pin, "date": f"{year_start}-08-31", "amount": opening, "kind": "kontrakt",
                "system": "Sayt", "tx": OPENING_TX,
                "purpose": "Avvalgi o'quv yillari uchun to'langan (sayt hisobi)", "contract_no": ""})
        fd.students.append({
            "row": s["id"], "jshshir": pin, "name": s["name"], "hemis_id": s["hemis_id"] or None,
            "group": s["grp"] or None, "edu_form": s["mode"] or None, "course": s["course"],
            "status": s["status"] or None, "credit_contract": credit_contract, "credit_paid": sums["credit"],
            # nazorat: saytdagi «Jami qarzdorlik» — apply_sync bot hisobini shu bilan solishtiradi
            "sheet_debt": fig["signedDebt"] if fig else -(sums["cur"] + sums["old"]),
            # joriy yil ko'rsatkichlari saytdagidek (to'langan, joriy qoldiq, avvalgi yil qoldig'i)
            "site": (fig["curPaid"], fig["balance"], fig["oldBalance"]) if fig else None,
            "opening": 0, "tutor": "", "years": years})
        if c is not None and (c["number"] or c["date"]):
            contracts_map[pin] = [(c["number"] or "—", c["date"] or None, c["kind"] or None, amount)]
    notes = []
    if no_pin:
        notes.append(f"ℹ️ JSHSHIRi yo'q yoki noto'g'ri talabalar botga o'tkazilmadi: {no_pin}")
    return list(faculties.values()), contracts_map, notes


def link_faculties(db, faculties):
    """Botdagi mavjud fakultetlarni (xodimlar biriktirilgan) sayt fakultetlariga nomi bo'yicha bog'laydi."""
    existing = db.all("SELECT id, name, sheet_id FROM faculties")
    by_sheet = {f["sheet_id"]: f for f in existing if f["sheet_id"]}
    by_norm = {}
    for f in existing:
        by_norm.setdefault(norm_faculty(f["name"]), f)
    with db.conn:
        for fd in faculties:
            if fd.sheet_id in by_sheet:
                continue
            f = by_norm.get(norm_faculty(fd.name))
            if f:
                db.conn.execute("UPDATE faculties SET sheet_id=? WHERE id=?", (fd.sheet_id, f["id"]))


def sync_once(db, path=None, year_start=None, now=None):
    """-> (hisobot matni, yangi to'lovlar)"""
    path = path or config.SITE_DB_PATH
    year_start = year_start or int(config.ACADEMIC_YEAR[:4])
    con = open_site_db(path)
    try:
        faculties, contracts_map, notes = read_site(con, year_start)
    finally:
        con.close()
    link_faculties(db, faculties)
    if db.get_meta("sync_source") != "site":
        # Sheets'dan saytga o'tish: tranzaksiya kalitlari boshqacha, shuning uchun birinchi yangilash
        # «birinchi sinxronlash» deb olinadi — eski to'lovlar uchun talabalarga ortiqcha xabar ketmaydi
        db.conn.execute("DELETE FROM meta WHERE key='last_sync'")
        db.conn.commit()
    report, new_payments = apply_sync(db, faculties, contracts_map, now=now, title="Sayt bazasidan yangilash",
                                     contracts_note=False)
    # Saytda yo'q (masalan, avval Sheets'dan kelgan, boshqa nomdagi fakultetdagi) talabalarni olib tashlash
    keep = {st["jshshir"] for fd in faculties for st in fd.students}
    stale = [r[0] for r in db.conn.execute("SELECT jshshir FROM students WHERE source='sheets'") if r[0] not in keep]
    if stale:
        with db.conn:
            for t in ("contracts", "payments", "students"):
                db.conn.executemany(f"DELETE FROM {t} WHERE source='sheets' AND jshshir=?", [(j,) for j in stale])
        notes.append(f"🧹 Saytda yo'q talabalar botdan olib tashlandi: {len(stale)}")
    db.set_meta("sync_source", "site")
    if notes:
        report += "\n" + "\n".join(notes)
        db.set_meta("last_sync_report", report)
    return report, new_payments


_lock = asyncio.Lock()


async def run_sync(db, bot=None):
    if _lock.locked():
        return "⏳ Yangilash allaqachon ketmoqda, birozdan so'ng qayta urinib ko'ring."
    async with _lock:
        try:
            report, new_payments = sync_once(db)
        except Exception as e:
            log.exception("Sayt bazasidan o'qishda xato")
            return f"❌ Sayt bazasidan o'qib bo'lmadi: {html.escape(str(e)[:200], quote=False)}"
    if bot and new_payments:
        from handlers.data_entry import notify_payments
        asyncio.create_task(notify_payments(bot, db, [(j, a, d, "kredit to'lovi" if k == "kredit" else "")
                                                      for j, a, d, k in new_payments]))
    return report


async def sync_loop(db, bot):
    while True:
        report = await run_sync(db, bot)
        log.info(re.sub(r"<[^>]+>", "", report))
        await asyncio.sleep(config.SYNC_INTERVAL_MIN * 60)


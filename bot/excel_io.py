"""Excel import (ma'lumot yuklash), shablon va hisobot eksporti."""
import datetime as dt
import io
import re
import sqlite3
from dataclasses import dataclass, field

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import config

# Varaq -> ustunlar: (kalit, sarlavha shablonda, [qabul qilinadigan sarlavhalar])
SHEETS = {
    "fakultetlar": ("Fakultetlar", [
        ("id", "ID", ["id", "fakultet_id", "n", "№"]),
        ("name", "Nomi", ["nomi", "fakultet", "fakultet_nomi", "name"]),
    ], ["name"]),
    "xodimlar": ("Xodimlar", [
        ("jshshir", "JSHSHIR", ["jshshir", "pinfl"]),
        ("full_name", "FISH", ["fish", "fio", "full_name", "familiya_ism_sharif", "xodim"]),
        ("role", "Rol", ["rol", "role", "lavozim"]),
        ("faculty", "Fakultet", ["fakultet", "fakultet_id", "faculty"]),
        ("phone", "Telefon", ["telefon", "phone", "tel"]),
    ], ["jshshir", "full_name", "role", "faculty"]),
    "talabalar": ("Talabalar", [
        ("jshshir", "JSHSHIR", ["jshshir", "pinfl"]),
        ("full_name", "FISH", ["fish", "fio", "full_name", "familiya_ism_sharif", "talaba"]),
        ("faculty", "Fakultet", ["fakultet", "fakultet_id", "faculty"]),
        ("group", "Guruh", ["guruh", "group"]),
        ("course", "Kurs", ["kurs", "course"]),
        ("tutor", "Tyutor JSHSHIR", ["tyutor_jshshir", "tyutor", "tutor"]),
        ("phone", "Telefon", ["telefon", "phone", "tel"]),
    ], ["jshshir", "full_name"]),
    "biriktirish": ("Biriktirish", [
        ("student", "Talaba JSHSHIR", ["talaba_jshshir", "jshshir", "talaba"]),
        ("tutor", "Tyutor JSHSHIR", ["tyutor_jshshir", "tyutor", "tutor"]),
    ], ["student", "tutor"]),
    "shartnomalar": ("Shartnomalar", [
        ("jshshir", "JSHSHIR", ["jshshir", "pinfl"]),
        ("number", "Shartnoma raqami", ["shartnoma_raqami", "raqam", "shartnoma", "number"]),
        ("year", "O'quv yili", ["oquv_yili", "yil", "year"]),
        ("amount", "Summa", ["summa", "shartnoma_summasi", "amount"]),
        ("date", "Sana", ["sana", "shartnoma_sanasi", "date"]),
        ("kind", "Turi", ["turi", "shartnoma_turi", "kind"]),
    ], ["jshshir", "number", "amount"]),
    "tolovlar": ("To'lovlar", [
        ("jshshir", "JSHSHIR", ["jshshir", "pinfl"]),
        ("year", "O'quv yili", ["oquv_yili", "yil", "year"]),
        ("amount", "Summa", ["summa", "tolov_summasi", "amount"]),
        ("date", "Sana", ["sana", "tolov_sanasi", "date"]),
        ("doc", "Hujjat raqami", ["hujjat_raqami", "hujjat", "doc", "tolov_hujjati"]),
        ("note", "Izoh", ["izoh", "note"]),
    ], ["jshshir", "amount", "date"]),
}
ORDER = ["fakultetlar", "xodimlar", "talabalar", "biriktirish", "shartnomalar", "tolovlar"]
ALLOWED = {
    "admin": set(ORDER),
    "accountant": {"talabalar", "biriktirish", "shartnomalar", "tolovlar"},
    "dean": {"biriktirish"},
    "dekan": {"biriktirish"},
}
if config.SHEETS_MODE:  # talabalar, shartnomalar va to'lovlar Google Sheets'dan keladi
    ALLOWED = {"admin": {"xodimlar", "biriktirish"},
               "accountant": {"biriktirish"}, "dean": {"biriktirish"}, "dekan": {"biriktirish"}}
EXAMPLES = {
    "fakultetlar": [1, "Iqtisodiyot fakulteti"],
    "xodimlar": ["31234567890123", "Aliyev Vali", "buxgalter", 1, "+998901234567"],
    "talabalar": ["51234567890123", "Karimova Nodira", 1, "IQ-21", 2, "31234567890124", "+998911234567"],
    "biriktirish": ["51234567890123", "31234567890124"],
    "shartnomalar": ["51234567890123", "K-2026/1543", config.ACADEMIC_YEAR, 12500000, "01.09.2026", "To'lov-kontrakt"],
    "tolovlar": ["51234567890123", config.ACADEMIC_YEAR, 3125000, "15.09.2026", "PP-88123", "Click"],
}
ROLE_ALIASES = {
    "dean": "dean", "dekan_orinbosari": "dean", "dekan_orinbosar": "dean", "dekan_muovini": "dean",
    "dekan": "dekan", "fakultet_dekani": "dekan",
    "prorektor": "prorector", "prorector": "prorector", "prorektor_oquv": "prorector",
    "oquv_ishlari_boshqarmasi_boshligi": "study_head", "oquv_boshqarmasi_boshligi": "study_head",
    "oquv_ishlari_boshligi": "study_head", "oquv_boshligi": "study_head", "study_head": "study_head",
    "bosh_auditor": "auditor", "auditor": "auditor",
    "admin": "admin", "administrator": "admin",
    "tutor": "tutor", "tyutor": "tutor", "tutor_": "tutor",
    "accountant": "accountant", "buxgalter": "accountant", "bugalter": "accountant", "hisobchi": "accountant",
}


def norm(s):
    s = str(s or "").strip().lower()
    s = re.sub(r"[\'`‘’ʻʼ\.]", "", s)
    s = re.sub(r"[\s\-/]+", "_", s)
    return s.strip("_")


def cell_jshshir(v):
    if v is None:
        return ""
    if isinstance(v, float):
        v = int(v)
    return re.sub(r"\D", "", str(v))


def cell_str(v):
    if v is None:
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = str(v).strip()
    return s or None


def cell_amount(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace(" ", "").replace(" ", "").replace("so'm", "").replace("сўм", "")
    if s.count(",") == 1 and "." not in s:
        s = s.replace(",", ".")
    s = s.replace(",", "")
    return float(s)


def cell_date(v):
    if v is None or v == "":
        return None
    if isinstance(v, (dt.datetime, dt.date)):
        return v.strftime("%Y-%m-%d")
    s = str(v).strip()
    for fmt in ("%d.%m.%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%y"):
        try:
            return dt.datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return s


@dataclass
class ImportResult:
    counts: dict = field(default_factory=dict)
    errors: list = field(default_factory=list)
    skipped_sheets: list = field(default_factory=list)
    new_payments: list = field(default_factory=list)  # (jshshir, amount, date, year)
    examples_skipped: int = 0

    def text(self):
        if not self.counts and not self.errors:
            return ("⚠️ Faylda tanish varaq topilmadi. Varaq nomlari: "
                    + ", ".join(SHEETS[k][0] for k in ORDER) + ". «📋 Shablon» dan foydalaning.")
        lines = ["📥 <b>Yuklash natijasi</b>"]
        for k in ORDER:
            if k in self.counts:
                lines.append(f"• {SHEETS[k][0]}: {self.counts[k]} ta qator qabul qilindi")
        if self.new_payments:
            lines.append(f"• Yangi to'lovlar: {len(self.new_payments)} ta")
        for s in self.skipped_sheets:
            if config.SHEETS_MODE and s == SHEETS["fakultetlar"][0]:
                lines.append(f"ℹ️ «{s}» varag'i o'tkazib yuborildi — fakultetlar " + ("saytdan" if config.SITE_MODE else "Google Sheets fayllaridan") + " olinadi")
            else:
                lines.append(f"⛔️ «{s}» varag'ini yuklashga huquqingiz yo'q — o'tkazib yuborildi")
        if self.examples_skipped:
            lines.append(f"ℹ️ Shablondagi namunaviy qatorlar ({self.examples_skipped} ta) o'tkazib yuborildi")
        if self.errors:
            lines.append(f"\n⚠️ Xatolar ({len(self.errors)} ta):")
            lines += [f"– {e}" for e in self.errors[:30]]
            if len(self.errors) > 30:
                lines.append(f"… yana {len(self.errors) - 30} ta")
        return "\n".join(lines)


def _resolve_faculty(db, v):
    s = cell_str(v)
    if not s:
        return None
    if s.isdigit():
        f = db.faculty(int(s))
    else:
        f = db.faculty_by_name(s)
    return f["id"] if f else None


def import_workbook(db, data: bytes, actor_role: str, actor_faculty, actor_tg) -> ImportResult:
    """actor_role: admin / accountant / dean. accountant va dean faqat o'z fakulteti bo'yicha yuklay oladi."""
    wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    res = ImportResult()
    by_key = {}
    for ws in wb.worksheets:
        k = norm(ws.title).replace("_", "")
        for key in SHEETS:
            if k == key or k == norm(SHEETS[key][0]).replace("_", ""):
                by_key[key] = ws
    allowed = ALLOWED[actor_role]
    restrict = actor_role != "admin"
    try:
        _import_sheets(db, by_key, allowed, restrict, actor_faculty, actor_tg, res)
        db.conn.commit()
    except Exception:
        db.conn.rollback()  # kutilmagan xatoda yarim yozilgan ma'lumot qolmasin
        raise
    finally:
        wb.close()
    return res


# Shablondagi namunaviy qatorlar JSHSHIRlari — unutib qoldirilsa bazaga tushmasligi uchun
EXAMPLE_IDS = {"31234567890123", "31234567890124", "51234567890123"}


def _import_sheets(db, by_key, allowed, restrict, actor_faculty, actor_tg, res):
    for key in ORDER:
        ws = by_key.get(key)
        if ws is None:
            continue
        title, cols, required = SHEETS[key]
        if key not in allowed:
            res.skipped_sheets.append(title)
            continue
        rows = ws.iter_rows(values_only=True)
        header = next(rows, None)
        if not header:
            continue
        hnorm = [norm(h) for h in header]
        idx = {}
        for ck, _, aliases in cols:
            for i, h in enumerate(hnorm):
                if h in aliases or h == norm(_):
                    idx[ck] = i
                    break
        missing = [ck for ck in required if ck not in idx]
        if missing:
            names = {ck: hdr for ck, hdr, _ in cols}
            res.errors.append(f"{title}: ustun(lar) topilmadi — " + ", ".join(names[m] for m in missing))
            continue
        n = 0
        for rn, row in enumerate(rows, start=2):
            get = lambda ck: row[idx[ck]] if ck in idx and idx[ck] < len(row) else None
            if all(v in (None, "") for v in row):
                continue
            if any(cell_jshshir(v) in EXAMPLE_IDS for v in row if v not in (None, "")):
                res.examples_skipped += 1
                continue
            try:
                err = _import_row(db, key, get, restrict, actor_faculty, actor_tg, res)
            except (ValueError, TypeError) as e:
                err = f"noto'g'ri qiymat ({e})"
            except sqlite3.IntegrityError as e:
                err = f"bazadagi ma'lumot bilan to'qnashuv ({e})"
            if err:
                res.errors.append(f"{title}, {rn}-qator: {err}")
            else:
                n += 1
        res.counts[key] = n


def _import_row(db, key, get, restrict, fac, actor_tg, res):
    if key == "fakultetlar":
        name = cell_str(get("name"))
        if not name:
            return "nomi bo'sh"
        fid = cell_str(get("id"))
        fid = int(fid) if fid and fid.isdigit() else None
        same = db.faculty_by_name(name)
        if same and fid and same["id"] != fid:
            return f"«{name}» nomli fakultet allaqachon {same['id']}-ID bilan mavjud"
        db.upsert_faculty(fid or (same["id"] if same else None), name)
        return None

    if key == "xodimlar":
        j = cell_jshshir(get("jshshir"))
        if len(j) != 14:
            return "JSHSHIR 14 xonali bo'lishi kerak"
        role = ROLE_ALIASES.get(norm(get("role")))
        if not role:
            return "rol noma'lum (prorektor / o'quv ishlari boshqarmasi boshlig'i / bosh auditor / dekan / dekan o'rinbosari / tyutor / buxgalter)"
        fid = _resolve_faculty(db, get("faculty"))
        if role in config.UNIVERSITY_ROLES or role == "admin":
            fid = None  # prorektor, o'quv ishlari boshlig'i, bosh auditor — barcha fakultetlarni ko'radi
        elif not fid:
            return "fakultet topilmadi"
        db.upsert_staff(j, cell_str(get("full_name")) or "", role, fid, cell_str(get("phone")))
        return None

    if key == "talabalar":
        j = cell_jshshir(get("jshshir"))
        if len(j) != 14:
            return "JSHSHIR 14 xonali bo'lishi kerak"
        fid = _resolve_faculty(db, get("faculty"))
        if restrict:
            if fid is None:
                fid = fac
            if fid != fac:
                return "boshqa fakultet talabasi"
            old = db.student(j)
            if old and old["faculty_id"] not in (None, fac):
                return "talaba boshqa fakultetda ro'yxatda turibdi"
        if not fid:
            return "fakultet topilmadi"
        tutor = cell_jshshir(get("tutor")) or None
        err = None
        if tutor:
            t = db.staff_member(tutor)
            if not t or t["role"] != "tutor" or t["faculty_id"] != fid:
                err = f"tyutor {tutor} shu fakultet tyutorlari ro'yxatida yo'q (talaba tyutorsiz saqlandi)"
                tutor = None
        course = cell_str(get("course"))
        db.upsert_student(j, cell_str(get("full_name")) or "", fid, cell_str(get("group")),
                          int(float(course)) if course and re.fullmatch(r"\d+(\.0)?", course) else None,
                          tutor, cell_str(get("phone")))
        if err:
            res.errors.append(f"Talabalar, {j}: {err}")
        return None

    if key == "biriktirish":
        sj, tj = cell_jshshir(get("student")), cell_jshshir(get("tutor"))
        s = db.student(sj)
        if not s:
            return f"talaba {sj} topilmadi"
        if restrict and s["faculty_id"] != fac:
            return "boshqa fakultet talabasi"
        t = db.staff_member(tj)
        if not t or t["role"] != "tutor":
            return f"tyutor {tj} topilmadi"
        if t["faculty_id"] != s["faculty_id"]:
            return "tyutor va talaba fakultetlari mos emas"
        db.set_tutor(sj, tj)
        return None

    # shartnomalar / to'lovlar
    j = cell_jshshir(get("jshshir"))
    s = db.student(j)
    if not s:
        return f"talaba {j or '(bo`sh)'} bazada yo'q — avval «Talabalar» varag'ida kiriting"
    if restrict and s["faculty_id"] != fac:
        return "boshqa fakultet talabasi"
    amount = cell_amount(get("amount"))
    if amount is None:
        return "summa bo'sh"
    year = cell_str(get("year")) or config.ACADEMIC_YEAR

    if key == "shartnomalar":
        number = cell_str(get("number"))
        if not number:
            return "shartnoma raqami bo'sh"
        db.upsert_contract(j, number, year, amount, cell_date(get("date")), cell_str(get("kind")))
        return None

    date = cell_date(get("date"))
    if not date:
        return "sana bo'sh"
    pid = db.add_payment(j, year, amount, date, cell_str(get("doc")) or "", cell_str(get("note")),
                         actor_tg, commit=False)
    if pid:
        res.new_payments.append((j, amount, date, year))
    return None


# ======================= Shablon va eksport =======================
HEAD_FONT = Font(bold=True, color="FFFFFF")
HEAD_FILL = PatternFill("solid", fgColor="305496")


def _style_header(ws, ncols):
    for c in range(1, ncols + 1):
        cell = ws.cell(row=1, column=c)
        cell.font, cell.fill = HEAD_FONT, HEAD_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(c)].width = 20
    ws.freeze_panes = "A2"


def make_template(role: str) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for key in ORDER:
        if key not in ALLOWED[role]:
            continue
        title, cols, _ = SHEETS[key]
        ws = wb.create_sheet(title)
        ws.append([hdr for _, hdr, _ in cols])
        ws.append(EXAMPLES[key])
        _style_header(ws, len(cols))
        for c in range(1, len(cols) + 1):  # JSHSHIR ustunlari matn formatida
            ws.cell(row=2, column=c).number_format = "@"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_rows(rows, year, title) -> bytes:
    """Talabalar hisoboti. year berilsa — shu o'quv yili ko'rsatkichlari + o'tgan yillar qarzi va jami qarz."""
    import math
    wb = Workbook()
    ws = wb.active
    ws.title = "Hisobot"
    ws["A1"] = title
    ws["A1"].font = Font(bold=True, size=13)
    if year:
        money_cols = [f"{year} shartnoma", f"{year} uchun to'langan", f"{year} bo'yicha qarz"]
    else:
        money_cols = ["Jami shartnoma", "To'langan", "Qarz"]
    headers = (["№", "JSHSHIR", "FISH", "Fakultet", "Guruh", "Kurs", "Tyutor"] + money_cols
               + ["Foiz", "O'tgan yillar qarzi", "Jami qarzdorlik (barcha yillar)"])
    ws.append(headers)  # 2-qator
    for c in range(1, len(headers) + 1):
        cell = ws.cell(row=2, column=c)
        cell.font, cell.fill = HEAD_FONT, HEAD_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(c)].width = 18
    ws.row_dimensions[2].height = 32
    ws.column_dimensions["A"].width = 6
    ws.column_dimensions["C"].width = 35
    red = PatternFill("solid", fgColor="F8CBAD")
    green = PatternFill("solid", fgColor="C6EFCE")
    for i, r in enumerate(rows, 1):
        rr = i + 2
        # foiz pastga kesiladi: 24,99% «25,0%» bo'lib ko'rinmasin
        p = math.floor(r["paid"] / r["contract"] * 1000 + 1e-9) / 10 if r["contract"] else None
        ws.append([i, r["jshshir"], r["full_name"], r["faculty_name"], r["group_name"], r["course"],
                   r["tutor_name"], r["contract"], r["paid"], r["debt"], p,
                   r.get("prior", 0), r.get("total_debt", r["debt"])])
        ws.cell(row=rr, column=2).number_format = "@"
        if r["contract"]:
            fill = green if r["debt"] <= 0 else red if r["paid"] <= 0 else None
            if fill:
                for c in range(1, len(headers) + 1):
                    ws.cell(row=rr, column=c).fill = fill
        for c in (8, 9, 10, 12, 13):
            ws.cell(row=rr, column=c).number_format = "#,##0"
    first, last = 3, len(rows) + 2
    tot = last + 1
    ws.append(["", "", "JAMI", "", "", "", "",
               f"=SUM(H{first}:H{last})", f"=SUM(I{first}:I{last})", f"=SUM(J{first}:J{last})",
               f'=IF(H{tot}=0,"",ROUNDDOWN(I{tot}/H{tot}*100,1))',
               f"=SUM(L{first}:L{last})", f"=SUM(M{first}:M{last})"])
    for c in range(1, len(headers) + 1):
        ws.cell(row=tot, column=c).font = Font(bold=True)
    for c in (8, 9, 10, 12, 13):
        ws.cell(row=tot, column=c).number_format = "#,##0"
    ws.freeze_panes = "A3"
    ws.auto_filter.ref = f"A2:{get_column_letter(len(headers))}{last}"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()

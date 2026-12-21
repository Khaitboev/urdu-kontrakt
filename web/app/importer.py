"""Excel (.xlsx) importi: HEMIS talabalar eksporti, Billing shartnomalar reyestri, Billing DT-KT,
to'lovlar reyestri va tyutorlar ro'yxati.

Ustunlar sarlavha nomi bo'yicha topiladi (katta-kichik harf, apostrof turlari va bo'shliqlar farqi
hisobga olinmaydi). Talaba JSHSHIR bo'yicha, JSHSHIR bo'lmasa HEMIS ID bo'yicha topiladi.
"""
import io
import json
import re
import secrets
from datetime import date, datetime, timedelta

from openpyxl import load_workbook

from . import config
from .auth import hash_password
from .db import add_history, now_label
from .records import CONTRACT_FIELDS, PAYMENT_FIELDS, STUDENT_FIELDS, diff


CYR = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j", "з": "z", "и": "i",
    "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t",
    "у": "u", "ф": "f", "х": "x", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "", "ы": "i", "ь": "",
    "э": "e", "ю": "yu", "я": "ya", "ў": "o", "қ": "q", "ғ": "g", "ҳ": "h",
}


def norm(s) -> str:
    """Sarlavha va qiymatlarni solishtirish uchun: kichik harf, kirill → lotin, apostrof va nuqtasiz."""
    s = str(s or "").lower()
    s = "".join(CYR.get(ch, ch) for ch in s)
    s = re.sub(r"[‘’`ʻʼ'´.]", "", s)
    return re.sub(r"[^0-9a-z%]+", " ", s).strip()


def _choice(v, choices, default):
    """Qiymatni sozlamadagi ro'yxatga moslaydi: «Noto'g'ri» → «Noto‘g‘ri», «UzAsbo» → «UzASBO»."""
    n = norm(v)
    if not n:
        return default
    for c in choices:
        if norm(c) == n:
            return c
    return None


def _ident(v) -> str:
    """HEMIS ID kabi identifikator: 341251101479.0 → 341251101479."""
    if v in (None, ""):
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    s = str(v).strip()
    return re.sub(r"^(\d+)\.0+$", r"\1", s)


# Har bir maydon uchun mumkin bo'lgan sarlavhalar (norm() dan keyingi ko'rinishda solishtiriladi)
ALIASES = {
    "students": {
        "name": ["talaba fish", "fish", "toliq ismi", "talaba", "familiya ism sharif", "fio", "full name"],
        "pinfl": ["jshshir", "talaba jshshiri", "pinfl", "jshshir raqami", "pasport jshshir", "jshshir pinfl",
                  "pinfl jshshir", "shaxsiy raqam", "pnfl"],
        "hemis_id": ["hemis id", "talaba id", "id raqami", "student id"],
        "faculty": ["fakultet", "fakultet nomi"],
        "specialty": ["mutaxassislik", "mutaxassislik nomi", "yonalish", "talim yonalishi"],
        "course": ["kurs", "talaba kursi", "bosqich"],
        "mode": ["talim shakli"],
        "level": ["talim bosqichi", "talim turi", "daraja"],
        "grp": ["guruh", "guruh nomi"],
        "status": ["talaba statusi", "status", "talaba holati", "holati"],
    },
    "contracts": {
        "pinfl": ["talaba jshshiri", "jshshir", "pinfl"],
        "hemis_id": ["hemis id"],
        "name": ["talaba fish", "toliq ismi", "fish"],
        "number": ["shartnoma raqami"],
        "date": ["shartnoma sanasi", "sana"],
        "amount": ["shartnoma summasi", "yillik summa", "kontrakt summasi", norm(config.CURRENT_YEAR)],
        "due": ["tolanishi kerak bolgan summa"],
        "fund": ["shartnoma summasi turi"],
        "kind": ["shartnoma turi"],
        "state": ["shartnoma holati"],
        "external": ["shartnoma holati tashqi"],
        "agreement": ["asosiy qoshimcha kelishuv"],
        "account": ["shgh"],
        "old": ["avvalgi yil boshlangich qarzi", "boshlangich qarz"],
        # 2022 gacha qoldiq: «давр боши» (Fizika-matematika) qarzga qo'shiladi,
        # «Davr boshiga qoldiq» (Intellektual ilmlar) qarzdan ayiriladi — ikkalasi «old» ga yoziladi
        "opening_add": ["davr boshi"],
        "opening_sub": ["davr boshiga qoldiq", "davr boshi qoldigi", "davr boshi qoldiq"],
        "credit_contract": ["kredit shartnoma", "kredit shartnoma summasi", "talim krediti shartnomasi"],
        "note": ["izoh"],
        **{f"y{i}": [norm(y)] for i, y in enumerate(config.ACADEMIC_YEARS[:4])},
    },
    "billing": {
        "pinfl": ["jshshir", "talaba jshshiri", "pinfl"],
        "hemis_id": ["hemis id"],
        "name": ["talaba fish", "fish"],
        "dt": ["dt"],
        "kt": ["kt"],
        "reference": ["shartnoma summasi dt"],
        "refund": ["qaytarilgan summa dt", "qaytarilgan summa"],
        "credit": ["tolangan summa kt"],
    },
    "payments": {
        "pinfl": ["jshshir", "talaba jshshiri", "pinfl"],
        "hemis_id": ["hemis id"],
        "name": ["talaba fish", "fish"],
        "date": ["sana", "tolov sanasi", "hujjat sanasi"],
        "amount": ["summa", "tolov summasi"],
        "action": ["tolov xarakati", "tolov harakati"],
        "source": ["tolov tizimi", "tulov tizimi"],
        "txn": ["tranzaksiya id", "tranzaksiya"],
        "purpose": ["tolov maqsadi"],
        "fee": ["bank xizmati uchun olingan pul", "bank xizmati uchun olgan pul", "bank hizmati uchun olgan pul"],
        "net": ["bankdan otgan pul"],
        "treasury": ["gazna id"],
        "treasury_date": ["gazna sanasi"],
        "kind": ["tolov shakli"],
        "status": ["holat", "holati"],
        "note": ["izoh"],
        "period": ["hisob davri"],
    },
    "tutors": {
        "tutor": ["tyutor", "tyutor fish", "tyutor login"],
        "pinfl": ["jshshir", "talaba jshshiri", "pinfl"],
        "hemis_id": ["hemis id"],
        "grp": ["guruh"],
    },
}
REQUIRED = {
    "students": ["name", "faculty"],
    "contracts": ["amount"],
    "billing": [],
    "payments": ["amount", "date"],
    "tutors": ["tutor"],
}
KINDS = {
    "students": "Talabalar (HEMIS eksporti)",
    "contracts": "Shartnomalar reyestri",
    "billing": "Billing DT-KT",
    "payments": "To‘lovlar reyestri",
    "tutors": "Tyutorlar biriktiruvi",
}


class ImportError_(ValueError):
    pass


def _find_header(ws, kind):
    aliases = ALIASES[kind]
    for r_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=15, values_only=True), start=1):
        cells = [norm(c) for c in row]
        mapping = {}
        for field, names in aliases.items():
            for i, c in enumerate(cells):
                if c and c in names and i not in mapping.values():
                    mapping[field] = i
                    break
        if all(f in mapping for f in REQUIRED[kind]) and len(mapping) >= max(2, len(REQUIRED[kind])):
            if kind not in ("tutors", "students") and not ({"pinfl", "hemis_id"} & mapping.keys()) \
                    and not (kind == "payments" and "name" in mapping):
                continue
            return r_idx, mapping
    need = ", ".join(aliases[f][0] for f in REQUIRED[kind]) or "JSHSHIR"
    raise ImportError_(f"Sarlavha qatori topilmadi. Kerakli ustunlar: {need} (va JSHSHIR yoki HEMIS ID).")


def _val(row, mapping, key):
    i = mapping.get(key)
    if i is None or i >= len(row):
        return None
    v = row[i]
    return v.strip() if isinstance(v, str) else v


def _money(v):
    if v in (None, ""):
        return 0
    if isinstance(v, (int, float)):
        return int(round(v))
    s = str(v).replace("\u00a0", "").replace(" ", "")
    s = re.sub(r",00$", "", s).replace(",", ".")
    try:
        return int(round(float(s)))
    except ValueError:
        raise ValueError(f"summa noto‘g‘ri: {v}")


SHEETS_EPOCH = date(1899, 12, 30)


def _serial(n):
    """Excel / Google Sheets sana raqami (masalan, 46253 → 2026-08-21)."""
    if 20000 <= n <= 80000:
        return (SHEETS_EPOCH + timedelta(days=int(n))).isoformat()
    raise ValueError(f"sana noto‘g‘ri: {n}")


def _date(v, swapped=False):
    """swapped=True: ustundagi sana kataklari kun va oyi almashib saqlangan (_swapped_date_fields)."""
    if v in (None, ""):
        return ""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return _serial(v)
    if isinstance(v, (datetime, date)) and swapped and v.day <= 12:
        return date(v.year, v.day, v.month).isoformat()
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, date):
        return v.isoformat()
    s = str(v).strip()
    if re.fullmatch(r"\d{5}(\.\d+)?", s):
        return _serial(float(s))
    m = re.match(r"^(\d{1,2})([./])(\d{1,2})[./](\d{4})", s)
    if m:
        a, b, y = int(m.group(1)), int(m.group(3)), int(m.group(4))
        # «17.12.2026» — kun.oy.yil; «12/17/2026» (Billing, Sheets en-US) — oy/kun/yil
        d, mo = (b, a) if m.group(2) == "/" and a <= 12 else (a, b)
        try:
            return date(y, mo, d).isoformat()
        except ValueError:
            try:
                return date(y, d, mo).isoformat()
            except ValueError:
                raise ValueError(f"sana noto‘g‘ri: {v}")
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return m.group(0)
    raise ValueError(f"sana noto‘g‘ri: {v}")


DATE_FIELDS = ("date", "treasury_date")
_US_TEXT = re.compile(r"^\s*(\d{1,2})/(\d{1,2})/(\d{4})")


def _swapped_date_fields(ws, hdr, mapping):
    """Billing sanasi «oy/kun/yil». Sheets yoki Excel kun.oy tilida o'qisa, kuni 12 dan katta
    sanalar («12/17/2026») matn bo'lib qoladi, qolganlari («12/05/2026») esa kun va oyi
    almashgan sanaga aylanadi (2026-05-12). Bir ustunda ikkalasi birga bo'lsa — shu holat:
    o'sha ustundagi sana kataklarining kun va oyi qaytariladi. Faqat matn yoki faqat sana
    bo'lgan ustun (Billing'ning o'z eksporti, oddiy Excel) o'zgarmaydi."""
    cols = {f: mapping[f] for f in DATE_FIELDS if f in mapping}
    if not cols:
        return set()
    us_text, dated = set(), set()
    for row in ws.iter_rows(min_row=hdr + 1, values_only=True):
        for f, i in cols.items():
            v = row[i] if i < len(row) else None
            if isinstance(v, (datetime, date)):
                dated.add(f)
            elif isinstance(v, str):
                m = _US_TEXT.match(v)
                if m and int(m.group(2)) > 12 and int(m.group(1)) <= 12:
                    us_text.add(f)
    return us_text & dated


def _d(row, mapping, res, key):
    return _date(_val(row, mapping, key), key in res.get("_swap", ()))


def _pinfl(v):
    if v in (None, ""):
        return ""
    if isinstance(v, float):
        v = int(v)
    s = re.sub(r"\D", "", str(v))
    return s.zfill(14) if 0 < len(s) <= 14 else s


def _course(v):
    m = re.search(r"\d+", str(v or ""))
    return int(m.group(0)) if m else 1


def _find_student(con, pinfl, hemis):
    if pinfl:
        r = con.execute("SELECT * FROM students WHERE pinfl=?", (pinfl,)).fetchone()
        if r:
            return r
    if hemis:
        return con.execute("SELECT * FROM students WHERE hemis_id=?", (_ident(hemis),)).fetchone()
    return None


UNDO_TABLES = {"students", "contracts", "payments", "pending_payments", "users"}
ENTITY = {"students": "s", "contracts": "c", "payments": "p"}


def _log(con, res, tbl, row_id, action, before=None):
    """Importni qaytarish uchun: created — o'chiriladi, updated/deleted — avvalgi holat tiklanadi."""
    iid = res.get("_iid") if res else None
    if iid:
        con.execute("INSERT INTO import_log(import_id, tbl, row_id, action, before) VALUES (?,?,?,?,?)",
                    (iid, tbl, row_id, action, json.dumps(before or {}, ensure_ascii=False)))


def run(con, scope, kind, content: bytes, by: str, filename: str = ""):
    if kind not in KINDS:
        raise ImportError_("Noma’lum import turi.")
    try:
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception:
        raise ImportError_("Faylni o‘qib bo‘lmadi. .xlsx formatidagi Excel fayl yuklang.")
    ws = wb.worksheets[0]
    hdr, mapping = _find_header(ws, kind)
    label = f"Import: {KINDS[kind]} · {by}"
    res = {"kind": KINDS[kind], "created": 0, "updated": 0, "unchanged": 0, "skipped": [], "credentials": []}
    res["_swap"] = _swapped_date_fields(ws, hdr, mapping)
    res["_iid"] = con.execute("INSERT INTO imports(kind, filename, by, at) VALUES (?,?,?,?)",
                              (kind, filename[:200], by, now_label())).lastrowid
    handler = {"students": _students, "contracts": _contracts, "billing": _billing,
               "payments": _payments, "tutors": _tutors}[kind]
    for n, row in enumerate(ws.iter_rows(min_row=hdr + 1, values_only=True), start=hdr + 1):
        if not any(c not in (None, "") for c in row):
            continue
        try:
            handler(con, scope, row, mapping, label, res)
        except ValueError as e:
            res["skipped"].append(f"{n}-qator: {e}")
    if kind in ("students", "payments"):
        res["matched"] = match_pending(con, label, res)
    if res.pop("_swap"):
        res["datesFixed"] = True
    iid = res.pop("_iid")
    res["importId"] = iid
    con.execute("UPDATE imports SET summary=? WHERE id=?", (json.dumps(
        {k: res.get(k, 0) for k in ("created", "updated", "unchanged", "pending", "matched", "undetermined")}
        | {"skipped": len(res["skipped"])}), iid))
    con.commit()
    wb.close()
    res["skipped"] = res["skipped"][:300]
    return res


def _upsert(con, table, entity, labels, old, d, label, res):
    if old:
        ch = diff(old, d, labels)
        if not ch:
            res["unchanged"] += 1
            return old["id"]
        _log(con, res, table, old["id"], "updated",
             {k: old[k] for k in (*d.keys(), "updated_by", "updated_at")})
        con.execute(f"UPDATE {table} SET " + ",".join(f"{k}=?" for k in d) + ", updated_by=?, updated_at=? WHERE id=?",
                    (*d.values(), label, now_label(), old["id"]))
        add_history(con, entity, old["id"], "Import orqali yangilandi", label, ch)
        res["updated"] += 1
        return old["id"]
    cur = con.execute(f"INSERT INTO {table}(" + ",".join(d) + ", created_by, created_at) VALUES ("
                      + ",".join("?" * len(d)) + ",?,?)", (*d.values(), label, now_label()))
    add_history(con, entity, cur.lastrowid, "Import orqali yaratildi", label)
    _log(con, res, table, cur.lastrowid, "created")
    res["created"] += 1
    return cur.lastrowid


def _student_for(con, scope, row, mapping):
    pinfl, hemis = _pinfl(_val(row, mapping, "pinfl")), _ident(_val(row, mapping, "hemis_id"))
    st = _find_student(con, pinfl, hemis)
    if not st:
        who = _val(row, mapping, "name") or pinfl or hemis or "—"
        raise ValueError(f"talaba bazada topilmadi ({who})")
    if not scope.can_write(st):
        raise ValueError("bu fakultetga yozish ruxsati yo‘q")
    return st


def _students(con, scope, row, mapping, label, res):
    pinfl, hemis = _pinfl(_val(row, mapping, "pinfl")), _ident(_val(row, mapping, "hemis_id"))
    name, faculty = _val(row, mapping, "name"), _val(row, mapping, "faculty")
    if not name or not faculty:
        raise ValueError("F.I.Sh. yoki fakultet bo‘sh")
    if not scope.can_write_faculty(str(faculty)):
        raise ValueError("bu fakultetga yozish ruxsati yo‘q")
    old = _find_student(con, pinfl, hemis)
    d = {"name": str(name), "faculty": str(faculty)}
    for k, conv in (("pinfl", lambda v: pinfl), ("hemis_id", lambda v: hemis), ("specialty", str),
                    ("course", _course), ("mode", str), ("level", str), ("grp", str), ("status", str)):
        if k in mapping:
            v = _val(row, mapping, k)
            d[k] = conv(v) if v not in (None, "") or k in ("pinfl", "hemis_id") else ("" if k != "course" else 1)
    _upsert(con, "students", "s", STUDENT_FIELDS, old, d, label, res)


def _contracts(con, scope, row, mapping, label, res):
    if norm(_val(row, mapping, "state")).startswith("bekor"):
        raise ValueError("bekor qilingan shartnoma — o‘tkazilmadi")
    st = _student_for(con, scope, row, mapping)
    year = config.CURRENT_YEAR
    old = con.execute("SELECT * FROM contracts WHERE student_id=? AND year=?", (st["id"], year)).fetchone()
    raw = _val(row, mapping, "amount")
    try:
        amount = _money(raw)
    except ValueError:
        amount = 0
    if amount <= 0:
        # «2026-2027» katagi bo'sh yoki matn: shartnoma «Summa aniqlanmagan» ro'yxatiga tushadi
        if old and old["amount"] > 0:
            raise ValueError(f"summa aniqlanmagan ({raw or 'bo‘sh'}), avvalgi summa {old['amount']} saqlandi")
        amount = 0
        d = {"amount": 0, "amount_note": str(raw if raw not in (None, "") else "bo‘sh katak")[:200]}
        res["undetermined"] = res.get("undetermined", 0) + 1
    else:
        d = {"amount": amount, "amount_note": ""}
    for k in ("number", "fund", "kind", "state", "external", "agreement", "account", "note"):
        if k in mapping:
            v = _ident(_val(row, mapping, k))
            d[k] = (_choice(v, config.CHOICES[k], "") or v) if k in config.CHOICES else v
    if "date" in mapping:
        d["date"] = _d(row, mapping, res, "date")
    if "due" in mapping:
        v = _val(row, mapping, "due")
        d["due"] = "" if v in (None, "") else str(_money(v))
    if "old" in mapping:
        d["old"] = _money(_val(row, mapping, "old"))
    if "opening_add" in mapping or "opening_sub" in mapping:
        try:
            opening = (_money(_val(row, mapping, "opening_add")) if "opening_add" in mapping else 0) \
                - (_money(_val(row, mapping, "opening_sub")) if "opening_sub" in mapping else 0)
        except ValueError:
            opening = 0
        base = d["old"] if "old" in d else ((old["old"] - old["opening_applied"]) if old else 0)
        d["old"] = base + opening
        d["opening_applied"] = opening
    if "credit_contract" in mapping:
        d["credit_contract"] = _money(_val(row, mapping, "credit_contract"))
    prior = json.loads(old["prior_years"]) if old else [0, 0, 0, 0]
    for i in range(4):
        if f"y{i}" in mapping:
            try:
                prior[i] = _money(_val(row, mapping, f"y{i}"))
            except ValueError:
                # «grant», «perevod», «#Н/Д» kabi matn — o'sha yil 0 deb olinadi, qator tashlab ketilmaydi
                prior[i] = 0
    d["prior_years"] = json.dumps(prior)
    if not old:
        d.update(student_id=st["id"], year=year, reference=amount)
        d["billing_debt"] = amount
    _upsert(con, "contracts", "c", {**CONTRACT_FIELDS, "amount": year, "prior_years": "Avvalgi yillar"},
            old, d, label, res)


def _billing(con, scope, row, mapping, label, res):
    st = _student_for(con, scope, row, mapping)
    old = con.execute("SELECT * FROM contracts WHERE student_id=? AND year=?",
                      (st["id"], config.CURRENT_YEAR)).fetchone()
    if not old:
        raise ValueError(f"joriy yil shartnomasi yo‘q ({st['name']})")
    d = {k: _money(_val(row, mapping, k)) if k in mapping else old[k] for k in ("dt", "kt", "reference", "refund", "credit")}
    d["billing_debt"] = d["dt"] - d["kt"] + d["reference"] + d["refund"] - d["credit"]
    d["ref_paid"] = d["credit"] - old["old_credit"]
    _upsert(con, "contracts", "c", CONTRACT_FIELDS, old, d, label, res)


def _pin_from_name(v):
    """Billing to'lovlar eksporti: «31412977100032 QO‘SHAYEV AZAMAT …» -> (JSHSHIR, F.I.Sh.)"""
    m = re.match(r"^\s*(\d{14})\b\s*(.*)$", str(v or ""))
    return (m.group(1), m.group(2).strip()) if m else ("", str(v or "").strip())


def _payments(con, scope, row, mapping, label, res):
    pinfl, hemis = _pinfl(_val(row, mapping, "pinfl")), _ident(_val(row, mapping, "hemis_id"))
    name = _val(row, mapping, "name")
    if not pinfl and not hemis:
        pinfl, name = _pin_from_name(name)
    st = _find_student(con, pinfl, hemis)
    if st and not scope.can_write(st):
        raise ValueError("bu fakultetga yozish ruxsati yo‘q")
    amount = _money(_val(row, mapping, "amount"))
    if amount == 0:
        raise ValueError("summa bo‘sh")
    if norm(_val(row, mapping, "action")).startswith("qaytarilgan"):
        amount = -abs(amount)  # Billing «Тўлов харакати» = «Қайтарилган»: talabaga qaytarilgan pul
    d = {"amount": amount, "date": _d(row, mapping, res, "date")}
    if not d["date"]:
        raise ValueError("sana bo‘sh")
    d["source"] = _choice(_val(row, mapping, "source"), config.PAYMENT_SOURCES, "Bank") or "Boshqa"
    txn = _ident(_val(row, mapping, "txn"))
    if not txn:
        txn = f"IMP-{st['id'] if st else (pinfl or hemis)}-{d['date']}-{amount}"
    d["txn"] = txn
    d["period"] = _choice(_val(row, mapping, "period"), config.PAYMENT_PERIODS, "Joriy yil") or "Joriy yil"
    for k in ("purpose", "treasury", "note"):
        if k in mapping:
            d[k] = _ident(_val(row, mapping, k))
    for k in ("fee", "net"):
        if k in mapping:
            v = _val(row, mapping, k)
            d[k] = "" if v in (None, "") else str(_money(v))
    if "treasury_date" in mapping:
        try:
            d["treasury_date"] = _d(row, mapping, res, "treasury_date")
        except ValueError:
            d["treasury_date"] = ""  # Billing'da «-» — g'aznaga hali o'tmagan
    d["kind"] = _payment_kind(_val(row, mapping, "kind"), d["period"])
    status = _payment_status(_val(row, mapping, "status"))
    if status:
        d["status"] = status
    if not st:
        if not (pinfl or hemis):
            raise ValueError("JSHSHIR va HEMIS ID bo‘sh")
        if not scope.can_import:
            raise ValueError("talaba bazada topilmadi")
        _queue_pending(con, pinfl, hemis, str(name or ""), {"status": "Tekshirilmagan", **d}, label, res)
        return
    old = con.execute("SELECT * FROM payments WHERE source=? AND txn=?", (d["source"], txn)).fetchone()
    if not old:
        d.setdefault("status", "Tekshirilmagan")
    if old and old["student_id"] != st["id"]:
        raise ValueError(f"tranzaksiya {txn} boshqa talabaga yozilgan")
    if not old:
        d.update(student_id=st["id"], year=config.CURRENT_YEAR)
    _upsert(con, "payments", "p", PAYMENT_FIELDS, old, d, label, res)


def _payment_status(v):
    """Holat: sayt qiymatlari (To‘g‘ri / Noto‘g‘ri / Tekshirilmagan) yoki Billing «Ҳолати».
    Billing «Рад этилган» -> «Noto‘g‘ri»; «Тасдиқланган» va bo'sh -> None (buxgalter tekshiruvi o'zgartirilmaydi)."""
    exact = _choice(v, config.PAYMENT_STATES, None)
    if exact:
        return exact
    n = norm(v)
    if n.startswith(("rad etil", "bekor")):
        return config.PAYMENT_EXCLUDED
    return None


def _payment_kind(v, period):
    """Tushum «To‘lov shakli»: Kontrakt / Kredit / Boshqa (Sheets) yoki sayt ro'yxatidagi qiymat."""
    exact = _choice(v, config.PAYMENT_KINDS, None)
    if exact:
        return exact
    n = norm(v)
    if n.startswith("kredit"):
        return "Kredit"
    if n.startswith("boshqa"):
        return "Boshqa"
    if n.startswith("avvalgi"):
        return "Avvalgi yil qarzdorligi"
    return "Avvalgi yil qarzdorligi" if period == "Avvalgi yil" else "Kontrakt to‘lov"


def _queue_pending(con, pinfl, hemis, name, d, label, res):
    """Talabasi bazada yo'q to'lov «Kutilayotgan to'lovlar»ga yoziladi (manba + tranzaksiya bo'yicha bir marta)."""
    old = con.execute("SELECT * FROM pending_payments WHERE source=? AND txn=?", (d["source"], d["txn"])).fetchone()
    if old:
        _log(con, res, "pending_payments", old["id"], "updated", {k: old[k] for k in ("pinfl", "hemis_id", "name", "data")})
    cur = con.execute(
        "INSERT INTO pending_payments(pinfl, hemis_id, name, source, txn, data, created_by, created_at) VALUES (?,?,?,?,?,?,?,?)"
        " ON CONFLICT(source, txn) DO UPDATE SET pinfl=excluded.pinfl, hemis_id=excluded.hemis_id, name=excluded.name,"
        " data=excluded.data",
        (pinfl, hemis, name, d["source"], d["txn"], json.dumps(d, ensure_ascii=False), label, now_label()))
    if not old:
        _log(con, res, "pending_payments", cur.lastrowid, "created")
    res["pending"] = res.get("pending", 0) + 1


def match_pending(con, by: str, res=None) -> int:
    """Kutilayotgan to'lovlarni bazadagi talabalarga bog'laydi. Bog'langanlar sonini qaytaradi."""
    n = 0
    for p in con.execute("SELECT * FROM pending_payments ORDER BY id").fetchall():
        st = _find_student(con, p["pinfl"], p["hemis_id"])
        if not st:
            continue
        d = json.loads(p["data"])
        if not con.execute("SELECT 1 FROM payments WHERE source=? AND txn=?", (d["source"], d["txn"])).fetchone():
            d.update(student_id=st["id"], year=config.CURRENT_YEAR)
            cur = con.execute("INSERT INTO payments(" + ",".join(d) + ", created_by, created_at) VALUES ("
                              + ",".join("?" * len(d)) + ",?,?)", (*d.values(), p["created_by"], p["created_at"]))
            add_history(con, "p", cur.lastrowid, "Kutilayotgan ro‘yxatdan bog‘landi", by)
            _log(con, res, "payments", cur.lastrowid, "created")
            n += 1
        _log(con, res, "pending_payments", p["id"], "deleted", dict(p))
        con.execute("DELETE FROM pending_payments WHERE id=?", (p["id"],))
    return n


def _tutors(con, scope, row, mapping, label, res):
    name = str(_val(row, mapping, "tutor") or "").strip()
    if not name:
        raise ValueError("tyutor bo‘sh")
    t = con.execute("SELECT * FROM users WHERE role='tutor' AND (username=? OR full_name=?)", (name, name)).fetchone()
    if not t:
        username = "tyutor" + str(con.execute("SELECT COUNT(*)+1 FROM users").fetchone()[0])
        password = secrets.token_urlsafe(8)
        cur = con.execute("INSERT INTO users(username, full_name, password_hash, role, created_at) VALUES (?,?,?,?,?)",
                          (username, name, hash_password(password), "tutor", now_label()))
        t = con.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone()
        _log(con, res, "users", t["id"], "created")
        res["credentials"].append({"full_name": name, "username": username, "password": password})
    pinfl, hemis, grp = _pinfl(_val(row, mapping, "pinfl")), _ident(_val(row, mapping, "hemis_id")), _val(row, mapping, "grp")
    if pinfl or hemis:
        st = _find_student(con, pinfl, hemis)
        targets = [st] if st else []
    elif grp:
        targets = con.execute("SELECT * FROM students WHERE grp=?", (str(grp),)).fetchall()
    else:
        raise ValueError("JSHSHIR, HEMIS ID yoki guruh ko‘rsatilmagan")
    if not targets:
        raise ValueError("talaba yoki guruh topilmadi")
    for st in targets:
        if not scope.can_write(st):
            raise ValueError("bu fakultetga yozish ruxsati yo‘q")
        _upsert(con, "students", "s", STUDENT_FIELDS, st, {"tutor_id": t["id"]}, label, res)


def undo(con, import_id: int, by: str) -> dict:
    """Importni qaytaradi. Faqat oxirgi (hali qaytarilmagan) importni: undan keyingilari unga tayanishi mumkin."""
    imp = con.execute("SELECT * FROM imports WHERE id=?", (import_id,)).fetchone()
    if not imp or imp["undone_at"]:
        raise ImportError_("Import topilmadi yoki allaqachon qaytarilgan.")
    last = con.execute("SELECT MAX(id) FROM imports WHERE undone_at=''").fetchone()[0]
    if last != import_id:
        raise ImportError_("Faqat eng oxirgi importni qaytarish mumkin. Avval undan keyingilarini qaytaring.")
    n = {"deleted": 0, "restored": 0}
    for r in con.execute("SELECT * FROM import_log WHERE import_id=? ORDER BY id DESC", (import_id,)).fetchall():
        tbl = r["tbl"]
        if tbl not in UNDO_TABLES:
            continue
        before = json.loads(r["before"])
        if r["action"] == "created":
            con.execute(f"DELETE FROM {tbl} WHERE id=?", (r["row_id"],))
            n["deleted"] += 1
        elif r["action"] == "updated" and before:
            cols = [k for k in before if re.fullmatch(r"[a-z_]+", k)]
            con.execute(f"UPDATE {tbl} SET " + ",".join(f"{k}=?" for k in cols) + " WHERE id=?",
                        (*[before[k] for k in cols], r["row_id"]))
            if tbl in ENTITY:
                add_history(con, ENTITY[tbl], r["row_id"], "Import qaytarildi", by)
            n["restored"] += 1
        elif r["action"] == "deleted" and before:
            cols = [k for k in before if re.fullmatch(r"[a-z_]+", k)]
            con.execute(f"INSERT OR IGNORE INTO {tbl}(" + ",".join(cols) + ") VALUES (" + ",".join("?" * len(cols)) + ")",
                        tuple(before[k] for k in cols))
            n["restored"] += 1
    con.execute("UPDATE imports SET undone_by=?, undone_at=? WHERE id=?", (by, now_label(), import_id))
    con.commit()
    return n

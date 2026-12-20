"""Excel (.xlsx) importi: HEMIS talabalar eksporti, Billing shartnomalar reyestri, Billing DT-KT,
to'lovlar reyestri va tyutorlar ro'yxati.

Ustunlar sarlavha nomi bo'yicha topiladi (katta-kichik harf, apostrof turlari va bo'shliqlar farqi
hisobga olinmaydi). Talaba JSHSHIR bo'yicha, JSHSHIR bo'lmasa HEMIS ID bo'yicha topiladi.
"""
import io
import json
import re
import secrets
from datetime import date, datetime

from openpyxl import load_workbook

from . import config
from .auth import hash_password
from .db import add_history, now_label
from .records import CONTRACT_FIELDS, PAYMENT_FIELDS, STUDENT_FIELDS, diff


def norm(s) -> str:
    s = str(s or "").lower()
    s = re.sub(r"[‘’`ʻʼ'´.]", "", s)
    s = s.replace("ё", "е")
    return re.sub(r"[^0-9a-zа-я%]+", " ", s).strip()


# Har bir maydon uchun mumkin bo'lgan sarlavhalar (norm() dan keyingi ko'rinishda solishtiriladi)
ALIASES = {
    "students": {
        "name": ["talaba fish", "fish", "toliq ismi", "talaba", "familiya ism sharif", "fio", "full name"],
        "pinfl": ["jshshir", "talaba jshshiri", "pinfl", "jshshir raqami", "pasport jshshir"],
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
        "amount": ["shartnoma summasi", "yillik summa", "kontrakt summasi"],
        "due": ["tolanishi kerak bolgan summa"],
        "fund": ["shartnoma summasi turi"],
        "kind": ["shartnoma turi"],
        "state": ["shartnoma holati"],
        "external": ["shartnoma holati tashqi"],
        "agreement": ["asosiy qoshimcha kelishuv"],
        "account": ["shgh"],
        "old": ["avvalgi yil boshlangich qarzi", "boshlangich qarz"],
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
        "date": ["sana", "tolov sanasi"],
        "amount": ["summa", "tolov summasi"],
        "source": ["tolov tizimi"],
        "txn": ["tranzaksiya id", "tranzaksiya"],
        "purpose": ["tolov maqsadi"],
        "fee": ["bank xizmati uchun olingan pul"],
        "net": ["bankdan otgan pul"],
        "treasury": ["gazna id"],
        "treasury_date": ["gazna sanasi"],
        "kind": ["tolov shakli"],
        "status": ["holat"],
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
            if kind != "tutors" and not ({"pinfl", "hemis_id"} & mapping.keys()) and kind != "students":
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


def _date(v):
    if v in (None, ""):
        return ""
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, date):
        return v.isoformat()
    s = str(v).strip()
    m = re.match(r"^(\d{1,2})[./](\d{1,2})[./](\d{4})", s)
    if m:
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return m.group(0)
    raise ValueError(f"sana noto‘g‘ri: {v}")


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
        return con.execute("SELECT * FROM students WHERE hemis_id=?", (str(hemis),)).fetchone()
    return None


def run(con, scope, kind, content: bytes, by: str):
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
    handler = {"students": _students, "contracts": _contracts, "billing": _billing,
               "payments": _payments, "tutors": _tutors}[kind]
    for n, row in enumerate(ws.iter_rows(min_row=hdr + 1, values_only=True), start=hdr + 1):
        if not any(c not in (None, "") for c in row):
            continue
        try:
            handler(con, scope, row, mapping, label, res)
        except ValueError as e:
            res["skipped"].append(f"{n}-qator: {e}")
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
        con.execute(f"UPDATE {table} SET " + ",".join(f"{k}=?" for k in d) + ", updated_by=?, updated_at=? WHERE id=?",
                    (*d.values(), label, now_label(), old["id"]))
        add_history(con, entity, old["id"], "Import orqali yangilandi", label, ch)
        res["updated"] += 1
        return old["id"]
    cur = con.execute(f"INSERT INTO {table}(" + ",".join(d) + ", created_by, created_at) VALUES ("
                      + ",".join("?" * len(d)) + ",?,?)", (*d.values(), label, now_label()))
    add_history(con, entity, cur.lastrowid, "Import orqali yaratildi", label)
    res["created"] += 1
    return cur.lastrowid


def _student_for(con, scope, row, mapping):
    pinfl, hemis = _pinfl(_val(row, mapping, "pinfl")), _val(row, mapping, "hemis_id")
    st = _find_student(con, pinfl, hemis)
    if not st:
        who = _val(row, mapping, "name") or pinfl or hemis or "—"
        raise ValueError(f"talaba bazada topilmadi ({who})")
    if not scope.can_write(st):
        raise ValueError("bu fakultetga yozish ruxsati yo‘q")
    return st


def _students(con, scope, row, mapping, label, res):
    pinfl, hemis = _pinfl(_val(row, mapping, "pinfl")), str(_val(row, mapping, "hemis_id") or "")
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
    st = _student_for(con, scope, row, mapping)
    year = config.CURRENT_YEAR
    old = con.execute("SELECT * FROM contracts WHERE student_id=? AND year=?", (st["id"], year)).fetchone()
    amount = _money(_val(row, mapping, "amount"))
    if amount <= 0:
        raise ValueError("shartnoma summasi bo‘sh")
    d = {"amount": amount}
    for k in ("number", "fund", "kind", "state", "external", "agreement", "account", "note"):
        if k in mapping:
            d[k] = str(_val(row, mapping, k) or "")
    if "date" in mapping:
        d["date"] = _date(_val(row, mapping, "date"))
    if "due" in mapping:
        v = _val(row, mapping, "due")
        d["due"] = "" if v in (None, "") else str(_money(v))
    if "old" in mapping:
        d["old"] = _money(_val(row, mapping, "old"))
    prior = json.loads(old["prior_years"]) if old else [0, 0, 0, 0]
    for i in range(4):
        if f"y{i}" in mapping:
            prior[i] = _money(_val(row, mapping, f"y{i}"))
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


def _payments(con, scope, row, mapping, label, res):
    st = _student_for(con, scope, row, mapping)
    amount = _money(_val(row, mapping, "amount"))
    if amount <= 0:
        raise ValueError("summa bo‘sh yoki manfiy")
    d = {"amount": amount, "date": _date(_val(row, mapping, "date"))}
    if not d["date"]:
        raise ValueError("sana bo‘sh")
    src = str(_val(row, mapping, "source") or "Bank")
    d["source"] = src if src in config.PAYMENT_SOURCES else "Boshqa"
    txn = str(_val(row, mapping, "txn") or "")
    if not txn:
        txn = f"IMP-{st['id']}-{d['date']}-{amount}"
    d["txn"] = txn
    period = str(_val(row, mapping, "period") or "Joriy yil")
    d["period"] = period if period in config.PAYMENT_PERIODS else "Joriy yil"
    for k in ("purpose", "treasury", "note"):
        if k in mapping:
            d[k] = str(_val(row, mapping, k) or "")
    for k in ("fee", "net"):
        if k in mapping:
            v = _val(row, mapping, k)
            d[k] = "" if v in (None, "") else str(_money(v))
    if "treasury_date" in mapping:
        d["treasury_date"] = _date(_val(row, mapping, "treasury_date"))
    kind = str(_val(row, mapping, "kind") or "")
    d["kind"] = kind if kind in config.PAYMENT_KINDS else (
        config.PAYMENT_KINDS[1] if d["period"] == "Avvalgi yil" else config.PAYMENT_KINDS[0])
    status = str(_val(row, mapping, "status") or "")
    d["status"] = status if status in config.PAYMENT_STATES else "Tekshirilmagan"
    old = con.execute("SELECT * FROM payments WHERE source=? AND txn=?", (d["source"], txn)).fetchone()
    if old and old["student_id"] != st["id"]:
        raise ValueError(f"tranzaksiya {txn} boshqa talabaga yozilgan")
    if not old:
        d.update(student_id=st["id"], year=config.CURRENT_YEAR)
    _upsert(con, "payments", "p", PAYMENT_FIELDS, old, d, label, res)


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
        res["credentials"].append({"full_name": name, "username": username, "password": password})
    pinfl, hemis, grp = _pinfl(_val(row, mapping, "pinfl")), _val(row, mapping, "hemis_id"), _val(row, mapping, "grp")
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

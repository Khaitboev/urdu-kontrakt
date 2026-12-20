"""Talaba, shartnoma va to'lov yozuvlari: saralash, tekshirish, saqlash va tarix."""
import json
import re

from . import config
from .db import add_history, now_label, today

STUDENT_FIELDS = {
    "name": "F.I.Sh.", "pinfl": "JSHSHIR", "hemis_id": "HEMIS ID", "faculty": "Fakultet",
    "specialty": "Mutaxassislik", "course": "Kurs", "mode": "Ta’lim shakli", "level": "Ta’lim bosqichi",
    "grp": "Guruh", "status": "Talaba statusi", "tutor_id": "Tyutor",
}
CONTRACT_FIELDS = {
    "number": "Shartnoma raqami", "date": "Sana", "amount": None, "old": "Avvalgi yil boshlang‘ich qarzi",
    "account": "ShG‘H", "fund": "Shartnoma summasi turi", "kind": "Shartnoma turi",
    "due": "To‘lanishi kerak bo‘lgan summa", "state": "Shartnoma holati", "external": "Shartnoma holati (tashqi)",
    "agreement": "Asosiy / qo‘shimcha kelishuv", "dt": "Boshlang‘ich DT", "kt": "Boshlang‘ich KT",
    "reference": "Billing shartnomasi", "refund": "Qaytarilgan summa", "credit": "Billing to‘lovi (KT)",
    "billing_debt": "Billingdagi qarzdorlik", "note": "Izoh", "amount_note": "Summa aniqlanmagan (import)",
    "credit_contract": "Kredit shartnoma summasi",
}
PAYMENT_FIELDS = {
    "date": "Sana", "amount": "Summa", "source": "To‘lov tizimi", "txn": "Tranzaksiya ID",
    "purpose": "To‘lov maqsadi", "fee": "Bank xizmati uchun olingan pul", "net": "Bankdan o‘tgan pul",
    "treasury": "G‘azna ID", "treasury_date": "G‘azna sanasi", "kind": "To‘lov shakli", "status": "Holat",
    "note": "Izoh", "period": "Hisob davri",
}
TEXT_META = ["number", "account", "fund", "kind", "state", "external", "agreement"]
MONEY_META = ["dt", "kt", "reference", "refund", "credit"]
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class Invalid(ValueError):
    pass


# ---------- JSON ko'rinishi (sayt uchun) ----------

def student_json(r, tutors=None):
    return {
        "id": str(r["id"]), "hemis": r["hemis_id"], "pin": r["pinfl"], "name": r["name"],
        "faculty": r["faculty"], "specialty": r["specialty"], "course": r["course"], "mode": r["mode"],
        "level": r["level"], "group": r["grp"], "status": r["status"],
        "tutor": str(r["tutor_id"]) if r["tutor_id"] else "",
        "tutorName": (tutors or {}).get(r["tutor_id"], ""),
    }


def contract_json(r):
    return {
        "id": str(r["id"]), "student": str(r["student_id"]), "year": r["year"], "number": r["number"],
        "date": r["date"], "amount": r["amount"], "priorYears": json.loads(r["prior_years"]), "old": r["old"],
        "account": r["account"], "fund": r["fund"], "kind": r["kind"], "due": r["due"], "state": r["state"],
        "external": r["external"], "agreement": r["agreement"], "dt": r["dt"], "kt": r["kt"],
        "reference": r["reference"], "refund": r["refund"], "credit": r["credit"], "oldCredit": r["old_credit"],
        "billingDebt": r["billing_debt"], "refPaid": r["ref_paid"], "note": r["note"], "amountNote": r["amount_note"],
        "creditContract": r["credit_contract"],
        "createdBy": r["created_by"], "createdAt": r["created_at"],
        "updatedBy": r["updated_by"], "updatedAt": r["updated_at"],
    }


def _num_or_blank(v):
    return "" if v in ("", None) else int(v)


def payment_json(r):
    return {
        "id": str(r["id"]), "student": str(r["student_id"]), "year": r["year"], "amount": r["amount"],
        "date": r["date"], "source": r["source"], "period": r["period"], "transaction": r["txn"],
        "purpose": r["purpose"], "fee": _num_or_blank(r["fee"]), "net": _num_or_blank(r["net"]),
        "treasury": r["treasury"], "treasuryDate": r["treasury_date"], "kind": r["kind"],
        "status": r["status"], "note": r["note"], "createdBy": r["created_by"], "createdAt": r["created_at"],
        "updatedBy": r["updated_by"], "updatedAt": r["updated_at"],
    }


def history_json(r):
    return {"action": r["action"], "by": r["by"], "at": r["at"], "ts": r["ts"],
            "changes": json.loads(r["changes"])}


# ---------- tekshiruv yordamchilari ----------

def as_int(v, label, minimum=0, allow_blank=False):
    if v in ("", None):
        if allow_blank:
            return ""
        raise Invalid(f"{label}: qiymat kiriting.")
    try:
        if isinstance(v, float) and not v.is_integer():
            raise ValueError
        n = int(str(v).replace(" ", "").replace("\u00a0", "")) if not isinstance(v, (int, float)) else int(v)
    except (TypeError, ValueError):
        raise Invalid(f"{label}: butun son bo‘lishi kerak.")
    if n < minimum:
        raise Invalid(f"{label}: {minimum} dan kichik bo‘lmasin.")
    if abs(n) > 10**15:
        raise Invalid(f"{label}: juda katta qiymat.")
    return n


def as_date(v, label, allow_blank=False):
    v = (v or "").strip()
    if not v and allow_blank:
        return ""
    if not DATE_RE.match(v):
        raise Invalid(f"{label}: sana noto‘g‘ri.")
    if v > today():
        raise Invalid(f"{label}: kelajakdagi sana kiritib bo‘lmaydi.")
    return v


def as_text(v, label, required=True, choices=None, maxlen=500):
    v = str(v if v is not None else "").strip()
    if required and not v:
        raise Invalid(f"{label}: maydonni to‘ldiring.")
    if v and v[0] in "=+@-" and not re.match(r"^-?\d", v):
        raise Invalid(f"{label}: formula belgisi bilan boshlanmasin.")
    if choices and v and v not in choices:
        raise Invalid(f"{label}: ro‘yxatdagi qiymatni tanlang.")
    return v[:maxlen]


def diff(before, after, labels):
    out = []
    for k, label in labels.items():
        if label is None or k not in after:
            continue
        old, new = before[k] if k in before.keys() else "", after[k]
        if str(old) != str(new):
            out.append({"field": label, "old": old, "next": new})
    return out


def _stamp(con, table, rid, by, created):
    col = "created" if created else "updated"
    con.execute(f"UPDATE {table} SET {col}_by=?, {col}_at=? WHERE id=?", (by, now_label(), rid))


def paid_sums(con, student_id, year):
    kinds = config.PAYMENT_KINDS_NOT_CONTRACT
    rows = con.execute("SELECT period, SUM(amount) s FROM payments WHERE student_id=? AND year=? AND status<>? "
                       f"AND kind NOT IN ({','.join('?' * len(kinds))}) GROUP BY period",
                       (student_id, year, config.PAYMENT_EXCLUDED, *kinds)).fetchall()
    d = {r["period"]: r["s"] or 0 for r in rows}
    return d.get("Joriy yil", 0), d.get("Avvalgi yil", 0)


# ---------- talaba ----------

def save_student(con, scope, data, sid=None, by=""):
    old = con.execute("SELECT * FROM students WHERE id=?", (sid,)).fetchone() if sid else None
    if sid and (not old or not scope.can_write(old)):
        raise Invalid("Bu talabani tahrirlashga ruxsat yo‘q.")
    d = {
        "name": as_text(data.get("name"), "F.I.Sh.", maxlen=200),
        "pinfl": as_text(data.get("pinfl"), "JSHSHIR", required=False, maxlen=20),
        "hemis_id": as_text(data.get("hemis_id"), "HEMIS ID", required=False, maxlen=40),
        "faculty": as_text(data.get("faculty"), "Fakultet", maxlen=120),
        "specialty": as_text(data.get("specialty"), "Mutaxassislik", required=False, maxlen=200),
        "course": as_int(data.get("course"), "Kurs", minimum=1),
        "mode": as_text(data.get("mode"), "Ta’lim shakli", maxlen=40),
        "level": as_text(data.get("level"), "Ta’lim bosqichi", maxlen=40),
        "grp": as_text(data.get("group"), "Guruh", maxlen=60),
        "status": as_text(data.get("status") or "Tahsil olmoqda", "Talaba statusi", maxlen=60),
    }
    if d["course"] > 7:
        raise Invalid("Kurs: 1–7 oralig‘ida bo‘lsin.")
    if d["pinfl"] and not re.fullmatch(r"\d{14}", d["pinfl"]):
        raise Invalid("JSHSHIR 14 ta raqamdan iborat bo‘lishi kerak.")
    if d["pinfl"] and con.execute("SELECT 1 FROM students WHERE pinfl=? AND id IS NOT ?", (d["pinfl"], sid)).fetchone():
        raise Invalid("Bu JSHSHIR bilan talaba allaqachon mavjud.")
    if not scope.can_write_faculty(d["faculty"]):
        raise Invalid("Bu fakultetga yozish ruxsati yo‘q.")
    tutor = data.get("tutor") or None
    if tutor:
        t = con.execute("SELECT id FROM users WHERE id=? AND role='tutor'", (int(tutor),)).fetchone()
        if not t:
            raise Invalid("Tyutor topilmadi.")
        tutor = t["id"]
    d["tutor_id"] = tutor
    if old:
        ch = diff(old, d, STUDENT_FIELDS)
        if not ch:
            raise Invalid("O‘zgarish kiritilmadi.")
        con.execute("UPDATE students SET " + ",".join(f"{k}=?" for k in d) + " WHERE id=?", (*d.values(), sid))
        _stamp(con, "students", sid, by, False)
        add_history(con, "s", sid, "Tahrirlandi", by, ch)
    else:
        cur = con.execute("INSERT INTO students(" + ",".join(d) + ") VALUES (" + ",".join("?" * len(d)) + ")",
                          tuple(d.values()))
        sid = cur.lastrowid
        _stamp(con, "students", sid, by, True)
        add_history(con, "s", sid, "Yaratildi", by)
    con.commit()
    return sid


# ---------- shartnoma ----------

def save_contract(con, scope, data, cid=None, by=""):
    year = config.CURRENT_YEAR
    old = con.execute("SELECT * FROM contracts WHERE id=?", (cid,)).fetchone() if cid else None
    if cid and not old:
        raise Invalid("Shartnoma topilmadi.")
    sid = old["student_id"] if old else as_int(data.get("student"), "Talaba", minimum=1)
    st = con.execute("SELECT * FROM students WHERE id=?", (sid,)).fetchone()
    if not st or not scope.can_write(st):
        raise Invalid("Bu talaba uchun shartnoma kiritishga ruxsat yo‘q.")
    if old and str(data.get("student", sid)) != str(sid):
        raise Invalid("Mavjud shartnoma talabasini o‘zgartirib bo‘lmaydi.")
    if not old and con.execute("SELECT 1 FROM contracts WHERE student_id=? AND year=?", (sid, year)).fetchone():
        raise Invalid("Bu talabaning joriy yil shartnomasi allaqachon bor.")
    amount = as_int(data.get("amount"), f"{year} kontrakt", minimum=1)
    date = as_date(data.get("date"), "Sana")
    prior = data.get("priorYears") or [0, 0, 0, 0]
    if len(prior) != 4:
        raise Invalid("Avvalgi 4 yil summalarini kiriting.")
    prior = [as_int(v, config.ACADEMIC_YEARS[i]) for i, v in enumerate(prior)]
    # manfiy = ortiqcha to'lov; «Davr boshiga qoldiq» (2022 gacha) qo'shilgani uchun eski yillar summasidan oshishi mumkin
    old_debt = as_int(data.get("old", 0), "Avvalgi yil boshlang‘ich qarzi", minimum=-10**12)
    meta = {}
    for k in TEXT_META:
        # Importdan kelgan shartnomada raqam / ShG'H bo'lmasligi mumkin: majburiy emas
        v = data.get(k) or (config.CHOICES[k][0] if k in config.CHOICES else "")
        meta[k] = as_text(v, CONTRACT_FIELDS[k], required=False, choices=config.CHOICES.get(k), maxlen=80)
    meta["due"] = str(as_int(data.get("due"), CONTRACT_FIELDS["due"], allow_blank=True))
    cur_paid, old_paid = paid_sums(con, sid, year)
    for k in MONEY_META:
        v = data.get(k)
        if v in ("", None) and k == "reference":
            v = amount
        if v in ("", None) and k == "credit":
            v = cur_paid + old_paid
        meta[k] = as_int(v, CONTRACT_FIELDS[k])
    if meta["number"] and con.execute("SELECT 1 FROM contracts WHERE lower(number)=lower(?) AND year=? AND id IS NOT ?",
                                      (meta["number"], year, cid)).fetchone():
        raise Invalid("Shartnoma raqami takrorlandi.")
    old_credit = old["old_credit"] if old else old_paid
    if meta["credit"] < old_credit:
        raise Invalid("Jami to‘lov avvalgi yilga ajratilgan to‘lovdan kam bo‘lishi mumkin emas.")
    d = {
        **meta, "amount": amount, "date": date, "old": old_debt, "prior_years": json.dumps(prior),
        "note": as_text(data.get("note"), "Izoh", required=False),
        "amount_note": "",
        "credit_contract": as_int(data.get("creditContract") or 0, "Kredit shartnoma summasi"),
        "old_credit": old_credit,
        "billing_debt": meta["dt"] - meta["kt"] + meta["reference"] + meta["refund"] - meta["credit"],
        "ref_paid": meta["credit"] - old_credit,
    }
    if old:
        ch = diff(old, d, {**CONTRACT_FIELDS, "amount": year})
        op = json.loads(old["prior_years"])
        ch += [{"field": config.ACADEMIC_YEARS[i], "old": op[i], "next": v} for i, v in enumerate(prior) if op[i] != v]
        if not ch:
            raise Invalid("O‘zgarish kiritilmadi.")
        con.execute("UPDATE contracts SET " + ",".join(f"{k}=?" for k in d) + " WHERE id=?", (*d.values(), cid))
        _stamp(con, "contracts", cid, by, False)
        add_history(con, "c", cid, "Tahrirlandi", by, ch)
    else:
        d.update(student_id=sid, year=year)
        cur = con.execute("INSERT INTO contracts(" + ",".join(d) + ") VALUES (" + ",".join("?" * len(d)) + ")",
                          tuple(d.values()))
        cid = cur.lastrowid
        _stamp(con, "contracts", cid, by, True)
        add_history(con, "c", cid, "Yaratildi", by)
    con.commit()
    return cid


# ---------- to'lov ----------

def save_payment(con, scope, data, pid=None, by=""):
    year = config.CURRENT_YEAR
    old = con.execute("SELECT * FROM payments WHERE id=?", (pid,)).fetchone() if pid else None
    if pid and not old:
        raise Invalid("To‘lov topilmadi.")
    sid = old["student_id"] if old else as_int(data.get("student"), "Talaba", minimum=1)
    st = con.execute("SELECT * FROM students WHERE id=?", (sid,)).fetchone()
    if not st or not scope.can_write(st):
        raise Invalid("Bu talaba uchun to‘lov kiritishga ruxsat yo‘q.")
    if old and str(data.get("student", sid)) != str(sid):
        raise Invalid("Mavjud yozuv talabasini o‘zgartirmang.")
    d = {
        # manfiy summa — qaytarish yoki tuzatish
        "amount": as_int(data.get("amount"), "Summa", minimum=-10**15),
        "date": as_date(data.get("date"), "Sana"),
        "source": as_text(data.get("source"), "To‘lov tizimi", choices=config.PAYMENT_SOURCES),
        "period": as_text(data.get("period"), "Hisob davri", choices=config.PAYMENT_PERIODS),
        "txn": as_text(data.get("transaction"), "Tranzaksiya ID", maxlen=80),
        "purpose": as_text(data.get("purpose"), "To‘lov maqsadi", maxlen=1000),
        "fee": str(as_int(data.get("fee"), "Bank xizmati", allow_blank=True)),
        "net": str(as_int(data.get("net"), "Bankdan o‘tgan pul", allow_blank=True)),
        "treasury": as_text(data.get("treasury"), "G‘azna ID", required=False, maxlen=80),
        "treasury_date": as_date(data.get("treasuryDate"), "G‘azna sanasi", allow_blank=True),
        "kind": as_text(data.get("kind"), "To‘lov shakli", choices=config.PAYMENT_KINDS),
        "status": as_text(data.get("status"), "Holat", choices=config.PAYMENT_STATES),
        "note": as_text(data.get("note"), "Izoh", required=False),
    }
    if d["amount"] == 0:
        raise Invalid("Summa: nol bo‘lmasin.")
    if con.execute("SELECT 1 FROM payments WHERE source=? AND txn=? AND id IS NOT ?",
                   (d["source"], d["txn"], pid)).fetchone():
        raise Invalid("Bu tizimda tranzaksiya ID takrorlangan.")
    if old:
        ch = diff(old, d, PAYMENT_FIELDS)
        if not ch:
            raise Invalid("O‘zgarish kiritilmadi.")
        con.execute("UPDATE payments SET " + ",".join(f"{k}=?" for k in d) + " WHERE id=?", (*d.values(), pid))
        _stamp(con, "payments", pid, by, False)
        add_history(con, "p", pid, "Tahrirlandi", by, ch)
    else:
        d.update(student_id=sid, year=year)
        cur = con.execute("INSERT INTO payments(" + ",".join(d) + ") VALUES (" + ",".join("?" * len(d)) + ")",
                          tuple(d.values()))
        pid = cur.lastrowid
        _stamp(con, "payments", pid, by, True)
        add_history(con, "p", pid, "Yaratildi", by)
    con.commit()
    return pid

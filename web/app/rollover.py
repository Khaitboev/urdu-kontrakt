"""Yangi o'quv yiliga o'tish (masalan 2026–2027 → 2027–2028).

Har bir joriy yil shartnomasidan yangi yil shartnomasi yaratiladi:
  * avvalgi 4 yil = [eski 2-, 3-, 4-yil, joriy yil summasi] (eng eski yil oynadan chiqadi);
  * «Avvalgi yil boshlang‘ich qarzi» = joriy yil oxiridagi jami qarz (calc.signedDebt; manfiy — ortiqcha to'lov);
  * yangi yil summasi 0 — «Summa aniqlanmagan» ro'yxatiga tushadi, shartnomalar importi bilan to'ldiriladi.
Shu tufayli talabaning jami qarzi o'tishdan oldin va keyin bir xil bo'ladi.
Eski yil shartnomalari va to'lovlari o'chirilmaydi (tarix sifatida qoladi).
"""
import json
import re
from pathlib import Path

from . import calc, config
from .db import add_history, now_label

NOTE = "Yangi o‘quv yili — summa kiritilmagan"


def plan(con, year_start=None) -> dict:
    """O'zgartirmasdan hisob-kitob: nechta shartnoma o'tadi, qancha qarz ko'chadi."""
    year_start = year_start or config.YEAR_START
    cur, nxt = config.year_label(year_start), config.year_label(year_start + 1)
    exists = con.execute("SELECT COUNT(*) FROM contracts WHERE year=?", (nxt,)).fetchone()[0]
    rows = []
    for c in con.execute("SELECT * FROM contracts WHERE year=? ORDER BY id", (cur,)).fetchall():
        sums = calc.student_sums(con, c["student_id"], cur)
        f = calc.figures(c, sums["cur"], sums["old"])
        rows.append((c, f))
    debt = sum(f["signedDebt"] for _, f in rows if f["signedDebt"] > 0)
    over = sum(-f["signedDebt"] for _, f in rows if f["signedDebt"] < 0)
    return {"from": cur, "to": nxt, "contracts": len(rows), "existing": exists, "rows": rows,
            "debtors": sum(1 for _, f in rows if f["signedDebt"] > 0), "debt": debt,
            "overpaid": sum(1 for _, f in rows if f["signedDebt"] < 0), "over": over}


def apply(con, by: str, year_start=None) -> dict:
    p = plan(con, year_start)
    if p["existing"]:
        raise ValueError(f"{p['to']} o‘quv yili shartnomalari allaqachon bor ({p['existing']} ta) — o‘tish bajarilgan.")
    at = now_label()
    for c, f in p["rows"]:
        prior = f["prior"][1:] + [f["amount"]]
        cur = con.execute(
            "INSERT INTO contracts(student_id, year, amount, amount_note, prior_years, old, created_by, created_at) "
            "VALUES (?,?,?,?,?,?,?,?)", (c["student_id"], p["to"], 0, NOTE, json.dumps(prior), f["signedDebt"], by, at))
        add_history(con, "c", cur.lastrowid, f"{p['from']} dan yangi o‘quv yiliga o‘tkazildi", by,
                    [{"field": "Avvalgi yil boshlang‘ich qarzi", "old": "", "next": f["signedDebt"]}])
    con.commit()
    return p


def set_env(path: Path, key: str, value: str):
    """.env faylida KEY=qiymat qatorini almashtiradi (yo'q bo'lsa qo'shadi)."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    pat = re.compile(rf"^\s*{re.escape(key)}\s*=")
    out, done = [], False
    for ln in lines:
        if pat.match(ln):
            if not done:
                out.append(f"{key}={value}")
                done = True
            continue
        out.append(ln)
    if not done:
        out.append(f"{key}={value}")
    path.write_text("\n".join(out) + "\n", encoding="utf-8")

"""Kontrakt hisob-kitobi qoidalari (Google Sheets «Jami» va «Umumiy ma'lumot» varaqlari bilan bir xil).

Asosiy qoida: to'lovlar avval o'tgan yillar qarzini yopadi, qolgani joriy o'quv yiliga o'tadi.
  jami qarz         = barcha yillar shartnomasi − barcha kontrakt to'lovlari (manfiy = ortiqcha to'lov)
  joriy yil qarzi   = min(max(jami qarz, 0), joriy yil shartnomasi)
  joriy yil to'lovi = joriy yil shartnomasi − joriy yil qarzi
  o'tgan yillar     = max(jami qarz − joriy yil shartnomasi, 0)
Faqat kontrakt to'lovlari hisoblanadi (kind = 'kontrakt'); kredit va boshqa to'lovlar alohida.
"""
import math
from collections import defaultdict

THRESHOLDS = (25, 50, 75, 100)


def split_year(total, paid_all, cur):
    """total — barcha yillar shartnomasi, paid_all — barcha kontrakt to'lovlari, cur — joriy yil shartnomasi."""
    diff = total - paid_all
    left = min(max(diff, 0), cur)
    return {
        "diff": diff,                       # jami qarz (manfiy = ortiqcha to'lov)
        "total_debt": max(diff, 0),
        "cur_left": left,                   # joriy yil bo'yicha qolgan qarz
        "cur_paid": cur - left,             # joriy yil uchun to'langan
        "prior": max(diff - cur, 0),        # o'tgan yillar qarzi
    }


def apply_year(r, year):
    """scope satriga (cur, total, paid_all) hisobot maydonlarini qo'shadi.

    year berilsa: contract/paid/debt — shu yil bo'yicha, prior — o'tgan yillar qarzi.
    year=None: barcha yillar jami (contract = jami shartnoma, paid = jami kontrakt to'lovi)."""
    s = split_year(r["total"], r["paid_all"], r["cur"])
    r["total_debt"] = s["total_debt"]
    if year:
        r["contract"], r["paid"], r["debt"], r["prior"] = r["cur"], s["cur_paid"], s["cur_left"], s["prior"]
    else:
        r["contract"], r["paid"], r["debt"], r["prior"] = r["total"], r["paid_all"], s["total_debt"], 0
    return r


def percent_row(r):
    """25/50/75/100% ro'yxatlari uchun: joriy yil to'lov foizi va qarzlar."""
    c = r["cur"]
    s = split_year(r["total"], r["paid"], c)
    r["paid_cur"] = s["cur_paid"]
    r["pct"] = s["cur_paid"] / c * 100
    r["prior"] = s["prior"]
    r["debt"] = s["total_debt"]
    return r


def debtors(rows, threshold):
    """To'lov foizi chegaradan kam talabalar; need — chegaraga yetishi uchun to'lashi kerak summa
    (o'tgan yillar qarzi bilan): jami qarz − (1 − T) × joriy shartnoma."""
    t = threshold / 100
    res = []
    for r in rows:
        if r["pct"] < threshold - 1e-9:
            d = dict(r)
            d["need"] = round(r["debt"] - (1 - t) * r["cur"], 2)
            res.append(d)
    return res


def by_course(items):
    """[(kurs, soni, kerakli summa, jami qarz)]"""
    g = defaultdict(lambda: [0, 0.0, 0.0])
    for r in items:
        a = g[r["course"] or 0]
        a[0] += 1
        a[1] += r["need"]
        a[2] += r["debt"]
    return [(k, *g[k]) for k in sorted(g)]


def overview(rows):
    """Har bir chegara bo'yicha: (qarzdorlar soni, to'lashi kerak summa)."""
    res = {}
    for t in THRESHOLDS:
        d = debtors(rows, t)
        res[t] = (len(d), sum(x["need"] for x in d))
    return res


def pct_floor(p):
    """Foizni pastga kesib ko'rsatish: 24,99% «25,0%» bo'lib ko'rinmasligi uchun."""
    return math.floor(p * 10 + 1e-9) / 10


def summarize(rows):
    """Hisobot ko'rsatkichlari (scope_rows natijasi bo'yicha). Faqat shartnomasi > 0 talabalar hisoblanadi."""
    act = [r for r in rows if r["contract"] > 0]
    return {
        "students": len(act),
        "no_contract": len(rows) - len(act),
        "contract": sum(r["contract"] for r in act),
        "paid": sum(r["paid"] for r in act),
        "debt": sum(r["debt"] for r in act),
        "prior": sum(r.get("prior", 0) for r in rows),
        "total_debt": sum(r.get("total_debt", r["debt"]) for r in rows),
        "full": sum(1 for r in act if r["paid"] >= r["contract"]),
        "partial": sum(1 for r in act if 0 < r["paid"] < r["contract"]),
        "zero": sum(1 for r in act if r["paid"] <= 0),
    }


def group_totals(rows, key):
    """{guruh: {n, contract, paid, debt}} — faqat shartnomasi > 0 talabalar; bo'sh guruhlar tashlanadi."""
    groups = defaultdict(list)
    for r in rows:
        groups[r[key] if r[key] not in (None, "") else "—"].append(r)
    out = {}
    for k in sorted(groups, key=lambda x: str(x)):
        g = [r for r in groups[k] if r["contract"] > 0]
        if g:
            out[k] = {"n": len(g), "contract": sum(r["contract"] for r in g),
                      "paid": sum(r["paid"] for r in g), "debt": sum(r["debt"] for r in g)}
    return out


def student_balance(db, j, year):
    """Talabaning hisob holati: jami shartnoma, kontrakt to'lovi, joriy yil va o'tgan yillar qarzi, kredit."""
    s = db.student(j)
    cs = db.contracts_of(j)
    paid = db.contract_paid(j)
    total = sum(c["amount"] for c in cs)
    cur = sum(c["amount"] for c in cs if c["academic_year"] == year)
    sp = split_year(total, paid, cur)
    return {"student": s, "contracts": cs, "total": total, "paid": paid, "diff": sp["diff"],
            "year": year, "cur": cur, "cur_paid": sp["cur_paid"], "cur_left": sp["cur_left"], "prior": sp["prior"],
            "credit_c": (s or {}).get("credit_contract") or 0, "credit_p": (s or {}).get("credit_paid") or 0}

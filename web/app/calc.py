"""Yagona hisob-kitob yadrosi: qarz, to'lov va 25/50/75/100 % qoidalari faqat shu yerda.

Foydalanuvchilar: sayt API va PDF ma'lumotnoma (reports.py), shartnoma saqlash (records.py),
Telegram bot (bot/site_sync.py). Brauzerdagi nusxa — static/calc.js; ikkalasi
tests/calc_cases.json dagi bir xil misollar bilan tekshiriladi (tests/test_calc.py).

Qoidalar (v0.9 maketi va Abror qarorlari, 2026-12-20):
  * «Noto‘g‘ri» holatdagi to'lov hech qayerda hisobga olinmaydi;
  * «Kredit» — alohida (ta'lim krediti), «Boshqa» — kontraktga qo'shilmaydi;
  * to'lov «Avvalgi yil» davriga yozilgan bo'lsa avvalgi yil qoldig'ini, aks holda joriy yilni yopadi;
  * manfiy summa (qaytarish) ham qo'shiladi;
  * jami shartnoma = avvalgi 4 yil + joriy yil;
    jami to'langan = (avvalgi 4 yil − avvalgi yil qoldig'i) + joriy yil + avvalgi yil to'lovlari;
    qarz = jami shartnoma − jami to'langan (0 bo'lsa «To‘liq to‘langan», manfiy — «Haqdor»);
  * T % nazorati: ⌈yillik shartnoma × T/100⌉ − joriy yil to'lovi (manfiy bo'lsa 0);
  * «Davr boshiga qoldiq» (2022 gacha, contracts.opening_applied, Sheets'dagidek): to'lov hisoblanmaydi —
    musbat bo'lsa jami shartnomaga qo'shiladi, manfiy bo'lsa faqat qarzdan ayiriladi. U «old» ichida saqlanadi,
    shuning uchun avvalgi yillarda to'langan = avvalgi 4 yil − (old − davr boshi).
"""
import json
import math

from . import config

MILESTONES = (25, 50, 75, 100)
OLD_PERIOD = "Avvalgi yil"
STATE_DEBT, STATE_OVER, STATE_PAID = "Qarzdor", "Haqdor", "To‘liq to‘langan"


def _get(p, k, default=None):
    try:
        return p[k]
    except (KeyError, IndexError):
        return default


def is_valid(p) -> bool:
    return _get(p, "status") != config.PAYMENT_EXCLUDED


def is_counted(p) -> bool:
    return is_valid(p) and _get(p, "kind") not in config.PAYMENT_KINDS_NOT_CONTRACT


def paid_sums(payments) -> dict:
    """To'lovlar ro'yxatidan -> {"cur": joriy yil, "old": avvalgi yil qoldig'iga, "credit": kredit}."""
    out = {"cur": 0, "old": 0, "credit": 0}
    for p in payments:
        if not is_valid(p):
            continue
        if _get(p, "kind") == "Kredit":
            out["credit"] += p["amount"]
        if is_counted(p):
            out["old" if _get(p, "period") == OLD_PERIOD else "cur"] += p["amount"]
    return out


def prior_list(contract) -> list:
    v = _get(contract, "priorYears", None)
    if v is None:
        v = _get(contract, "prior_years", "[0,0,0,0]")
    if isinstance(v, str):
        v = json.loads(v or "[0,0,0,0]")
    return [int(x or 0) for x in v]


def opening_of(contract) -> int:
    v = _get(contract, "opening", None)
    if v is None:
        v = _get(contract, "opening_applied", 0)
    return int(v or 0)


def milestone_target(amount, percent) -> int:
    return math.ceil(amount * percent / 100)


def milestone_debt(amount, cur_paid, percent) -> int:
    return max(0, milestone_target(amount, percent) - cur_paid)


def contract_state(signed_debt) -> str:
    return STATE_DEBT if signed_debt > 0 else STATE_OVER if signed_debt < 0 else STATE_PAID


def figures(contract, cur_paid=0, old_paid=0) -> dict:
    """Bitta talaba shartnomasi bo'yicha barcha ko'rsatkichlar (static/calc.js: UC.figures bilan bir xil)."""
    amount = int(_get(contract, "amount", 0) or 0)
    old = int(_get(contract, "old", 0) or 0)
    opening = opening_of(contract)
    prior = prior_list(contract)
    prior_total = sum(prior)
    total_contract = prior_total + amount + max(opening, 0)
    opening_paid = prior_total - (old - opening)
    total_paid = opening_paid + cur_paid + old_paid
    signed = total_contract - total_paid + min(opening, 0)
    return {
        "amount": amount, "old": old, "opening": opening, "prior": prior, "priorTotal": prior_total,
        "curPaid": cur_paid, "oldPaid": old_paid,
        "totalContract": total_contract, "openingPaid": opening_paid, "totalPaid": total_paid,
        "signedDebt": signed, "state": contract_state(signed),
        "balance": max(0, amount - cur_paid), "oldBalance": max(0, old - old_paid), "over": max(0, cur_paid - amount),
        "percent": total_paid / total_contract * 100 if total_contract else 0,
        "milestones": {p: milestone_debt(amount, cur_paid, p) for p in MILESTONES},
    }


def billing(contract) -> dict:
    """Billing DT-KT qoldig'i: DT − KT + shartnoma + qaytarilgan − to'langan (KT)."""
    g = lambda k: int(_get(contract, k, 0) or 0)
    net = g("dt") - g("kt") + g("reference") + g("refund") - g("credit")
    ref = g("reference")
    return {"debt": net, "dt3": max(net, 0), "kt3": max(-net, 0), "percent": 100 * (ref - net) / ref if ref else 0}


# ---------- bazadan ----------

def student_sums(con, student_id, year=None) -> dict:
    year = year or config.CURRENT_YEAR
    pays = con.execute("SELECT amount, status, kind, period FROM payments WHERE student_id=? AND year=?",
                       (student_id, year)).fetchall()
    return paid_sums(pays)


def student_figures(con, student_id, year=None):
    """-> (shartnoma qatori yoki None, to'lov yig'indilari, ko'rsatkichlar yoki None)"""
    year = year or config.CURRENT_YEAR
    c = con.execute("SELECT * FROM contracts WHERE student_id=? AND year=?", (student_id, year)).fetchone()
    sums = student_sums(con, student_id, year)
    return c, sums, (figures(c, sums["cur"], sums["old"]) if c else None)

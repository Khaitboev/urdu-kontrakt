"""Umumiy yordamchilar: formatlash, klaviaturalar, middleware va rol filtri."""
import html
import re
from collections import defaultdict

from aiogram import BaseMiddleware
from aiogram.filters import Filter
from aiogram.types import (InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton,
                           Message, ReplyKeyboardMarkup)

import config


# ======================= Tugma matnlari =======================
class B:
    # talaba
    CONTRACTS = "📄 Shartnomalarim"
    PAYMENTS = "💳 To'lovlarim"
    BALANCE = "📊 Hisob holati"
    ASK = "✉️ Savol yuborish"
    MY_Q = "📨 Savollarim"
    # tyutor / dekan o'rinbosari / buxgalter
    MY_STUDENTS = "👥 Talabalarim"
    SUMMARY = "📊 Umumiy holat"
    FAC_REPORT = "📊 Fakultet hisoboti"
    BY_TUTOR = "👨‍🏫 Tyutorlar kesimida"
    DEBTORS = "🔴 Qarzdorlar"
    EXCEL = "📥 Excel hisobot"
    SEARCH = "🔎 Talaba qidirish"
    NEW_Q = "📨 Yangi savollar"
    ADD_PAY = "➕ To'lov kiritish"
    TEMPLATE = "📋 Shablon"
    ADD_STAFF = "👤 Xodim qo'shish"
    STAFF_LIST = "👥 Xodimlar"
    PAY_DYN = "💰 To'lovlar (kunlik)"
    PAY_DYN_OLD = "💰 To'lovlar (2 kunlik)"   # eski menyusi qolganlar uchun
    ADMIN_Q = "📨 Savollar"
    PCT_UNIV = "📋 25/50/75/100% (universitet)"
    Q_LOG = "📒 Savollar jurnali"
    MY_PDF = "📄 Ma'lumotnoma (PDF)"
    SYNC = "🔄 Saytdan yangilash" if config.SITE_MODE else "🔄 Sheets'dan yangilash"
    SUMMARY_PDF = "📄 Umumiy ma'lumot (PDF)"
    PCT_DEBT = "📋 25/50/75/100% qarzdorlar"
    UPLOAD_HELP = "ℹ️ Ma'lumot yuklash"
    # admin
    FACULTIES = "🏛 Fakultetlar"
    STATS = "📈 Statistika"
    REPORTS = "📊 Hisobotlar"
    # umumiy
    CANCEL = "❌ Bekor qilish"
    SHARE_PHONE = "📱 Telefon raqamni ulashish"
    TODAY = "📅 Bugun"
    SKIP = "➡️ O'tkazib yuborish"


def _kb(rows):
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=t) for t in r] for r in rows],
                               resize_keyboard=True)


MENUS = {
    # Sheets rejimida soddalashtirilgan: shartnoma va to'lovlar tafsiloti PDF ma'lumotnomada
    "student": _kb([[B.BALANCE, B.MY_PDF], [B.ASK, B.MY_Q]]) if config.SHEETS_MODE else
               _kb([[B.CONTRACTS, B.PAYMENTS], [B.BALANCE, B.MY_PDF], [B.ASK, B.MY_Q]]),
    "tutor": _kb([[B.MY_STUDENTS, B.SUMMARY], [B.DEBTORS, B.EXCEL], [B.SEARCH, B.ASK], [B.MY_Q]]),
    "dean": _kb(([[B.SUMMARY_PDF, B.PCT_DEBT]] if config.GOOGLE_MODE else [[B.PCT_DEBT]]) + [[B.PAY_DYN]]
                + [[B.FAC_REPORT, B.BY_TUTOR], [B.DEBTORS, B.EXCEL], [B.SEARCH, B.ASK],
                 [B.MY_Q, B.TEMPLATE]]),
    # Sheets rejimida to'lovlar Google Sheets'da kiritiladi — «To'lov kiritish» o'rniga «Yangilash»
    "prorector": _kb([[B.SUMMARY, B.PAY_DYN], [B.PCT_UNIV], [B.FACULTIES, B.REPORTS], [B.DEBTORS, B.EXCEL],
                      [B.SEARCH]]),
    # Sheets rejimida buxgalter ma'lumotni Google Sheets'da yuritadi — yuklash/shablon tugmalari kerak emas
    "accountant": _kb([[B.NEW_Q, B.SYNC], [B.FAC_REPORT, B.DEBTORS],
                       [B.SUMMARY_PDF, B.PCT_DEBT] if config.GOOGLE_MODE else [B.PCT_DEBT],
                       [B.PAY_DYN], [B.EXCEL, B.SEARCH]]) if config.SHEETS_MODE else
                  _kb([[B.NEW_Q, B.ADD_PAY], [B.FAC_REPORT, B.DEBTORS], [B.PCT_DEBT],
                       [B.EXCEL, B.SEARCH], [B.UPLOAD_HELP, B.TEMPLATE]]),
    "admin": _kb([[B.ADD_STAFF, B.STAFF_LIST], [B.ADMIN_Q, B.Q_LOG], [B.PCT_UNIV], [B.FACULTIES, B.REPORTS],
                  [B.PAY_DYN, B.STATS], [B.SEARCH],
                  [B.TEMPLATE, B.UPLOAD_HELP]]
                 + ([[B.SYNC]] if config.SHEETS_MODE else [])),
}
MENUS["dekan"] = MENUS["dean"]
for _r in config.UNIVERSITY_ROLES:     # o'quv ishlari boshlig'i va bosh auditor — prorektor menyusi
    MENUS[_r] = MENUS["prorector"]
CANCEL_KB = _kb([[B.CANCEL]])
PHONE_KB = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text=B.SHARE_PHONE, request_contact=True)]],
    resize_keyboard=True, one_time_keyboard=True)


# Rol guruhlari
LEADERS = ("dekan", "dean")                      # dekan va dekan o'rinbosari — o'z fakulteti rahbariyati
FACULTY_ROLES = LEADERS + ("accountant",)        # fakultet bo'yicha ko'radiganlar
ALL_FACULTIES = config.UNIVERSITY_ROLES          # barcha fakultetlarni ko'radiganlar (prorektor va b.)


def menu_for(profile, is_admin=False):
    if profile and profile.role in MENUS:
        return MENUS[profile.role]
    if is_admin:
        return MENUS["admin"]
    return None


def ikb(rows):
    """rows: [[(matn, callback_data), ...], ...]"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t, callback_data=d) for t, d in r] for r in rows])


# ======================= Middleware va filtr =======================
class ProfileMiddleware(BaseMiddleware):
    """Har bir xabar/callback uchun foydalanuvchi profilini yuklaydi (rol bazadan dinamik olinadi)."""

    def __init__(self, db):
        self.db = db

    async def __call__(self, handler, event, data):
        user = data.get("event_from_user")
        data["profile"] = self.db.get_profile(user.id) if user else None
        # Administrator: .env dagi ADMIN_IDS yoki botda «Administrator» roli bilan qo'shilgan xodim
        data["is_admin"] = bool(user and (user.id in config.ADMIN_IDS or
                                          (data["profile"] and data["profile"].role == "admin")))
        return await handler(event, data)


class Role(Filter):
    def __init__(self, *roles):
        self.roles = roles

    async def __call__(self, event, profile=None, is_admin=False) -> bool:
        if "admin" in self.roles and is_admin:
            return True
        return profile is not None and profile.role in self.roles


# ======================= Formatlash =======================
def esc(s):
    return html.escape(str(s if s is not None else ""), quote=False)


def money(x):
    x = x or 0
    s = f"{abs(x):,.0f}".replace(",", " ")
    return f"{'-' if x < 0 else ''}{s} so'm"


def pct(paid, contract):
    return f"{(paid / contract * 100):.1f}%" if contract else "—"


def phone_digits(p):
    return re.sub(r"\D", "", p or "")[-9:]


def valid_jshshir(s):
    return bool(re.fullmatch(r"\d{14}", s or ""))


def status_icon(r):
    if not r["contract"]:
        return "⚪️"
    if r["paid"] >= r["contract"]:
        return "✅"
    if r["paid"] > 0:
        return "🟡"
    return "🔴"


async def send_long(message: Message, text: str, reply_markup=None, **kw):
    """4096 belgidan uzun matnni bo'lib yuboradi; tugmalar (reply_markup) oxirgi bo'lakka qo'yiladi."""
    chunk = ""
    for line in text.split("\n"):
        if len(chunk) + len(line) + 1 > 3900:
            await message.answer(chunk, **kw)
            chunk = ""
        chunk += line + "\n"
    if chunk.strip():
        await message.answer(chunk, reply_markup=reply_markup, **kw)


# ======================= Matn bloklari =======================
def period_label():
    return f"{config.REPORT_YEAR} o'quv yili" if config.REPORT_YEAR else "barcha yillar jami"


def freshness(db):
    """Sheets rejimida ma'lumot qachon yangilanganini ko'rsatadi."""
    if not config.SHEETS_MODE:
        return ""
    return f"\n\n🕒 <i>Ma'lumot holati: {esc(db.get_meta('last_sync', '—'))}</i>"


def summary_text(rows, title, year):
    """Joriy o'quv yili hisoboti. Ko'rsatkichlar shu yil shartnomasi bor talabalar bo'yicha
    («Umumiy ma'lumot» varag'i bilan bir xil); o'tgan yillar qarzi alohida ko'rsatiladi."""
    act = [r for r in rows if r["contract"] > 0]
    n0 = len(rows) - len(act)
    contract = sum(r["contract"] for r in act)
    paid = sum(r["paid"] for r in act)
    debt = sum(r["debt"] for r in act)
    prior = sum(r.get("prior", 0) for r in rows)
    total_debt = sum(r.get("total_debt", r["debt"]) for r in rows)
    full = sum(1 for r in act if r["paid"] >= r["contract"])
    partial = sum(1 for r in act if 0 < r["paid"] < r["contract"])
    zero = sum(1 for r in act if r["paid"] <= 0)
    y = esc(year or period_label())
    text = (
        f"📊 <b>{esc(title)}</b>\n🗓 O'quv yili: <b>{y}</b>\n\n"
        f"👥 {y} shartnomasi bor talabalar: <b>{len(act)}</b>\n"
        f"📄 {y} shartnoma summasi: <b>{money(contract)}</b>\n"
        f"💳 {y} uchun to'langan: <b>{money(paid)}</b> ({pct(paid, contract)})\n"
        f"🔴 {y} bo'yicha qarz: <b>{money(debt)}</b>\n\n"
        f"✅ To'liq to'laganlar: {full}\n"
        f"🟡 Qisman to'laganlar: {partial}\n"
        f"🔴 Umuman to'lamaganlar: {zero}\n"
    )
    if year:
        text += (f"\n📚 O'tgan yillar qarzi: {money(prior)}\n"
                 f"💰 Jami qarzdorlik (barcha yillar): {money(total_debt)}")
        if n0:
            text += f"\n⚪️ {y} shartnomasi yo'q talabalar: {n0}"
    return text


def grouped_text(rows, key, label):
    groups = defaultdict(list)
    for r in rows:
        groups[r[key] if r[key] not in (None, "") else "—"].append(r)
    lines = [f"\n<b>{label} kesimida:</b>"]
    for k in sorted(groups, key=lambda x: str(x)):
        g = [r for r in groups[k] if r["contract"] > 0]   # faqat joriy yil shartnomasi borlar
        if not g:
            continue
        c = sum(r["contract"] for r in g)
        p = sum(r["paid"] for r in g)
        name = f"{k}-kurs" if key == "course" and str(k).isdigit() else k
        lines.append(f"• {esc(name)}: {len(g)} ta | to'langan {pct(p, c)} | qarz {money(sum(r['debt'] for r in g))}")
    return "\n".join(lines)


def debtors_text(rows, title, limit=80):
    """Joriy o'quv yili bo'yicha qarzdorlar (qarz = shu yil uchun qolgan summa)."""
    d = sorted([r for r in rows if r["debt"] > 0], key=lambda r: -r["debt"])
    if not d:
        return f"✅ <b>{esc(title)}</b>: qarzdor talabalar yo'q."
    y = config.REPORT_YEAR or ""
    lines = [f"🔴 <b>{esc(title)} — {esc(y)} bo'yicha qarzdorlar ({len(d)} ta)</b>",
             f"{esc(y)} bo'yicha qarz: <b>{money(sum(r['debt'] for r in d))}</b>\n"]
    for i, r in enumerate(d[:limit], 1):
        extra = f" + o'tgan yillar {money(r['prior'])}" if r.get("prior") else ""
        lines.append(f"{i}. {esc(r['full_name'])} ({esc(r['group_name'] or '—')}) — {money(r['debt'])}{extra}")
    if len(d) > limit:
        lines.append(f"\n… yana {len(d) - limit} ta. To'liq ro'yxat uchun «{B.EXCEL}» tugmasini bosing.")
    return "\n".join(lines)


def balances_text(db, j):
    if config.SHEETS_MODE:
        return balances_text_total(db, j)
    bal = db.year_balances(j)
    if not bal:
        return "Hozircha shartnoma va to'lov ma'lumotlari kiritilmagan."
    lines = []
    tc = tp = 0
    for b in bal:
        diff = b["contract"] - b["paid"]
        tc += b["contract"]
        tp += b["paid"]
        state = (f"🔴 Qarz: <b>{money(diff)}</b>" if diff > 0 else
                 f"🟢 Ortiqcha to'lov: <b>{money(-diff)}</b>" if diff < 0 else "✅ To'liq to'langan")
        lines.append(f"🗓 <b>{esc(b['academic_year'])}</b>\n"
                     f"   Shartnoma: {money(b['contract'])}\n"
                     f"   To'langan: {money(b['paid'])} ({pct(b['paid'], b['contract'])})\n   {state}")
    if len(bal) > 1:
        lines.append(f"\n<b>Jami:</b> shartnoma {money(tc)}, to'langan {money(tp)}, "
                     f"qoldiq {money(tc - tp)}")
    return "\n".join(lines)


def balances_text_total(db, j, compact=False):
    """Google Sheets «Jami» varag'i mantig'i: Qarzdorlik = Jami shartnoma − Kontrakt to'lov (barcha yillar).
    compact=True — faqat yillar bo'yicha summalar va joriy o'quv yili bloki (talaba kartasi uchun;
    qolgan ma'lumot PDF ma'lumotnomada)."""
    s = db.student(j)
    cs = db.contracts_of(j)
    paid = db.conn.execute("SELECT COALESCE(SUM(amount),0) FROM payments WHERE jshshir=? AND kind='kontrakt'",
                           (j,)).fetchone()[0]
    if not cs and not paid:
        return "Hozircha shartnoma va to'lov ma'lumotlari kiritilmagan."
    total = sum(c["amount"] for c in cs)
    lines = ["📄 Shartnoma summalari (o'quv yillari bo'yicha):"]
    lines += [f"   {esc(c['academic_year'])}: {money(c['amount'])}" for c in cs]
    diff = total - paid
    state = (f"🔴 Qarzdorlik: <b>{money(diff)}</b>" if diff > 0.5 else
             f"🟢 Ortiqcha to'lov: <b>{money(-diff)}</b>" if diff < -0.5 else "✅ Kontrakt to'liq to'langan")
    y = config.ACADEMIC_YEAR
    cur = sum(c["amount"] for c in cs if c["academic_year"] == y)
    if cur > 0:  # joriy o'quv yili (sayt rejimida — saytdagi hisob bilan bir xil)
        from db import year_split
        cur_paid, left, prior = year_split(s, cur, diff)
        lines += [f"\n🗓 <b>{esc(y)} o'quv yili</b>",
                  f"   Shartnoma: {money(cur)}",
                  f"   To'langan: {money(cur_paid)} ({pct(cur_paid, cur)})",
                  (f"   🔴 Qolgan qarz: <b>{money(left)}</b>" if left > 0.5 else "   ✅ To'liq to'langan")]
        if prior > 0.5:
            lines.append(f"   📚 O'tgan yillar qarzi: {money(prior)}")
    if compact:
        return "\n".join(lines)
    lines += [f"\n<b>Jami shartnoma (barcha yillar):</b> {money(total)}",
              f"<b>Kontrakt to'lovi:</b> {money(paid)} ({pct(paid, total)})", state]
    if s and (s.get("credit_contract") or s.get("credit_paid")):
        cd = (s["credit_contract"] or 0) - (s["credit_paid"] or 0)
        lines += [f"\n🏦 <b>Ta'lim krediti:</b> shartnoma {money(s['credit_contract'])}, "
                  f"to'langan {money(s['credit_paid'])}, qoldiq {money(cd)}"]
    if s and s.get("status"):
        lines.append(f"\n🎓 Talaba statusi: {esc(s['status'])}")
    return "\n".join(lines) + freshness(db)


def contracts_text(db, j):
    cs = db.contracts_of(j)
    if not cs:
        return "Shartnomalar topilmadi."
    out = []
    for c in cs:
        if c["number"] and c["number"] != "—":
            t = f"📄 №<b>{esc(c['number'])}</b> | {esc(c['academic_year'])}"
        else:
            t = (f"📄 <b>Davr boshi qoldig'i</b>" if c["academic_year"] == "Davr boshi"
                 else f"📄 <b>{esc(c['academic_year'])}</b> o'quv yili")
        t += f"\n   Summa: {money(c['amount'])}"
        if c["contract_date"]:
            t += f"\n   Sana: {fmt_date(c['contract_date'])}"
        if c["kind"]:
            t += f"\n   Turi: {esc(c['kind'])}"
        out.append(t)
    return "\n".join(out)


def payments_text(db, j, limit=30, show_ids=False):
    ps = db.payments_of(j, limit)
    if not ps:
        return "To'lovlar topilmadi."
    lines = []
    for p in ps:
        idp = f"[#{p['id']}] " if show_ids else ""
        if p.get("source") == "sheets":
            kind = {"kredit": "kredit", "boshqa": "boshqa"}.get(p.get("kind"), "kontrakt")
            extra = f"{kind}" + (f", {esc(p['system'])}" if p.get("system") else "")
        else:
            extra = esc(p["academic_year"]) + (f", hujjat №{esc(p['doc_number'])}" if p["doc_number"] else "")
        sign = "↩️ " if p["amount"] < 0 else ""
        lines.append(f"💳 {idp}{sign}{fmt_date(p['pay_date'])} — <b>{money(p['amount'])}</b> ({extra})")
    return "\n".join(lines)


def fmt_date(iso):
    if iso and len(iso) == 10 and iso[4] == "-":
        return f"{iso[8:10]}.{iso[5:7]}.{iso[:4]}"
    return esc(iso)


def student_card(db, j, show_ids=False):
    s = db.student(j)
    if not s:
        return "Talaba topilmadi."
    head = (f"👤 <b>{esc(s['full_name'])}</b>\n"
            f"🆔 JSHSHIR: <code>{s['jshshir']}</code>\n"
            f"🏛 {esc(s['faculty_name'] or '—')}\n"
            f"👥 Guruh: {esc(s['group_name'] or '—')}, kurs: {esc(s['course'] or '—')}\n"
            f"👨‍🏫 Tyutor: {esc(s['tutor_name'] or '—')}")
    if s.get("hemis_id"):
        head += f"\n🪪 Talaba ID: {esc(s['hemis_id'])}"
    if s.get("phone"):
        head += f"\n📞 {esc(s['phone'])}"
    if config.SHEETS_MODE:  # qisqa karta: to'liq ma'lumot (jami, shartnomalar, to'lovlar) — PDF ma'lumotnomada
        return f"{head}\n\n<b>Hisob holati</b>\n{balances_text_total(db, j, compact=True)}"
    return (f"{head}\n\n<b>Hisob holati</b>\n{balances_text(db, j)}\n\n"
            f"<b>Shartnomalar</b>\n{contracts_text(db, j)}\n\n"
            f"<b>Oxirgi to'lovlar</b>\n{payments_text(db, j, 15, show_ids)}")


def can_view_student(profile, is_admin, s):
    """Talaba ma'lumotini ko'rish huquqi."""
    if is_admin:
        return True
    if not profile or not s:
        return False
    if profile.role == "tutor":
        return s["tutor_jshshir"] == profile.jshshir
    if profile.role in ALL_FACULTIES:
        return True
    if profile.role in FACULTY_ROLES:
        return s["faculty_id"] == profile.faculty_id
    if profile.role == "student":
        return s["jshshir"] == profile.jshshir
    return False

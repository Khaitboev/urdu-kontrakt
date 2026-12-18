"""Tyutor, dekan o'rinbosari va buxgalter uchun hisobotlar, talabalar ro'yxati va qidiruv.

Ko'rish doirasi:
  tyutor            -> faqat o'ziga biriktirilgan talabalar
  dekan o'rinbosari -> faqat o'z fakulteti (tyutorlar kesimida ham)
  buxgalter         -> faqat o'z fakulteti
"""
from collections import defaultdict

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, CallbackQuery, Message

import config
from common import (B, CANCEL_KB, FACULTY_ROLES, LEADERS, Role, can_view_student, freshness, period_label, debtors_text, esc, grouped_text, ikb, menu_for,
                    money, pct, send_long, status_icon, student_card, summary_text)
from excel_io import export_rows

router = Router(name="staff")
STAFF = ("tutor", "dean", "dekan", "accountant") + config.UNIVERSITY_ROLES
PAGE = 10


class Search(StatesGroup):
    query = State()


def scope_of(profile):
    if profile.role == "tutor":
        return "tutor", profile.jshshir, f"Tyutor {profile.full_name} talabalari"
    if profile.role in config.UNIVERSITY_ROLES:
        return "all", None, "Universitet (barcha fakultetlar)"
    return "faculty", profile.faculty_id, profile.faculty_name or "Fakultet"


def short_money(x):
    if x >= 1_000_000:
        return f"{x / 1_000_000:.1f} mln"
    if x >= 1000:
        return f"{x / 1000:.0f} ming"
    return f"{x:.0f}"


def students_page_kb(rows, kind, val, page):
    total_pages = max((len(rows) - 1) // PAGE + 1, 1)
    page = min(max(page, 0), total_pages - 1)
    btns = []
    for r in rows[page * PAGE:(page + 1) * PAGE]:
        tail = f"qarz {short_money(r['debt'])}" if r["debt"] > 0 else ("to'langan" if r["contract"] else "shartnoma yo'q")
        btns.append([(f"{status_icon(r)} {r['full_name'][:30]} — {tail}", f"st:{r['jshshir']}")])
    nav = []
    if page > 0:
        nav.append(("⬅️", f"sl:{kind}:{val}:{page - 1}"))
    nav.append((f"{page + 1}/{total_pages}", "noop"))
    if page < total_pages - 1:
        nav.append(("➡️", f"sl:{kind}:{val}:{page + 1}"))
    btns.append(nav)
    return ikb(btns)


def pdf_kb(j):
    return ikb([[("📄 PDF ma'lumotnoma (to'lov maqsadlari bilan)", f"sq:{j}")]])


LEGEND = "✅ to'liq  🟡 qisman  🔴 to'lanmagan  ⚪️ shartnoma yo'q"


# ---------------- Umumiy hisobot ----------------
@router.message(Role(*STAFF), F.text.in_({B.SUMMARY, B.FAC_REPORT}))
async def summary(message: Message, profile, db):
    kind, val, title = scope_of(profile)
    rows = db.scope_rows(kind, val, config.REPORT_YEAR)
    text = summary_text(rows, title, config.REPORT_YEAR)
    if rows and kind == "all":
        text += "\n" + grouped_text(rows, "faculty_name", "Fakultetlar")
        text += "\n" + grouped_text(rows, "course", "Kurslar")
    elif rows:
        text += "\n" + grouped_text(rows, "course", "Kurslar")
        text += "\n" + grouped_text(rows, "group_name", "Guruhlar")
    await send_long(message, text + freshness(db))


@router.message(Role(*STAFF), F.text == B.DEBTORS)
async def debtors(message: Message, profile, db):
    kind, val, title = scope_of(profile)
    rows = db.scope_rows(kind, val, config.REPORT_YEAR)
    await send_long(message, debtors_text(rows, title))


@router.message(Role(*STAFF), F.text == B.EXCEL)
async def excel(message: Message, profile, db):
    kind, val, title = scope_of(profile)
    rows = db.scope_rows(kind, val, config.REPORT_YEAR)
    if not rows:
        await message.answer("Talabalar topilmadi.")
        return
    data = export_rows(rows, config.REPORT_YEAR, f"{title} — {period_label()}")
    await message.answer_document(BufferedInputFile(data, filename=f"hisobot.xlsx"),
                                  caption=f"📥 {esc(title)} — {len(rows)} ta talaba")


# ---------------- Tyutor: talabalarim ----------------
@router.message(Role("tutor"), F.text == B.MY_STUDENTS)
async def my_students(message: Message, profile, db):
    rows = db.scope_rows("tutor", profile.jshshir, config.REPORT_YEAR)
    if not rows:
        await message.answer("Sizga hali talabalar biriktirilmagan.")
        return
    await message.answer(f"👥 <b>Biriktirilgan talabalar: {len(rows)} ta</b>\n{LEGEND}\n\nTalabani tanlang:",
                         reply_markup=students_page_kb(rows, "t", profile.jshshir, 0))


# ---------------- Dekan o'rinbosari: tyutorlar kesimida ----------------
@router.message(Role(*LEADERS), F.text == B.BY_TUTOR)
async def by_tutor(message: Message, profile, db):
    rows = db.scope_rows("faculty", profile.faculty_id, config.REPORT_YEAR)
    groups = defaultdict(list)
    for r in rows:
        groups[r["tutor_jshshir"] or ""].append(r)
    tutors = db.tutors_of_faculty(profile.faculty_id)
    lines = [f"👨‍🏫 <b>{esc(profile.faculty_name)} — tyutorlar kesimida</b> ({period_label()})\n"]
    btns = []
    for t in tutors:
        g = groups.pop(t["jshshir"], [])
        c, p, d = (sum(r[k] for r in g) for k in ("contract", "paid", "debt"))
        lines.append(f"• <b>{esc(t['full_name'])}</b>: {len(g)} talaba | to'langan {pct(p, c)} | qarz {money(d)}")
        if g:
            btns.append([(f"{t['full_name'][:35]} ({len(g)})", f"sl:t:{t['jshshir']}:0")])
    unassigned = groups.pop("", [])
    for leftover in groups.values():  # tyutori ro'yxatda yo'q / boshqa fakultetga o'tgan
        unassigned += leftover
    if unassigned:
        d = sum(r["debt"] for r in unassigned)
        lines.append(f"• <i>Tyutor biriktirilmagan</i>: {len(unassigned)} talaba | qarz {money(d)}")
        btns.append([(f"Tyutor biriktirilmagan ({len(unassigned)})", f"sl:u:{profile.faculty_id}:0")])
    if not tutors and not unassigned:
        lines.append("Ma'lumot yo'q.")
    await send_long(message, "\n".join(lines))
    if btns:
        await message.answer("Tyutor talabalarini ko'rish uchun tanlang:", reply_markup=ikb(btns))


# ---------------- Ro'yxat sahifalari va talaba kartasi ----------------
@router.callback_query(F.data.startswith("sl:"))
async def cb_list(call: CallbackQuery, profile, is_admin, db):
    _, kind, val, page = call.data.split(":")
    page = int(page)
    if kind == "t":
        t = db.staff_member(val)
        allowed = is_admin or (profile and (
            (profile.role == "tutor" and profile.jshshir == val) or
            profile.role in config.UNIVERSITY_ROLES or
            (profile.role in FACULTY_ROLES and t and t["faculty_id"] == profile.faculty_id)))
        rows = db.scope_rows("tutor", val, config.REPORT_YEAR) if allowed else []
        title = f"👨‍🏫 {esc(t['full_name']) if t else val}"
    else:  # u: biriktirilmaganlar
        fid = int(val)
        allowed = is_admin or (profile and (profile.role in config.UNIVERSITY_ROLES or
                                            (profile.role in FACULTY_ROLES and profile.faculty_id == fid)))
        rows = db.scope_rows("faculty", fid, config.REPORT_YEAR) if allowed else []
        tutor_ids = {t["jshshir"] for t in db.tutors_of_faculty(fid)}
        rows = [r for r in rows if r["tutor_jshshir"] not in tutor_ids]
        title = "Tyutor biriktirilmagan talabalar"
    if not allowed:
        await call.answer("Ruxsat yo'q", show_alert=True)
        return
    if not rows:
        await call.answer("Talabalar yo'q", show_alert=True)
        return
    kb = students_page_kb(rows, kind, val, page)
    text = f"<b>{title}</b>: {len(rows)} ta\n{LEGEND}"
    is_list_page = call.message.reply_markup and any(
        b.callback_data == "noop" for row in call.message.reply_markup.inline_keyboard for b in row)
    if is_list_page:  # sahifalashda shu xabarning o'zini yangilaymiz
        await call.message.edit_text(text, reply_markup=kb)
    else:
        await call.message.answer(text, reply_markup=kb)
    await call.answer()


@router.callback_query(F.data == "noop")
async def cb_noop(call: CallbackQuery):
    await call.answer()


@router.callback_query(F.data.startswith("st:"))
async def cb_student(call: CallbackQuery, profile, is_admin, db):
    j = call.data[3:]
    s = db.student(j)
    if not can_view_student(profile, is_admin, s):
        await call.answer("Ruxsat yo'q", show_alert=True)
        return
    show_ids = is_admin or (profile and profile.role == "accountant")
    await send_long(call.message, student_card(db, j, show_ids), reply_markup=pdf_kb(j))
    await call.answer()


# ---------------- Qidiruv ----------------
@router.message(Role(*STAFF, "admin"), F.text == B.SEARCH)
async def search_start(message: Message, state: FSMContext):
    await state.set_state(Search.query)
    await message.answer("🔎 Talabaning JSHSHIR raqamini yoki familiyasi/ismini (kamida 3 harf) yuboring:",
                         reply_markup=CANCEL_KB)


@router.message(Search.query, F.text)
async def search_do(message: Message, state: FSMContext, profile, is_admin, db):
    q = message.text.strip()
    if len(q) < 3:
        await message.answer("Kamida 3 ta belgi kiriting.")
        return
    if profile and profile.role in STAFF:
        kind, val, _ = scope_of(profile)
    elif is_admin:
        kind, val = "all", None
    else:
        await state.clear()
        return
    found = db.search_students(kind, val, q.replace(" ", "") if q.replace(" ", "").isdigit() else q)
    await state.clear()
    kb = menu_for(profile, is_admin)
    if not found:
        await message.answer("Sizning ko'rish doirangizda bunday talaba topilmadi.", reply_markup=kb)
    elif len(found) == 1:
        await message.answer("Natija:", reply_markup=kb)
        await send_long(message, student_card(db, found[0]["jshshir"],
                                              is_admin or (profile and profile.role == "accountant")),
                        reply_markup=pdf_kb(found[0]["jshshir"]))
    else:
        await message.answer(f"Topildi: {len(found)} ta", reply_markup=kb)
        await message.answer("Talabani tanlang:", reply_markup=ikb(
            [[(f"{s['full_name'][:35]} ({s['group_name'] or '—'})", f"st:{s['jshshir']}")] for s in found]))

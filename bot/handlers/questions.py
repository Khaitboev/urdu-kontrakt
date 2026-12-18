"""Savol-javob: savol faqat savol beruvchining fakultet buxgalteriga boradi,
javob faqat savol beruvchiga qaytadi. Boshqa hech kim (tyutor, dekan, boshqa talabalar) ko'rmaydi."""
import asyncio
import re
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

import config
from common import B, CANCEL_KB, MENUS, Role, esc, ikb, menu_for, send_long

router = Router(name="questions")
log = logging.getLogger(__name__)


class Ask(StatesGroup):
    text = State()


class Answer(StatesGroup):
    text = State()


def extract(message: Message):
    """Matn, rasm yoki hujjatni ajratib oladi."""
    if message.photo:
        return message.caption or "", message.photo[-1].file_id, "photo"
    if message.document:
        return message.caption or "", message.document.file_id, "document"
    return message.text or "", None, None


async def _send(bot, chat_id, text, file_id, file_type, reply_markup):
    if file_type == "photo":
        await bot.send_photo(chat_id, file_id, caption=text[:1024], reply_markup=reply_markup)
    elif file_type == "document":
        await bot.send_document(chat_id, file_id, caption=text[:1024], reply_markup=reply_markup)
    else:
        await bot.send_message(chat_id, text, reply_markup=reply_markup)


async def send_payload(bot: Bot, chat_id, text, file_id, file_type, reply_markup=None):
    """Yuboradi; Telegram ism ustidagi profil havolasini (tg://user) rad etsa — havolasiz qayta yuboradi.
    (Foydalanuvchi maxfiylik sozlamalarida «Forwarded messages» ni yopgan bo'lsa shunday bo'lishi mumkin.)"""
    try:
        await _send(bot, chat_id, text, file_id, file_type, reply_markup)
    except TelegramBadRequest as e:
        if "tg://user" not in text:
            raise
        log.warning("Profil havolasi rad etildi (%s) — havolasiz yuborilmoqda", e)
        plain = re.sub(r'<a href="tg://user\?id=\d+">(.*?)</a>', r"\1", text)
        await _send(bot, chat_id, plain, file_id, file_type, reply_markup)


def fmt_time(ts):
    """'2026-11-23 10:15:42' (UTC) -> '23.11.2026 15:15' (Toshkent, UTC+5)."""
    import datetime as dt
    try:
        t = dt.datetime.strptime(ts[:19], "%Y-%m-%d %H:%M:%S") + dt.timedelta(hours=5)
        return t.strftime("%d.%m.%Y %H:%M")
    except (TypeError, ValueError):
        return ts or ""


def question_header(db, q):
    """Savol kimdan kelgani: rol, ism (bosilsa Telegram profili ochiladi), @username, fakultet, guruh/kurs,
    JSHSHIR, telefon va vaqt. Faqat javob beruvchi buxgalterga ko'rsatiladi."""
    role, person = db.find_person(q["asker_jshshir"])
    u = db.user_by_tg(q["asker_tg_id"])
    name = esc(person["full_name"]) if person else "—"
    who = f'<a href="tg://user?id={q["asker_tg_id"]}">{name}</a>'
    if u and u.get("tg_username"):
        who += f" (@{esc(u['tg_username'])})"
    lines = [f"❓ <b>Savol #{q['id']}</b> · {esc(fmt_time(q.get('created_at')))}",
             f"👤 {config.ROLE_NAMES.get(role, 'Foydalanuvchi')}: <b>{who}</b>"]
    if person and person.get("faculty_name"):
        lines.append(f"🏛 {esc(person['faculty_name'])}")
    if role == "student" and person:
        lines.append(f"👥 Guruh: {esc(person.get('group_name') or '—')}, kurs: {esc(person.get('course') or '—')}")
        if person.get("tutor_name"):
            lines.append(f"👨‍🏫 Tyutor: {esc(person['tutor_name'])}")
    lines.append(f"🆔 JSHSHIR: <code>{q['asker_jshshir']}</code>")
    lines.append(f"📞 {esc(u['phone']) if u else '—'}")
    return "\n".join(lines) + "\n\n"


# ---------------- Savol berish ----------------
@router.message(Role("student", "tutor", "dean", "dekan"), F.text == B.ASK)
async def ask_start(message: Message, state: FSMContext):
    await state.set_state(Ask.text)
    await message.answer("✍️ Savolingizni yozing (rasm yoki fayl ham biriktirish mumkin).\n"
                         "🔒 Savolingizni fakultetingiz buxgalteri (va bot administratori) ko'radi.",
                         reply_markup=CANCEL_KB)


@router.message(Ask.text, F.text | F.photo | F.document)
async def ask_receive(message: Message, state: FSMContext, profile, db, bot: Bot):
    if not profile or not profile.role:
        await state.clear()
        return
    body, file_id, file_type = extract(message)
    if not body.strip() and not file_id:
        await message.answer("Savol matnini yozing.")
        return
    qid = db.add_question(profile.tg_id, profile.jshshir, profile.faculty_id, body, file_id, file_type)
    await state.clear()
    q = db.question(qid)
    acc = db.accountant_tg_ids(profile.faculty_id)
    text = question_header(db, q) + esc(body)
    kb = ikb([[("✍️ Javob berish", f"ans:{qid}")]])
    delivered = 0
    for tg in acc:
        try:
            await send_payload(bot, tg, text, file_id, file_type, kb)
            delivered += 1
        except Exception as e:  # buxgalter botni bloklagan bo'lishi mumkin
            log.warning("Buxgalterga yuborilmadi %s: %s", tg, e)
    if not delivered:  # fakultet buxgalteri botda yo'q — savol javobsiz qolmasin: administratorga yuboriladi
        for tg in db.admin_tg_ids(config.ADMIN_IDS):
            try:
                await send_payload(bot, tg, "⚠️ <i>Fakultet buxgalteri botga ulanmagan — savol administratorga "
                                            "yuborildi.</i>\n\n" + text, file_id, file_type, kb)
                delivered += 1
            except Exception as e:
                log.warning("Administratorga yuborilmadi %s: %s", tg, e)
    note = "" if delivered else "\n(Javob beruvchi hozircha botga ulanmagan — ulanganida savolingizni ko'radi.)"
    await message.answer(f"✅ Savolingiz qabul qilindi (#{qid}). Javob shu botga keladi.{note}",
                         reply_markup=MENUS[profile.role])


@router.message(Ask.text)
async def ask_wrong(message: Message):
    await message.answer("Matn, rasm yoki hujjat yuboring.")


@router.message(Role("student", "tutor", "dean", "dekan"), F.text == B.MY_Q)
async def my_questions(message: Message, profile, db):
    qs = db.questions_of(profile.tg_id, 10)
    if not qs:
        await message.answer("Siz hali savol yubormagansiz.")
        return
    parts = []
    for q in qs:
        st = "✅ Javob berilgan" if q["status"] == "answered" else "⏳ Javob kutilmoqda"
        p = f"<b>#{q['id']}</b> ({esc(q['created_at'][:16])}) — {st}\n❓ {esc(q['body'] or '[fayl]')}"
        if q["answer"]:
            p += f"\n💬 {esc(q['answer'])}"
        parts.append(p)
    await send_long(message, "📨 <b>Oxirgi savollaringiz</b>\n\n" + "\n\n".join(parts))


# ---------------- Buxgalter: savollar va javob ----------------
@router.message(Role("accountant"), F.text == B.NEW_Q)
async def open_questions(message: Message, profile, db, bot: Bot):
    qs = db.open_questions(profile.faculty_id, 20)
    if not qs:
        await message.answer("✅ Javob kutayotgan savollar yo'q.")
        return
    await message.answer(f"📨 Javob kutayotgan savollar: {len(qs)} ta")
    failed = []
    for q in qs:
        text, kb = question_header(db, q) + esc(q["body"]), ikb([[("✍️ Javob berish", f"ans:{q['id']}")]])
        try:
            await send_payload(bot, message.chat.id, text, q["file_id"], q["file_type"], kb)
        except Exception as e:  # bitta savoldagi xato qolganlarini to'xtatmasin
            log.warning("Savol #%s fayl bilan ko'rsatilmadi: %s", q["id"], e)
            try:  # rasm/fayl ochilmasa — matn ko'rinishida, javob tugmasi bilan
                await send_payload(bot, message.chat.id, text + "\n\n📎 <i>(biriktirilgan fayl ochilmadi)</i>",
                                   None, None, kb)
            except Exception as e2:
                log.warning("Savol #%s ko'rsatilmadi: %s", q["id"], e2)
                failed.append(q["id"])
        await asyncio.sleep(0.05)
    if failed:
        await message.answer("⚠️ Quyidagi savollarni ko'rsatib bo'lmadi: " + ", ".join(f"#{i}" for i in failed))


def can_answer(profile, is_admin, q):
    """Javob berish huquqi: o'z fakulteti buxgalteri yoki administrator (barcha fakultetlar)."""
    if not q:
        return False
    if is_admin:
        return True
    return profile is not None and profile.role == "accountant" and q["faculty_id"] == profile.faculty_id


@router.callback_query(F.data.startswith("ans:"))
async def answer_start(call: CallbackQuery, state: FSMContext, profile, is_admin, db):
    qid = int(call.data[4:])
    q = db.question(qid)
    if not can_answer(profile, is_admin, q):
        await call.answer("Ruxsat yo'q", show_alert=True)
        return
    if q["status"] != "open":
        await call.answer("Bu savolga allaqachon javob berilgan.", show_alert=True)
        return
    await state.set_state(Answer.text)
    await state.update_data(qid=qid)
    await call.message.answer(f"✍️ Savol #{qid} ga javobingizni yozing (matn, rasm yoki fayl):",
                              reply_markup=CANCEL_KB)
    await call.answer()


@router.message(Answer.text, F.text | F.photo | F.document)
async def answer_receive(message: Message, state: FSMContext, profile, is_admin, db, bot: Bot):
    data = await state.get_data()
    qid = data.get("qid")
    q = db.question(qid) if qid else None
    await state.clear()
    kb = menu_for(profile, is_admin)
    if not can_answer(profile, is_admin, q):
        await message.answer("Savol topilmadi.", reply_markup=kb)
        return
    body, file_id, file_type = extract(message)
    if not db.answer_question(qid, body or "[fayl]", message.from_user.id):
        await message.answer("Bu savolga allaqachon javob berilgan.", reply_markup=kb)
        return
    who_ans = "\n👤 Javob berdi: " + answerer_label(db, message.from_user.id, message.from_user.full_name)
    text = (f"💬 <b>Buxgalteriya javobi</b> (savol #{qid}){who_ans}\n\n"
            f"❓ <i>{esc((q['body'] or '[fayl]')[:300])}</i>\n\n{esc(body)}")
    try:
        await send_payload(bot, q["asker_tg_id"], text, file_id, file_type)
        role, person = db.find_person(q["asker_jshshir"])
        to = esc(person["full_name"]) if person else q["asker_jshshir"]
        await message.answer(f"✅ Javob yuborildi: {to} (savol #{qid}).", reply_markup=kb)
    except Exception as e:
        log.warning("Javob yetkazilmadi: %s", e)
        await message.answer("⚠️ Javob saqlandi, lekin foydalanuvchiga yetkazib bo'lmadi "
                             "(botni bloklagan bo'lishi mumkin). U «Savollarim» bo'limida ko'radi.", reply_markup=kb)


def answerer_label(db, tg_id, fallback=""):
    """Kim javob bergani: «F.I.Sh, Iqtisodiyot fakulteti buxgalteri» yoki «F.I.Sh, administrator»."""
    p = db.get_profile(tg_id)
    if p and p.role == "accountant":
        return f"{esc(p.full_name)}, {esc(p.faculty_name)} buxgalteri"
    name = p.full_name if p and p.full_name else fallback
    return f"{esc(name)}, administrator" if name else "administrator"


# ---------------- Administrator: barcha savollar ----------------
@router.message(Role("admin"), F.text == B.ADMIN_Q)
async def admin_questions(message: Message, db, bot: Bot):
    qs = db.open_questions_all(30)
    hist = ikb([[("📜 Javob berilganlar", "qh:0")]])
    if not qs:
        await message.answer("✅ Javob kutayotgan savollar yo'q.", reply_markup=hist)
        return
    await message.answer(f"📨 Javob kutayotgan savollar (barcha fakultetlar): {len(qs)} ta", reply_markup=hist)
    for q in qs:
        text, kb = question_header(db, q) + esc(q["body"]), ikb([[("✍️ Javob berish", f"ans:{q['id']}")]])
        try:
            await send_payload(bot, message.chat.id, text, q["file_id"], q["file_type"], kb)
        except Exception:
            try:
                await send_payload(bot, message.chat.id, text + "\n\n📎 <i>(biriktirilgan fayl ochilmadi)</i>",
                                   None, None, kb)
            except Exception as e:
                log.warning("Savol #%s ko'rsatilmadi: %s", q["id"], e)
        await asyncio.sleep(0.05)


@router.callback_query(Role("admin"), F.data.startswith("qh:"))
async def admin_history(call: CallbackQuery, db):
    off = max(int(call.data[3:]), 0)
    qs = db.answered_questions(10, off)
    if not qs:
        await call.answer("Boshqa yozuv yo'q", show_alert=True)
        return
    parts = []
    for q in qs:
        role, person = db.find_person(q["asker_jshshir"])
        who = esc(person["full_name"]) if person else q["asker_jshshir"]
        fac = esc(person.get("faculty_name") or "") if person else ""
        parts.append(f"<b>#{q['id']}</b> · {esc(fmt_time(q.get('answered_at')))}\n"
                     f"👤 {config.ROLE_NAMES.get(role, '')}: {who}" + (f" ({fac})" if fac else "") + "\n"
                     f"❓ {esc((q['body'] or '[fayl]')[:300])}\n"
                     f"💬 {esc((q['answer'] or '')[:300])}\n"
                     f"✍️ Javob berdi: {answerer_label(db, q['answered_by'])}")
    nav = [("⬅️ Yangiroq", f"qh:{off - 10}")] if off > 0 else []
    if len(qs) == 10:
        nav.append(("Eskiroq ➡️", f"qh:{off + 10}"))
    await send_long(call.message, f"📜 <b>Javob berilgan savollar</b> ({off + 1}–{off + len(qs)})\n\n"
                    + "\n\n".join(parts), reply_markup=ikb([nav]) if nav else None)
    await call.answer()


@router.message(Answer.text)
async def answer_wrong(message: Message):
    await message.answer("Matn, rasm yoki hujjat yuboring.")

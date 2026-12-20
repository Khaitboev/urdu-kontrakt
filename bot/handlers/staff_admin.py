"""Administrator: xodimni Excel shablonsiz, bot orqali qo'shish; xodimlar ro'yxati va o'chirish.

Qadamlar: JSHSHIR → F.I.Sh → telefon → rol (tugmalar) → fakultet (kerak bo'lsa) → tasdiqlash.
"""
import re

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

import config
from common import B, CANCEL_KB, Role, _kb, esc, ikb, menu_for, send_long, valid_jshshir

router = Router(name="staff_admin")
router.message.filter(Role("admin"))
router.callback_query.filter(Role("admin"))

# Tanlash tartibi (tugmalar shu tartibda chiqadi)
ROLE_CHOICES = ["prorector", "study_head", "auditor", "dekan", "dean", "tutor", "accountant", "admin"]
NO_FACULTY = set(config.UNIVERSITY_ROLES) | {"admin"}   # fakultet so'ralmaydigan rollar


class AddStaff(StatesGroup):
    jshshir = State()
    name = State()
    phone = State()
    role = State()
    faculty = State()
    confirm = State()


def norm_phone(text):
    """+998 90 123 45 67 / 901234567 / 998901234567 -> +998901234567; noto'g'ri bo'lsa None."""
    d = re.sub(r"\D", "", text or "")
    if len(d) == 9:
        d = "998" + d
    if len(d) == 12 and d.startswith("998"):
        return "+" + d
    return None


def summary(d, db):
    f = db.faculty(d["faculty_id"]) if d.get("faculty_id") else None
    return (f"🆔 JSHSHIR: <code>{d['jshshir']}</code>\n"
            f"👤 F.I.Sh: <b>{esc(d['name'])}</b>\n"
            f"📞 Telefon: {esc(d.get('phone') or '— (tekshirilmaydi)')}\n"
            f"🎓 Rol: <b>{config.ROLE_NAMES.get(d.get('role'), '—')}</b>\n"
            f"🏛 Fakultet: {esc(f['name']) if f else '— (barcha fakultetlar)'}")


# ---------------- Xodim qo'shish ----------------
@router.message(StateFilter(None), F.text == B.ADD_STAFF)
async def start(message: Message, state: FSMContext):
    await state.set_state(AddStaff.jshshir)
    await message.answer("👤 <b>Yangi xodim qo'shish</b>\n\n1/5. Xodimning <b>JSHSHIR</b> (14 xonali) raqamini yuboring:",
                         reply_markup=CANCEL_KB)


@router.message(AddStaff.jshshir, F.text)
async def got_jshshir(message: Message, state: FSMContext, db):
    j = message.text.strip().replace(" ", "")
    if not valid_jshshir(j):
        await message.answer("❗️ JSHSHIR 14 ta raqamdan iborat bo'lishi kerak. Qaytadan yuboring:")
        return
    await state.update_data(jshshir=j)
    old = db.staff_member(j)
    note = ""
    if old:
        note = (f"ℹ️ Bu JSHSHIR bazada bor: <b>{esc(old['full_name'])}</b> — "
                f"{config.ROLE_NAMES.get(old['role'], old['role'])}. Ma'lumotlari yangilanadi.\n\n")
        await state.update_data(old_name=old["full_name"])
    elif db.student(j):
        note = "⚠️ Bu JSHSHIR talabalar ro'yxatida ham bor. Xodim sifatida qo'shilsa, botda xodim menyusi ochiladi.\n\n"
    await state.set_state(AddStaff.name)
    hint = f" (o'zgartirmaslik uchun «{B.SKIP}»)" if old else ""
    await message.answer(note + f"2/5. Xodimning <b>familiyasi, ismi, sharifi</b>ni yozing{hint}:",
                         reply_markup=_kb([[B.SKIP], [B.CANCEL]]) if old else CANCEL_KB)


@router.message(AddStaff.name, F.text)
async def got_name(message: Message, state: FSMContext):
    d = await state.get_data()
    if message.text == B.SKIP and d.get("old_name"):
        name = d["old_name"]
    else:
        name = " ".join(message.text.split())
        if len(name) < 5 or name == B.SKIP:
            await message.answer("F.I.Sh ni to'liq yozing (masalan: Karimov Anvar Baxtiyorovich):")
            return
    await state.update_data(name=name)
    await state.set_state(AddStaff.phone)
    await message.answer("3/5. Xodimning <b>telefon raqami</b>ni yozing (masalan: +998901234567).\n\n"
                         "Raqam kiritilsa, xodim botda faqat shu raqam bilan ro'yxatdan o'ta oladi. "
                         f"Kiritmaslik uchun «{B.SKIP}» ni bosing.",
                         reply_markup=_kb([[B.SKIP], [B.CANCEL]]))


@router.message(AddStaff.phone, F.text)
async def got_phone(message: Message, state: FSMContext):
    if message.text == B.SKIP:
        phone = None
    else:
        phone = norm_phone(message.text)
        if not phone:
            await message.answer("❗️ Telefon raqam noto'g'ri. Masalan: +998901234567 yoki 901234567")
            return
    await state.update_data(phone=phone)
    await state.set_state(AddStaff.role)
    await message.answer("4/5. Xodimning <b>rolini</b> tanlang:", reply_markup=ikb(
        [[(config.ROLE_NAMES[r], f"sr:{r}")] for r in ROLE_CHOICES]))
    await message.answer("👆", reply_markup=CANCEL_KB)


@router.callback_query(AddStaff.role, F.data.startswith("sr:"))
async def got_role(call: CallbackQuery, state: FSMContext, db):
    role = call.data[3:]
    if role not in ROLE_CHOICES:
        await call.answer()
        return
    await state.update_data(role=role)
    await call.message.edit_text(f"4/5. Rol: <b>{config.ROLE_NAMES[role]}</b>")
    await call.answer()
    if role in NO_FACULTY:
        await state.update_data(faculty_id=None)
        await ask_confirm(call.message, state, db)
        return
    fs = db.faculties()
    if not fs:
        await state.clear()
        await call.message.answer(f"Fakultetlar hali yo'q — avval {config.SOURCE_FROM} yangilang.",
                                  reply_markup=menu_for(None, True))
        return
    await state.set_state(AddStaff.faculty)
    await call.message.answer("5/5. <b>Fakultet</b>ni tanlang:",
                              reply_markup=ikb([[(f["name"][:60], f"sf:{f['id']}")] for f in fs]))


@router.callback_query(AddStaff.faculty, F.data.startswith("sf:"))
async def got_faculty(call: CallbackQuery, state: FSMContext, db):
    f = db.faculty(int(call.data[3:]))
    if not f:
        await call.answer("Fakultet topilmadi", show_alert=True)
        return
    await state.update_data(faculty_id=f["id"])
    await call.message.edit_text(f"5/5. Fakultet: <b>{esc(f['name'])}</b>")
    await call.answer()
    await ask_confirm(call.message, state, db)


async def ask_confirm(message: Message, state: FSMContext, db):
    await state.set_state(AddStaff.confirm)
    d = await state.get_data()
    await message.answer("Tekshiring va tasdiqlang:\n\n" + summary(d, db),
                         reply_markup=ikb([[("✅ Saqlash", "sc:ok"), ("❌ Bekor qilish", "sc:no")]]))


@router.callback_query(AddStaff.confirm, F.data.startswith("sc:"))
async def confirm(call: CallbackQuery, state: FSMContext, profile, db):
    d = await state.get_data()
    await state.clear()
    await call.message.edit_reply_markup(reply_markup=None)
    kb = menu_for(profile, True)
    if call.data == "sc:no":
        await call.message.answer("Bekor qilindi.", reply_markup=kb)
        await call.answer()
        return
    db.upsert_staff(d["jshshir"], d["name"], d["role"], d.get("faculty_id"), d.get("phone"))
    if not d.get("phone"):  # telefon kiritilmagan bo'lsa, eski raqam ham olib tashlanadi
        db.conn.execute("UPDATE staff SET phone=NULL WHERE jshshir=?", (d["jshshir"],))
    db.conn.commit()
    u = db.user_by_jshshir(d["jshshir"])
    tail = ("\n\nXodim botda allaqachon ro'yxatdan o'tgan — yangi menyu uchun unga /start yozishni ayting."
            if u else "\n\nEndi xodim botga /start yozib, telefon va JSHSHIR orqali ro'yxatdan o'tishi mumkin.")
    await call.message.answer("✅ <b>Xodim saqlandi</b>\n\n" + summary(d, db) + tail, reply_markup=kb)
    await call.answer()


@router.message(StateFilter(AddStaff.role, AddStaff.faculty, AddStaff.confirm))
async def use_buttons(message: Message):
    await message.answer("Yuqoridagi tugmalardan tanlang yoki «❌ Bekor qilish» ni bosing.")


# ---------------- Xodimlar ro'yxati, karta va tahrirlash ----------------
PAGE = 10
SHORT = {"prorector": "Prorektor", "study_head": "O'quv boshq.", "auditor": "Bosh auditor", "dekan": "Dekan",
         "dean": "Dekan o'rinb.", "tutor": "Tyutor", "accountant": "Buxgalter", "admin": "Admin"}


class EditStaff(StatesGroup):
    phone = State()
    name = State()


def list_view(db, page):
    rows = sorted(db.staff_list(), key=lambda r: (ROLE_CHOICES.index(r["role"]) if r["role"] in ROLE_CHOICES else 99,
                                                  r["faculty_name"] or "", r["full_name"]))
    pages = max((len(rows) - 1) // PAGE + 1, 1)
    page = min(max(page, 0), pages - 1)
    counts = {}
    for r in rows:
        counts[r["role"]] = counts.get(r["role"], 0) + 1
    text = (f"👥 <b>Xodimlar: {len(rows)} ta</b>\n"
            + ", ".join(f"{SHORT.get(k, k)}: {v}" for k, v in sorted(counts.items(), key=lambda x: ROLE_CHOICES.index(x[0])))
            + "\n\n✅ botda ro'yxatdan o'tgan · ⏳ hali o'tmagan\nTahrirlash uchun xodimni tanlang 👇")
    btns = [[(f"{'✅' if r['in_bot'] else '⏳'} {r['full_name'][:28]} · {SHORT.get(r['role'], r['role'])}"
              + (f" · {r['faculty_name'][:14]}" if r["faculty_name"] else ""), f"se:{r['jshshir']}")]
            for r in rows[page * PAGE:(page + 1) * PAGE]]
    nav = []
    if page > 0:
        nav.append(("⬅️", f"sp:{page - 1}"))
    nav.append((f"{page + 1}/{pages}", "noop"))
    if page < pages - 1:
        nav.append(("➡️", f"sp:{page + 1}"))
    btns.append(nav)
    return text, ikb(btns), len(rows)


def card_view(db, j):
    s = db.staff_member(j)
    if not s:
        return None, None
    u = db.user_by_jshshir(j)
    if u:
        bot_line = f"✅ Botda ro'yxatdan o'tgan: {esc(u['phone'])}" + (f" (@{esc(u['tg_username'])})" if u.get("tg_username") else "")
    else:
        bot_line = "⏳ Botda hali ro'yxatdan o'tmagan"
    text = (f"✏️ <b>{esc(s['full_name'])}</b>\n"
            f"🎓 Rol: {config.ROLE_NAMES.get(s['role'], s['role'])}\n"
            f"🏛 Fakultet: {esc(s['faculty_name']) or '— (barcha fakultetlar)'}\n"
            f"🆔 JSHSHIR: <code>{j}</code>\n"
            f"📞 Bazadagi telefon: {esc(s['phone'] or '— (tekshirilmaydi)')}\n"
            f"{bot_line}\n\nNimani o'zgartirasiz?")
    rows = [[("📞 Telefon", f"ep:{j}"), ("👤 F.I.Sh", f"en:{j}")],
            [("🎓 Rol", f"er:{j}"), ("🏛 Fakultet", f"ef:{j}")]]
    if u:
        rows.append([("🔓 Telegram bog'lanishini bekor qilish", f"eu:{j}")])
    rows += [[("🗑 O'chirish", f"ed:{j}")], [("⬅️ Ro'yxatga qaytish", "sp:0")]]
    return text, ikb(rows)


async def show_card(message: Message, db, j, edit=False):
    text, kb = card_view(db, j)
    if not text:
        await message.answer("Xodim topilmadi (o'chirilgan bo'lishi mumkin).")
        return
    if edit:
        await message.edit_text(text, reply_markup=kb)
    else:
        await message.answer(text, reply_markup=kb)


@router.message(StateFilter(None), F.text == B.STAFF_LIST)
async def staff_list(message: Message, db):
    text, kb, n = list_view(db, 0)
    if not n:
        await message.answer(f"Xodimlar yo'q. «{B.ADD_STAFF}» orqali qo'shing.")
        return
    await message.answer(text, reply_markup=kb)


@router.callback_query(F.data.startswith("sp:"))
async def staff_page(call: CallbackQuery, db):
    text, kb, _ = list_view(db, int(call.data[3:]))
    await call.message.edit_text(text, reply_markup=kb)
    await call.answer()


@router.callback_query(F.data.startswith("se:"))
async def staff_card(call: CallbackQuery, db):
    await show_card(call.message, db, call.data[3:], edit=True)
    await call.answer()


@router.message(Command("xodim"))
async def staff_card_cmd(message: Message, command: CommandObject, db):
    j = (command.args or "").strip().replace(" ", "")
    if not valid_jshshir(j) or not db.staff_member(j):
        await message.answer("Foydalanish: <code>/xodim 12345678901234</code> — xodim kartasini ochadi.")
        return
    await show_card(message, db, j)


# --- telefon ---
@router.callback_query(F.data.startswith("ep:"))
async def edit_phone(call: CallbackQuery, state: FSMContext, db):
    j = call.data[3:]
    await state.set_state(EditStaff.phone)
    await state.update_data(j=j)
    await call.message.answer("📞 Yangi telefon raqamini yozing (masalan: +998901234567).\n"
                              f"Raqamni olib tashlash (tekshirmaslik) uchun «{B.SKIP}» ni bosing.",
                              reply_markup=_kb([[B.SKIP], [B.CANCEL]]))
    await call.answer()


@router.message(EditStaff.phone, F.text)
async def edit_phone_save(message: Message, state: FSMContext, profile, db):
    phone = None if message.text == B.SKIP else norm_phone(message.text)
    if message.text != B.SKIP and not phone:
        await message.answer("❗️ Telefon raqam noto'g'ri. Masalan: +998901234567 yoki 901234567")
        return
    j = (await state.get_data())["j"]
    await state.clear()
    db.run("UPDATE staff SET phone=? WHERE jshshir=?", (phone, j))
    note = ""
    if db.user_by_jshshir(j):
        note = ("\nℹ️ Xodim botda ro'yxatdan o'tgan — u ishlashda davom etadi. Yangi Telegram hisobdan kirishi "
                "kerak bo'lsa, «🔓 Telegram bog'lanishini bekor qilish» ni bosing.")
    await message.answer(f"✅ Telefon {'yangilandi: ' + phone if phone else 'olib tashlandi'}.{note}",
                         reply_markup=menu_for(profile, True))
    await show_card(message, db, j)


# --- F.I.Sh ---
@router.callback_query(F.data.startswith("en:"))
async def edit_name(call: CallbackQuery, state: FSMContext):
    await state.set_state(EditStaff.name)
    await state.update_data(j=call.data[3:])
    await call.message.answer("👤 Yangi familiya, ism, sharifni yozing:", reply_markup=CANCEL_KB)
    await call.answer()


@router.message(EditStaff.name, F.text)
async def edit_name_save(message: Message, state: FSMContext, profile, db):
    name = " ".join(message.text.split())
    if len(name) < 5:
        await message.answer("F.I.Sh ni to'liq yozing (masalan: Karimov Anvar Baxtiyorovich):")
        return
    j = (await state.get_data())["j"]
    await state.clear()
    db.run("UPDATE staff SET full_name=? WHERE jshshir=?", (name, j))
    await message.answer("✅ F.I.Sh yangilandi.", reply_markup=menu_for(profile, True))
    await show_card(message, db, j)


# --- rol ---
@router.callback_query(F.data.startswith("er:"))
async def edit_role(call: CallbackQuery, db):
    j = call.data[3:]
    s = db.staff_member(j)
    if not s:
        await call.answer("Xodim topilmadi", show_alert=True)
        return
    await call.message.edit_text(f"🎓 <b>{esc(s['full_name'])}</b> uchun yangi rolni tanlang:", reply_markup=ikb(
        [[(("• " if r == s["role"] else "") + config.ROLE_NAMES[r], f"eR:{j}:{r}")] for r in ROLE_CHOICES]
        + [[("⬅️ Orqaga", f"se:{j}")]]))
    await call.answer()


@router.callback_query(F.data.startswith("eR:"))
async def edit_role_save(call: CallbackQuery, db):
    _, j, role = call.data.split(":")
    s = db.staff_member(j)
    if not s or role not in ROLE_CHOICES:
        await call.answer("Xodim topilmadi", show_alert=True)
        return
    if role in NO_FACULTY:
        db.run("UPDATE staff SET role=?, faculty_id=NULL WHERE jshshir=?", (role, j))
    elif s["faculty_id"]:
        db.run("UPDATE staff SET role=? WHERE jshshir=?", (role, j))
    else:  # yangi rolga fakultet kerak, hozir yo'q — avval fakultet tanlanadi
        await call.message.edit_text(f"🏛 «{config.ROLE_NAMES[role]}» uchun fakultetni tanlang:", reply_markup=ikb(
            [[(f["name"][:60], f"eF:{j}:{f['id']}:{role}")] for f in db.faculties()] + [[("⬅️ Orqaga", f"se:{j}")]]))
        await call.answer()
        return
    await call.answer("Rol yangilandi ✅")
    await show_card(call.message, db, j, edit=True)


# --- fakultet ---
@router.callback_query(F.data.startswith("ef:"))
async def edit_faculty(call: CallbackQuery, db):
    j = call.data[3:]
    s = db.staff_member(j)
    if not s:
        await call.answer("Xodim topilmadi", show_alert=True)
        return
    if s["role"] in NO_FACULTY:
        await call.answer(f"«{config.ROLE_NAMES[s['role']]}» barcha fakultetlarni ko'radi — fakultet tanlanmaydi.",
                          show_alert=True)
        return
    await call.message.edit_text(f"🏛 <b>{esc(s['full_name'])}</b> uchun fakultetni tanlang:", reply_markup=ikb(
        [[(("• " if f["id"] == s["faculty_id"] else "") + f["name"][:60], f"eF:{j}:{f['id']}:")] for f in db.faculties()]
        + [[("⬅️ Orqaga", f"se:{j}")]]))
    await call.answer()


@router.callback_query(F.data.startswith("eF:"))
async def edit_faculty_save(call: CallbackQuery, db):
    _, j, fid, role = call.data.split(":")
    s, f = db.staff_member(j), db.faculty(int(fid))
    if not s or not f:
        await call.answer("Topilmadi", show_alert=True)
        return
    role = role if role in ROLE_CHOICES else s["role"]
    db.run("UPDATE staff SET role=?, faculty_id=? WHERE jshshir=?", (role, f["id"], j))
    await call.answer("Saqlandi ✅")
    await show_card(call.message, db, j, edit=True)


# --- Telegram bog'lanishini bekor qilish ---
@router.callback_query(F.data.startswith("eu:"))
async def unlink(call: CallbackQuery, db):
    j = call.data[3:]
    s = db.staff_member(j)
    await call.message.edit_text(
        f"🔓 <b>{esc(s['full_name'] if s else j)}</b> ning Telegram hisobi bilan bog'lanish bekor qilinsinmi?\n\n"
        "Xodim botdan chiqadi va keyin istalgan (yangi) Telegram hisobidan /start orqali qayta ro'yxatdan o'tadi. "
        "Bazadagi ma'lumotlari saqlanadi.",
        reply_markup=ikb([[("🔓 Ha, bekor qilish", f"eU:{j}"), ("⬅️ Yo'q", f"se:{j}")]]))
    await call.answer()


@router.callback_query(F.data.startswith("eU:"))
async def unlink_ok(call: CallbackQuery, db):
    j = call.data[3:]
    db.delete_user_by_jshshir(j)
    await call.answer("Bog'lanish bekor qilindi ✅")
    await show_card(call.message, db, j, edit=True)


# --- o'chirish ---
@router.callback_query(F.data.startswith("ed:"))
async def delete_ask(call: CallbackQuery, db):
    j = call.data[3:]
    s = db.staff_member(j)
    if not s:
        await call.answer("Xodim topilmadi", show_alert=True)
        return
    await call.message.edit_text(
        f"🗑 «<b>{esc(s['full_name'])}</b>» ({config.ROLE_NAMES.get(s['role'], s['role'])}) xodimlar ro'yxatidan "
        "o'chirilsinmi? U botdagi barcha huquqlarini yo'qotadi.",
        reply_markup=ikb([[("🗑 Ha, o'chirish", f"sd:{j}"), ("⬅️ Yo'q", f"se:{j}")]]))
    await call.answer()


@router.message(Command("xodim_ochir"))
async def staff_delete(message: Message, command: CommandObject, db):
    j = (command.args or "").strip().replace(" ", "")
    s = db.staff_member(j) if valid_jshshir(j) else None
    if not s:
        await message.answer("Foydalanish: <code>/xodim_ochir 12345678901234</code>\nBu JSHSHIR bilan xodim topilmadi.")
        return
    await message.answer(f"«{esc(s['full_name'])}» ({config.ROLE_NAMES.get(s['role'], s['role'])}) o'chirilsinmi?",
                         reply_markup=ikb([[("🗑 Ha, o'chirish", f"sd:{j}"), ("Yo'q", "sd:no")]]))


@router.callback_query(F.data.startswith("sd:"))
async def staff_delete_ok(call: CallbackQuery, db):
    j = call.data[3:]
    if j == "no":
        await call.message.edit_reply_markup(reply_markup=None)
        await call.answer("Bekor qilindi")
        return
    s = db.staff_member(j)
    n = db.delete_staff(j)
    text, kb, total = list_view(db, 0)
    msg = f"🗑 «{esc(s['full_name'])}» xodimlar ro'yxatidan o'chirildi." if n and s else "Xodim topilmadi."
    await call.message.edit_text(msg + ("\n\n" + text if total else ""), reply_markup=kb if total else None)
    await call.answer()

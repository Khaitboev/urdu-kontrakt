"""/start, ro'yxatdan o'tish (telefon + JSHSHIR), menyu, bekor qilish."""
from aiogram import F, Router
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, ReplyKeyboardRemove

import config
from common import B, MENUS, PHONE_KB, esc, menu_for, phone_digits, valid_jshshir

router = Router(name="start")


class Reg(StatesGroup):
    phone = State()
    jshshir = State()


def welcome(profile):
    role = config.ROLE_NAMES.get(profile.role, "")
    fac = f"\n🏛 {esc(profile.faculty_name)}" if profile.faculty_name else ""
    return f"Assalomu alaykum, <b>{esc(profile.full_name)}</b>!\n👤 Rol: {role}{fac}\n\nKerakli bo'limni tanlang 👇"


@router.message(CommandStart())
@router.message(Command("menu"))
async def cmd_start(message: Message, state: FSMContext, profile, is_admin):
    await state.clear()
    if profile and profile.role:
        await message.answer(welcome(profile), reply_markup=MENUS[profile.role])
        return
    if profile and not profile.role:
        await message.answer("⚠️ Sizning JSHSHIR ma'lumotingiz bazadan topilmadi (o'chirilgan bo'lishi mumkin). "
                             "Fakultet buxgalteriyasiga yoki administratorga murojaat qiling.")
        return
    if is_admin:
        await message.answer("🛠 Administrator paneli.", reply_markup=MENUS["admin"])
        return
    await state.set_state(Reg.phone)
    await message.answer(
        "Assalomu alaykum! Bu bot orqali kontrakt shartnomalari va to'lovlar haqida ma'lumot olasiz.\n\n"
        "Ro'yxatdan o'tish uchun pastdagi <b>«📱 Telefon raqamni ulashish»</b> tugmasini bosing.",
        reply_markup=PHONE_KB)


@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext, is_admin):
    if not is_admin:
        return
    await state.clear()
    await message.answer("🛠 Administrator paneli.", reply_markup=MENUS["admin"])


@router.message(Command("myid"))
async def cmd_myid(message: Message):
    await message.answer(f"Sizning Telegram ID: <code>{message.from_user.id}</code>")


@router.message(Reg.phone, F.contact)
async def reg_phone(message: Message, state: FSMContext):
    c = message.contact
    if c.user_id != message.from_user.id:
        await message.answer("❗️ Iltimos, faqat <b>o'zingizning</b> raqamingizni tugma orqali ulashing.",
                             reply_markup=PHONE_KB)
        return
    phone = c.phone_number if c.phone_number.startswith("+") else "+" + c.phone_number
    await state.update_data(phone=phone)
    await state.set_state(Reg.jshshir)
    await message.answer("✅ Raqam qabul qilindi.\n\nEndi <b>JSHSHIR</b> (PINFL, 14 xonali raqam) ni yuboring:",
                         reply_markup=ReplyKeyboardRemove())


@router.message(Reg.phone)
async def reg_phone_wrong(message: Message):
    await message.answer("Telefon raqamni qo'lda yozmang — pastdagi tugmani bosing 👇", reply_markup=PHONE_KB)


@router.message(Reg.jshshir, F.text)
async def reg_jshshir(message: Message, state: FSMContext, db):
    j = message.text.strip().replace(" ", "")
    if not valid_jshshir(j):
        await message.answer("❗️ JSHSHIR 14 ta raqamdan iborat bo'lishi kerak. Qaytadan yuboring:")
        return
    role, person = db.find_person(j)
    if not person:
        await message.answer("❌ Bu JSHSHIR bo'yicha ma'lumot topilmadi.\n"
                             "JSHSHIR to'g'ri ekanini tekshiring yoki fakultet buxgalteriyasiga murojaat qiling.\n\n"
                             "Qaytadan urinish uchun JSHSHIR ni yuboring yoki /start bosing.")
        return
    data = await state.get_data()
    phone = data.get("phone", "")
    bound = db.user_by_jshshir(j)
    if bound and bound["tg_id"] != message.from_user.id:
        await message.answer("⛔️ Bu JSHSHIR boshqa Telegram hisobiga biriktirilgan.\n"
                             "Agar bu siz bo'lsangiz, administratorga murojaat qiling.")
        return
    # Bazada telefon raqam bo'lsa — mosligini tekshiramiz (begona odam JSHSHIR bilan kira olmasligi uchun)
    if person.get("phone") and phone_digits(person["phone"]) != phone_digits(phone):
        await message.answer("⛔️ Ulashilgan telefon raqam bazadagi raqamga mos kelmadi.\n"
                             "Raqamingiz o'zgargan bo'lsa, buxgalteriya yoki administratorga murojaat qiling.")
        return
    db.register_user(message.from_user.id, j, phone, message.from_user.username)
    await state.clear()
    profile = db.get_profile(message.from_user.id)
    await message.answer("🎉 Ro'yxatdan muvaffaqiyatli o'tdingiz!\n\n" + welcome(profile),
                         reply_markup=MENUS[profile.role])
    if profile.role == "accountant":
        n = len(db.open_questions(profile.faculty_id, 100))
        if n:
            await message.answer(f"📨 Sizda javob kutayotgan {n} ta savol bor. «{B.NEW_Q}» ni bosing.")


@router.message(StateFilter("*"), F.text == B.CANCEL)
@router.message(StateFilter("*"), Command("cancel"))
async def cancel(message: Message, state: FSMContext, profile, is_admin):
    await state.clear()
    await message.answer("Bekor qilindi.", reply_markup=menu_for(profile, is_admin) or ReplyKeyboardRemove())

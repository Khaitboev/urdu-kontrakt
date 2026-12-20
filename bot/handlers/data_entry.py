"""Ma'lumot kiritish: Excel yuklash (buxgalter / dekan o'rinbosari / admin), shablon,
to'lovni qo'lda kiritish va o'chirish (buxgalter)."""
import asyncio
import datetime as dt
import io
import logging
import re

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, CallbackQuery, Message

import config
from common import (B, CANCEL_KB, Role, _kb, esc, fmt_date, ikb, menu_for, money, valid_jshshir)
from excel_io import cell_amount, cell_date, import_workbook, make_template

router = Router(name="data_entry")
log = logging.getLogger(__name__)


def actor_role(profile, is_admin):
    if profile and profile.role in ("accountant", "dean", "dekan"):
        return profile.role
    return "admin" if is_admin else None


async def notify_payments(bot: Bot, db, payments):
    """Talabaga yangi to'lov qayd etilgani haqida xabar (faqat o'ziga)."""
    for j, amount, date, year in payments:
        u = db.user_by_jshshir(j)
        if not u:
            continue
        try:
            note = f" ({esc(year)})" if year else ""
            await bot.send_message(u["tg_id"], f"💳 Hisobingizga to'lov qayd etildi:\n"
                                               f"<b>{money(amount)}</b>, sana: {fmt_date(date)}{note}")
        except Exception as e:
            log.info("To'lov xabari yetkazilmadi %s: %s", j, e)
        await asyncio.sleep(0.05)


UPLOAD_HELP_SHEETS = {
    "admin": "Talabalar, shartnomalar va to'lovlar <b>Google Sheets</b>'dan avtomatik olinadi. Excel orqali "
             "faqat <b>Fakultetlar, Xodimlar, Biriktirish</b> yuklanadi.\nXodimlar'dagi «Fakultet» — «🏛 Fakultetlar» "
             "ro'yxatidagi ID yoki nom (Sheets fayli nomidan olinadi). Rol: <i>prorektor / o'quv ishlari boshqarmasi boshlig'i / bosh auditor / dekan / dekan o'rinbosari / tyutor / buxgalter</i>; prorektor, o'quv ishlari boshlig'i va bosh auditor uchun «Fakultet» bo'sh qoldiriladi.",
    "accountant": "Shartnoma va to'lovlarni fakultetingizning <b>Google Sheets</b> faylida (Jami / Tushum) "
                  "yangilang — bot ularni har " + str(config.SYNC_INTERVAL_MIN) + " daqiqada o'qiydi "
                  "(darhol kerak bo'lsa «🔄 Sheets'dan yangilash»).\nBotga faqat <b>Biriktirish</b> varag'i "
                  "(talabalarni tyutorlarga biriktirish) yuklanadi.",
    "dean": "Siz o'z fakultetingiz bo'yicha <b>Biriktirish</b> varag'i orqali talabalarni tyutorlarga "
            "biriktira olasiz.",
}
UPLOAD_HELP = {
    "admin": "Siz barcha varaqlarni yuklashingiz mumkin: <b>Fakultetlar, Xodimlar, Talabalar, Biriktirish, "
             "Shartnomalar, To'lovlar</b>.\nXodimlar varag'idagi «Rol»: <i>prorektor / o'quv ishlari boshqarmasi boshlig'i / bosh auditor / dekan / dekan o'rinbosari / tyutor / buxgalter</i>; prorektor, o'quv ishlari boshlig'i va bosh auditor uchun «Fakultet» bo'sh qoldiriladi.",
    "accountant": "Siz o'z fakultetingiz bo'yicha <b>Talabalar, Biriktirish, Shartnomalar, To'lovlar</b> "
                  "varaqlarini yuklashingiz mumkin.",
    "dean": "Siz o'z fakultetingiz bo'yicha <b>Biriktirish</b> varag'i orqali talabalarni tyutorlarga "
            "biriktira olasiz.",
}


# Sheets rejimida buxgalter Excel yuklamaydi (ma'lumot Google Sheets'dan olinadi)
UPLOADERS = ("dean", "dekan", "admin") + (() if config.SHEETS_MODE else ("accountant",))


@router.message(Role(*UPLOADERS), F.text.in_({B.TEMPLATE, B.UPLOAD_HELP}))
async def template(message: Message, profile, is_admin):
    role = actor_role(profile, is_admin)
    data = make_template(role)
    await message.answer_document(
        BufferedInputFile(data, filename="kontrakt_shablon.xlsx"),
        caption=("📋 <b>Ma'lumot yuklash</b>\n\n" + (UPLOAD_HELP_SHEETS if config.SHEETS_MODE else UPLOAD_HELP)[role] +
                 "\n\n1) Shablonni to'ldiring (namunaviy qatorni o'chiring).\n"
                 "2) JSHSHIR ustunlarini <b>matn</b> formatida saqlang.\n"
                 "3) Tayyor .xlsx faylni shu botga yuboring.\n\n"
                 "Mavjud yozuvlar yangilanadi, yangilari qo'shiladi; bir xil to'lov ikki marta yozilmaydi."))


@router.message(StateFilter(None), Role(*UPLOADERS), F.document)
async def upload(message: Message, profile, is_admin, db, bot: Bot):
    role = actor_role(profile, is_admin)
    name = (message.document.file_name or "").lower()
    if not name.endswith((".xlsx", ".xlsm")):
        await message.answer("Faqat .xlsx formatidagi Excel fayl qabul qilinadi.")
        return
    if message.document.file_size and message.document.file_size > 20 * 1024 * 1024:
        await message.answer("Fayl juda katta (20 MB dan oshmasin).")
        return
    wait = await message.answer("⏳ Fayl tekshirilmoqda...")
    buf = io.BytesIO()
    await bot.download(message.document, destination=buf)
    try:
        res = import_workbook(db, buf.getvalue(), role, profile.faculty_id if profile else None,
                              message.from_user.id)
    except Exception as e:
        log.exception("Import xatosi")
        await wait.edit_text(f"❌ Faylni o'qib bo'lmadi: {esc(e)}")
        return
    await wait.edit_text(res.text())
    if res.new_payments:
        asyncio.create_task(notify_payments(bot, db, res.new_payments))


# ---------------- To'lovni qo'lda kiritish ----------------
class Pay(StatesGroup):
    jshshir = State()
    amount = State()
    date = State()
    doc = State()
    confirm = State()


@router.message(Role("accountant"), F.text == B.ADD_PAY)
async def pay_start(message: Message, state: FSMContext):
    if config.SHEETS_MODE:
        await message.answer("To'lovlar saytda kiritiladi, bot ularni avtomatik o'qiydi." if config.SITE_MODE else
                             "To'lovlar Google Sheets'dagi Tushum varag'iga kiritiladi, bot ularni avtomatik o'qiydi.")
        return
    await state.set_state(Pay.jshshir)
    await message.answer(f"➕ To'lov kiritish ({config.ACADEMIC_YEAR} o'quv yili).\n\nTalaba JSHSHIR ini yuboring:",
                         reply_markup=CANCEL_KB)


@router.message(Pay.jshshir, F.text)
async def pay_jshshir(message: Message, state: FSMContext, profile, db):
    j = message.text.strip().replace(" ", "")
    s = db.student(j) if valid_jshshir(j) else None
    if not s or s["faculty_id"] != profile.faculty_id:
        await message.answer("Fakultetingizda bunday JSHSHIR li talaba topilmadi. Qaytadan yuboring:")
        return
    await state.update_data(jshshir=j, name=s["full_name"])
    await state.set_state(Pay.amount)
    await message.answer(f"👤 {esc(s['full_name'])} ({esc(s['group_name'] or '—')})\n\nTo'lov summasini kiriting (so'm):")


@router.message(Pay.amount, F.text)
async def pay_amount(message: Message, state: FSMContext):
    try:
        amount = cell_amount(message.text)
    except ValueError:
        amount = None
    if not amount or amount <= 0:
        await message.answer("Summani raqam bilan kiriting, masalan: 3125000")
        return
    await state.update_data(amount=amount)
    await state.set_state(Pay.date)
    await message.answer("To'lov sanasini kiriting (kk.oo.yyyy) yoki «Bugun» tugmasini bosing:",
                         reply_markup=_kb([[B.TODAY], [B.CANCEL]]))


@router.message(Pay.date, F.text)
async def pay_date(message: Message, state: FSMContext):
    if message.text == B.TODAY:
        date = dt.date.today().isoformat()
    else:
        date = cell_date(message.text.strip())
        if not date or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
            await message.answer("Sana formati noto'g'ri. Masalan: 15.09.2026")
            return
    await state.update_data(date=date)
    await state.set_state(Pay.doc)
    await message.answer("To'lov hujjati raqamini kiriting (yoki o'tkazib yuboring):",
                         reply_markup=_kb([[B.SKIP], [B.CANCEL]]))


@router.message(Pay.doc, F.text)
async def pay_doc(message: Message, state: FSMContext):
    doc = "" if message.text == B.SKIP else message.text.strip()[:64]
    await state.update_data(doc=doc)
    d = await state.get_data()
    await state.set_state(Pay.confirm)
    await message.answer(
        f"Tasdiqlang:\n👤 {esc(d['name'])}\n🆔 <code>{d['jshshir']}</code>\n💳 <b>{money(d['amount'])}</b>\n"
        f"📅 {d['date']}\n🧾 Hujjat: {esc(doc or '—')}\n🗓 {config.ACADEMIC_YEAR}",
        reply_markup=ikb([[("✅ Saqlash", "pay:ok"), ("❌ Bekor", "pay:no")]]))


@router.callback_query(Pay.confirm, F.data.startswith("pay:"))
async def pay_confirm(call: CallbackQuery, state: FSMContext, profile, is_admin, db, bot: Bot):
    d = await state.get_data()
    await state.clear()
    kb = menu_for(profile, is_admin)
    await call.message.edit_reply_markup(reply_markup=None)
    if call.data == "pay:no":
        await call.message.answer("Bekor qilindi.", reply_markup=kb)
    else:
        pid = db.add_payment(d["jshshir"], config.ACADEMIC_YEAR, d["amount"], d["date"], d["doc"],
                             "Qo'lda kiritildi", call.from_user.id)
        if pid:
            await call.message.answer(f"✅ To'lov saqlandi (#{pid}).", reply_markup=kb)
            await notify_payments(bot, db, [(d["jshshir"], d["amount"], d["date"], config.ACADEMIC_YEAR)])
        else:
            await call.message.answer("⚠️ Bunday to'lov (sana, summa, hujjat) allaqachon mavjud.", reply_markup=kb)
    await call.answer()


@router.message(Command("tolov_ochir"), Role("accountant", "admin"))
async def pay_delete(message: Message, command: CommandObject, profile, is_admin, db):
    arg = (command.args or "").strip().lstrip("#")
    if not arg.isdigit():
        await message.answer("Foydalanish: <code>/tolov_ochir 123</code>\n"
                             "(To'lov raqami talaba kartasida [#123] ko'rinishida chiqadi.)")
        return
    p = db.payment(int(arg))
    s = db.student(p["jshshir"]) if p else None
    if not p or (not is_admin and (not s or s["faculty_id"] != profile.faculty_id)):
        await message.answer("To'lov topilmadi yoki ruxsat yo'q.")
        return
    if p.get("source") == "sheets" and config.SITE_MODE:
        await message.answer("Bu to'lov saytdan olingan — uni saytda «Noto‘g‘ri» deb belgilang, "
                             "keyingi yangilanishda botdan ham chiqadi.")
        return
    if p.get("source") == "sheets":
        await message.answer("Bu to'lov Google Sheets'dan olingan — uni Tushum varag'ida "
                             "(Holat = «Noto'g'ri») belgilang, keyingi yangilanishda botdan ham chiqadi.")
        return
    db.delete_payment(p["id"])
    await message.answer(f"🗑 To'lov #{p['id']} o'chirildi: {money(p['amount'])}, {esc(p['pay_date'])}, "
                         f"{esc(s['full_name'] if s else p['jshshir'])}")


# ---------------- Google Sheets'dan qo'lda yangilash ----------------
_last_manual_sync = float("-inf")


@router.message(Role("accountant", "admin"), F.text == B.SYNC)
async def manual_sync(message: Message, db, bot: Bot):
    global _last_manual_sync
    if not config.SHEETS_MODE:
        await message.answer("Tashqi manba ulanmagan (DATA_SOURCE=site yoki sheets emas).")
        return
    import time
    if config.SITE_MODE:
        from site_sync import run_sync
    else:
        from sheets_sync import run_sync
    if time.monotonic() - _last_manual_sync < 60:
        await message.answer("⏳ Yaqinda yangilandi, 1 daqiqadan so'ng qayta urinib ko'ring.\n\n"
                             + (db.get_meta("last_sync_report") or ""))
        return
    _last_manual_sync = time.monotonic()
    wait = await message.answer("⏳ Sayt bazasidan o'qilmoqda..." if config.SITE_MODE
                                else "⏳ Google Sheets'dan o'qilmoqda (1–2 daqiqa)...")
    report = await run_sync(db, bot)
    log.info("Qo'lda sinxronlash: %s", re.sub(r"<[^>]+>", "", report))
    try:
        await wait.edit_text(report)
    except TelegramBadRequest:  # hisobotda kutilmagan belgi bo'lsa — oddiy matn sifatida
        await wait.edit_text(re.sub(r"<[^>]+>", "", report), parse_mode=None)


UPLOAD_HELP["dekan"] = UPLOAD_HELP["dean"]
UPLOAD_HELP_SHEETS["dekan"] = UPLOAD_HELP_SHEETS["dean"]
if config.SITE_MODE:
    UPLOAD_HELP_SHEETS["admin"] = (
        "Talabalar, shartnomalar va to'lovlar <b>UniContract sayti</b>dan avtomatik olinadi. Excel orqali "
        "faqat <b>Xodimlar, Biriktirish</b> yuklanadi.\nXodimlar'dagi «Fakultet» — «🏛 Fakultetlar» ro'yxatidagi "
        "ID yoki nom (saytdagi fakultet nomi). Rol: <i>prorektor / o'quv ishlari boshqarmasi boshlig'i / bosh auditor / "
        "dekan / dekan o'rinbosari / tyutor / buxgalter</i>.")
    UPLOAD_HELP_SHEETS["accountant"] = (
        "Shartnoma va to'lovlarni <b>saytda</b> kiriting yoki import qiling — bot ularni har "
        + str(config.SYNC_INTERVAL_MIN) + " daqiqada o'qiydi (darhol kerak bo'lsa «" + B.SYNC + "»).\n"
        "Botga faqat <b>Biriktirish</b> varag'i (talabalarni tyutorlarga biriktirish) yuklanadi.")

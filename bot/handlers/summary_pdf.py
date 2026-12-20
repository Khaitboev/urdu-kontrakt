"""Fakultet faylidagi «Umumiy ma'lumot» varag'ini PDF ko'rinishida yuborish.

Dekan o'rinbosari — faqat o'z fakulteti fayli; administrator — istalgan fakultet (hisobotlar bo'limidan).
"""
import datetime as dt
import logging
import re

from aiogram import F, Router
from aiogram.types import BufferedInputFile, CallbackQuery, Message

import config
from common import B, Role, esc

router = Router(name="summary_pdf")
log = logging.getLogger(__name__)


async def send_faculty_pdf(message: Message, db, fid):
    f = db.faculty(fid) if fid else None
    if not f or not f.get("sheet_id"):
        await message.answer("Bu fakultet uchun Google Sheets fayli topilmadi. "
                             "Administrator «🔄 Sheets'dan yangilash» ni bajarishi kerak.")
        return
    wait = await message.answer("⏳ PDF tayyorlanmoqda (10–30 soniya)...")
    try:
        from sheets_sync import summary_pdf
        pdf = await summary_pdf(f["sheet_id"])
    except LookupError as e:
        await wait.edit_text(f"⚠️ {esc(e)}")
        return
    except Exception as e:
        log.exception("PDF eksport xatosi")
        await wait.edit_text("❌ PDF olib bo'lmadi. Keyinroq qayta urinib ko'ring.\n"
                             f"<i>{esc(str(e)[:200])}</i>")
        return
    today = dt.date.today().strftime("%d.%m.%Y")
    safe = re.sub(r"[^\w\- ]+", "", f["name"]).strip() or "fakultet"
    await message.answer_document(
        BufferedInputFile(pdf, filename=f"{safe} - Umumiy ma'lumot - {today}.pdf"),
        caption=f"📄 <b>{esc(f['name'])}</b>\n«{esc(config.SUMMARY_SHEET_NAME)}» varag'i — {today}")
    await wait.delete()


@router.message(Role("dean", "dekan", "accountant"), F.text == B.SUMMARY_PDF)
async def dean_pdf(message: Message, profile, db):
    if not config.GOOGLE_MODE:
        await message.answer("Bu bo'lim faqat Google Sheets ulanganida ishlaydi.")
        return
    await send_faculty_pdf(message, db, profile.faculty_id)


@router.callback_query(Role("admin", *config.UNIVERSITY_ROLES), F.data.startswith("ap:"))
async def admin_pdf(call: CallbackQuery, db):
    await call.answer()
    await send_faculty_pdf(call.message, db, int(call.data[3:]))

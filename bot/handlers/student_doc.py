"""Talabaning to'lov-kontrakt ma'lumotnomasi (PDF, to'lov maqsadlari bilan).

Talaba — o'zi uchun («📄 Ma'lumotnoma (PDF)»); xodimlar — talaba kartasidagi tugma orqali, o'z ko'rish doirasida.
"""
import asyncio
import logging

from aiogram import F, Router
from aiogram.types import BufferedInputFile, CallbackQuery, Message

import config
from common import B, Role, can_view_student, esc
from kontrakt.reports import student_statement as student_pdf

router = Router(name="student_doc")
log = logging.getLogger(__name__)


async def send_pdf(message: Message, db, j):
    wait = await message.answer("⏳ Ma'lumotnoma tayyorlanmoqda...")
    try:
        name, data = await asyncio.to_thread(student_pdf.build, db, j,
                                            db.get_meta("last_sync") if config.SHEETS_MODE else None)
    except Exception as e:
        log.exception("Ma'lumotnoma yaratilmadi")
        await wait.edit_text(f"❌ Ma'lumotnoma tayyorlanmadi: {esc(str(e)[:200])}")
        return
    await message.answer_document(BufferedInputFile(data, filename=name),
                                  caption="📄 To'lov-kontrakt bo'yicha ma'lumotnoma")
    await wait.delete()


@router.message(Role("student"), F.text == B.MY_PDF)
async def my_pdf(message: Message, profile, db):
    await send_pdf(message, db, profile.jshshir)


@router.callback_query(F.data.startswith("sq:"))
async def staff_pdf(call: CallbackQuery, profile, is_admin, db):
    j = call.data[3:]
    if not can_view_student(profile, is_admin, db.student(j)):
        await call.answer("Ruxsat yo'q", show_alert=True)
        return
    await call.answer("Tayyorlanmoqda...")
    await send_pdf(call.message, db, j)

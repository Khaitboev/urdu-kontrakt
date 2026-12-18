"""Dekan o'rinbosari: joriy o'quv yili bo'yicha 25/50/75/100 % to'lovdan qarzdorlar ro'yxati (PDF / Excel).

Dekan o'rinbosari — faqat o'z fakulteti; administrator — istalgan fakultet (Hisobotlar bo'limidan).
"""
import asyncio
import logging

from aiogram import F, Router
from aiogram.types import BufferedInputFile, CallbackQuery, Message

import config
from kontrakt.reports import debtors as dr
from kontrakt.roles import can_view_faculty
from common import B, Role, esc, ikb, money

router = Router(name="debt_lists")
log = logging.getLogger(__name__)


def allowed(profile, is_admin, fid):
    return can_view_faculty(profile, is_admin, fid)


def stamp(db):
    """Sheets rejimida hisobotga oxirgi yangilanish vaqti yoziladi."""
    return db.get_meta("last_sync") if config.SHEETS_MODE else None


async def show_menu(message: Message, db, fid):
    f = db.faculty(fid)
    rows = await asyncio.to_thread(dr.year_rows, db, fid)
    ov = dr.overview(rows)
    lines = [f"📋 <b>{esc(f['name'] if f else '')}</b>",
             f"{config.ACADEMIC_YEAR} o'quv yili — to'lov foizi bo'yicha qarzdorlar",
             f"({len(rows)} ta talabaning {config.ACADEMIC_YEAR} shartnomasi bor)\n"]
    for t in dr.THRESHOLDS:
        n, need = ov[t]
        lines.append(f"• <b>{t}%</b> to'lovdan qarzdor: <b>{n}</b> talaba — {t}% gacha to'lashi kerak: {money(need)}")
    lines.append("\nRo'yxatni yuklab olish uchun tanlang 👇")
    kb = ikb([[(f"📄 {t}% — PDF", f"pq:{fid}:{t}:pdf"), (f"📊 {t}% — Excel", f"pq:{fid}:{t}:xlsx")]
              for t in dr.THRESHOLDS])
    await message.answer("\n".join(lines), reply_markup=kb)


@router.message(Role("dean", "dekan", "accountant"), F.text == B.PCT_DEBT)
async def dean_menu(message: Message, profile, db):
    await show_menu(message, db, profile.faculty_id)


@router.callback_query(F.data.startswith("pm:"))
async def admin_menu(call: CallbackQuery, profile, is_admin, db):
    fid = int(call.data[3:])
    if not allowed(profile, is_admin, fid):
        await call.answer("Ruxsat yo'q", show_alert=True)
        return
    await call.answer()
    await show_menu(call.message, db, fid)


@router.callback_query(F.data.startswith("pq:"))
async def download(call: CallbackQuery, profile, is_admin, db):
    _, fid, t, kind = call.data.split(":")
    fid, t = int(fid), int(t)
    if t not in dr.THRESHOLDS or kind not in ("pdf", "xlsx") or not allowed(profile, is_admin, fid):
        await call.answer("Ruxsat yo'q", show_alert=True)
        return
    await call.answer("Tayyorlanmoqda...")
    wait = await call.message.answer(f"⏳ {t}% qarzdorlar ro'yxati ({'PDF' if kind == 'pdf' else 'Excel'}) tayyorlanmoqda...")
    try:
        name, data, n, need = await asyncio.to_thread(dr.build, db, fid, t, kind, stamp(db))
    except Exception as e:
        log.exception("Ro'yxat yaratilmadi")
        await wait.edit_text(f"❌ Fayl tayyorlanmadi: {esc(str(e)[:200])}")
        return
    await call.message.answer_document(
        BufferedInputFile(data, filename=name),
        caption=f"📋 {t}% to'lovdan qarzdorlar: <b>{n}</b> talaba\n{t}% gacha to'lashi kerak: <b>{money(need)}</b>")
    await wait.delete()

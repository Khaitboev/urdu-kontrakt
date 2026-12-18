"""«💰 To'lovlar (kunlik)»: har kuni qancha kontrakt to'lovi tushgani.

Prorektor, o'quv ishlari boshlig'i, bosh auditor, admin — fakultetlar kesimida (orqaga varaqlash + Excel).
Dekan, dekan o'rinbosari, buxgalter — faqat o'z fakulteti (oxirgi 20 kun + Excel).
"""
import asyncio
import datetime as dt

from aiogram import F, Router
from aiogram.types import BufferedInputFile, CallbackQuery, Message

import config
from kontrakt.reports import payments as pr
from common import B, Role, freshness, ikb, send_long

router = Router(name="pay_dynamics")
UNIV = ("admin",) + config.UNIVERSITY_ROLES
FAC = ("dean", "dekan", "accountant")


def nav_kb(offset):
    row = [("⬅️ Oldingi kun", f"pdn:{offset + 1}")]
    if offset > 0:
        row.append(("Keyingi kun ➡️", f"pdn:{offset - 1}"))
    return ikb([row, [("📥 Excel: oxirgi 30 kun (kunlik)", "pdx:u")]])


def is_univ(profile, is_admin):
    return is_admin or (profile is not None and profile.role in config.UNIVERSITY_ROLES)


@router.message(Role(*UNIV, *FAC), F.text.in_({B.PAY_DYN, B.PAY_DYN_OLD}))
async def show(message: Message, profile, is_admin, db):
    if is_univ(profile, is_admin):
        await message.answer(pr.university_text(db, 0) + freshness(db), reply_markup=nav_kb(0))
    else:
        await send_long(message, pr.faculty_text(db, profile.faculty_id) + freshness(db))
        await message.answer("Excel jadval:", reply_markup=ikb([[("📥 Excel: oxirgi 30 kun (kunlik)",
                                                                  f"pdx:{profile.faculty_id}")]]))


@router.callback_query(F.data.startswith("pdn:"))
async def navigate(call: CallbackQuery, profile, is_admin, db):
    if not is_univ(profile, is_admin):
        await call.answer("Ruxsat yo'q", show_alert=True)
        return
    k = max(int(call.data[4:]), 0)
    await call.message.edit_text(pr.university_text(db, k) + freshness(db), reply_markup=nav_kb(k))
    await call.answer()


@router.callback_query(F.data.startswith("pdx:"))
async def excel(call: CallbackQuery, profile, is_admin, db):
    arg = call.data[4:]
    fid = None if arg == "u" else int(arg)
    allowed = is_univ(profile, is_admin) or (
        fid is not None and profile is not None and profile.role in FAC and profile.faculty_id == fid)
    if not allowed:
        await call.answer("Ruxsat yo'q", show_alert=True)
        return
    await call.answer("Tayyorlanmoqda...")
    data = await asyncio.to_thread(pr.build_excel, db, fid)
    f = db.faculty(fid) if fid else None
    name = (f["name"] if f else "Fakultetlar") + f" - kunlik to'lovlar - {dt.date.today().strftime('%d.%m.%Y')}.xlsx"
    await call.message.answer_document(BufferedInputFile(data, filename=name),
                                       caption="📥 Kontrakt to'lovlari, kunlik (oxirgi 30 kun)")

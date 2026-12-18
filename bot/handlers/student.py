"""Talaba bo'limi: o'z shartnomalari, to'lovlari va hisob holati (faqat o'z JSHSHIR i bo'yicha)."""
from aiogram import F, Router
from aiogram.types import Message

import config
from common import (B, MENUS, Role, balances_text, balances_text_total, contracts_text, freshness, ikb, payments_text,
                    send_long)

router = Router(name="student")
router.message.filter(Role("student"))


# Sheets rejimida bu tugmalar menyuda yo'q; eski menyusi qolgan talaba bossa — javob beriladi va menyu yangilanadi
OLD_MENU_NOTE = ("\n\nℹ️ Menyu yangilandi: shartnoma va barcha to'lovlar (maqsadi bilan) endi "
                 f"«{B.MY_PDF}» da.")


@router.message(F.text == B.CONTRACTS)
async def my_contracts(message: Message, profile, db):
    note = OLD_MENU_NOTE if config.SHEETS_MODE else ""
    await send_long(message, "📄 <b>Shartnomalaringiz</b>\n\n" + contracts_text(db, profile.jshshir) + freshness(db)
                    + note, reply_markup=MENUS["student"])


@router.message(F.text == B.PAYMENTS)
async def my_payments(message: Message, profile, db):
    note = OLD_MENU_NOTE if config.SHEETS_MODE else ""
    await send_long(message, "💳 <b>To'lovlaringiz</b> (oxirgi 50 ta)\n\n" + payments_text(db, profile.jshshir, 50)
                    + freshness(db) + note, reply_markup=MENUS["student"])


@router.message(F.text == B.BALANCE)
async def my_balance(message: Message, profile, db):
    if config.SHEETS_MODE:  # qisqa: yillar bo'yicha summalar + joriy o'quv yili; to'liq ma'lumot — PDF'da
        await send_long(message, "📊 <b>Hisob holatingiz</b>\n\n" + balances_text_total(db, profile.jshshir, compact=True),
                        reply_markup=ikb([[("📄 To'liq ma'lumotnoma (PDF)", f"sq:{profile.jshshir}")]]))
        return
    await send_long(message, "📊 <b>Hisob holatingiz</b>\n\n" + balances_text(db, profile.jshshir))

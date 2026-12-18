"""Tanilmagan xabarlar uchun."""
from aiogram import Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from common import menu_for

router = Router(name="fallback")


@router.message()
async def unknown(message: Message, state: FSMContext, profile, is_admin):
    if await state.get_state():
        await message.answer("Iltimos, so'ralgan ma'lumotni yuboring yoki «❌ Bekor qilish» ni bosing.")
        return
    kb = menu_for(profile, is_admin)
    if kb is None:
        await message.answer("Botdan foydalanish uchun /start bosing va ro'yxatdan o'ting.")
    else:
        await message.answer("Quyidagi menyudan tanlang 👇", reply_markup=kb)


@router.callback_query()
async def unknown_cb(call: CallbackQuery):
    await call.answer("Ruxsat yo'q yoki eskirgan tugma.", show_alert=True)

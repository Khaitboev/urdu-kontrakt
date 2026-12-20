"""Kontrakt shartnoma va to'lovlar bo'yicha Telegram bot — ishga tushirish nuqtasi."""
import asyncio
import logging

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand

import config
from common import ProfileMiddleware
from kontrakt.db import DB
from handlers import (admin, data_entry, debt_lists, fallback, questions, pay_dynamics, staff, staff_admin, start,
                      student, student_doc, summary_pdf, univ_reports)


def build_dispatcher(db: DB) -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())
    dp["db"] = db
    # Faqat shaxsiy chat: yozishmalar guruhlarda ko'rinmasligi uchun
    dp.message.filter(F.chat.type == "private")
    dp.message.outer_middleware(ProfileMiddleware(db))
    dp.callback_query.outer_middleware(ProfileMiddleware(db))
    # Tartib muhim: start (bekor qilish) birinchi, fallback oxirida
    dp.include_routers(start.router, staff_admin.router, questions.router, student.router, staff.router,
                       data_entry.router, summary_pdf.router, debt_lists.router, pay_dynamics.router, student_doc.router, univ_reports.router, admin.router, fallback.router)
    return dp


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not config.BOT_TOKEN:
        raise SystemExit("BOT_TOKEN topilmadi. .env faylini to'ldiring (.env.example ga qarang).")
    db = DB(config.DB_PATH)
    bot = Bot(config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    await bot.set_my_commands([
        BotCommand(command="start", description="Boshlash / menyu"),
        BotCommand(command="cancel", description="Amalni bekor qilish"),
        BotCommand(command="myid", description="Telegram ID ni bilish"),
    ])
    dp = build_dispatcher(db)
    if config.SITE_MODE:
        import os
        from site_sync import sync_loop
        if not os.path.exists(config.SITE_DB_PATH):
            raise SystemExit(f"Sayt bazasi topilmadi: {config.SITE_DB_PATH} (SITE_DB_PATH ni tekshiring)")
        sync_task = asyncio.create_task(sync_loop(db, bot))  # noqa: F841 — fonda ishlaydi
    elif config.SHEETS_MODE:
        import os
        from sheets_sync import sync_loop
        if not os.path.exists(config.GOOGLE_CREDENTIALS):
            raise SystemExit(f"Google service account kaliti topilmadi: {config.GOOGLE_CREDENTIALS}")
        if not (config.GSHEETS_FOLDER_ID or config.GSHEETS_FILE_IDS):
            raise SystemExit("GSHEETS_FOLDER_ID yoki GSHEETS_FILE_IDS ko'rsatilmagan.")
        sync_task = asyncio.create_task(sync_loop(db, bot))  # noqa: F841 — fonda ishlaydi
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())

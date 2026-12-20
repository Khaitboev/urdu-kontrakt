"""Administrator: fakultetlar, statistika, istalgan fakultet hisobotlari, foydalanuvchini bog'lashni bekor qilish."""
from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import BufferedInputFile, CallbackQuery, Message

import config
from common import B, Role, period_label, debtors_text, esc, grouped_text, ikb, money, pct, send_long, summary_text
from excel_io import export_rows

router = Router(name="admin")
# Fakultetlar va hisobotlar: administrator va prorektor; Statistika va /reset — faqat administrator
router.message.filter(Role("admin", *config.UNIVERSITY_ROLES))
router.callback_query.filter(Role("admin", *config.UNIVERSITY_ROLES))


@router.message(F.text == B.FACULTIES)
async def faculties(message: Message, db):
    fs = db.faculties()
    if not fs:
        await message.answer("Fakultetlar yo'q. «📋 Shablon» dagi «Fakultetlar» varag'ini to'ldirib yuboring.")
        return
    lines = [f"🏛 <b>Fakultetlar</b> ({period_label()})\n"]
    for f in fs:
        rows = db.scope_rows("faculty", f["id"], config.REPORT_YEAR)
        c, p = sum(r["contract"] for r in rows), sum(r["paid"] for r in rows)
        debt = sum(r["debt"] for r in rows)
        staff = db.all("SELECT role, COUNT(*) n FROM staff WHERE faculty_id=? GROUP BY role", (f["id"],))
        st = {r["role"]: r["n"] for r in staff}
        acc = "✅" if db.accountant_tg_ids(f["id"]) else "❌"
        lines.append(f"<b>{f['id']}. {esc(f['name'])}</b>\n"
                     f"   Talabalar: {len(rows)} | to'langan {pct(p, c)} | qarz {money(debt)}\n"
                     f"   Dekan: {st.get('dekan', 0)}, dekan o'rinb.: {st.get('dean', 0)}, tyutor: {st.get('tutor', 0)}, "
                     f"buxgalter: {st.get('accountant', 0)} (botda: {acc})")
    await send_long(message, "\n".join(lines))


@router.message(Role("admin"), F.text == B.STATS)
async def stats(message: Message, db):
    s = db.stats()
    await message.answer(
        "📈 <b>Statistika</b>\n\n"
        f"🏛 Fakultetlar: {s['faculties']}\n"
        f"🎓 Talabalar bazada: {s['students']} (botda: {s['users_students']})\n"
        f"👔 Xodimlar bazada: {s['staff']} (botda: {s['users_staff']})\n"
        f"📄 Shartnomalar: {s['contracts']}\n💳 To'lovlar: {s['payments']}\n"
        f"❓ Savollar: ochiq {s['open_q']}, javob berilgan {s['answered_q']}\n\n"
        "Buyruqlar:\n<code>/reset JSHSHIR</code> — Telegram hisob bog'lanishini bekor qilish\n"
        "<code>/tolov_ochir ID</code> — to'lovni o'chirish")


@router.message(F.text == B.REPORTS)
async def reports(message: Message, db):
    fs = db.faculties()
    if not fs:
        await message.answer("Fakultetlar yo'q.")
        return
    await message.answer("Fakultetni tanlang:", reply_markup=ikb(
        [[(f["name"][:40], f"af:{f['id']}")] for f in fs] + [[("🌐 Barcha fakultetlar (Excel)", "ax:0")]]))


@router.callback_query(F.data.startswith("af:"))
async def faculty_report(call: CallbackQuery, db):
    fid = int(call.data[3:])
    f = db.faculty(fid)
    rows = db.scope_rows("faculty", fid, config.REPORT_YEAR)
    text = summary_text(rows, f["name"] if f else "?", config.REPORT_YEAR)
    if rows:
        text += "\n" + grouped_text(rows, "course", "Kurslar") + "\n" + grouped_text(rows, "tutor_name", "Tyutorlar")
    await send_long(call.message, text)
    extra = [("📥 Excel", f"ax:{fid}"), ("🔴 Qarzdorlar", f"ad:{fid}")]
    if config.GOOGLE_MODE:
        extra.append(("📄 PDF", f"ap:{fid}"))
    await call.message.answer("Qo'shimcha:", reply_markup=ikb([extra, [("📋 25/50/75/100% qarzdorlar", f"pm:{fid}")]]))
    await call.answer()


@router.callback_query(F.data.startswith("ad:"))
async def faculty_debtors(call: CallbackQuery, db):
    fid = int(call.data[3:])
    f = db.faculty(fid)
    await send_long(call.message, debtors_text(db.scope_rows("faculty", fid, config.REPORT_YEAR),
                                               f["name"] if f else "?"))
    await call.answer()


@router.callback_query(F.data.startswith("ax:"))
async def faculty_excel(call: CallbackQuery, db):
    fid = int(call.data[3:])
    if fid:
        f = db.faculty(fid)
        rows, title = db.scope_rows("faculty", fid, config.REPORT_YEAR), f["name"] if f else "?"
    else:
        rows, title = db.scope_rows("all", None, config.REPORT_YEAR), "Barcha fakultetlar"
    if not rows:
        await call.answer("Ma'lumot yo'q", show_alert=True)
        return
    data = export_rows(rows, config.REPORT_YEAR, f"{title} — {period_label()}")
    await call.message.answer_document(BufferedInputFile(data, filename=f"hisobot_{fid or 'hammasi'}.xlsx"),
                                       caption=f"📥 {esc(title)} — {len(rows)} ta talaba")
    await call.answer()


@router.message(Role("admin"), Command("reset"))
async def reset_user(message: Message, command: CommandObject, db):
    j = (command.args or "").strip()
    if not j:
        await message.answer("Foydalanish: <code>/reset 12345678901234</code>")
        return
    n = db.delete_user_by_jshshir(j)
    await message.answer("✅ Bog'lanish bekor qilindi. Foydalanuvchi qaytadan ro'yxatdan o'tishi mumkin."
                         if n else "Bu JSHSHIR bilan ro'yxatdan o'tgan foydalanuvchi yo'q.")

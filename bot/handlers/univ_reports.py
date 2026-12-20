"""Rahbariyat (prorektor, o'quv ishlari boshlig'i, bosh auditor, admin):
«Fakultetlar jamlanmasi 2026-2027» bo'yicha 25/50/75/100 % to'lov holati.
Administrator: «📒 Savollar jurnali» — barcha savollar, kim yuborgani, kim va qanday javob bergani (Excel).
"""
import asyncio
import datetime as dt
import html
import io
import logging

from aiogram import F, Router
from aiogram.types import BufferedInputFile, CallbackQuery, Message

import config
import jamlanma as jm
from common import B, Role, esc, ikb, send_long

router = Router(name="univ_reports")
log = logging.getLogger(__name__)
UNIV = ("admin",) + config.UNIVERSITY_ROLES


def t_kb():
    return ikb([[(f"{t}%", f"ju:{t}") for t in jm.THRESHOLDS]])


async def _rows(message, db):
    try:
        return await jm.load(db)
    except Exception as e:
        log.exception("Jamlanma o'qilmadi")
        await message.answer(f"❌ «Fakultetlar jamlanmasi» faylini o'qib bo'lmadi: {esc(str(e)[:200])}")
        return None, None


@router.message(Role(*UNIV), F.text == B.PCT_UNIV)
async def overview(message: Message, db):
    wait = await message.answer("⏳ Hisoblanmoqda..." if config.SITE_MODE else "⏳ «Fakultetlar jamlanmasi» o'qilmoqda...")
    rows, stamp = await _rows(message, db)
    await wait.delete()
    if rows is None:
        return
    await message.answer(jm.overview_text(rows, stamp), reply_markup=t_kb())


@router.callback_query(Role(*UNIV), F.data.startswith("ju:"))
async def by_threshold(call: CallbackQuery, db):
    t = int(call.data[3:])
    if t not in jm.THRESHOLDS:
        await call.answer()
        return
    await call.answer()
    rows, stamp = await _rows(call.message, db)
    if rows is None:
        return
    await send_long(call.message, jm.threshold_text(rows, t), reply_markup=ikb([
        [(f"📄 {t}% — PDF", f"jp:{t}"), (f"📥 {t}% — Excel", f"jx:{t}")],
        [(f"{x}%", f"ju:{x}") for x in jm.THRESHOLDS if x != t]]))


@router.callback_query(Role(*UNIV), F.data.startswith(("jp:", "jx:")))
async def download(call: CallbackQuery, db):
    kind, t = call.data[:2], int(call.data[3:])
    if t not in jm.THRESHOLDS:
        await call.answer()
        return
    await call.answer("Tayyorlanmoqda...")
    rows, stamp = await _rows(call.message, db)
    if rows is None:
        return
    builder, ext = (jm.build_pdf, "pdf") if kind == "jp" else (jm.build_excel, "xlsx")
    data = await asyncio.to_thread(builder, rows, t, stamp)
    name = f"Universitet - {t}% to'lov holati - {dt.date.today().strftime('%d.%m.%Y')}.{ext}"
    await call.message.answer_document(BufferedInputFile(data, filename=name),
                                       caption=f"📋 {t}% to'lov holati — fakultetlar, kurslar, ta'lim shakllari kesimida")


# ---------------- Administrator: savollar jurnali ----------------
def _fmt_time(ts):
    from handlers.questions import fmt_time
    return fmt_time(ts) if ts else ""


def journal(db):
    """Barcha savollar: kim yuborgan, holati, kim va qanday javob bergan, qancha vaqtda."""
    from handlers.questions import answerer_label
    out = []
    for q in db.all("SELECT * FROM questions ORDER BY id DESC"):
        role, person = db.find_person(q["asker_jshshir"])
        u = db.user_by_tg(q["asker_tg_id"])
        fac = db.faculty(q["faculty_id"]) if q["faculty_id"] else None
        hours = None
        if q["answered_at"] and q["created_at"]:
            try:
                d = (dt.datetime.fromisoformat(q["answered_at"][:19]) - dt.datetime.fromisoformat(q["created_at"][:19]))
                hours = round(d.total_seconds() / 3600, 1)
            except ValueError:
                pass
        out.append({
            "id": q["id"], "asked": _fmt_time(q["created_at"]), "faculty": fac["name"] if fac else "",
            "role": config.ROLE_NAMES.get(role, ""), "name": person["full_name"] if person else "",
            "jshshir": q["asker_jshshir"] or "", "group": (person or {}).get("group_name") or "",
            "phone": u["phone"] if u else "", "username": ("@" + u["tg_username"]) if u and u.get("tg_username") else "",
            "question": (q["body"] or "") + (" [fayl]" if q["file_id"] else ""),
            "status": "Javob berilgan" if q["status"] == "answered" else "Javob kutilmoqda",
            "answer": q["answer"] or "",
            "answerer": html.unescape(answerer_label(db, q["answered_by"])) if q["answered_by"] else "",
            "answered": _fmt_time(q["answered_at"]), "hours": hours})
    return out


def journal_excel(items):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws = wb.active
    ws.title = "Savollar jurnali"
    cols = [("№", "id", 6), ("Savol vaqti", "asked", 16), ("Fakultet", "faculty", 26), ("Kim yubordi (rol)", "role", 16),
            ("F.I.Sh", "name", 30), ("JSHSHIR", "jshshir", 16), ("Guruh", "group", 14), ("Telefon", "phone", 15),
            ("Telegram", "username", 14), ("Savol", "question", 50), ("Holati", "status", 16),
            ("Javob", "answer", 50), ("Kim javob berdi", "answerer", 34), ("Javob vaqti", "answered", 16),
            ("Javob muddati, soat", "hours", 12)]
    ws["A1"] = f"Savollar jurnali — {dt.datetime.now().strftime('%d.%m.%Y %H:%M')}"
    ws["A1"].font = Font(bold=True, size=13)
    thin = Side(style="thin", color="BFBFBF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for c, (h, _, w) in enumerate(cols, 1):
        cell = ws.cell(row=3, column=c, value=h)
        cell.font, cell.fill, cell.border = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1B4134"), border
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(c)].width = w
    open_fill = PatternFill("solid", fgColor="FCE4D6")
    for r, it in enumerate(items, 4):
        for c, (_, k, _) in enumerate(cols, 1):
            cell = ws.cell(row=r, column=c, value=it[k])
            cell.border = border
            cell.alignment = Alignment(vertical="top", wrap_text=k in ("question", "answer", "answerer"))
            if it["status"] != "Javob berilgan":
                cell.fill = open_fill
        ws.cell(row=r, column=6).number_format = "@"
    ws.freeze_panes = "A4"
    if items:
        ws.auto_filter.ref = f"A3:{get_column_letter(len(cols))}{3 + len(items)}"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@router.message(Role("admin"), F.text == B.Q_LOG)
async def questions_log(message: Message, db):
    items = await asyncio.to_thread(journal, db)
    if not items:
        await message.answer("Hali savollar kelmagan.")
        return
    answered = [i for i in items if i["status"] == "Javob berilgan"]
    hours = [i["hours"] for i in answered if i["hours"] is not None]
    by_fac, by_ans = {}, {}
    for i in items:
        a = by_fac.setdefault(i["faculty"] or "—", [0, 0])
        a[0] += 1
        a[1] += i["status"] != "Javob berilgan"
    for i in answered:
        by_ans[i["answerer"] or "—"] = by_ans.get(i["answerer"] or "—", 0) + 1
    lines = [f"📒 <b>Savollar jurnali</b>\n",
             f"Jami savollar: <b>{len(items)}</b> · javob berilgan: <b>{len(answered)}</b> · "
             f"kutilmoqda: <b>{len(items) - len(answered)}</b>"]
    if hours:
        lines.append(f"O'rtacha javob muddati: <b>{sum(hours) / len(hours):.1f} soat</b>")
    lines.append("\n<b>Fakultetlar bo'yicha</b> (jami / kutilmoqda):")
    lines += [f"• {esc(k)}: {v[0]} / {v[1]}" for k, v in sorted(by_fac.items(), key=lambda x: -x[1][0])]
    if by_ans:
        lines.append("\n<b>Kim javob bergan:</b>")
        lines += [f"• {esc(k)}: {v} ta" for k, v in sorted(by_ans.items(), key=lambda x: -x[1])]
    lines.append("\nTo'liq ro'yxat (savol, javob, kim yuborgan, kim javob bergan) — Excel faylda 👇")
    await send_long(message, "\n".join(lines))
    data = await asyncio.to_thread(journal_excel, items)
    await message.answer_document(BufferedInputFile(data, filename=f"Savollar jurnali - {dt.date.today().strftime('%d.%m.%Y')}.xlsx"),
                                  caption="📒 Barcha savollar va javoblar")

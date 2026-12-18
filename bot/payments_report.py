"""Kunlik kontrakt to'lovlari: fakultetlar kesimida (matn va Excel).

Davr = 1 kun (STEP), bugundan orqaga: 0-davr = bugun, 1-davr = kecha, ...
Sana = to'lov sanasi (Tushum varag'idagi «Sana»). Faqat kontrakt to'lovlari; qaytarilganlar alohida.
"""
import datetime as dt
import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

STEP = 1  # kun


def window(offset, today=None):
    """offset-davrning (boshlanish, tugash) sanalari, ISO."""
    today = today or dt.date.today()
    end = today - dt.timedelta(days=STEP * offset)
    start = end - dt.timedelta(days=STEP - 1)
    return start.isoformat(), end.isoformat()


def ddmm(iso, year=False):
    return f"{iso[8:10]}.{iso[5:7]}" + (f".{iso[:4]}" if year else "")


WD_SHORT = ["Du", "Se", "Ch", "Pa", "Ju", "Sh", "Ya"]
WEEKDAYS = ["dushanba", "seshanba", "chorshanba", "payshanba", "juma", "shanba", "yakshanba"]


def period(s, e, short=False):
    """Bir kun: '18.11.2026 (chorshanba)'; bir necha kun: '17.11 – 18.11.2026'."""
    if s == e:
        wd = WEEKDAYS[dt.date.fromisoformat(s).weekday()]
        return f"{ddmm(s)}, {WD_SHORT[dt.date.fromisoformat(s).weekday()]}" if short else f"{ddmm(s, True)} ({wd})"
    return f"{ddmm(s)}–{ddmm(e)}" if short else f"{ddmm(s)} – {ddmm(e, True)}"


def by_faculty(db, start, end, fid=None):
    """[{id, name, cnt, paid, refund}] — barcha fakultetlar (to'lovi yo'qlari ham 0 bilan)."""
    cond = "AND s.faculty_id=?" if fid else ""
    params = [start, end] + ([fid] if fid else [])
    got = {r["id"]: r for r in db.all(
        "SELECT s.faculty_id AS id, SUM(p.amount > 0) AS cnt, "
        "COALESCE(SUM(CASE WHEN p.amount > 0 THEN p.amount END), 0) AS paid, "
        "COALESCE(-SUM(CASE WHEN p.amount < 0 THEN p.amount END), 0) AS refund "
        "FROM payments p JOIN students s ON s.jshshir = p.jshshir "
        "WHERE p.pay_date BETWEEN ? AND ? AND COALESCE(p.kind,'kontrakt') = 'kontrakt' " + cond +
        " GROUP BY s.faculty_id", params)}
    facs = [db.faculty(fid)] if fid else db.faculties()
    out = []
    for f in facs:
        if not f:
            continue
        r = got.get(f["id"], {})
        out.append({"id": f["id"], "name": f["name"], "cnt": r.get("cnt") or 0,
                    "paid": r.get("paid") or 0.0, "refund": r.get("refund") or 0.0})
    return out


def money(x):
    return f"{x:,.0f}".replace(",", " ") + " so'm"


def change(cur, prev):
    if not prev:
        return ""
    d = (cur - prev) / prev * 100
    return f" ({'▲' if d >= 0 else '▼'} {abs(d):.0f}% oldingi kunga nisbatan)"


def university_text(db, offset, today=None):
    s, e = window(offset, today)
    ps, pe = window(offset + 1, today)
    rows = sorted(by_faculty(db, s, e), key=lambda r: -r["paid"])
    prev = sum(r["paid"] for r in by_faculty(db, ps, pe))
    tot_c, tot_p = sum(r["cnt"] for r in rows), sum(r["paid"] for r in rows)
    tot_r = sum(r["refund"] for r in rows)
    lines = [f"💰 <b>Kontrakt to'lovlari: {period(s, e)}</b>\n",
             f"Jami: <b>{tot_c}</b> ta to'lov, <b>{money(tot_p)}</b>{change(tot_p, prev)}"]
    if tot_r:
        lines.append(f"↩️ Qaytarilgan: {money(tot_r)}")
    lines.append("\n<b>Fakultetlar kesimida:</b>")
    for r in rows:
        share = f" · {r['paid'] / tot_p * 100:.0f}%" if tot_p else ""
        lines.append(f"• {r['name']}: <b>{r['cnt']}</b> ta — {money(r['paid'])}{share}"
                     + (f" (↩️ {money(r['refund'])})" if r["refund"] else ""))
    return "\n".join(lines)


def faculty_text(db, fid, periods=15, today=None):
    f = db.faculty(fid)
    lines = [f"💰 <b>{f['name'] if f else ''} — kunlik kontrakt to'lovlari</b>\n"]
    total_c = total_p = 0
    for k in range(periods):
        s, e = window(k, today)
        r = by_faculty(db, s, e, fid)
        r = r[0] if r else {"cnt": 0, "paid": 0, "refund": 0}
        total_c += r["cnt"]
        total_p += r["paid"]
        lines.append(f"• {period(s, e, short=True)}: <b>{r['cnt']}</b> ta — {money(r['paid'])}"
                     + (f" (↩️ {money(r['refund'])})" if r["refund"] else ""))
    lines.append(f"\nOxirgi {periods * STEP} kunda: <b>{total_c}</b> ta, <b>{money(total_p)}</b>")
    return "\n".join(lines)


def build_excel(db, fid=None, periods=30, today=None):
    """Qatorlar — kunlar (yangisi yuqorida), ustunlar — fakultetlar; 2 varaq: summa va soni."""
    facs = [db.faculty(fid)] if fid else db.faculties()
    wins = [window(k, today) for k in range(periods)]
    data = [{r["id"]: r for r in by_faculty(db, s, e, fid)} for s, e in wins]
    wb = Workbook()
    head_font, head_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="305496")
    thin = Side(style="thin", color="BFBFBF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for si, (title, key, fmt) in enumerate([("Summa (so'm)", "paid", "#,##0"), ("To'lovlar soni", "cnt", "0")]):
        ws = wb.active if si == 0 else wb.create_sheet()
        ws.title = title
        ws["A1"] = (f"{facs[0]['name'] if fid and facs[0] else 'Fakultetlar kesimida'} — kontrakt to'lovlari, "
                    f"kunlik ({ddmm(wins[-1][0], True)} – {ddmm(wins[0][1], True)})")
        ws["A1"].font = Font(bold=True, size=12)
        heads = ["Sana"] + [f["name"] for f in facs] + (["JAMI"] if not fid else [])
        ws.append([])
        ws.append(heads)
        for c in range(1, len(heads) + 1):
            cell = ws.cell(row=3, column=c)
            cell.font, cell.fill, cell.border = head_font, head_fill, border
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            ws.column_dimensions[get_column_letter(c)].width = 18 if c > 1 else 16
        ws.row_dimensions[3].height = 45
        for i, ((s, e), d) in enumerate(zip(wins, data)):
            row = 4 + i
            vals = [d.get(f["id"], {}).get(key, 0) for f in facs]
            ws.append([period(s, e)] + vals)
            if not fid:
                L = get_column_letter(len(facs) + 1)
                ws.cell(row=row, column=len(heads), value=f"=SUM(B{row}:{L}{row})")
            for c in range(1, len(heads) + 1):
                ws.cell(row=row, column=c).border = border
                if c > 1:
                    ws.cell(row=row, column=c).number_format = fmt
        last = 3 + periods
        tot = last + 1
        ws.cell(row=tot, column=1, value="JAMI")
        for c in range(2, len(heads) + 1):
            L = get_column_letter(c)
            cell = ws.cell(row=tot, column=c, value=f"=SUM({L}4:{L}{last})")
            cell.number_format = fmt
        for c in range(1, len(heads) + 1):
            ws.cell(row=tot, column=c).font = Font(bold=True)
            ws.cell(row=tot, column=c).border = border
        ws.freeze_panes = "B4"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()

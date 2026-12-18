"""Joriy o'quv yili bo'yicha 25 / 50 / 75 / 100 % to'lovdan qarzdorlar ro'yxati (PDF va Excel).

Hisob «Umumiy ma'lumot» varag'idagi usul bilan bir xil:
  to'lovlar avval o'tgan yillar qarzini yopadi;
  joriy yil uchun to'langan = joriy shartnoma − min(max(jami qarz, 0), joriy shartnoma);
  to'lov foizi = joriy yil uchun to'langan / joriy shartnoma.
Ro'yxatga faqat joriy yil shartnomasi > 0 bo'lgan va to'lov foizi chegaradan kam talabalar kiradi.
«T% gacha to'lashi kerak» = jami qarz − (1 − T) × joriy shartnoma (o'tgan yillar qarzi ham shu summaga kiradi).
"""
import datetime as dt
import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .. import settings
from ..calc import THRESHOLDS, by_course, debtors, overview, pct_floor  # noqa: F401 — bot shu nomlarni ishlatadi
from .fonts import register_fonts


def year_rows(db, fid, year=None):
    """Fakultetning joriy yil shartnomasi bor talabalari, foiz va qarz hisobi bilan."""
    return db.faculty_year_rows(fid, year or settings.ACADEMIC_YEAR)


def fmt(x):
    return f"{x:,.0f}".replace(",", " ")


def title_of(faculty, threshold, year=None):
    return f"{faculty} — {year or settings.ACADEMIC_YEAR} o'quv yili {threshold}% to'lovdan qarzdorlar ro'yxati"


NOTE = ("To'lov foizi: to'lovlar avval o'tgan yillar qarzini yopadi deb hisoblangan. "
        "«{t}% gacha to'lashi kerak» — talaba {t}% ga yetishi uchun to'lashi kerak bo'lgan summa "
        "(o'tgan yillar qarzi bilan birga).")


# ============================ Excel ============================
def build_excel(faculty, threshold, items, generated):
    wb = Workbook()
    ws = wb.active
    ws.title = f"{threshold}% qarzdorlar"
    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor="305496")
    thin = Side(style="thin", color="BFBFBF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    ws["A1"] = title_of(faculty, threshold)
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"] = f"Holat: {generated}. " + NOTE.format(t=threshold)
    ws["A2"].font = Font(italic=True, size=9)
    headers = ["№", "F.I.Sh", "JSHSHIR", "Guruh", "Kurs", "Ta'lim shakli", "Talaba statusi", "Tyutor",
               f"{settings.ACADEMIC_YEAR} shartnoma", f"{settings.ACADEMIC_YEAR} uchun to'langan", "To'lov foizi",
               "O'tgan yillar qarzi", f"{threshold}% gacha to'lashi kerak", "Jami qarzdorlik"]
    widths = [6, 38, 17, 18, 6, 16, 14, 26, 16, 16, 10, 16, 18, 16]
    ws.append([])
    ws.append(headers)
    hr = 4
    for i, w in enumerate(widths, 1):
        c = ws.cell(row=hr, column=i)
        c.font, c.fill, c.border = head_font, head_fill, border
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.row_dimensions[hr].height = 32
    for n, r in enumerate(items, 1):
        ws.append([n, r["full_name"], r["jshshir"], r["group_name"], r["course"], r["edu_form"], r["status"],
                   r["tutor_name"], r["cur"], r["paid_cur"], pct_floor(r["pct"]) / 100, r["prior"], r["need"], r["debt"]])
        row = hr + n
        ws.cell(row=row, column=3).number_format = "@"
        for col in (9, 10, 12, 13, 14):
            ws.cell(row=row, column=col).number_format = "#,##0"
        ws.cell(row=row, column=11).number_format = "0.0%"
        for col in range(1, len(headers) + 1):
            ws.cell(row=row, column=col).border = border
    first, last = hr + 1, hr + len(items)
    tot = last + 1
    ws.cell(row=tot, column=2, value="JAMI")
    if items:
        for col in (9, 10, 12, 13, 14):
            L = get_column_letter(col)
            ws.cell(row=tot, column=col, value=f"=SUM({L}{first}:{L}{last})").number_format = "#,##0"
        ws.cell(row=tot, column=11, value=f'=IF(I{tot}=0,"",J{tot}/I{tot})').number_format = "0.0%"
    for col in range(1, len(headers) + 1):
        ws.cell(row=tot, column=col).font = Font(bold=True)
        ws.cell(row=tot, column=col).border = border
    ws.freeze_panes = f"C{hr + 1}"
    if items:
        ws.auto_filter.ref = f"A{hr}:{get_column_letter(len(headers))}{last}"

    ws2 = wb.create_sheet("Kurslar kesimida")
    ws2["A1"] = f"{faculty} — {threshold}% to'lovdan qarzdorlar, kurslar kesimida ({generated})"
    ws2["A1"].font = Font(bold=True, size=12)
    ws2.append([])
    ws2.append(["Kurs", "Qarzdorlar soni", f"{threshold}% gacha to'lashi kerak", "Jami qarzdorlik"])
    for i, w in enumerate([10, 16, 22, 20], 1):
        c = ws2.cell(row=3, column=i)
        c.font, c.fill, c.border = head_font, head_fill, border
        c.alignment = Alignment(horizontal="center", wrap_text=True)
        ws2.column_dimensions[get_column_letter(i)].width = w
    rows = by_course(items)
    for k, n, need, debt in rows:
        ws2.append([f"{k}-kurs" if k else "—", n, need, debt])
    t = 4 + len(rows)
    ws2.append(["JAMI", f"=SUM(B4:B{t - 1})", f"=SUM(C4:C{t - 1})", f"=SUM(D4:D{t - 1})"])
    for r in range(4, t + 1):
        for col in range(1, 5):
            ws2.cell(row=r, column=col).border = border
        for col in (3, 4):
            ws2.cell(row=r, column=col).number_format = "#,##0"
    for col in range(1, 5):
        ws2.cell(row=t, column=col).font = Font(bold=True)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ============================ PDF ============================
def build_pdf(faculty, threshold, items, generated):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    reg, bold = register_fonts()
    st_title = ParagraphStyle("t", fontName=bold, fontSize=13, leading=16, spaceAfter=3)
    st_sub = ParagraphStyle("s", fontName=reg, fontSize=8, leading=10, textColor=colors.HexColor("#444444"))
    st_cell = ParagraphStyle("c", fontName=reg, fontSize=7, leading=8.4)
    st_head = ParagraphStyle("h", fontName=bold, fontSize=7, leading=8.4, alignment=1, textColor=colors.white)
    blue = colors.HexColor("#305496")
    zebra = colors.HexColor("#EEF3FA")

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=10 * mm, rightMargin=10 * mm,
                            topMargin=10 * mm, bottomMargin=12 * mm,
                            title=title_of(faculty, threshold), author="Kontrakt bot")

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont(reg, 7)
        canvas.setFillColor(colors.HexColor("#666666"))
        canvas.drawString(10 * mm, 6 * mm, f"{faculty} · {threshold}% to'lovdan qarzdorlar · {generated}")
        canvas.drawRightString(landscape(A4)[0] - 10 * mm, 6 * mm, f"{d.page}-bet")
        canvas.restoreState()

    story = [Paragraph(title_of(faculty, threshold), st_title),
             Paragraph(f"Holat: {generated}. " + NOTE.format(t=threshold), st_sub), Spacer(1, 4 * mm)]

    # Kurslar kesimida qisqa jadval
    crs = by_course(items)
    summ = [[Paragraph(h, st_head) for h in ("Kurs", "Qarzdorlar soni", f"{threshold}% gacha to'lashi kerak",
                                             "Jami qarzdorlik")]]
    for k, n, need, debt in crs:
        summ.append([f"{k}-kurs" if k else "—", fmt(n), fmt(need), fmt(debt)])
    summ.append(["JAMI", fmt(sum(x[1] for x in crs)), fmt(sum(x[2] for x in crs)), fmt(sum(x[3] for x in crs))])
    t = Table(summ, colWidths=[25 * mm, 30 * mm, 45 * mm, 40 * mm], hAlign="LEFT")
    t.setStyle(TableStyle([
        ("FONT", (0, 1), (-1, -1), reg, 8), ("FONT", (0, -1), (-1, -1), bold, 8),
        ("BACKGROUND", (0, 0), (-1, 0), blue), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#BFBFBF")),
        ("ALIGN", (1, 1), (-1, -1), "RIGHT"), ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#DDE6F3")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    story += [t, Spacer(1, 5 * mm)]

    if not items:
        story.append(Paragraph(f"✔ {threshold}% to'lovdan qarzdor talabalar yo'q.", st_title))
    else:
        heads = ["№", "F.I.Sh", "JSHSHIR", "Guruh", "Kurs", f"{settings.ACADEMIC_YEAR} shartnoma",
                 "Joriy yil uchun to'langan", "Foiz", "O'tgan yillar qarzi", f"{threshold}% gacha to'lashi kerak",
                 "Jami qarzdorlik"]
        data = [[Paragraph(h, st_head) for h in heads]]
        for n, r in enumerate(items, 1):
            data.append([str(n), Paragraph(r["full_name"] or "", st_cell), r["jshshir"],
                         Paragraph(r["group_name"] or "—", st_cell), str(r["course"] or "—"),
                         fmt(r["cur"]), fmt(r["paid_cur"]), f"{pct_floor(r['pct']):.1f}%", fmt(r["prior"]),
                         fmt(r["need"]), fmt(r["debt"])])
        data.append(["", "JAMI", "", "", "", fmt(sum(r["cur"] for r in items)),
                     fmt(sum(r["paid_cur"] for r in items)), "", fmt(sum(r["prior"] for r in items)),
                     fmt(sum(r["need"] for r in items)), fmt(sum(r["debt"] for r in items))])
        widths = [9, 60, 25, 38, 11, 23, 23, 12, 22, 25, 23]
        lt = LongTable(data, colWidths=[w * mm for w in widths], repeatRows=1)
        style = [
            ("FONT", (0, 1), (-1, -1), reg, 7), ("FONT", (0, -1), (-1, -1), bold, 7),
            ("BACKGROUND", (0, 0), (-1, 0), blue), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#BFBFBF")),
            ("ALIGN", (5, 1), (-1, -1), "RIGHT"), ("ALIGN", (0, 1), (0, -1), "CENTER"),
            ("ALIGN", (4, 1), (4, -1), "CENTER"),
            ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#DDE6F3")),
            ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
            ("TEXTCOLOR", (9, 1), (9, -2), colors.HexColor("#B00020")),
        ]
        for i in range(2, len(data) - 1, 2):
            style.append(("BACKGROUND", (0, i), (-1, i), zebra))
        lt.setStyle(TableStyle(style))
        story.append(lt)

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def build(db, fid, threshold, kind, stamp=None):
    """kind: 'pdf' | 'xlsx' -> (fayl nomi, baytlar, qarzdorlar soni, kerakli summa).
    stamp — ma'lumot holati vaqti (bo'lmasa hozirgi vaqt)."""
    f = db.faculty(fid)
    faculty = f["name"] if f else "Fakultet"
    items = debtors(year_rows(db, fid), threshold)
    generated = stamp or dt.datetime.now().strftime("%d.%m.%Y %H:%M")
    safe = "".join(ch for ch in faculty if ch.isalnum() or ch in " -_").strip() or "fakultet"
    base = f"{safe} - {threshold}% qarzdorlar - {dt.date.today().strftime('%d.%m.%Y')}"
    if kind == "pdf":
        data, name = build_pdf(faculty, threshold, items, generated), base + ".pdf"
    else:
        data, name = build_excel(faculty, threshold, items, generated), base + ".xlsx"
    return name, data, len(items), sum(r["need"] for r in items)

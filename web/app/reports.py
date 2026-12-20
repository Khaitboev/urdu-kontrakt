"""Hujjatlar: Excel (.xlsx) hisobot va talaba uchun PDF ma'lumotnoma."""
import io
import json
import re
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import config, db

REPO = Path(__file__).resolve().parent.parent.parent
FONT_DIRS = [Path(__file__).resolve().parent / "static" / "fonts", REPO / "bot" / "fonts"]
LOGO = REPO / "bot" / "logo" / "emblem_green.png"
NOT_COUNTED_KINDS = set(config.PAYMENT_KINDS_NOT_CONTRACT)


# ---------- Excel ----------

def xlsx(title: str, rows: list) -> bytes:
    """rows[0] — sarlavha. Sonlar son bo'lib yoziladi (Excel'da yig'indi olish mumkin)."""
    wb = Workbook()
    ws = wb.active
    ws.title = re.sub(r"[\[\]:*?/\\]", "", title)[:31] or "Hisobot"
    head_fill = PatternFill("solid", fgColor="1F5F4F")
    for r_i, row in enumerate(rows[:200_000], start=1):
        for c_i, v in enumerate(row[:200], start=1):
            if isinstance(v, str):
                v = v[:32000]
                # Formula sifatida o'qilmasin
                if v[:1] in ("=", "+", "@") or (v[:1] == "-" and not re.fullmatch(r"-?\d+([.,]\d+)?", v)):
                    v = "'" + v
            cell = ws.cell(row=r_i, column=c_i, value=v)
            if r_i == 1:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = head_fill
                cell.alignment = Alignment(wrap_text=True, vertical="center")
            elif isinstance(v, (int, float)) and not isinstance(v, bool):
                cell.number_format = "#,##0" if float(v).is_integer() else "#,##0.00"
    for c_i in range(1, (max((len(r) for r in rows), default=0)) + 1):
        width = max((len(str(r[c_i - 1])) for r in rows[:500] if len(r) >= c_i and r[c_i - 1] is not None), default=8)
        ws.column_dimensions[get_column_letter(c_i)].width = min(max(width + 2, 8), 60)
    ws.freeze_panes = "A2"
    if len(rows) > 1:
        ws.auto_filter.ref = ws.dimensions
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# ---------- PDF ma'lumotnoma ----------

def fmt(x) -> str:
    return f"{x:,.0f}".replace(",", " ")


def dmy(iso: str) -> str:
    return f"{iso[8:10]}.{iso[5:7]}.{iso[:4]}" if iso and len(iso) >= 10 and iso[4] == "-" else (iso or "—")


def _fonts():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    for d in FONT_DIRS:
        reg, bold = d / "DejaVuSans.ttf", d / "DejaVuSans-Bold.ttf"
        if reg.exists() and bold.exists():
            if "DejaVu" not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont("DejaVu", str(reg)))
                pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(bold)))
            return "DejaVu", "DejaVu-Bold"
    return "Helvetica", "Helvetica-Bold"


def figures(con, sid: int) -> dict:
    """Sayt hisob-kitobi bilan bir xil (app.js: totalContract, totalPaid, signedDebt)."""
    year = config.CURRENT_YEAR
    c = con.execute("SELECT * FROM contracts WHERE student_id=? AND year=?", (sid, year)).fetchone()
    pays = con.execute("SELECT * FROM payments WHERE student_id=? AND year=? ORDER BY date, id", (sid, year)).fetchall()
    ok = [p for p in pays if p["status"] != config.PAYMENT_EXCLUDED]
    contract_pays = [p for p in ok if p["kind"] not in NOT_COUNTED_KINDS]
    cur = sum(p["amount"] for p in contract_pays if p["period"] != "Avvalgi yil")
    old = sum(p["amount"] for p in contract_pays if p["period"] == "Avvalgi yil")
    credit_paid = sum(p["amount"] for p in ok if p["kind"] == "Kredit")
    f = {"year": year, "contract": c, "payments": pays, "cur_paid": cur, "old_paid": old, "credit_paid": credit_paid}
    if c:
        prior = json.loads(c["prior_years"])
        f["prior"] = prior
        f["total"] = sum(prior) + c["amount"]
        f["paid_total"] = sum(prior) - c["old"] + cur + old
        f["debt"] = f["total"] - f["paid_total"]
        f["cur_left"] = max(0, c["amount"] - cur)
    return f


def statement_pdf(con, sid: int, by: str) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, LongTable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    reg, bold = _fonts()
    s = con.execute("SELECT s.*, u.full_name AS tutor_name FROM students s LEFT JOIN users u ON u.id=s.tutor_id "
                    "WHERE s.id=?", (sid,)).fetchone()
    f = figures(con, sid)
    c = f["contract"]
    now = db.now_label()
    green, grey, red = colors.HexColor("#1F5F4F"), colors.HexColor("#B8C4BF"), colors.HexColor("#B00020")
    st = lambda name, **kw: ParagraphStyle(name, fontName=kw.pop("font", reg), fontSize=kw.pop("size", 8.5),
                                           leading=kw.pop("leading", 11), **kw)
    p_uni, p_title = st("u", font=bold, size=11, textColor=green), st("t", font=bold, size=14, leading=18)
    p_sub, p_h = st("s", size=8, textColor=colors.HexColor("#555555")), st("h", font=bold, size=10.5, spaceBefore=8, spaceAfter=4)
    p_c, p_cb, p_head = st("c"), st("cb", font=bold), st("hd", font=bold, size=8, textColor=colors.white)
    p_note = st("n", size=7.5, textColor=colors.HexColor("#555555"))
    esc = lambda t: str(t if t is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def kv(rows):
        t = Table([[Paragraph(k, p_cb), Paragraph(v, p_c)] for k, v in rows], colWidths=[62 * mm, None])
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, grey), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                               ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF3F0"))]))
        return t

    def grid(data, widths, money_col=None, long=False):
        t = (LongTable if long else Table)(data, colWidths=widths, repeatRows=1)
        style = [("FONT", (0, 1), (-1, -1), reg, 8), ("BACKGROUND", (0, 0), (-1, 0), green),
                 ("GRID", (0, 0), (-1, -1), 0.3, grey), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                 ("FONT", (0, -1), (-1, -1), bold, 8), ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#EEF3F0"))]
        if money_col is not None:
            style.append(("ALIGN", (money_col, 1), (money_col, -1), "RIGHT"))
        t.setStyle(TableStyle(style))
        return t

    story = []
    head = [Paragraph(esc(config.UNIVERSITY.upper()), p_uni),
            Paragraph("To‘lov-kontrakt bo‘yicha ma’lumotnoma", p_title),
            Paragraph(f"{f['year']} o‘quv yili · shakllantirildi: {now}", p_sub)]
    if LOGO.exists():
        ht = Table([[Image(str(LOGO), width=16 * mm, height=16 * mm), head]], colWidths=[20 * mm, None])
        ht.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        story.append(ht)
    else:
        story += head
    story.append(Spacer(1, 3 * mm))

    story.append(Paragraph("Talaba ma’lumotlari", p_h))
    info = [("F.I.Sh.", esc(s["name"])), ("JSHSHIR", esc(s["pinfl"] or "—")), ("HEMIS ID", esc(s["hemis_id"] or "—")),
            ("Fakultet", esc(s["faculty"])), ("Mutaxassislik", esc(s["specialty"] or "—")),
            ("Guruh, kurs", f"{esc(s['grp'])}, {s['course']}-kurs"), ("Ta’lim shakli, bosqichi", f"{esc(s['mode'])}, {esc(s['level'])}"),
            ("Talaba statusi", esc(s["status"]))]
    if s["tutor_name"]:
        info.append(("Tyutor", esc(s["tutor_name"])))
    story.append(kv(info))

    story.append(Paragraph("Hisob holati", p_h))
    if not c:
        story.append(Paragraph(f"{f['year']} o‘quv yili uchun shartnoma ma’lumoti yo‘q.", p_c))
    else:
        money = lambda x, col=None: (f"<font color='{col}'><b>{fmt(x)} so‘m</b></font>" if col else f"{fmt(x)} so‘m")
        pct = f["cur_paid"] / c["amount"] * 100 if c["amount"] else 0
        rows = [("Shartnoma raqami, sanasi", f"{esc(c['number'] or '—')}, {dmy(c['date'])}"),
                (f"{f['year']} shartnoma summasi", money(c["amount"]) if c["amount"] else "<b>aniqlanmagan</b>"),
                (f"{f['year']} uchun to‘langan", f"{money(f['cur_paid'])} ({pct:.1f}%)"),
                (f"{f['year']} bo‘yicha qoldiq", money(f["cur_left"], "#B00020" if f["cur_left"] else "#1E7B34")),
                ("Jami shartnoma (barcha yillar)", money(f["total"])),
                ("Jami kontrakt to‘lovi", money(f["paid_total"]))]
        if f["debt"] > 0:
            rows.append(("Jami qarzdorlik", money(f["debt"], "#B00020")))
        elif f["debt"] < 0:
            rows.append(("Ortiqcha to‘lov (haqdorlik)", money(-f["debt"], "#1E7B34")))
        else:
            rows.append(("Jami qarzdorlik", "<font color='#1E7B34'><b>Yo‘q — to‘liq to‘langan</b></font>"))
        if c["credit_contract"] or f["credit_paid"]:
            rows.append(("Ta’lim krediti", f"shartnoma {fmt(c['credit_contract'])}, to‘langan {fmt(f['credit_paid'])}, "
                                            f"qoldiq {fmt(c['credit_contract'] - f['credit_paid'])} so‘m"))
        story.append(kv(rows))

        story.append(Paragraph("Shartnomalar o‘quv yillari bo‘yicha", p_h))
        data = [[Paragraph(h, p_head) for h in ("O‘quv yili", "Summa, so‘m")]]
        for y, v in zip(config.ACADEMIC_YEARS, f["prior"] + [c["amount"]]):
            if v:
                data.append([y, fmt(v)])
        data.append([Paragraph("<b>Jami</b>", p_c), fmt(f["total"])])
        story.append(grid(data, [40 * mm, 40 * mm], money_col=1))
        if c["old"]:
            story.append(Paragraph(f"Avvalgi yillardan o‘tgan boshlang‘ich qarz: {fmt(c['old'])} so‘m.", p_note))

    pays = f["payments"]
    story.append(Paragraph(f"To‘lovlar ({len(pays)} ta)", p_h))
    if not pays:
        story.append(Paragraph("To‘lovlar topilmadi.", p_c))
    else:
        data = [[Paragraph(h, p_head) for h in ("№", "Sana", "Summa, so‘m", "Tizim, shakl", "Holat", "To‘lov maqsadi")]]
        for n, p in enumerate(pays, 1):
            note = " (hisobga olinmagan)" if p["status"] == config.PAYMENT_EXCLUDED or p["kind"] in NOT_COUNTED_KINDS else ""
            data.append([str(n), dmy(p["date"]), fmt(p["amount"]), Paragraph(esc(f"{p['source']}, {p['kind']}"), p_c),
                         Paragraph(esc(p["status"] + note), p_c), Paragraph(esc(p["purpose"] or "—"), p_c)])
        data.append(["", Paragraph("<b>Jami</b>", p_c), fmt(f["cur_paid"] + f["old_paid"]),
                     Paragraph("kontrakt to‘lovlari", p_c), "", ""])
        story.append(grid(data, [8 * mm, 19 * mm, 24 * mm, 32 * mm, 30 * mm, None], money_col=2, long=True))

    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph("Ma’lumotnoma UniContract tizimidagi ma’lumotlar asosida avtomatik shakllantirildi. "
                           "Rasmiy hisob-kitob uchun Billing ma’lumotlari asos bo‘ladi.", p_note))

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont(reg, 7)
        canvas.setFillColor(colors.HexColor("#777777"))
        canvas.drawString(14 * mm, 7 * mm, f"{s['name']} · {now} · {by}")
        canvas.drawRightString(A4[0] - 14 * mm, 7 * mm, f"{d.page}-bet")
        canvas.restoreState()

    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=12 * mm, bottomMargin=14 * mm,
                      title=f"Ma'lumotnoma — {s['name']}").build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()

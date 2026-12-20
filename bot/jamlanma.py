"""«Fakultetlar jamlanmasi 2026-2027» faylidan 25/50/75/100 % to'lov holati (universitet bo'yicha).

Manba: shu faylning «Baza» varag'i. U yerda har bir talaba uchun «T% gacha to'lanishi kerak» summalari va
«Hisobga olinadi (1/0)» belgisi (faqat «O‘qimoqda» va 2026-2027 shartnomasi > 0) tayyor hisoblangan.
Hisob «Umumiy ma'lumot» varag'idagi formulalar bilan bir xil:
  talabalar = COUNTIFS(Q=1), shartnoma = SUMIFS(F), to'langan = SUMIFS(I),
  T% ga yetmaganlar = COUNTIFS(Q=1; «T% gacha» > 0), kerakli summa = SUMIFS(«T% gacha»), to'laganlar = jami − yetmaganlar.
Varaqdagi B3 tanlovi (foiz) ishlatilmaydi — bot to'rttala foizni bir vaqtda hisoblaydi.
"""
import asyncio
import datetime as dt
import io
import time
from collections import OrderedDict

import config

THRESHOLDS = (25, 50, 75, 100)
SOURCE_LABEL = ("UniContract sayti bazasi" if config.SITE_MODE
                else "«Fakultetlar jamlanmasi 2026-2027», Baza varag'i")
# «O'qimoqda» statusining turli yozilishi (HEMIS / sayt)
STUDYING = {"oqimoqda", "tahsil olmoqda", "обучается", "ўқимоқда", "укимокда"}
SHEET = "Baza"
FIELDS = {
    "faculty": ["fakultet"],
    "form": ["talim_shakli"],
    "course": ["kurs"],
    "contract": ["2026_2027_shartnoma"],
    "paid": ["2026_2027_uchun_tolangan"],
    "need25": ["25_gacha_tolanishi_kerak"],
    "need50": ["50_gacha_tolanishi_kerak"],
    "need75": ["75_gacha_tolanishi_kerak"],
    "need100": ["100_gacha_tolanishi_kerak"],
    "counted": ["hisobga_olinadi_1_0", "hisobga_olinadi"],
}
GROUPS = (("faculty", "Fakultetlar kesimida", "Fakultet"),
          ("course", "Kurslar kesimida", "Kurs"),
          ("form", "Ta'lim shakllari kesimida", "Ta'lim shakli"))


def parse_baza(header, cols):
    """-> faqat «Hisobga olinadi = 1» qatorlar: [{faculty, form, course, contract, paid, need25..need100}]"""
    from sheets_sync import map_header, num
    idx = map_header(header, FIELDS)
    missing = [k for k in FIELDS if k not in idx]
    if missing:
        raise ValueError("«Baza» varag'ida ustun topilmadi: " + ", ".join(missing))
    n = max((len(v) for v in cols.values()), default=0)
    get = lambda k, r: (cols.get(idx[k], [])[r] if r < len(cols.get(idx[k], [])) else None)
    out = []
    for r in range(n):
        if num(get("counted", r)) != 1:
            continue
        row = {k: (str(get(k, r) or "").strip() or "—") for k in ("faculty", "form", "course")}
        for k in ("contract", "paid", "need25", "need50", "need75", "need100"):
            row[k] = num(get(k, r))
        out.append(row)
    return out


def aggregate(rows, key, t):
    """{guruh: {n, contract, paid, pct, reached, reached_share, debtors, need}} + JAMI (oxirida)."""
    g = OrderedDict()
    for r in sorted(rows, key=lambda r: (r[key] == "—", r[key])):
        a = g.setdefault(r[key], {"n": 0, "contract": 0.0, "paid": 0.0, "debtors": 0, "need": 0.0})
        a["n"] += 1
        a["contract"] += r["contract"]
        a["paid"] += r["paid"]
        if r[f"need{t}"] > 0:
            a["debtors"] += 1
            a["need"] += r[f"need{t}"]
    tot = {"n": 0, "contract": 0.0, "paid": 0.0, "debtors": 0, "need": 0.0}
    for a in g.values():
        for k in tot:
            tot[k] += a[k]
    g["JAMI"] = tot
    for a in g.values():
        a["pct"] = a["paid"] / a["contract"] * 100 if a["contract"] else 0.0
        a["reached"] = a["n"] - a["debtors"]
        a["share"] = a["reached"] / a["n"] * 100 if a["n"] else 0.0
    return g


def fmt(x):
    return f"{x:,.0f}".replace(",", " ")


def pct1(x):
    return f"{x:.1f}%".replace(".", ",")


def overview_text(rows, stamp):
    tot = {t: aggregate(rows, "faculty", t)["JAMI"] for t in THRESHOLDS}
    a = tot[25]
    lines = ["📋 <b>2026-2027 o'quv yili — to'lov foizi bo'yicha holat</b>",
             f"<i>Manba: {SOURCE_LABEL} (faqat «O‘qimoqda» talabalar)</i>\n",
             f"👥 Talabalar: <b>{fmt(a['n'])}</b>",
             f"📄 Shartnoma: <b>{fmt(a['contract'])} so'm</b>",
             f"💳 To'langan: <b>{fmt(a['paid'])} so'm</b> ({pct1(a['pct'])})\n"]
    for t in THRESHOLDS:
        x = tot[t]
        lines.append(f"<b>{t}%</b>: to'laganlar {fmt(x['reached'])} ({pct1(x['share'])}) · to'lamaganlar "
                     f"<b>{fmt(x['debtors'])}</b> · kerak <b>{fmt(x['need'])}</b> so'm")
    lines.append(f"\n🕒 <i>Ma'lumot olingan: {stamp}</i>\nFoizni tanlang — fakultetlar, kurslar va ta'lim shakllari kesimida:")
    return "\n".join(lines)


def threshold_text(rows, t):
    g = aggregate(rows, "faculty", t)
    lines = [f"📋 <b>{t}% to'lov holati — fakultetlar kesimida</b> (2026-2027)\n"]
    for name, a in g.items():
        b = "<b>" if name == "JAMI" else ""
        e = "</b>" if b else ""
        lines.append(f"{b}{name}{e}: {fmt(a['n'])} talaba, to'langan {pct1(a['pct'])}; "
                     f"{t}% to'laganlar {fmt(a['reached'])} ({pct1(a['share'])}), "
                     f"to'lamaganlar {b}{fmt(a['debtors'])}{e}, kerak {b}{fmt(a['need'])}{e} so'm")
    return "\n".join(lines)


def table(rows, key, t):
    g = aggregate(rows, key, t)
    return [[name, a["n"], a["contract"], a["paid"], a["pct"] / 100, a["reached"], a["share"] / 100,
             a["debtors"], a["need"]] for name, a in g.items()]


def headers(first, t):
    return [first, "Talabalar soni", "2026-2027 shartnoma summasi", "To'langan", "To'lov foizi",
            f"{t}% to'laganlar soni", f"{t}% to'laganlar ulushi", f"{t}% to'lamaganlar soni",
            f"{t}% gacha to'lanishi kerak summa"]


def build_excel(rows, t, stamp):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws = wb.active
    ws.title = f"{t}%"
    hf, hfill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1B4134")
    thin = Side(style="thin", color="BFBFBF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    ws["A1"] = f"2026-2027 O'QUV YILI — {t}% TO'LOV HOLATI (faqat «O‘qimoqda» statusdagi talabalar)"
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"] = f"Manba: {SOURCE_LABEL}. Olingan: {stamp}"
    ws["A2"].font = Font(italic=True, size=9)
    r = 4
    for key, title, first in GROUPS:
        ws.cell(row=r, column=1, value=f"{GROUPS.index((key, title, first)) + 1}. {title.upper()}").font = Font(bold=True)
        r += 1
        for c, h in enumerate(headers(first, t), 1):
            cell = ws.cell(row=r, column=c, value=h)
            cell.font, cell.fill, cell.border = hf, hfill, border
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.row_dimensions[r].height = 42
        r += 1
        for row in table(rows, key, t):
            for c, v in enumerate(row, 1):
                cell = ws.cell(row=r, column=c, value=v)
                cell.border = border
                cell.number_format = "0.0%" if c in (5, 7) else "#,##0"
                if row[0] == "JAMI":
                    cell.font = Font(bold=True)
            r += 1
        r += 1
    for c, w in enumerate([42, 12, 22, 20, 11, 14, 14, 14, 24], 1):
        ws.column_dimensions[get_column_letter(c)].width = w
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_pdf(rows, t, stamp):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from kontrakt.reports.fonts import register_fonts
    reg, bold = register_fonts()
    green, grey = colors.HexColor("#1B4134"), colors.HexColor("#BFBFBF")
    st_t = ParagraphStyle("t", fontName=bold, fontSize=13, leading=16, textColor=green)
    st_s = ParagraphStyle("s", fontName=reg, fontSize=8, leading=10, textColor=colors.HexColor("#555555"))
    st_h2 = ParagraphStyle("h", fontName=bold, fontSize=10.5, leading=13, spaceBefore=6, spaceAfter=3, textColor=green)
    st_hd = ParagraphStyle("hd", fontName=bold, fontSize=7.5, leading=9, alignment=1, textColor=colors.white)
    st_c = ParagraphStyle("c", fontName=reg, fontSize=7.5, leading=9)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=10 * mm, rightMargin=10 * mm,
                            topMargin=10 * mm, bottomMargin=10 * mm, title=f"{t}% to'lov holati 2026-2027")
    story = [Paragraph(f"2026-2027 o'quv yili — {t}% to'lov holati (faqat «O‘qimoqda» talabalar)", st_t),
             Paragraph(f"Manba: {SOURCE_LABEL}. Olingan: {stamp}. "
                       f"«{t}% to'laganlar» — shartnomaning kamida {t}% ini to'laganlar; «{t}% gacha to'lanishi kerak» — "
                       f"to'lamaganlar shu foizga yetishi uchun to'lashi kerak bo'lgan summa.", st_s), Spacer(1, 3 * mm)]
    widths = [70, 20, 34, 30, 17, 22, 22, 24, 34]
    for i, (key, title, first) in enumerate(GROUPS, 1):
        story.append(Paragraph(f"{i}. {title}", st_h2))
        data = [[Paragraph(h, st_hd) for h in headers(first, t)]]
        for row in table(rows, key, t):
            data.append([Paragraph(str(row[0]), st_c), fmt(row[1]), fmt(row[2]), fmt(row[3]), pct1(row[4] * 100),
                         fmt(row[5]), pct1(row[6] * 100), fmt(row[7]), fmt(row[8])])
        tb = Table(data, colWidths=[w * mm for w in widths], repeatRows=1)
        tb.setStyle(TableStyle([("FONT", (0, 1), (-1, -1), reg, 7.5), ("FONT", (0, -1), (-1, -1), bold, 7.5),
                                ("BACKGROUND", (0, 0), (-1, 0), green), ("GRID", (0, 0), (-1, -1), 0.3, grey),
                                ("ALIGN", (1, 1), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#E5EFEA")),
                                ("TEXTCOLOR", (8, 1), (8, -1), colors.HexColor("#B00020"))]))
        story.append(tb)
    doc.build(story)
    return buf.getvalue()


# ---------------- Google'dan o'qish (keshlangan) ----------------
_cache = {"t": 0.0, "rows": None, "stamp": ""}
_lock = asyncio.Lock()


def _find_sheet_id(client):
    if config.JAMLANMA_SHEET_ID:
        return config.JAMLANMA_SHEET_ID
    for sid, title in client.list_folder(config.GSHEETS_FOLDER_ID):
        if "jamlanma" in title.lower() and not any(w in title.lower() for w in ("namuna", "zaxira", "копия")):
            return sid
    raise LookupError("«Fakultetlar jamlanmasi» fayli papkada topilmadi")


def _fetch(client):
    from sheets_sync import map_header
    sid = _find_sheet_id(client)
    header = client.header(sid, SHEET)
    idx = map_header(header, FIELDS)
    return parse_baza(header, client.columns(sid, SHEET, idx.values()))


def _studying(status):
    import re
    s = re.sub(r"[\'`‘’ʻʼ]", "", str(status or "")).strip().lower()
    return not s or s in STUDYING


def rows_from_db(db, year=None):
    """Bot bazasidan (sayt rejimi) «Baza» varag'i bilan bir xil qatorlar: faqat «O'qimoqda» va
    joriy yil shartnomasi > 0. «T% gacha to'lanishi kerak» = max(0, ⌈shartnoma × T%⌉ − to'langan)."""
    import math
    year = year or config.ACADEMIC_YEAR
    forms = {r["jshshir"]: r["edu_form"] for r in db.all("SELECT jshshir, edu_form FROM students")}
    out = []
    for r in db.scope_rows("all", None, year):
        if r["contract"] <= 0 or not _studying(r["status"]):
            continue
        row = {"faculty": r["faculty_name"] or "—", "form": forms.get(r["jshshir"]) or "—",
               "course": str(r["course"]) if r["course"] else "—",
               "contract": float(r["contract"]), "paid": float(r["paid"])}
        for t in THRESHOLDS:
            row[f"need{t}"] = float(max(0, math.ceil(r["contract"] * t / 100) - r["paid"]))
        out.append(row)
    return out


async def load(db=None):
    """-> (qatorlar, olingan vaqt). 10 daqiqa keshlanadi (sayt rejimida — har safar bot bazasidan)."""
    if config.SITE_MODE and db is not None:
        rows = await asyncio.to_thread(rows_from_db, db)
        return rows, db.get_meta("last_sync") or dt.datetime.now().strftime("%d.%m.%Y %H:%M")
    async with _lock:
        if _cache["rows"] is not None and time.monotonic() - _cache["t"] < config.SUMMARY_PDF_CACHE_MIN * 60:
            return _cache["rows"], _cache["stamp"]
        from sheets_sync import get_client
        client = await get_client()
        rows = await asyncio.to_thread(_fetch, client)
        _cache.update(t=time.monotonic(), rows=rows, stamp=dt.datetime.now().strftime("%d.%m.%Y %H:%M"))
        return rows, _cache["stamp"]

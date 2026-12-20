"""Talabaning to'lov-kontrakt bo'yicha ma'lumotnomasi (PDF): shartnomalar, to'lovlar (maqsadi bilan) va qarzdorlik.

Hisob boshqa hisobotlar bilan bir xil: qarzdorlik = barcha yillar shartnomalari − kontrakt to'lovlari;
joriy o'quv yili bo'yicha to'lovlar avval o'tgan yillar qarzini yopadi.
"""
import datetime as dt
import io
import math
import os
import re

import config
from debt_report import _register_fonts

HERE = os.path.dirname(os.path.abspath(__file__))


def fmt(x):
    return f"{x:,.0f}".replace(",", " ")


def ddmmyyyy(iso):
    return f"{iso[8:10]}.{iso[5:7]}.{iso[:4]}" if iso and len(iso) >= 10 and iso[4] == "-" else (iso or "")


def looks_like_jshshir(x):
    """JSHSHIR: 1-raqam 1–6 (jins/asr), 2–7-raqamlar tug'ilgan sana KKOOYY. Byudjet kodlari (3412311…) o'tmaydi."""
    try:
        return x[0] in "123456" and 1 <= int(x[1:3]) <= 31 and 1 <= int(x[3:5]) <= 12
    except ValueError:
        return False


def other_ids(purpose, j):
    """To'lov maqsadida boshqa JSHSHIR yozilgan bo'lsa, ularni qaytaradi (xato bog'langan to'lov belgisi)."""
    ids = {x for x in re.findall(r"(?<!\d)\d{14}(?!\d)", purpose or "") if looks_like_jshshir(x)}
    return sorted(ids - {j}) if ids and j not in ids else []


def contract_year(number):
    """B341 + YY + tartib raqam: B34125117684/K -> '2025-2026'."""
    m = re.match(r"[BM]341(\d{2})", number or "")
    return f"20{m.group(1)}-20{int(m.group(1)) + 1:02d}" if m else None


def esc_xml(t):
    return (t or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def figures(db, j):
    """Hisob ko'rsatkichlari (talaba bo'limidagi «Hisob holati» bilan bir xil)."""
    s = db.student(j)
    cs = db.contracts_of(j)
    paid = db.conn.execute("SELECT COALESCE(SUM(amount),0) FROM payments WHERE jshshir=? "
                           "AND COALESCE(kind,'kontrakt')='kontrakt'", (j,)).fetchone()[0]
    total = sum(c["amount"] for c in cs)
    diff = total - paid
    y = config.ACADEMIC_YEAR
    cur = sum(c["amount"] for c in cs if c["academic_year"] == y)
    from db import year_split
    cur_paid, left, prior = year_split(s, cur, diff)
    return {"student": s, "contracts": cs, "total": total, "paid": paid, "diff": diff,
            "year": y, "cur": cur, "cur_paid": cur_paid, "cur_left": left, "prior": prior,
            "credit_c": (s or {}).get("credit_contract") or 0, "credit_p": (s or {}).get("credit_paid") or 0}


def build(db, j):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, LongTable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    reg, bold = _register_fonts()
    f = figures(db, j)
    s = f["student"]
    if not s:
        raise LookupError("Talaba topilmadi")
    pays = list(reversed(db.payments_of(j, 5000)))          # eskidan yangiga
    stamp = db.get_meta("last_sync") if config.SHEETS_MODE else None
    now = dt.datetime.now().strftime("%d.%m.%Y %H:%M")

    blue, grey, red, green = (colors.HexColor("#1B4134"), colors.HexColor("#BFBFBF"),
                              colors.HexColor("#B00020"), colors.HexColor("#1E7B34"))
    st = lambda name, **kw: ParagraphStyle(name, fontName=kw.pop("font", reg), **kw)
    p_title = st("t", font=bold, fontSize=13, leading=16, textColor=blue)
    p_uni = st("u", font=bold, fontSize=10, leading=12, textColor=blue)
    p_sub = st("s", fontSize=8, leading=10, textColor=colors.HexColor("#555555"))
    p_h = st("h", font=bold, fontSize=10.5, leading=13, spaceBefore=8, spaceAfter=4, textColor=blue)
    p_c = st("c", fontSize=7.5, leading=9)
    p_cb = st("cb", font=bold, fontSize=7.5, leading=9)
    p_head = st("hd", font=bold, fontSize=7.5, leading=9, textColor=colors.white, alignment=1)
    p_note = st("n", fontSize=7, leading=9, textColor=colors.HexColor("#666666"))

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=12 * mm,
                            bottomMargin=14 * mm, title=f"Ma'lumotnoma — {s['full_name']}", author="UrDU Kontrakt bot")

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont(reg, 7)
        canvas.setFillColor(colors.HexColor("#777777"))
        canvas.drawString(14 * mm, 7 * mm, f"{s['full_name']} · JSHSHIR {j} · shakllantirildi {now}")
        canvas.drawRightString(A4[0] - 14 * mm, 7 * mm, f"{d.page}-bet")
        canvas.restoreState()

    story = []
    # --- sarlavha (logotip + nom) ---
    logo = os.path.join(HERE, "logo", "emblem_green.png")
    head_txt = [Paragraph("URGANCH DAVLAT UNIVERSITETI", p_uni),
                Paragraph("To'lov-kontrakt bo'yicha ma'lumotnoma", p_title),
                Paragraph(f"Sana: {now}" + (f" · Ma'lumot holati: {stamp}" if stamp else ""), p_sub)]
    if os.path.exists(logo):
        ht = Table([[Image(logo, width=16 * mm, height=16 * mm), head_txt]], colWidths=[20 * mm, None])
        ht.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        story.append(ht)
    else:
        story += head_txt
    story.append(Spacer(1, 3 * mm))

    def kv_table(rows, widths=(62 * mm, None)):
        t = Table([[Paragraph(k, p_cb), v if not isinstance(v, str) else Paragraph(v, p_c)] for k, v in rows],
                  colWidths=list(widths))
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, grey), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                               ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF3F0")),
                               ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]))
        return t

    # --- talaba ---
    story.append(Paragraph("Talaba ma'lumotlari", p_h))
    info = [("F.I.Sh", s["full_name"]), ("JSHSHIR", j)]
    if s.get("hemis_id"):
        info.append(("Talaba ID (HEMIS)", s["hemis_id"]))
    info += [("Fakultet", s.get("faculty_name") or "—"),
             ("Guruh, kurs", f"{s.get('group_name') or '—'}, {s.get('course') or '—'}-kurs")]
    if s.get("edu_form"):
        info.append(("Ta'lim shakli", s["edu_form"]))
    if s.get("status"):
        info.append(("Talaba statusi", s["status"]))
    if s.get("tutor_name"):
        info.append(("Tyutor", s["tutor_name"]))
    story.append(kv_table(info))

    # --- hisob holati ---
    story.append(Paragraph("Hisob holati", p_h))
    color = lambda x: "#B00020" if x > 0.5 else "#1E7B34"
    def money_p(x, strong=False, col=None):
        txt = f"{fmt(x)} so'm"
        if col:
            txt = f"<font color='{col}'>{txt}</font>"
        return Paragraph(f"<b>{txt}</b>" if strong else txt, p_c)
    rows = []
    if f["cur"] > 0:
        pct = math.floor(f["cur_paid"] / f["cur"] * 1000 + 1e-9) / 10
        rows += [(f"{f['year']} o'quv yili shartnomasi", money_p(f["cur"])),
                 (f"{f['year']} uchun to'langan", Paragraph(f"{fmt(f['cur_paid'])} so'm ({pct:.1f}%)", p_c)),
                 (f"{f['year']} bo'yicha qolgan qarz", money_p(f["cur_left"], True, color(f["cur_left"])))]
        if f["prior"] > 0.5:
            rows.append(("O'tgan yillar qarzi", money_p(f["prior"], True, "#B00020")))
    rows += [("Jami shartnoma (barcha yillar)", money_p(f["total"])),
             ("Jami kontrakt to'lovi", money_p(f["paid"]))]
    if f["diff"] > 0.5:
        rows.append(("Jami qarzdorlik", money_p(f["diff"], True, "#B00020")))
    elif f["diff"] < -0.5:
        rows.append(("Ortiqcha to'lov (haqdorlik)", money_p(-f["diff"], True, "#1E7B34")))
    else:
        rows.append(("Jami qarzdorlik", Paragraph("<b><font color='#1E7B34'>Yo'q — to'liq to'langan</font></b>", p_c)))
    if f["credit_c"] or f["credit_p"]:
        rows.append(("Ta'lim krediti", Paragraph(f"shartnoma {fmt(f['credit_c'])}, to'langan {fmt(f['credit_p'])}, "
                                                 f"qoldiq {fmt(f['credit_c'] - f['credit_p'])} so'm", p_c)))
    story.append(kv_table(rows))

    # --- shartnomalar ---
    story.append(Paragraph("Shartnomalar", p_h))
    data = [[Paragraph(h, p_head) for h in ("O'quv yili", "Shartnoma raqami", "Sana", "Turi", "Summa, so'm")]]
    from_pays = {}
    for p in pays:  # talabaning o'z to'lovlari maqsadidagi shartnoma raqamlari (boshqa JSHSHIR yozilganlari emas)
        y = contract_year(p.get("contract_no"))
        if y and not other_ids(p.get("purpose"), j):
            from_pays.setdefault(y, []).append(p["contract_no"])
    derived = False
    for c in f["contracts"]:
        number = c["number"] if c["number"] != "—" else ""
        if not number and from_pays.get(c["academic_year"]):
            number = ", ".join(dict.fromkeys(from_pays[c["academic_year"]])) + " *"
            derived = True
        data.append([c["academic_year"], Paragraph(number or "—", p_c),
                     ddmmyyyy(c["contract_date"]), Paragraph(c["kind"] or "—", p_c), fmt(c["amount"])])
    data.append(["", "", "", Paragraph("<b>Jami</b>", p_c), fmt(f["total"])])
    t = Table(data, colWidths=[22 * mm, 56 * mm, 22 * mm, 48 * mm, 34 * mm], repeatRows=1)
    t.setStyle(TableStyle([("FONT", (0, 1), (-1, -1), reg, 7.5), ("FONT", (0, -1), (-1, -1), bold, 7.5),
                           ("BACKGROUND", (0, 0), (-1, 0), blue), ("GRID", (0, 0), (-1, -1), 0.3, grey),
                           ("ALIGN", (-1, 1), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                           ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#EEF3F0"))]))
    story.append(t)
    if derived:
        story.append(Paragraph("* shartnoma raqami talabaning to'lovlari maqsadidan aniqlangan.", p_note))

    # --- to'lovlar ---
    story.append(Paragraph(f"To'lovlar ({len(pays)} ta)", p_h))
    if not pays:
        story.append(Paragraph("To'lovlar topilmadi.", p_c))
    else:
        flagged = []
        data = [[Paragraph(h, p_head) for h in ("№", "Sana", "Summa, so'm", "To'lov tizimi", "Shartnoma",
                                                 "To'lov maqsadi")]]
        for n, p in enumerate(pays, 1):
            kind = {"kredit": " (kredit)", "boshqa": " (boshqa)"}.get(p.get("kind"), "")
            purpose = esc_xml(p.get("purpose") or p.get("note") or "")
            others = other_ids(p.get("purpose"), j)
            if others:
                flagged.append(n)
                purpose = (f"<font color='#B00020'><b>⚠ Maqsadda boshqa JSHSHIR: {', '.join(others)}.</b></font> "
                           + purpose)
            data.append([str(n), "—" if p.get("doc_number") == "davr-boshi" else ddmmyyyy(p["pay_date"]), fmt(p["amount"]),
                         Paragraph((p.get("system") or "—") + kind, p_c),
                         Paragraph(p.get("contract_no") or "—", p_c), Paragraph(purpose or "—", p_c)])
        kontrakt = sum(p["amount"] for p in pays if (p.get("kind") or "kontrakt") == "kontrakt")
        data.append(["", Paragraph("<b>Jami</b>", p_c), fmt(kontrakt), Paragraph("kontrakt to'lovlari", p_c), "", ""])
        t = LongTable(data, colWidths=[8 * mm, 18 * mm, 21 * mm, 19 * mm, 30 * mm, None], repeatRows=1)
        style = [("FONT", (0, 1), (-1, -1), reg, 7.5), ("FONT", (0, -1), (-1, -1), bold, 7.5),
                 ("BACKGROUND", (0, 0), (-1, 0), blue), ("GRID", (0, 0), (-1, -1), 0.3, grey),
                 ("ALIGN", (2, 1), (2, -1), "RIGHT"), ("ALIGN", (0, 1), (0, -1), "CENTER"),
                 ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                 ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#EEF3F0"))]
        for i, p in enumerate(pays, 1):
            if p["amount"] < 0:
                style.append(("TEXTCOLOR", (2, i), (2, i), red))
            if i % 2 == 0:
                style.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#F6F8F7")))
        t.setStyle(TableStyle(style))
        story.append(t)
        if flagged:
            story.append(Spacer(1, 2 * mm))
            story.append(Paragraph(
                f"<font color='#B00020'><b>⚠ Diqqat:</b></font> {', '.join(map(str, flagged))}-to'lov(lar) maqsadida "
                "boshqa shaxsning JSHSHIR raqami ko'rsatilgan. Bu to'lov boshqa talaba nomidan yoki uning uchun "
                "qilingan bo'lishi mumkin — fakultet buxgalteriyasida aniqlashtiring.", p_c))

    story += [Spacer(1, 5 * mm), Paragraph(
        "Ma'lumotnoma fakultet buxgalteriyasi ma'lumotlari asosida «UrDU Kontrakt» Telegram boti tomonidan "
        "avtomatik shakllantirildi. Qarzdorlik barcha o'quv yillari shartnomalari va kontrakt to'lovlari bo'yicha "
        "hisoblangan; to'lovlar avval o'tgan yillar qarzini yopadi. Rasmiy hujjat sifatida foydalanish uchun "
        "fakultet buxgalteriyasi tasdig'i talab etiladi.", p_note)]
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    safe = "".join(ch for ch in s["full_name"] if ch.isalnum() or ch in " -_'‘’").strip() or j
    return f"{safe} - ma'lumotnoma - {dt.date.today().strftime('%d.%m.%Y')}.pdf", buf.getvalue()

"""DATA_SOURCE=site: bot sayt bazasidan o'qiydi (python -m pytest bot/tests)."""
import json
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "bot"))
sys.path.insert(0, str(ROOT / "web"))

from app import calc  # noqa: E402
from app import db as site_db  # noqa: E402

import jamlanma  # noqa: E402
import site_sync  # noqa: E402
from db import DB  # noqa: E402

A, B, C, D = "11111111111111", "22222222222222", "33333333333333", "44444444444444"


def make_site(path):
    site_db.init(path)
    con = sqlite3.connect(path)
    st = [(A, "Aliyev Ali", "Tarix va huquq fakulteti", "TH-1", 2, "Kunduzgi", "Tahsil olmoqda"),
          (B, "Boboyev Bobur", "Tarix va huquq fakulteti", "TH-1", 2, "Sirtqi", "Tahsil olmoqda"),
          (C, "Choriyev Chori", "Filologiya", "FL-1", 1, "Kunduzgi", "Akademik ta’tilda"),
          ("", "JSHSHIRsiz", "Filologiya", "FL-1", 1, "Kunduzgi", "Tahsil olmoqda")]
    ids = {}
    for pin, name, fac, grp, course, mode, status in st:
        ids[pin] = con.execute("INSERT INTO students(pinfl,name,faculty,grp,course,mode,status) VALUES(?,?,?,?,?,?,?)",
                               (pin, name, fac, grp, course, mode, status)).lastrowid
    y = "2026–2027"
    # A: avvalgi yillar 7 mln, shundan 1 mln qarz qolgan; joriy 10 mln
    con.execute("INSERT INTO contracts(student_id,year,number,date,amount,prior_years,old,credit_contract) "
                "VALUES(?,?,?,?,?,?,?,?)", (ids[A], y, "B12345678/K", "2026-09-05", 10_000_000,
                                            json.dumps([0, 0, 3_000_000, 4_000_000]), 1_000_000, 5_000_000))
    con.execute("INSERT INTO contracts(student_id,year,amount) VALUES(?,?,?)", (ids[B], y, 8_000_000))
    con.execute("INSERT INTO contracts(student_id,year,amount) VALUES(?,?,?)", (ids[C], y, 6_000_000))
    J, O = "Joriy yil", "Avvalgi yil"
    pays = [(A, 4_000_000, "2026-10-01", "Bank", "T1", "Kontrakt to‘lov", "To‘g‘ri", J),
            (A, 500_000, "2026-10-02", "Bank", "T2", "Avvalgi yil qarzdorligi", "Tekshirilmagan", O),
            (A, 9_999_999, "2026-10-03", "Bank", "T3", "Kontrakt to‘lov", "Noto‘g‘ri", J),
            (A, 2_000_000, "2026-10-04", "Billing", "T4", "Kredit", "To‘g‘ri", J),
            (A, -200_000, "2026-10-05", "Bank", "T5", "Kontrakt to‘lov", "To‘g‘ri", J),
            (B, 8_000_000, "2026-11-01", "UzASBO", "T6", "Kontrakt to‘lov", "To‘g‘ri", J),
            (B, 300_000, "2026-11-02", "Boshqa", "T7", "Boshqa", "To‘g‘ri", J)]
    for pin, amount, date, src, txn, kind, status, period in pays:
        con.execute("INSERT INTO payments(student_id,year,amount,date,source,txn,kind,status,period) "
                    "VALUES(?,?,?,?,?,?,?,?,?)", (ids[pin], y, amount, date, src, txn, kind, status, period))
    con.commit()
    con.close()
    return ids


@pytest.fixture
def env(tmp_path):
    site = str(tmp_path / "unicontract.db")
    ids = make_site(site)
    bot = DB(str(tmp_path / "kontrakt.db"))
    # botda avvaldan bor fakultet va dekan o'rinbosari (nomi biroz boshqacha)
    bot.conn.execute("INSERT INTO faculties(name) VALUES('Tarix va huquq')")
    bot.conn.execute("INSERT INTO staff(jshshir,full_name,role,faculty_id) VALUES(?,?,?,1)", (D, "Dekan o'rinbosari", "dean"))
    bot.conn.commit()
    return site, bot, ids


def test_sync_from_site(env):
    site, bot, _ = env
    report, new = site_sync.sync_once(bot, path=site, year_start=2026)
    assert "Sayt bazasidan yangilash" in report and "farq qiladi" not in report, report
    assert "JSHSHIRi yo'q" in report
    assert new == []  # birinchi yangilash — xabar yuborilmaydi
    # mavjud fakultet saqlanadi (xodim biriktirilgan), yangisi qo'shiladi
    fac = {r["name"]: r["id"] for r in bot.all("SELECT * FROM faculties")}
    assert fac["Tarix va huquq fakulteti"] == 1 and "Filologiya" in fac
    rows = {r["jshshir"]: r for r in bot.scope_rows("all", None, "2026-2027")}
    assert set(rows) == {A, B, C}
    # A: jami qarz = 1 mln (avvalgi) + 10 mln − 4 mln − 0,5 mln + 0,2 mln (qaytarish) = 6,7 mln
    assert rows[A]["total_debt"] == 6_700_000
    # joriy yil — saytdagidek (web/app/calc.py): to'langan 3,8 mln, joriy qoldiq 6,2 mln, avvalgi yil qoldig'i 0,5 mln
    assert (rows[A]["contract"], rows[A]["paid"], rows[A]["debt"], rows[A]["prior"]) == \
        (10_000_000, 3_800_000, 6_200_000, 500_000)
    con = sqlite3.connect(site)
    con.row_factory = sqlite3.Row
    sid = con.execute("SELECT id FROM students WHERE pinfl=?", (A,)).fetchone()[0]
    _, _, fig = calc.student_figures(con, sid, "2026–2027")
    assert (fig["curPaid"], fig["balance"], fig["oldBalance"], fig["signedDebt"]) == \
        (rows[A]["paid"], rows[A]["debt"], rows[A]["prior"], rows[A]["total_debt"])
    # B: to'liq to'langan, «Boshqa» kontraktga qo'shilmaydi
    assert rows[B]["total_debt"] == 0 and rows[B]["paid"] == 8_000_000
    sa = bot.one("SELECT * FROM students WHERE jshshir=?", (A,))
    assert sa["credit_contract"] == 5_000_000 and sa["credit_paid"] == 2_000_000 and sa["edu_form"] == "Kunduzgi"
    c = bot.one("SELECT * FROM contracts WHERE jshshir=? AND academic_year='2026-2027'", (A,))
    assert c["number"] == "B12345678/K" and c["contract_date"] == "2026-09-05"
    assert bot.one("SELECT COUNT(*) n FROM payments WHERE jshshir=? AND doc_number LIKE '%T3'", (A,))["n"] == 0


def test_new_payment_notification_and_resync(env):
    site, bot, ids = env
    site_sync.sync_once(bot, path=site, year_start=2026)
    con = sqlite3.connect(site)
    con.execute("INSERT INTO payments(student_id,year,amount,date,source,txn,kind,status) VALUES(?,?,?,?,?,?,?,?)",
                (ids[B], "2026–2027", 700_000, site_db.today(), "Bank", "T9", "Kontrakt to‘lov", "Tekshirilmagan"))
    con.execute("DELETE FROM students WHERE pinfl=?", (C,))
    con.commit()
    con.close()
    _, new = site_sync.sync_once(bot, path=site, year_start=2026)
    assert [(j, a) for j, a, _, _ in new] == [(B, 700_000)]
    assert bot.one("SELECT * FROM students WHERE jshshir=?", (C,)) is None
    # takror yangilashda xabar takrorlanmaydi
    assert site_sync.sync_once(bot, path=site, year_start=2026)[1] == []


def test_switch_from_sheets_does_not_spam(env):
    site, bot, _ = env
    bot.set_meta("last_sync", "01.12.2026 10:00")  # avval Sheets rejimida ishlagan
    _, new = site_sync.sync_once(bot, path=site, year_start=2026)
    assert new == []


def test_percent_lists_from_db(env):
    site, bot, _ = env
    site_sync.sync_once(bot, path=site, year_start=2026)
    rows = jamlanma.rows_from_db(bot, "2026-2027")
    assert len(rows) == 2  # C akademik ta'tilda — hisobga olinmaydi
    a = next(r for r in rows if r["paid"] < r["contract"])
    assert a["faculty"] == "Tarix va huquq fakulteti" and a["need25"] == 0 and a["need50"] == 1_200_000
    agg = jamlanma.aggregate(rows, "faculty", 100)["JAMI"]
    assert agg["n"] == 2 and agg["debtors"] == 1


def test_missing_site_db(tmp_path):
    bot = DB(str(tmp_path / "k.db"))
    with pytest.raises(FileNotFoundError):
        site_sync.sync_once(bot, path=str(tmp_path / "yoq.db"), year_start=2026)


def test_opening_balance_not_a_payment(env):
    site, bot, _ = env
    con = sqlite3.connect(site)
    con.execute("UPDATE contracts SET old=old-400000, opening_applied=-400000 WHERE student_id="
                "(SELECT id FROM students WHERE pinfl=?)", (A,))
    con.commit()
    con.close()
    report, _ = site_sync.sync_once(bot, path=site, year_start=2026)
    assert "farq qiladi" not in report, report
    rows = {r["jshshir"]: r for r in bot.scope_rows("all", None, "2026-2027")}
    assert rows[A]["total_debt"] == 6_300_000  # 6,7 mln − 0,4 mln davr boshi
    c = bot.one("SELECT amount FROM contracts WHERE jshshir=? AND academic_year='Davr boshi'", (A,))
    assert c["amount"] == -400000
    # to'lovlar yig'indisiga qo'shilmaydi: avvalgi yillar yozuvi o'zgarmaydi (7 mln − 1 mln)
    p = bot.one("SELECT amount FROM payments WHERE jshshir=? AND doc_number=?", (A, site_sync.OPENING_TX))
    assert p["amount"] == 6_000_000

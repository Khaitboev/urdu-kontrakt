"""Pilot import (Tarix va huquq, Magistratura) fayllarida topilgan holatlar."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config  # noqa: E402
from app.importer import _choice, _date, _ident, norm  # noqa: E402
from tests.test_api import H, setup_admin, upload  # noqa: E402,F401
from tests.test_api import client  # noqa: E402,F401  (fixture)


def test_cyrillic_headers():
    assert norm("Талаба ЖШШИРи") == "talaba jshshiri"
    assert norm("Шартнома суммаси") == "shartnoma summasi"
    assert norm("ЖШШИР") == "jshshir"
    assert norm("Сумма") == "summa"
    assert norm("Тўлов тизими") == "tolov tizimi"
    assert norm("F.I.Sh.") == "fish"


def test_sheets_date_serial():
    assert _date(45658) == "2025-01-01"
    assert _date(46253.0) == "2026-08-19"
    assert _date("46253") == "2026-08-19"
    assert _date("01.09.2026") == "2026-09-01"


def test_ident_and_choices():
    assert _ident(341251101479.0) == "341251101479"
    assert _ident("341251101479.0") == "341251101479"
    assert _ident("H-12") == "H-12"
    assert _choice("UzAsbo", config.PAYMENT_SOURCES, "Boshqa") == "UzASBO"
    assert _choice("Noto'g'ri", config.PAYMENT_STATES, None) == "Noto‘g‘ri"
    assert _choice("", config.PAYMENT_STATES, "Tekshirilmagan") == "Tekshirilmagan"
    assert _choice("nimadir", config.PAYMENT_STATES, None) is None


def test_real_style_import(client):  # noqa: F811
    setup_admin(client)
    r = upload(client, "students", [
        ["F.I.Sh.", "JSHSHIR", "HEMIS ID", "Fakultet", "Guruh"],
        ["Aliyev Ali", "12345678901234", 341251101479.0, "Tarix va huquq", "TH-201"],
    ])
    assert r.json()["created"] == 1
    st = client.get("/api/data").json()["students"][0]
    assert st["hemis"] == "341251101479"
    # Jami varag'i uslubi: summa «2026-2027» ustunida, talaba HEMIS ID bo'yicha
    r = upload(client, "contracts", [["HEMIS ID", "Талаба ЖШШИРи", "2026-2027"], [341251101479.0, "", 9800000]])
    assert r.json()["created"] == 1, r.json()
    # Tushum: kirill sarlavhalar, Sheets sana raqami, apostrofli holat, UzAsbo
    r = upload(client, "payments", [
        ["ЖШШИР", "Сана", "Сумма", "To'lov tizimi", "Tranzaksiya ID", "G'azna sanasi", "Holat"],
        ["12345678901234", 46253, 1000000, "UzAsbo", 777001.0, 46254, "Noto'g'ri"],
    ])
    j = r.json()
    assert j["created"] == 1 and not j["skipped"], j
    p = client.get("/api/data").json()["payments"][0]
    assert (p["date"], p["source"], p["status"], p["transaction"], p["treasuryDate"]) == \
        ("2026-08-19", "UzASBO", "Noto‘g‘ri", "777001", "2026-08-20")


def test_refunds_and_wrong_payments(client):  # noqa: F811
    setup_admin(client)
    upload(client, "students", [["F.I.Sh.", "JSHSHIR", "Fakultet", "Guruh"], ["A", "12345678901234", "Tarix va huquq", "TH-1"]])
    r = upload(client, "payments", [
        ["JSHSHIR", "Sana", "Summa", "Tranzaksiya ID", "Holat"],
        ["12345678901234", "2026-10-01", 5000000, "T1", "To'g'ri"],
        ["12345678901234", "2026-10-02", -1000000, "T2", "To'g'ri"],      # qaytarish
        ["12345678901234", "2026-10-03", 2000000, "T3", "Noto'g'ri"],     # hisobga olinmaydi
        ["12345678901234", "2026-10-04", 0, "T4", ""],                     # nol — o'tkaziladi
    ])
    j = r.json()
    assert j["created"] == 3 and len(j["skipped"]) == 1, j
    from app import db, records
    con = db.connect()
    sid = int(client.get("/api/data").json()["students"][0]["id"])
    assert records.paid_sums(con, sid, config.CURRENT_YEAR) == (4000000, 0)
    # qo'lda manfiy summa ham qabul qilinadi, nol esa yo'q
    base = {"student": sid, "amount": -500000, "date": "2026-11-01", "source": "Bank", "transaction": "R1",
            "period": "Joriy yil", "purpose": "Qaytarish", "kind": "Kontrakt to‘lov", "status": "To‘g‘ri"}
    assert client.post("/api/payments", json=base, headers=H).status_code == 200
    assert client.post("/api/payments", json={**base, "amount": 0, "transaction": "R2"}, headers=H).status_code == 400

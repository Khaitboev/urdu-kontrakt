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

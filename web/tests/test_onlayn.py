"""5-band: HEMIS/Billing'dan avtomatik yuklash (brauzersiz qismlari)."""
import importlib.util
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests.test_api import H, client, setup_admin, xlsx  # noqa: E402,F401

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("yuklash", ROOT / "integrations" / "onlayn" / "yuklash.py")
Y = importlib.util.module_from_spec(spec)
spec.loader.exec_module(Y)
CFG = Y.load_config(ROOT / "integrations" / "onlayn" / "manbalar.json")
SRC = {s["kalit"]: s for s in CFG["manbalar"]}


def test_names_map_to_import_kinds():
    from app import inbox
    now = datetime(2026, 12, 20, 9, 5)
    kinds = {k: inbox.kind_from_name(Y.file_name(s, now)) for k, s in SRC.items()}
    assert kinds == {"billing_tolov": "payments", "billing_shartnoma": "contracts", "hemis_talaba": "students"}
    # qo'lda yuklangan HEMIS va Billing eksportlari nomlari
    for name, kind in [("student-contingent-2026-12-21.xlsx", "students"), ("Talabalar ro'yxati.xlsx", "students"),
                       ("Talaba_kontingenti.xlsx", "students"), ("StudentPayment.xlsx", "payments"),
                       ("Tolov.xlsx", "payments"), ("Shartnomalar (2).xlsx", "contracts")]:
        assert inbox.kind_from_name(name) == kind, name


def test_hemis_source_is_off():
    """Abror (2026-12-21): HEMIS qo'lda eksport; onlayn manba o'chiq, eski holati o'chiriladi."""
    assert [s["kalit"] for s in Y.active_sources(CFG)] == ["billing_tolov", "billing_shartnoma"]
    assert Y.active_sources(CFG, {"hemis_talaba"}) == []
    st = {"sources": {"hemis_talaba": {"needs_login": True}, "billing_tolov": {"last_ok": "x"}}}
    Y.drop_inactive(st, CFG)
    assert list(st["sources"]) == ["billing_tolov"]


def test_urls_and_login_detection(monkeypatch):
    monkeypatch.setenv("UNICONTRACT_YEAR_START", "2026")
    url = Y.build_url(SRC["billing_tolov"]["url"], CFG, datetime(2026, 12, 20))
    assert "f_organizationId=91" in url and "fromDocDate=01.01.2026" in url and "toDocDate=20.12.2026" in url
    assert "eduYearId=6" in Y.build_url(SRC["billing_shartnoma"]["url"], CFG)
    assert not Y.is_login_url(url, "billing.edu.uz")
    assert Y.is_login_url("https://billing.edu.uz/auth/login", "billing.edu.uz")
    assert Y.is_login_url("https://id.egov.uz/?client_id=x", "hemis.urdu.uz")
    assert not Y.is_login_url("https://hemis.urdu.uz/student/student-contingent?download=1", "hemis.urdu.uz")


def test_payments_button_is_print_icon():
    """Billing to'lovlar: Excel fayl «chop etish» ikonkasidan (uil-print) keladi, uil-edit — ustunlar sozlamasi."""
    src = SRC["billing_tolov"]
    assert src["tugma"][0] == "button:has(i.uil-print)"
    assert not any("edit" in t or "ikonka" in t for t in src["tugma"] + src["ikkinchi_tugma"])
    assert src["javob_url"] == "StudentPayment/Download" and src["kutish_daqiqa"] >= 3


def test_payments_at_12_and_18():
    """Abror (2026-12-21): Billing to'lovlari kuniga 2 marta, 12:00 va 18:00 da."""
    src, h = SRC["billing_tolov"], (8, 20)
    assert src["vaqtlar"] == ["12:00", "18:00"]
    st = {"sources": {}}
    assert not Y.is_due(src, st, datetime(2026, 12, 21, 9, 0), h)     # 12:00 gacha hech narsa
    t = datetime(2026, 12, 21, 12, 0)
    assert Y.is_due(src, st, t, h)
    Y.mark(st, src, t, ok="yangi fayl")
    assert not Y.is_due(src, st, datetime(2026, 12, 21, 15, 0), h)
    assert Y.is_due(src, st, datetime(2026, 12, 21, 18, 1), h)
    Y.mark(st, src, datetime(2026, 12, 21, 18, 1), ok="yangi fayl")
    assert not Y.is_due(src, st, datetime(2026, 12, 21, 23, 0), h)
    assert not Y.is_due(src, st, datetime(2026, 12, 22, 11, 59), h)   # kechagi 18:00 dan keyin ertasi 12:00 gacha
    assert Y.is_due(src, st, datetime(2026, 12, 22, 12, 0), h)
    # 12:00 dagi urinish sessiya tugagani uchun o'xshamadi — qayta kirilgach 2 daqiqada
    Y.mark(st, src, datetime(2026, 12, 22, 12, 0), error="x", needs_login=True)
    assert not Y.is_due(src, st, datetime(2026, 12, 22, 12, 1), h)
    assert Y.is_due(src, st, datetime(2026, 12, 22, 12, 2), h)
    # kompyuter 12:00 da o'chiq edi — yoqilganda (13:30) yuklaydi
    st = {"sources": {}}
    assert Y.is_due(src, st, datetime(2026, 12, 22, 13, 30), h)


def test_schedule():
    src, now = SRC["billing_shartnoma"], datetime(2026, 12, 20, 10, 0)
    st = {"sources": {}}
    assert Y.is_due(src, st, now, (8, 20))
    Y.mark(st, src, now - timedelta(minutes=10), ok="yangi fayl")
    assert not Y.is_due(src, st, now, (8, 20))
    assert not Y.is_due(src, st, now + timedelta(minutes=25), (8, 20))
    assert Y.is_due(src, st, now + timedelta(minutes=355), (8, 20))
    assert not Y.is_due(src, st, now.replace(hour=22), (8, 20))   # tunda yuklamaydi
    Y.mark(st, src, now - timedelta(minutes=16), error="tarmoq")   # xatodan keyin 15 daqiqada qayta
    assert Y.is_due(src, st, now, (8, 20))


def test_login_needed_notifies_once():
    """Telegram «qayta kiring» xabari: manba muvaffaqiyatli bo'lguncha bir marta (6 soatda bir eslatma)."""
    src, now, st = SRC["hemis_talaba"], datetime(2026, 12, 20, 10), {"sources": {}}
    assert Y.mark(st, src, now, error="x", needs_login=True) is True
    assert Y.mark(st, src, now + timedelta(minutes=2), error="x", needs_login=True) is False
    # orada boshqa xato bo'lsa ham qayta yuborilmaydi (avval shunday takrorlanardi)
    Y.mark(st, src, now + timedelta(minutes=4), error="tugma topilmadi")
    assert Y.mark(st, src, now + timedelta(minutes=6), error="x", needs_login=True) is False
    # dastur qayta ishga tushsa ham
    Y.reset_login_state(st)
    assert Y.mark(st, src, now + timedelta(minutes=8), error="x", needs_login=True) is False
    assert Y.mark(st, src, now + timedelta(hours=6), error="x", needs_login=True) is True   # eslatma
    Y.mark(st, src, now + timedelta(hours=7), ok="yangi fayl")
    assert Y.mark(st, src, now + timedelta(hours=8), error="x", needs_login=True) is True

def test_deliver_skips_same_file(tmp_path):
    src, st, now = SRC["billing_tolov"], {"sources": {}}, datetime(2026, 12, 20, 10, 0)
    data = xlsx([["a"], [1]])
    assert Y.deliver(data, src, st, tmp_path, now) == "yangi fayl"
    assert Y.deliver(data, src, st, tmp_path, now + timedelta(minutes=30)) == "o‘zgarmagan"
    assert [p.name for p in tmp_path.iterdir()] == ["tolovlar_onlayn_20261220-1000.xlsx"]
    try:
        Y.deliver(b"<html>", src, st, tmp_path, now)
        assert False
    except ValueError:
        pass


def test_site_shows_online_status(client, tmp_path):  # noqa: F811
    from app import db
    setup_admin(client)
    assert client.get("/api/inbox", headers=H).json()["online"] == {}
    st = {"heartbeat": datetime.now().isoformat(timespec="seconds"),
          "sources": {"billing_tolov": {"title": "Billing: to'lovlar", "last_ok": "2026-12-20T10:00:00",
                                        "result": "yangi fayl"},
                      "hemis_talaba": {"title": "HEMIS", "needs_login": True, "error": "Sessiya tugagan"}}}
    (db.db_path().parent / "onlayn_holat.json").write_text(json.dumps(st), encoding="utf-8")
    o = client.get("/api/inbox", headers=H).json()["online"]
    assert o["running"] and o["needsLogin"]
    assert [s["key"] for s in o["sources"]] == ["billing_tolov", "hemis_talaba"]
    st["heartbeat"] = (datetime.now() - timedelta(minutes=30)).isoformat()
    (db.db_path().parent / "onlayn_holat.json").write_text(json.dumps(st), encoding="utf-8")
    assert client.get("/api/inbox", headers=H).json()["online"]["running"] is False


def test_login_retry_is_fast_and_reset_on_start():
    """Qayta kirish kerak bo'lsa, manba o'z oralig'ini (HEMIS — 24 soat) kutmaydi."""
    now = datetime(2026, 12, 21, 10, 0)
    for key in [k for k, v in SRC.items() if not v.get("vaqtlar")]:   # vaqtli manba: test_payments_at_12_and_18
        st = {"sources": {}}
        Y.mark(st, SRC[key], now, error="Sessiya tugagan", needs_login=True)
        assert not Y.is_due(SRC[key], st, now + timedelta(minutes=1), (8, 20))
        assert Y.is_due(SRC[key], st, now + timedelta(minutes=2), (8, 20)), key
    st = {"sources": {}}
    Y.mark(st, SRC["hemis_talaba"], now, ok="yangi fayl")
    Y.mark(st, SRC["billing_shartnoma"], now, error="Sessiya tugagan", needs_login=True)
    Y.reset_login_state(st)
    assert Y.is_due(SRC["billing_shartnoma"], st, now, (8, 20))
    assert not st["sources"]["billing_shartnoma"]["needs_login"]
    assert not Y.is_due(SRC["hemis_talaba"], st, now, (8, 20))   # muvaffaqiyatli manba tegilmaydi

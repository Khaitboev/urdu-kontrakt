"""2-bosqich: kredit, tekshiruv navbati."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config, db, records  # noqa: E402
from tests.test_api import H, client, setup_admin, upload  # noqa: E402,F401


def test_credit_and_other_not_counted(client):  # noqa: F811
    setup_admin(client)
    upload(client, "students", [["F.I.Sh.", "JSHSHIR", "Fakultet", "Guruh"], ["A", "11111111111111", "Tarix va huquq", "TH-1"]])
    r = upload(client, "contracts", [["JSHSHIR", "2026-2027", "Kredit shartnoma"], ["11111111111111", 9800000, 4900000]])
    assert r.json()["created"] == 1
    r = upload(client, "payments", [
        ["JSHSHIR", "Sana", "Summa", "Tranzaksiya ID", "To'lov shakli"],
        ["11111111111111", "2026-10-01", 3000000, "T1", "Kontrakt"],
        ["11111111111111", "2026-10-02", 2000000, "T2", "Kredit"],
        ["11111111111111", "2026-10-03", 100000, "T3", "Boshqa"],
    ])
    assert r.json()["created"] == 3
    d = client.get("/api/data").json()
    assert sorted(p["kind"] for p in d["payments"]) == ["Boshqa", "Kontrakt to‘lov", "Kredit"]
    assert d["contracts"][0]["creditContract"] == 4900000
    sid = int(d["students"][0]["id"])
    assert records.paid_sums(db.connect(), sid, config.CURRENT_YEAR) == (3000000, 0)


def test_check_queue(client):  # noqa: F811
    setup_admin(client)
    upload(client, "students", [["F.I.Sh.", "JSHSHIR", "Fakultet", "Guruh"], ["A", "11111111111111", "Tarix va huquq", "TH-1"]])
    upload(client, "payments", [["JSHSHIR", "Sana", "Summa", "Tranzaksiya ID"],
                                ["11111111111111", "2026-10-01", 100, "T1"], ["11111111111111", "2026-10-02", 200, "T2"]])
    ps = client.get("/api/data").json()["payments"]
    assert {p["status"] for p in ps} == {"Tekshirilmagan"}
    r = client.post("/api/payments/status", json={"ids": [p["id"] for p in ps], "status": "To‘g‘ri"}, headers=H)
    assert r.json()["changed"] == 2
    assert {p["status"] for p in client.get("/api/data").json()["payments"]} == {"To‘g‘ri"}
    assert client.get(f"/api/history/p/{ps[0]['id']}").json()[-1]["action"] == "Tekshirildi"
    assert client.post("/api/payments/status", json={"ids": [ps[0]["id"]], "status": "x"}, headers=H).status_code == 400
    # o'qish huquqidagi foydalanuvchi o'zgartira olmaydi
    client.post("/api/users", json={"fullName": "R", "username": "rah1", "password": "rah123456", "role": "rector"}, headers=H)
    client.post("/api/logout", headers=H)
    client.post("/api/login", json={"username": "rah1", "password": "rah123456"}, headers=H)
    assert client.post("/api/payments/status", json={"ids": [ps[0]["id"]], "status": "Noto‘g‘ri"},
                       headers=H).status_code == 403

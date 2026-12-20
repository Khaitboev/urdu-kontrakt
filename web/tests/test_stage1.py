"""1-bosqich: «Summa aniqlanmagan» shartnomalar va «Kutilayotgan to'lovlar»."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests.test_api import H, client, setup_admin, upload  # noqa: E402,F401

FORM = {"date": "2026-09-01", "old": 0, "priorYears": [0, 0, 0, 0], "number": "", "account": "", "fund": "",
        "kind": "", "state": "", "external": "", "agreement": "", "due": "", "dt": 0, "kt": 0, "reference": "",
        "refund": 0, "credit": ""}


def test_undetermined_amount(client):  # noqa: F811
    setup_admin(client)
    upload(client, "students", [["F.I.Sh.", "JSHSHIR", "Fakultet", "Guruh"],
                                ["A", "11111111111111", "Tarix va huquq", "TH-1"],
                                ["B", "22222222222222", "Tarix va huquq", "TH-1"],
                                ["C", "33333333333333", "Tarix va huquq", "TH-1"]])
    r = upload(client, "contracts", [["JSHSHIR", "2026-2027"],
                                     ["11111111111111", 9800000],
                                     ["22222222222222", None],
                                     ["33333333333333", "grant"]])
    j = r.json()
    assert j["created"] == 3 and j["undetermined"] == 2 and not j["skipped"], j
    cs = {c["student"]: c for c in client.get("/api/data").json()["contracts"]}
    notes = sorted(c["amountNote"] for c in cs.values() if c["amount"] == 0)
    assert notes == ["bo‘sh katak", "grant"]
    # qayta import: mavjud summa bo'sh katak bilan o'chirilmaydi
    r = upload(client, "contracts", [["JSHSHIR", "2026-2027"], ["11111111111111", ""]])
    assert len(r.json()["skipped"]) == 1
    # raqamsiz, ShG'Hsiz shartnomaga summani qo'lda kiritish
    c = next(c for c in cs.values() if c["amountNote"] == "grant")
    r = client.put(f"/api/contracts/{c['id']}", json={**FORM, "student": c["student"], "amount": 8400000}, headers=H)
    assert r.status_code == 200, r.text
    c2 = next(x for x in client.get("/api/data").json()["contracts"] if x["id"] == c["id"])
    assert c2["amount"] == 8400000 and c2["amountNote"] == "" and c2["state"] == "Tasdiqlangan"


def test_pending_payments(client):  # noqa: F811
    setup_admin(client)
    rows = [["ЖШШИР", "Сана", "Сумма", "Tranzaksiya ID", "F.I.Sh."],
            ["44444444444444", "2026-10-01", 3000000, "TX-P1", "Yangi talaba"]]
    r = upload(client, "payments", rows)
    assert r.json()["pending"] == 1 and r.json()["created"] == 0
    assert upload(client, "payments", rows).json()["pending"] == 1  # takror yozilmaydi
    p = client.get("/api/pending").json()
    assert len(p) == 1 and p[0]["amount"] == 3000000 and p[0]["name"] == "Yangi talaba"
    assert client.get("/api/data").json()["pendingCount"] == 1
    # talaba importi kutilayotgan to'lovni bog'laydi
    r = upload(client, "students", [["F.I.Sh.", "JSHSHIR", "Fakultet", "Guruh"],
                                    ["Yangi talaba", "44444444444444", "Filologiya", "FL-1"]])
    assert r.json()["matched"] == 1
    d = client.get("/api/data").json()
    assert d["pendingCount"] == 0 and len(d["payments"]) == 1 and d["payments"][0]["transaction"] == "TX-P1"
    hist = client.get(f"/api/history/p/{d['payments'][0]['id']}").json()
    assert hist[0]["action"] == "Kutilayotgan ro‘yxatdan bog‘landi"
    # qo'lda qo'shilgan talaba ham bog'lanadi; keraksizini o'chirish
    upload(client, "payments", [["JSHSHIR", "Sana", "Summa", "Tranzaksiya ID"],
                                ["55555555555555", "2026-10-02", 100, "TX-P2"],
                                ["66666666666666", "2026-10-02", 200, "TX-P3"]])
    r = client.post("/api/students", json={"name": "D", "pinfl": "55555555555555", "faculty": "Filologiya",
                                          "course": 1, "mode": "Kunduzgi", "level": "Bakalavr", "group": "FL-1"},
                    headers=H)
    assert r.json()["matched"] == 1
    left = client.get("/api/pending").json()
    assert [x["transaction"] for x in left] == ["TX-P3"]
    assert client.delete(f"/api/pending/{left[0]['id']}", headers=H).status_code == 200
    assert client.get("/api/pending").json() == []


def test_prior_year_text_does_not_skip_row(client):  # noqa: F811
    setup_admin(client)
    upload(client, "students", [["F.I.Sh.", "JSHSHIR", "Fakultet", "Guruh"],
                                ["D", "66666666666666", "Tarix va huquq", "TH-1"]])
    r = upload(client, "contracts", [["JSHSHIR", "2022-2023", "2023-2024", "2024-2025", "2025-2026", "2026-2027"],
                                     ["66666666666666", 0, 0, "grant", 8140000, 8954000]])
    j = r.json()
    assert j["created"] == 1 and not j["skipped"], j
    c = client.get("/api/data").json()["contracts"][0]
    assert c["amount"] == 8954000 and c["priorYears"] == [0, 0, 0, 8140000]


def test_opening_balance_goes_to_old(client):  # noqa: F811
    setup_admin(client)
    upload(client, "students", [["F.I.Sh.", "JSHSHIR", "Fakultet", "Guruh"],
                                ["E", "77777777777777", "Fizika-matematika", "FM-1"],
                                ["F", "88888888888888", "Intellektual ilmlar", "II-1"]])
    head = ["JSHSHIR", "давр боши", "2025-2026", "2026-2027"]
    upload(client, "contracts", [head, ["77777777777777", 1500000, 8000000, 9000000]])
    upload(client, "contracts", [["JSHSHIR", "Davr boshiga qoldiq", "2025-2026", "2026-2027"],
                                 ["88888888888888", 400000, 8000000, 9000000]])
    cs = {c["student"]: c for c in client.get("/api/data").json()["contracts"]}
    olds = sorted(c["old"] for c in cs.values())
    assert olds == [-400000, 1500000]
    # qayta import ikki marta qo'shmaydi, qiymat o'zgarsa almashtiradi
    upload(client, "contracts", [head, ["77777777777777", 1500000, 8000000, 9000000]])
    r = upload(client, "contracts", [head, ["77777777777777", 1200000, 8000000, 9000000]])
    assert r.json()["updated"] == 1
    c = next(c for c in client.get("/api/data").json()["contracts"] if c["old"] > 0)
    assert c["old"] == 1200000
    # bunday shartnomani qo'lda tahrirlash rad etilmaydi
    r = client.put(f"/api/contracts/{c['id']}", json={**FORM, "student": c["student"], "amount": 9000000,
                                                      "old": c["old"], "priorYears": c["priorYears"]}, headers=H)
    assert r.status_code == 200, r.text

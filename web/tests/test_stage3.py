"""3-bosqich: Excel, PDF ma'lumotnoma, importni qaytarish."""
import io
import sys
from pathlib import Path

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests.test_api import H, client, setup_admin, upload  # noqa: E402,F401

STUD = [["F.I.Sh.", "JSHSHIR", "Fakultet", "Guruh"], ["Aliyev Ali", "11111111111111", "Tarix va huquq", "TH-1"]]


def test_excel_export(client):  # noqa: F811
    setup_admin(client)
    r = client.post("/api/export", json={"name": "qarzdorlar", "rows": [["Talaba", "Summa"], ["A", 9800000], ["=1+1", -5]]},
                    headers=H)
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"]
    ws = load_workbook(io.BytesIO(r.content)).active
    assert ws["B2"].value == 9800000 and ws["A3"].value == "'=1+1" and ws["B3"].value == -5
    assert client.post("/api/export", json={"rows": []}, headers=H).status_code == 400


def test_statement_pdf(client):  # noqa: F811
    setup_admin(client)
    upload(client, "students", STUD)
    upload(client, "contracts", [["JSHSHIR", "2026-2027"], ["11111111111111", 9800000]])
    upload(client, "payments", [["JSHSHIR", "Sana", "Summa", "Tranzaksiya ID"], ["11111111111111", "2026-10-01", 4900000, "T1"]])
    sid = client.get("/api/data").json()["students"][0]["id"]
    r = client.get(f"/api/students/{sid}/statement.pdf")
    assert r.status_code == 200 and r.content[:4] == b"%PDF" and len(r.content) > 5000
    assert client.get("/api/students/9999/statement.pdf").status_code == 404


def test_undo_import(client):  # noqa: F811
    setup_admin(client)
    upload(client, "students", STUD)
    # 2-import: bitta talabani yangilaydi, bittasini qo'shadi
    upload(client, "students", [STUD[0], ["Aliyev Vali", "11111111111111", "Tarix va huquq", "TH-2"],
                                ["Yangi", "22222222222222", "Filologiya", "FL-1"]])
    # 3-import: to'lov (biri kutilayotganga)
    upload(client, "payments", [["JSHSHIR", "Sana", "Summa", "Tranzaksiya ID"],
                                ["22222222222222", "2026-10-01", 100, "T1"], ["33333333333333", "2026-10-01", 200, "T2"]])
    imps = client.get("/api/imports").json()
    assert [i["canUndo"] for i in imps] == [True, False, False]
    assert client.post(f"/api/imports/{imps[1]['id']}/undo", headers=H).status_code == 400  # oxirgisi emas
    assert client.post(f"/api/imports/{imps[0]['id']}/undo", headers=H).status_code == 200
    d = client.get("/api/data").json()
    assert d["payments"] == [] and d["pendingCount"] == 0
    r = client.post(f"/api/imports/{imps[1]['id']}/undo", headers=H)
    assert r.json() == {"deleted": 1, "restored": 1}
    d = client.get("/api/data").json()
    assert [(s["name"], s["group"]) for s in d["students"]] == [("Aliyev Ali", "TH-1")]
    assert client.get("/api/imports").json()[0]["undoneAt"]


def test_undo_restores_matched_pending(client):  # noqa: F811
    setup_admin(client)
    upload(client, "payments", [["JSHSHIR", "Sana", "Summa", "Tranzaksiya ID"], ["11111111111111", "2026-10-01", 100, "T1"]])
    upload(client, "students", STUD)  # kutilayotgan to'lov bog'lanadi
    assert len(client.get("/api/data").json()["payments"]) == 1
    last = client.get("/api/imports").json()[0]
    client.post(f"/api/imports/{last['id']}/undo", headers=H)
    d = client.get("/api/data").json()
    assert d["students"] == [] and d["pendingCount"] == 1  # to'lov yana kutilayotganda

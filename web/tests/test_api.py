import io
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

H = {"X-Requested-With": "UniContract"}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("UNICONTRACT_DB", str(tmp_path / "t.db"))
    from app import main
    with TestClient(main.app) as c:
        yield c


def login(c, user, pw):
    r = c.post("/api/login", json={"username": user, "password": pw}, headers=H)
    assert r.status_code == 200, r.text


def setup_admin(c):
    assert c.get("/api/setup").json()["needed"] is True
    r = c.post("/api/setup", json={"fullName": "Admin", "username": "admin", "password": "parol1234"}, headers=H)
    assert r.status_code == 200, r.text
    assert c.get("/api/setup").json()["needed"] is False


def xlsx(rows):
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def upload(c, kind, rows):
    return c.post(f"/api/import/{kind}", files={"file": ("f.xlsx", xlsx(rows))}, headers=H)


def test_requires_login_and_header(client):
    assert client.get("/api/data").status_code == 401
    assert client.get("/", follow_redirects=False).status_code == 307
    assert client.post("/api/login", json={}).status_code == 403  # X-Requested-With yo'q


def test_full_flow(client):
    setup_admin(client)
    # talabalar importi (HEMIS eksporti uslubida, sarlavha 2-qatorda)
    r = upload(client, "students", [
        ["HEMIS eksporti"],
        ["F.I.Sh.", "JSHSHIR", "HEMIS ID", "Fakultet", "Mutaxassislik", "Kurs", "Ta'lim shakli", "Guruh", "Talaba statusi"],
        ["Aliyev Ali", "12345678901234", "H1", "Iqtisodiyot", "Iqtisodiyot", "2-kurs", "Kunduzgi", "IQ-201", "Tahsil olmoqda"],
        ["Valiyeva Vali", 23456789012345, "H2", "Matematika", "Matematika", 1, "Kunduzgi", "MT-101", "Tahsil olmoqda"],
    ])
    assert r.status_code == 200, r.text
    assert r.json()["created"] == 2
    # qayta import — o'zgarishsiz
    r = upload(client, "students", [
        ["F.I.Sh.", "JSHSHIR", "Fakultet", "Kurs", "Guruh"],
        ["Aliyev Ali", "12345678901234", "Iqtisodiyot", 2, "IQ-201"],
    ])
    assert r.json()["unchanged"] == 1
    # shartnomalar
    r = upload(client, "contracts", [
        ["Shartnoma raqami", "Shartnoma sanasi", "Talaba JSHSHIRi", "Shartnoma summasi", "ShG‘H", "Shartnoma holati"],
        ["26/1", "01.09.2026", "12345678901234", "9 800 000,00", "HR-1", "Tasdiqlangan"],
        ["26/2", "01.09.2026", "99999999999999", 1000, "HR-1", "Tasdiqlangan"],
    ])
    j = r.json()
    assert j["created"] == 1 and len(j["skipped"]) == 1
    # to'lovlar
    r = upload(client, "payments", [
        ["JSHSHIR", "Sana", "Summa", "To‘lov tizimi", "Tranzaksiya ID"],
        ["12345678901234", "2026-10-01", 5000000, "Bank", "TX1"],
        ["12345678901234", "2026-10-02", 1000000, "Bank", "TX1"],  # takror → yangilanadi
    ])
    j = r.json()
    assert j["created"] == 1 and j["updated"] == 1
    # billing DT-KT
    r = upload(client, "billing", [
        ["JSHSHIR", "DT", "KT", "Shartnoma summasi (DT)", "Qaytarilgan summa (DT)", "To‘langan summa (KT)"],
        ["12345678901234", 0, 0, 9800000, 0, 1000000],
    ])
    assert r.json()["updated"] == 1
    d = client.get("/api/data").json()
    assert len(d["students"]) == 2 and len(d["contracts"]) == 1 and len(d["payments"]) == 1
    c = d["contracts"][0]
    assert c["billingDebt"] == 8800000 and c["refPaid"] == 1000000
    sid = c["student"]

    # qo'lda to'lov: kelajak sanasi va takror tranzaksiya rad etiladi
    base = {"student": sid, "amount": 100000, "date": "2026-11-01", "source": "Bank", "transaction": "TX9",
            "period": "Joriy yil", "purpose": "Kontrakt", "kind": "Kontrakt to‘lov", "status": "To‘g‘ri"}
    assert client.post("/api/payments", json={**base, "date": "2999-01-01"}, headers=H).status_code == 400
    assert client.post("/api/payments", json={**base, "transaction": "TX1"}, headers=H).status_code == 400
    r = client.post("/api/payments", json=base, headers=H)
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    r = client.put(f"/api/payments/{pid}", json={**base, "amount": 200000}, headers=H)
    assert r.status_code == 200
    hist = client.get(f"/api/history/p/{pid}").json()
    assert [h["action"] for h in hist] == ["Yaratildi", "Tahrirlandi"]
    assert hist[1]["changes"][0]["field"] == "Summa"

    # tyutor biriktirish: yangi tyutor hisobi yaratiladi
    r = upload(client, "tutors", [["Tyutor", "Guruh"], ["Karimov Karim", "MT-101"]])
    cred = r.json()["credentials"]
    assert len(cred) == 1
    # dekan foydalanuvchisi
    r = client.post("/api/users", json={"fullName": "Dekan", "username": "dekan1", "password": "dekan12345",
                                        "role": "dean", "readFaculties": ["Iqtisodiyot"]}, headers=H)
    assert r.status_code == 200, r.text
    client.post("/api/logout", headers=H)

    login(client, "dekan1", "dekan12345")
    d = client.get("/api/data").json()
    assert [s["faculty"] for s in d["students"]] == ["Iqtisodiyot"]
    assert d["me"]["writeFaculties"] == []
    assert client.post("/api/payments", json=base, headers=H).status_code == 400  # yozish ruxsati yo'q
    assert client.get("/api/users").status_code == 403
    assert upload(client, "students", [["F.I.Sh.", "Fakultet"], ["X", "Y"]]).status_code == 403
    client.post("/api/logout", headers=H)

    login(client, cred[0]["username"], cred[0]["password"])
    d = client.get("/api/data").json()
    assert [s["name"] for s in d["students"]] == ["Valiyeva Vali"]
    assert client.get(f"/api/history/p/{pid}").status_code == 404  # boshqa fakultet to'lovi


def test_accountant_scope_and_contract_form(client):
    setup_admin(client)
    upload(client, "students", [
        ["F.I.Sh.", "JSHSHIR", "Fakultet", "Kurs", "Guruh"],
        ["A", "11111111111111", "Iqtisodiyot", 2, "IQ-201"],
        ["B", "22222222222222", "Matematika", 1, "MT-101"],
    ])
    client.post("/api/users", json={"fullName": "Bux", "username": "bux", "password": "bux123456",
                                    "role": "accountant", "writeFaculties": ["Iqtisodiyot"]}, headers=H)
    client.post("/api/logout", headers=H)
    login(client, "bux", "bux123456")
    d = client.get("/api/data").json()
    assert len(d["students"]) == 2 and d["me"]["writeFaculties"] == ["Iqtisodiyot"]
    ids = {s["faculty"]: s["id"] for s in d["students"]}
    form = {"date": "2026-09-01", "amount": 9000000, "old": 0, "priorYears": [0, 0, 0, 0], "number": "K-1",
            "account": "HR", "fund": "Stipendiyasiz", "kind": "Bazaviy shartnoma", "state": "Tasdiqlangan",
            "external": "Qabul qilindi", "agreement": "Asosiy shartnoma", "due": "", "dt": 0, "kt": 0,
            "reference": "", "refund": 0, "credit": ""}
    assert client.post("/api/contracts", json={**form, "student": ids["Matematika"]}, headers=H).status_code == 400
    r = client.post("/api/contracts", json={**form, "student": ids["Iqtisodiyot"]}, headers=H)
    assert r.status_code == 200, r.text
    # bitta talabaga ikkinchi shartnoma bo'lmaydi
    assert client.post("/api/contracts", json={**form, "student": ids["Iqtisodiyot"], "number": "K-2"},
                       headers=H).status_code == 400
    c = client.get("/api/data").json()["contracts"][0]
    assert c["reference"] == 9000000 and c["billingDebt"] == 9000000
    # formula bilan boshlanuvchi matn rad etiladi
    r = client.put(f"/api/contracts/{c['id']}", json={**form, "student": ids["Iqtisodiyot"], "number": "=HYPERLINK()"},
                   headers=H)
    assert r.status_code == 400


def test_demo_loads(tmp_path, monkeypatch):
    monkeypatch.setenv("UNICONTRACT_DB", str(tmp_path / "d.db"))
    import manage
    manage.demo([])
    from app import db
    con = db.connect()
    assert con.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 13
    assert con.execute("SELECT COUNT(*) FROM contracts").fetchone()[0] == 12

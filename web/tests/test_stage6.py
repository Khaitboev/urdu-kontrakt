"""6-band: kirishlar jurnali, bloklash, yangi o'quv yiliga o'tish."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests.test_api import H, client, login, setup_admin, upload  # noqa: E402,F401


def bad_login(c, user="admin"):
    return c.post("/api/login", json={"username": user, "password": "xato-parol"}, headers=H)


def test_lockout_and_journal(client):  # noqa: F811
    from app import config
    setup_admin(client)
    client.post("/api/logout", headers=H)
    for _ in range(config.LOGIN_MAX_FAILS):
        assert bad_login(client).status_code == 401
    # to'g'ri parol ham endi rad etiladi
    r = client.post("/api/login", json={"username": "ADMIN", "password": "parol1234"}, headers=H)
    assert r.status_code == 429 and "daqiqadan" in r.json()["detail"]
    # boshqa foydalanuvchi bloklanmaydi: zaxira admin yaratib, u orqali blokdan chiqaramiz
    from app import auth, db
    con = db.connect()
    con.execute("INSERT INTO users(username, full_name, password_hash, role, created_at) VALUES "
                "('admin2','Ikkinchi',?,'admin','x')", (auth.hash_password("parol5678"),))
    con.commit()
    login(client, "admin2", "parol5678")
    users = {u["username"]: u for u in client.get("/api/users").json()["users"]}
    assert users["admin"]["lockedMinutes"] > 0 and users["admin2"]["lastLogin"]
    assert client.post(f"/api/users/{users['admin']['id']}/unlock", headers=H).status_code == 200
    client.post("/api/logout", headers=H)
    login(client, "admin", "parol1234")
    events = [e["event"] for e in client.get("/api/logins").json()]
    assert events[:4] == ["ok", "logout", "unlock", "ok"]
    assert events.count("fail") == config.LOGIN_MAX_FAILS and "locked" in events


def test_failures_reset_after_success(client):  # noqa: F811
    from app import config
    setup_admin(client)
    client.post("/api/logout", headers=H)
    for _ in range(config.LOGIN_MAX_FAILS - 1):
        bad_login(client)
    login(client, "admin", "parol1234")
    client.post("/api/logout", headers=H)
    bad_login(client)
    login(client, "admin", "parol1234")  # muvaffaqiyatli kirish hisoblagichni nollaydi


def test_ip_limit(client, monkeypatch):  # noqa: F811
    from app import config
    monkeypatch.setattr(config, "IP_MAX_FAILS", 3)
    setup_admin(client)
    client.post("/api/logout", headers=H)
    for u in ("a", "b", "c"):
        bad_login(client, u)
    r = client.post("/api/login", json={"username": "admin", "password": "parol1234"}, headers=H)
    assert r.status_code == 429


def test_journal_admin_only(client):  # noqa: F811
    setup_admin(client)
    r = client.post("/api/users", json={"fullName": "Tyutor", "username": "tyutor1", "password": "parol1234",
                                        "role": "tutor", "readFaculties": [], "writeFaculties": []}, headers=H)
    assert r.status_code == 200, r.text
    client.post("/api/logout", headers=H)
    login(client, "tyutor1", "parol1234")
    assert client.get("/api/logins").status_code == 403


def test_new_year_keeps_debt(client, tmp_path):  # noqa: F811
    from app import calc, config, db, rollover
    setup_admin(client)
    upload(client, "students", [["F.I.Sh.", "JSHSHIR", "Fakultet", "Guruh"],
                                ["A", "11111111111111", "Tarix", "T-1"], ["B", "22222222222222", "Tarix", "T-1"]])
    upload(client, "contracts", [["JSHSHIR", "2022-2023", "2023-2024", "2024-2025", "2025-2026", "2026-2027",
                                  "Avvalgi yil boshlang‘ich qarzi"],
                                 ["11111111111111", 5000000, 6000000, 7000000, 8000000, 9000000, 1000000],
                                 ["22222222222222", 0, 0, 0, 0, 9000000, 0]])
    upload(client, "payments", [["JSHSHIR", "Sana", "Summa", "Tranzaksiya ID", "Hisob davri"],
                                ["11111111111111", "2026-10-01", 4000000, "T1", "Joriy yil"],
                                ["11111111111111", "2026-10-02", 600000, "T2", "Avvalgi yil"],
                                ["22222222222222", "2026-10-03", 9500000, "T3", "Joriy yil"]])
    con = db.connect()
    before = {}
    for sid, in con.execute("SELECT id FROM students"):
        before[sid] = calc.student_figures(con, sid)[2]["signedDebt"]
    assert sorted(before.values()) == [-500000, 5400000]
    p = rollover.apply(con, "test")
    assert p["contracts"] == 2 and p["debtors"] == 1 and p["debt"] == 5400000 and p["over"] == 500000
    nxt = config.year_label(config.YEAR_START + 1)
    for sid, debt in before.items():
        c, sums, f = calc.student_figures(con, sid, nxt)
        assert f["signedDebt"] == debt and c["amount"] == 0 and c["amount_note"] == rollover.NOTE
    a = con.execute("SELECT c.* FROM contracts c JOIN students s ON s.id=c.student_id "
                    "WHERE s.pinfl='11111111111111' AND c.year=?", (nxt,)).fetchone()
    assert json.loads(a["prior_years"]) == [6000000, 7000000, 8000000, 9000000] and a["old"] == 5400000
    try:
        rollover.apply(con, "test")
        raise AssertionError("ikkinchi marta bajarilmasligi kerak")
    except ValueError:
        pass
    env = tmp_path / ".env"
    env.write_text("# izoh\nUNICONTRACT_YEAR_START=2026\nUNICONTRACT_UNIVERSITY=X\n", encoding="utf-8")
    rollover.set_env(env, "UNICONTRACT_YEAR_START", "2027")
    rollover.set_env(env, "YANGI", "1")
    assert env.read_text(encoding="utf-8") == "# izoh\nUNICONTRACT_YEAR_START=2027\nUNICONTRACT_UNIVERSITY=X\nYANGI=1\n"

"""Boshqaruv buyruqlari (web/ papkasidan ishga tushiriladi).

  python manage.py run                 saytni ishga tushirish (http://127.0.0.1:8000)
  python manage.py run --lan           lokal tarmoqdagi boshqa kompyuterlar ham kira oladi
  python manage.py create-user         yangi foydalanuvchi (masalan, administrator) yaratish
  python manage.py reset-password      foydalanuvchi parolini almashtirish
  python manage.py demo                bo'sh bazaga sun'iy sinov ma'lumotlarini yuklash
  python manage.py backup              bazaning nusxasini data/backup/ ga saqlash
  python manage.py yangi-yil [--tasdiqlash]  yangi o'quv yiliga o'tish (avval faqat ko'rsatadi)
  python manage.py inbox [--hozir]     data/kiruvchi/ papkasidagi fayllarni bir marta import qilish
"""
import getpass
import json
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app import auth, config, db  # noqa: E402
from app.roles import ROLES  # noqa: E402


def run(args):
    import uvicorn
    host = "0.0.0.0" if "--lan" in args else "127.0.0.1"
    port = 8000
    for a in args:
        if a.startswith("--port="):
            port = int(a.split("=", 1)[1])
    db.init()
    print(f"\nUniContract ishga tushdi: http://127.0.0.1:{port}\nTo‘xtatish uchun: Ctrl+C\n")
    uvicorn.run("app.main:app", host=host, port=port, log_level="warning")


def create_user(_args):
    db.init()
    con = db.connect()
    print("Rollar:", ", ".join(f"{k} ({v['name']})" for k, v in ROLES.items()))
    role = input("Rol [admin]: ").strip() or "admin"
    if role not in ROLES:
        sys.exit("Noma’lum rol.")
    username = input("Login: ").strip()
    full = input("F.I.Sh.: ").strip() or username
    pw = getpass.getpass("Parol (kamida 8 belgi): ")
    if len(pw) < 8:
        sys.exit("Parol juda qisqa.")
    try:
        con.execute("INSERT INTO users(username, full_name, password_hash, role, created_at) VALUES (?,?,?,?,?)",
                    (username, full, auth.hash_password(pw), role, db.now_label()))
        con.commit()
    except sqlite3.IntegrityError:
        sys.exit("Bu login band.")
    print("Foydalanuvchi yaratildi.")


def reset_password(_args):
    con = db.connect()
    username = input("Login: ").strip()
    pw = getpass.getpass("Yangi parol (kamida 8 belgi): ")
    if len(pw) < 8:
        sys.exit("Parol juda qisqa.")
    n = con.execute("UPDATE users SET password_hash=?, active=1 WHERE username=?",
                    (auth.hash_password(pw), username)).rowcount
    con.execute("DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE username=?)", (username,))
    con.commit()
    if n:
        auth.log_event(con, username, auth.UNLOCK, note="manage.py reset-password")
    print("Parol almashtirildi." if n else "Bunday login topilmadi.")


def backup(_args):
    src = db.connect()
    dest_dir = db.db_path().parent / "backup"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"unicontract_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
    with sqlite3.connect(dest) as out:
        src.backup(out)
    print("Nusxa saqlandi:", dest)


def demo(_args, con=None):
    """v0.9 maketidagi sun'iy ma'lumotlar (13 talaba, 12 shartnoma). Faqat bo'sh bazaga."""
    db.init()
    con = con or db.connect()
    if con.execute("SELECT COUNT(*) FROM students").fetchone()[0]:
        sys.exit("Bazada talabalar bor — demo ma’lumot faqat bo‘sh bazaga yuklanadi.")
    by, at = "Sinov importi", db.now_label()
    faculties = ["Iqtisodiyot", "Matematika", "Tarix va huquq", "Filologiya", "Muhandislik"]
    specs = ["Iqtisodiyot", "Matematika", "Yurisprudensiya", "Filologiya va tillarni o‘qitish", "Mexatronika va robototexnika"]
    rows = [(0, 2, "Kunduzgi", "Bakalavr"), (0, 1, "Kunduzgi", "Bakalavr"), (1, 3, "Kunduzgi", "Bakalavr"),
            (2, 2, "Kunduzgi", "Bakalavr"), (3, 4, "Kunduzgi", "Bakalavr"), (0, 1, "Kunduzgi", "Magistratura"),
            (4, 2, "Kechki", "Bakalavr"), (1, 1, "Kunduzgi", "Bakalavr"), (2, 2, "Kunduzgi", "Magistratura"),
            (3, 3, "Sirtqi", "Bakalavr"), (4, 1, "Kunduzgi", "Bakalavr"), (1, 2, "Kunduzgi", "Bakalavr"),
            (0, 1, "Kunduzgi", "Bakalavr")]
    sids = []
    for i, (f, course, mode, level) in enumerate(rows):
        cur = con.execute(
            "INSERT INTO students(hemis_id,pinfl,name,faculty,specialty,course,mode,level,grp,status,created_by,created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (f"H-{i + 1:03d}", f"{99000000000000 + i + 1}", "Namuna talaba " + chr(65 + i), faculties[f], specs[f],
             course, mode, level, ["IQ", "MT", "TH", "FL", "MH"][f] + f"-{course}01", "Tahsil olmoqda", by, at))
        sids.append(cur.lastrowid)
        db.add_history(con, "s", cur.lastrowid, "Yaratildi", by)
    year = config.CURRENT_YEAR
    amounts = [9800000, 10500000, 8400000, 9800000, 8400000, 12500000, 9200000, 8400000, 12500000, 9000000, 9800000, 8400000]
    olds = [600000, 0, 1200000, 0, 800000, 0, 0, 0, 100000, 0, 0, 0]
    initial = [5000000, 2600000, 8400000, 4900000, 1000000, 7000000, 0, 5500000, 12700000, 4500000, 3400000, 2100000]
    end = date.today()
    pays = []
    for i, amount in enumerate(initial):
        if not amount:
            continue
        a = round(amount * .6 / 1000) * 1000
        pays.append((sids[i], a, (end - timedelta(days=9 - i % 10)).isoformat(), "Bank", "Joriy yil"))
        pays.append((sids[i], amount - a, (end - timedelta(days=9 - (i + 3) % 10)).isoformat(), "Billing", "Joriy yil"))
    pays.append((sids[0], 400000, (end - timedelta(days=3)).isoformat(), "Bank", "Avvalgi yil"))
    pays.append((sids[12], 500000, end.isoformat(), "Bank", "Joriy yil"))
    for n, (sid, amount, d, src, period) in enumerate(pays, start=1):
        cur = con.execute(
            "INSERT INTO payments(student_id,year,amount,date,source,period,txn,purpose,kind,status,created_by,created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (sid, year, amount, d, src, period, f"DEMO-TR-{n:05d}",
             f"{year} o‘quv yili uchun " + ("avvalgi yil qarzdorligi" if period == "Avvalgi yil" else "kontrakt to‘lovi")
             + ". Sun’iy sinov yozuvi.", config.PAYMENT_KINDS[1 if period == "Avvalgi yil" else 0],
             "Noto‘g‘ri" if n == 1 else "Tekshirilmagan" if n % 4 == 1 else "To‘g‘ri", by, at))
        db.add_history(con, "p", cur.lastrowid, "Yaratildi", by)
    prior_scale = [6400000, 7100000, 7600000, 8140000]
    for i, amount in enumerate(amounts):
        course = rows[i][1]
        prior = [prior_scale[j] if j >= 5 - course else 0 for j in range(4)]
        old_paid = 400000 if i == 0 else 0
        ref_paid = initial[i] - (200000 if i == 0 else 0)
        reference = amount + (200000 if i == 1 else 0)
        credit = ref_paid + old_paid
        dt = olds[i]
        cur = con.execute(
            "INSERT INTO contracts(student_id,year,number,date,amount,prior_years,old,account,fund,kind,state,external,"
            "agreement,dt,kt,reference,refund,credit,old_credit,billing_debt,ref_paid,created_by,created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (sids[i], year, f"DEMO-26/{i + 1:03d}", f"{config.YEAR_START}-09-01", amount, json.dumps(prior), olds[i],
             f"DEMO-HR-0{i % 3 + 1}", config.CHOICES["fund"][1 if i % 5 == 2 else 0], config.CHOICES["kind"][0],
             config.CHOICES["state"][0], config.CHOICES["external"][1 if i % 5 == 1 else 0], config.CHOICES["agreement"][0],
             dt, 0, reference, 0, credit, old_paid, dt + reference - credit, ref_paid, by, at))
        db.add_history(con, "c", cur.lastrowid, "Yaratildi", by)
    con.commit()
    print("Demo ma’lumotlar yuklandi: 13 talaba, 12 shartnoma,", len(pays), "to‘lov.")


def inbox_once(_args):
    """Kuzatiladigan papkani bir marta tekshirish (sayt ishlamayotgan bo'lsa ham)."""
    from app import inbox
    db.init()
    print("Papka:", inbox.inbox_dir())
    done = inbox.process_once(now=float("inf") if "--hozir" in _args else None)
    for name, res in done:
        print(" -", name, ":", res if isinstance(res, str) else f"{res['kind']}, yangi {res['created']}, yangilandi {res['updated']}")
    if not done:
        print("Import qilinadigan fayl yo‘q.")


def new_year(args):
    """Yangi o'quv yiliga o'tish. --tasdiqlash bo'lmasa faqat nima bo'lishini ko'rsatadi."""
    from app import rollover
    db.init()
    con = db.connect()
    p = rollover.plan(con)
    fmt = lambda n: f"{n:,}".replace(",", " ")
    print(f"\n{p['from']} → {p['to']}")
    print(f"  O‘tadigan shartnomalar: {p['contracts']}")
    print(f"  Qarzdorlar: {p['debtors']} ta, jami {fmt(p['debt'])} so‘m — «Avvalgi yil boshlang‘ich qarzi» bo‘lib o‘tadi")
    print(f"  Ortiqcha to‘laganlar: {p['overpaid']} ta, jami {fmt(p['over'])} so‘m — manfiy qarz bo‘lib o‘tadi")
    print(f"  Yangi yil summasi 0 bo‘ladi («Summa aniqlanmagan»): shartnomalar importi bilan to‘ldiring.")
    if p["existing"]:
        sys.exit(f"\n{p['to']} shartnomalari allaqachon bor ({p['existing']} ta). O‘tish bajarilgan.")
    if "--tasdiqlash" not in args:
        print("\nHech narsa o‘zgarmadi. Bajarish uchun: python manage.py yangi-yil --tasdiqlash")
        return
    backup([])
    rollover.apply(con, "Yangi o‘quv yiliga o‘tish (manage.py)")
    root = Path(__file__).resolve().parent
    rollover.set_env(root / ".env", "UNICONTRACT_YEAR_START", str(config.YEAR_START + 1))
    bot_env = root.parent / "bot" / ".env"
    if bot_env.exists():
        rollover.set_env(bot_env, "ACADEMIC_YEAR", f"{config.YEAR_START + 1}-{config.YEAR_START + 2}")
    print(f"\nBajarildi. web/.env da UNICONTRACT_YEAR_START={config.YEAR_START + 1}"
          + (f", bot/.env da ACADEMIC_YEAR={config.YEAR_START + 1}-{config.YEAR_START + 2}" if bot_env.exists() else ""))
    print("Endi sayt va botni qayta ishga tushiring.")


COMMANDS = {"yangi-yil": new_year, "inbox": inbox_once, "run": run, "create-user": create_user, "reset-password": reset_password, "demo": demo, "backup": backup}

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    if cmd not in COMMANDS:
        sys.exit(__doc__)
    COMMANDS[cmd](sys.argv[2:])

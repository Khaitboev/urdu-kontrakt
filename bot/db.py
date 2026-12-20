"""SQLite ma'lumotlar bazasi qatlami."""
import sqlite3
from dataclasses import dataclass
from typing import Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS faculties(
    id   INTEGER PRIMARY KEY,
    name TEXT UNIQUE NOT NULL
);
-- Xodimlar ro'yxati (admin yuklaydi): dekan o'rinbosari, tyutor, buxgalter
CREATE TABLE IF NOT EXISTS staff(
    jshshir    TEXT PRIMARY KEY,
    full_name  TEXT NOT NULL,
    role       TEXT NOT NULL CHECK(role IN ('admin','prorector','study_head','auditor','dekan','dean','tutor','accountant')),
    faculty_id INTEGER REFERENCES faculties(id),
    phone      TEXT
);
CREATE TABLE IF NOT EXISTS students(
    jshshir       TEXT PRIMARY KEY,
    full_name     TEXT NOT NULL,
    faculty_id    INTEGER REFERENCES faculties(id),
    group_name    TEXT,
    course        INTEGER,
    tutor_jshshir TEXT,
    phone         TEXT
);
-- Botda ro'yxatdan o'tgan Telegram foydalanuvchilar
CREATE TABLE IF NOT EXISTS users(
    tg_id         INTEGER PRIMARY KEY,
    jshshir       TEXT UNIQUE NOT NULL,
    phone         TEXT NOT NULL,
    tg_username   TEXT,
    registered_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS contracts(
    id            INTEGER PRIMARY KEY,
    jshshir       TEXT NOT NULL,
    number        TEXT NOT NULL,
    academic_year TEXT NOT NULL,
    amount        REAL NOT NULL,
    contract_date TEXT,
    kind          TEXT,
    updated_at    TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(jshshir, number, academic_year)
);
CREATE TABLE IF NOT EXISTS payments(
    id            INTEGER PRIMARY KEY,
    jshshir       TEXT NOT NULL,
    academic_year TEXT NOT NULL,
    amount        REAL NOT NULL,
    pay_date      TEXT NOT NULL,
    doc_number    TEXT NOT NULL DEFAULT '',
    note          TEXT,
    created_by    INTEGER,
    created_at    TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(jshshir, pay_date, amount, doc_number)
);
-- Savol-javoblar: faqat savol beruvchi va fakultet buxgalteri ko'radi
CREATE TABLE IF NOT EXISTS questions(
    id            INTEGER PRIMARY KEY,
    asker_tg_id   INTEGER NOT NULL,
    asker_jshshir TEXT,
    faculty_id    INTEGER,
    body          TEXT,
    file_id       TEXT,
    file_type     TEXT,
    status        TEXT NOT NULL DEFAULT 'open',
    answer        TEXT,
    answered_by   INTEGER,
    created_at    TEXT DEFAULT CURRENT_TIMESTAMP,
    answered_at   TEXT
);
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE INDEX IF NOT EXISTS ix_students_faculty ON students(faculty_id);
CREATE INDEX IF NOT EXISTS ix_students_tutor   ON students(tutor_jshshir);
CREATE INDEX IF NOT EXISTS ix_contracts_j      ON contracts(jshshir, academic_year);
CREATE INDEX IF NOT EXISTS ix_payments_j       ON payments(jshshir, academic_year);
CREATE INDEX IF NOT EXISTS ix_payments_date    ON payments(pay_date);
CREATE INDEX IF NOT EXISTS ix_questions_fac    ON questions(faculty_id, status);
"""


# staff.role uchun ruxsat etilgan qiymatlar (yangi rol qo'shilsa — shu yerga va SCHEMA ga)
def year_split(student, cur, diff):
    """Joriy o'quv yili bo'yicha -> (to'langan, qolgan qarz, o'tgan yillar qarzi).

    Sayt rejimida saytning yagona hisob yadrosi (web/app/calc.py) bergan qiymatlar olinadi — bot va sayt
    bir xil raqam ko'rsatadi. Boshqa rejimlarda (Sheets/Excel): to'lovlar avval o'tgan yillar qarzini yopadi.
    cur — shu yil shartnomasi, diff — jami shartnoma − jami kontrakt to'lovi."""
    if student and student.get("site_paid") is not None:
        return student["site_paid"], student["site_debt"] or 0, student["site_prior"] or 0
    left = min(max(diff, 0), cur)
    return cur - left, left, max(diff - cur, 0)


STAFF_ROLES = ("admin", "prorector", "study_head", "auditor", "dekan", "dean", "tutor", "accountant")


@dataclass
class Profile:
    tg_id: int
    jshshir: str
    phone: str
    role: Optional[str]  # student / tutor / dean / accountant / None (bazadan o'chirilgan)
    full_name: str
    faculty_id: Optional[int]
    faculty_name: str


class DB:
    def __init__(self, path: str):
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)
        self._migrate()
        self.conn.commit()

    # Eski bazaga yangi ustunlarni qo'shish (Google Sheets rejimi uchun)
    MIGRATIONS = {
        "faculties": [("sheet_id", "TEXT")],
        "students": [("hemis_id", "TEXT"), ("status", "TEXT"), ("edu_form", "TEXT"),
                     ("credit_contract", "REAL DEFAULT 0"), ("credit_paid", "REAL DEFAULT 0"),
                     ("sheet_debt", "REAL"), ("source", "TEXT DEFAULT 'bot'"),
                     # sayt rejimi: joriy yil ko'rsatkichlari saytning hisob yadrosidan (web/app/calc.py)
                     ("site_paid", "REAL"), ("site_debt", "REAL"), ("site_prior", "REAL")],
        "contracts": [("source", "TEXT DEFAULT 'bot'")],
        "payments": [("kind", "TEXT DEFAULT 'kontrakt'"), ("system", "TEXT"), ("source", "TEXT DEFAULT 'bot'"),
                     ("purpose", "TEXT"), ("contract_no", "TEXT")],
    }

    def _migrate(self):
        # staff.role CHECK cheklovini yangi rollar (prorektor, dekan) uchun kengaytirish — jadval qayta quriladi
        sql = (self.conn.execute("SELECT sql FROM sqlite_master WHERE name='staff'").fetchone() or [""])[0]
        if any(f"'{r}'" not in sql for r in STAFF_ROLES):
            self.conn.executescript("""
                CREATE TABLE staff_new(
                    jshshir    TEXT PRIMARY KEY,
                    full_name  TEXT NOT NULL,
                    role       TEXT NOT NULL CHECK(role IN ('admin','prorector','study_head','auditor','dekan','dean','tutor','accountant')),
                    faculty_id INTEGER REFERENCES faculties(id),
                    phone      TEXT);
                INSERT INTO staff_new(jshshir, full_name, role, faculty_id, phone)
                    SELECT jshshir, full_name, role, faculty_id, phone FROM staff;
                DROP TABLE staff;
                ALTER TABLE staff_new RENAME TO staff;
            """)
        for table, cols in self.MIGRATIONS.items():
            have = {r[1] for r in self.conn.execute(f"PRAGMA table_info({table})")}
            for name, decl in cols:
                if name not in have:
                    self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")

    def get_meta(self, key, default=None):
        r = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return r[0] if r else default

    def set_meta(self, key, value):
        self.run("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)", (key, value))

    # ---------- yordamchi ----------
    def one(self, sql, params=()):
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row else None

    def all(self, sql, params=()):
        return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def run(self, sql, params=()):
        cur = self.conn.execute(sql, params)
        self.conn.commit()
        return cur

    # ---------- fakultetlar ----------
    def faculties(self):
        return self.all("SELECT * FROM faculties ORDER BY id")

    def faculty(self, fid):
        return self.one("SELECT * FROM faculties WHERE id=?", (fid,))

    def faculty_by_name(self, name):
        return self.one("SELECT * FROM faculties WHERE lower(trim(name))=lower(trim(?))", (name,))

    def upsert_faculty(self, fid, name):
        if fid:
            self.conn.execute(
                "INSERT INTO faculties(id,name) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name",
                (fid, name))
        else:
            self.conn.execute("INSERT OR IGNORE INTO faculties(name) VALUES(?)", (name,))

    # ---------- shaxslar ----------
    def staff_member(self, j):
        return self.one(
            "SELECT s.*, COALESCE(f.name,'') AS faculty_name FROM staff s "
            "LEFT JOIN faculties f ON f.id=s.faculty_id WHERE s.jshshir=?", (j,))

    def student(self, j):
        return self.one(
            "SELECT s.*, COALESCE(f.name,'') AS faculty_name, COALESCE(t.full_name,'') AS tutor_name "
            "FROM students s LEFT JOIN faculties f ON f.id=s.faculty_id "
            "LEFT JOIN staff t ON t.jshshir=s.tutor_jshshir WHERE s.jshshir=?", (j,))

    def find_person(self, j):
        st = self.staff_member(j)
        if st:
            return st["role"], st
        s = self.student(j)
        if s:
            return "student", s
        return None, None

    def upsert_staff(self, j, name, role, fid, phone):
        self.conn.execute(
            "INSERT INTO staff(jshshir,full_name,role,faculty_id,phone) VALUES(?,?,?,?,?) "
            "ON CONFLICT(jshshir) DO UPDATE SET full_name=excluded.full_name, role=excluded.role, "
            "faculty_id=excluded.faculty_id, phone=COALESCE(excluded.phone, staff.phone)",
            (j, name, role, fid, phone))

    def upsert_student(self, j, name, fid, group, course, tutor, phone):
        self.conn.execute(
            "INSERT INTO students(jshshir,full_name,faculty_id,group_name,course,tutor_jshshir,phone) "
            "VALUES(?,?,?,?,?,?,?) ON CONFLICT(jshshir) DO UPDATE SET full_name=excluded.full_name, "
            "faculty_id=excluded.faculty_id, group_name=COALESCE(excluded.group_name, students.group_name), "
            "course=COALESCE(excluded.course, students.course), "
            "tutor_jshshir=COALESCE(excluded.tutor_jshshir, students.tutor_jshshir), "
            "phone=COALESCE(excluded.phone, students.phone)",
            (j, name, fid, group, course, tutor, phone))

    def staff_list(self):
        return self.all(
            "SELECT s.*, COALESCE(f.name,'') AS faculty_name, u.tg_id IS NOT NULL AS in_bot "
            "FROM staff s LEFT JOIN faculties f ON f.id=s.faculty_id LEFT JOIN users u ON u.jshshir=s.jshshir "
            "ORDER BY s.role, f.name, s.full_name")

    def delete_staff(self, j):
        """Xodimni o'chiradi; talaba bo'lmasa Telegram bog'lanishini ham bekor qiladi."""
        n = self.conn.execute("DELETE FROM staff WHERE jshshir=?", (j,)).rowcount
        if n and not self.student(j):
            self.conn.execute("DELETE FROM users WHERE jshshir=?", (j,))
        self.conn.commit()
        return n

    def set_tutor(self, student_j, tutor_j):
        self.conn.execute("UPDATE students SET tutor_jshshir=? WHERE jshshir=?", (tutor_j, student_j))

    def tutors_of_faculty(self, fid):
        return self.all("SELECT * FROM staff WHERE role='tutor' AND faculty_id=? ORDER BY full_name", (fid,))

    # ---------- foydalanuvchilar ----------
    def user_by_tg(self, tg_id):
        return self.one("SELECT * FROM users WHERE tg_id=?", (tg_id,))

    def user_by_jshshir(self, j):
        return self.one("SELECT * FROM users WHERE jshshir=?", (j,))

    def register_user(self, tg_id, j, phone, username):
        self.run("INSERT OR REPLACE INTO users(tg_id,jshshir,phone,tg_username) VALUES(?,?,?,?)",
                 (tg_id, j, phone, username))

    def delete_user_by_jshshir(self, j):
        return self.run("DELETE FROM users WHERE jshshir=?", (j,)).rowcount

    def get_profile(self, tg_id) -> Optional[Profile]:
        u = self.user_by_tg(tg_id)
        if not u:
            return None
        role, person = self.find_person(u["jshshir"])
        if not person:
            return Profile(tg_id, u["jshshir"], u["phone"], None, "", None, "")
        return Profile(tg_id, u["jshshir"], u["phone"], role, person["full_name"],
                       person.get("faculty_id"), person.get("faculty_name", ""))

    def accountant_tg_ids(self, fid):
        rows = self.all(
            "SELECT u.tg_id FROM users u JOIN staff s ON s.jshshir=u.jshshir "
            "WHERE s.role='accountant' AND s.faculty_id=?", (fid,))
        return [r["tg_id"] for r in rows]

    # ---------- shartnoma va to'lovlar ----------
    def contracts_of(self, j):
        return self.all("SELECT * FROM contracts WHERE jshshir=? ORDER BY academic_year, contract_date", (j,))

    def payments_of(self, j, limit=50):
        return self.all("SELECT * FROM payments WHERE jshshir=? ORDER BY pay_date DESC, id DESC LIMIT ?",
                        (j, limit))

    def year_balances(self, j):
        return self.all(
            "SELECT y AS academic_year, SUM(c) AS contract, SUM(p) AS paid FROM ("
            " SELECT academic_year y, amount c, 0 p FROM contracts WHERE jshshir=?"
            " UNION ALL SELECT academic_year, 0, amount FROM payments WHERE jshshir=? AND COALESCE(kind,'kontrakt')='kontrakt'"
            ") GROUP BY y ORDER BY y", (j, j))

    def upsert_contract(self, j, number, year, amount, date, kind):
        self.conn.execute(
            "INSERT INTO contracts(jshshir,number,academic_year,amount,contract_date,kind) VALUES(?,?,?,?,?,?) "
            "ON CONFLICT(jshshir,number,academic_year) DO UPDATE SET amount=excluded.amount, "
            "contract_date=excluded.contract_date, kind=excluded.kind, updated_at=CURRENT_TIMESTAMP",
            (j, number, year, amount, date, kind))

    def add_payment(self, j, year, amount, date, doc, note, by, commit=True):
        cur = self.conn.execute(
            "INSERT OR IGNORE INTO payments(jshshir,academic_year,amount,pay_date,doc_number,note,created_by) "
            "VALUES(?,?,?,?,?,?,?)", (j, year, amount, date, doc or "", note, by))
        if commit:
            self.conn.commit()
        return cur.lastrowid if cur.rowcount else None

    def payment(self, pid):
        return self.one("SELECT * FROM payments WHERE id=?", (pid,))

    def delete_payment(self, pid):
        self.run("DELETE FROM payments WHERE id=?", (pid,))

    def scope_rows(self, kind, value, year):
        """kind: 'tutor' (tyutor JSHSHIR), 'faculty' (id), 'unassigned' (fakultet id), 'all'.

        year berilsa — shu o'quv yili bo'yicha («Umumiy ma'lumot» varag'i usuli):
          contract = shu yil shartnomasi;
          paid     = shu yil uchun to'langan (to'lovlar avval o'tgan yillar qarzini yopadi);
          debt     = shu yil bo'yicha qolgan qarz;
          prior    = o'tgan yillar qarzi;  total_debt = jami qarzdorlik (barcha yillar).
        year=None — barcha yillar jami (contract = jami shartnoma, paid = jami kontrakt to'lovi)."""
        cond, params = {
            "tutor": ("s.tutor_jshshir=?", [value]),
            "faculty": ("s.faculty_id=?", [value]),
            "unassigned": ("s.faculty_id=? AND (s.tutor_jshshir IS NULL OR s.tutor_jshshir='')", [value]),
            "all": ("1=1", []),
        }[kind]
        rows = self.all(
            "SELECT s.jshshir, s.full_name, s.group_name, s.course, s.tutor_jshshir, s.faculty_id, s.status, "
            "s.site_paid, s.site_debt, s.site_prior, "
            "COALESCE(t.full_name,'') AS tutor_name, COALESCE(f.name,'') AS faculty_name, "
            "COALESCE((SELECT SUM(amount) FROM contracts c WHERE c.jshshir=s.jshshir AND c.academic_year=?),0) AS cur, "
            "COALESCE((SELECT SUM(amount) FROM contracts c WHERE c.jshshir=s.jshshir),0) AS total, "
            "COALESCE((SELECT SUM(amount) FROM payments p WHERE p.jshshir=s.jshshir "
            "          AND COALESCE(p.kind,'kontrakt')='kontrakt'),0) AS paid_all "
            "FROM students s LEFT JOIN staff t ON t.jshshir=s.tutor_jshshir "
            "LEFT JOIN faculties f ON f.id=s.faculty_id "
            f"WHERE {cond} ORDER BY s.course, s.group_name, s.full_name",
            [year or ""] + params)
        for r in rows:
            all_debt = r["total"] - r["paid_all"]            # manfiy = ortiqcha to'lov
            r["total_debt"] = max(all_debt, 0)
            if year:
                c = r["cur"]
                paid, left, prior = year_split(r, c, all_debt)   # shu yil: to'langan / qolgan / o'tgan yillar
                r["contract"], r["paid"], r["debt"], r["prior"] = c, paid, left, prior
            else:
                r["contract"], r["paid"] = r["total"], r["paid_all"]
                r["debt"], r["prior"] = r["total_debt"], 0
        return rows

    def search_students(self, kind, value, query):
        cond, params = {
            "tutor": ("tutor_jshshir=?", [value]),
            "faculty": ("faculty_id=?", [value]),
            "all": ("1=1", []),
        }[kind]
        if query.isdigit():
            return self.all(f"SELECT * FROM students WHERE {cond} AND jshshir=?", params + [query])
        return self.all(
            f"SELECT * FROM students WHERE {cond} AND lower(full_name) LIKE ? ORDER BY full_name LIMIT 30",
            params + [f"%{query.lower()}%"])

    # ---------- savollar ----------
    def add_question(self, tg_id, j, fid, body, file_id, file_type):
        return self.run(
            "INSERT INTO questions(asker_tg_id,asker_jshshir,faculty_id,body,file_id,file_type) VALUES(?,?,?,?,?,?)",
            (tg_id, j, fid, body, file_id, file_type)).lastrowid

    def question(self, qid):
        return self.one("SELECT * FROM questions WHERE id=?", (qid,))

    def open_questions(self, fid, limit=20):
        return self.all("SELECT * FROM questions WHERE faculty_id=? AND status='open' ORDER BY id LIMIT ?",
                        (fid, limit))

    def open_questions_all(self, limit=30):
        return self.all("SELECT * FROM questions WHERE status='open' ORDER BY id LIMIT ?", (limit,))

    def answered_questions(self, limit=10, offset=0):
        return self.all("SELECT * FROM questions WHERE status='answered' ORDER BY answered_at DESC, id DESC "
                        "LIMIT ? OFFSET ?", (limit, offset))

    def admin_tg_ids(self):
        """Administratorlar: .env dagi ADMIN_IDS + botda «Administrator» roli bilan ro'yxatdan o'tganlar."""
        import config
        rows = self.all("SELECT u.tg_id FROM users u JOIN staff s ON s.jshshir=u.jshshir WHERE s.role='admin'")
        return sorted(set(config.ADMIN_IDS) | {r["tg_id"] for r in rows})

    def questions_of(self, tg_id, limit=10):
        return self.all("SELECT * FROM questions WHERE asker_tg_id=? ORDER BY id DESC LIMIT ?", (tg_id, limit))

    def answer_question(self, qid, answer, by):
        cur = self.run(
            "UPDATE questions SET status='answered', answer=?, answered_by=?, answered_at=CURRENT_TIMESTAMP "
            "WHERE id=? AND status='open'", (answer, by, qid))
        return cur.rowcount == 1

    # ---------- statistika ----------
    def stats(self):
        q = lambda sql: self.conn.execute(sql).fetchone()[0]
        return {
            "faculties": q("SELECT COUNT(*) FROM faculties"),
            "students": q("SELECT COUNT(*) FROM students"),
            "staff": q("SELECT COUNT(*) FROM staff"),
            "users": q("SELECT COUNT(*) FROM users"),
            "users_students": q("SELECT COUNT(*) FROM users u JOIN students s ON s.jshshir=u.jshshir"),
            "users_staff": q("SELECT COUNT(*) FROM users u JOIN staff s ON s.jshshir=u.jshshir"),
            "contracts": q("SELECT COUNT(*) FROM contracts"),
            "payments": q("SELECT COUNT(*) FROM payments"),
            "open_q": q("SELECT COUNT(*) FROM questions WHERE status='open'"),
            "answered_q": q("SELECT COUNT(*) FROM questions WHERE status='answered'"),
        }

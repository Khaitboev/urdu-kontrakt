"""SQLite bazasi: sxema, ulanish va umumiy yordamchilar."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Tashkent")
BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB = BASE_DIR / "data" / "unicontract.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    full_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL,
    read_faculties TEXT NOT NULL DEFAULT '',
    write_faculties TEXT NOT NULL DEFAULT '',
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY,
    hemis_id TEXT NOT NULL DEFAULT '',
    pinfl TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL,
    faculty TEXT NOT NULL,
    specialty TEXT NOT NULL DEFAULT '',
    course INTEGER NOT NULL DEFAULT 1,
    mode TEXT NOT NULL DEFAULT 'Kunduzgi',
    level TEXT NOT NULL DEFAULT 'Bakalavr',
    grp TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Tahsil olmoqda',
    tutor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    updated_by TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_students_pinfl ON students(pinfl);
CREATE INDEX IF NOT EXISTS ix_students_hemis ON students(hemis_id);
CREATE TABLE IF NOT EXISTS contracts (
    id INTEGER PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    year TEXT NOT NULL,
    number TEXT NOT NULL DEFAULT '',
    date TEXT NOT NULL DEFAULT '',
    amount INTEGER NOT NULL DEFAULT 0,
    prior_years TEXT NOT NULL DEFAULT '[0,0,0,0]',
    old INTEGER NOT NULL DEFAULT 0,
    account TEXT NOT NULL DEFAULT '',
    fund TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT '',
    due TEXT NOT NULL DEFAULT '',
    state TEXT NOT NULL DEFAULT '',
    external TEXT NOT NULL DEFAULT '',
    agreement TEXT NOT NULL DEFAULT '',
    dt INTEGER NOT NULL DEFAULT 0,
    kt INTEGER NOT NULL DEFAULT 0,
    reference INTEGER NOT NULL DEFAULT 0,
    refund INTEGER NOT NULL DEFAULT 0,
    credit INTEGER NOT NULL DEFAULT 0,
    old_credit INTEGER NOT NULL DEFAULT 0,
    billing_debt INTEGER NOT NULL DEFAULT 0,
    ref_paid INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT '',
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    updated_by TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT '',
    UNIQUE(student_id, year)
);
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    year TEXT NOT NULL,
    amount INTEGER NOT NULL,
    date TEXT NOT NULL,
    source TEXT NOT NULL,
    period TEXT NOT NULL DEFAULT 'Joriy yil',
    txn TEXT NOT NULL,
    purpose TEXT NOT NULL DEFAULT '',
    fee TEXT NOT NULL DEFAULT '',
    net TEXT NOT NULL DEFAULT '',
    treasury TEXT NOT NULL DEFAULT '',
    treasury_date TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Tekshirilmagan',
    note TEXT NOT NULL DEFAULT '',
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    updated_by TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT '',
    UNIQUE(source, txn)
);
CREATE INDEX IF NOT EXISTS ix_payments_student ON payments(student_id);
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY,
    entity TEXT NOT NULL,
    entity_id INTEGER NOT NULL,
    action TEXT NOT NULL,
    by TEXT NOT NULL,
    at TEXT NOT NULL,
    ts REAL NOT NULL,
    changes TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS ix_history_entity ON history(entity, entity_id);
-- Bazada hali yo'q talabaning to'lovi: talaba qo'shilgach payments ga o'tkaziladi
CREATE TABLE IF NOT EXISTS pending_payments (
    id INTEGER PRIMARY KEY,
    pinfl TEXT NOT NULL DEFAULT '',
    hemis_id TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL,
    txn TEXT NOT NULL,
    data TEXT NOT NULL,
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    UNIQUE(source, txn)
);
CREATE INDEX IF NOT EXISTS ix_pending_pinfl ON pending_payments(pinfl);
-- Importlar jurnali va har bir o'zgargan yozuvning avvalgi holati (importni qaytarish uchun)
CREATE TABLE IF NOT EXISTS imports (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,
    filename TEXT NOT NULL DEFAULT '',
    by TEXT NOT NULL,
    at TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '{}',
    undone_by TEXT NOT NULL DEFAULT '',
    undone_at TEXT NOT NULL DEFAULT ''
);
-- Kirishlar jurnali: har bir urinish (muvaffaqiyatli / noto'g'ri parol / bloklangan), chiqish va blokdan chiqarish
CREATE TABLE IF NOT EXISTS login_log (
    id INTEGER PRIMARY KEY,
    ts REAL NOT NULL,
    at TEXT NOT NULL,
    username TEXT NOT NULL,
    user_id INTEGER,
    ip TEXT NOT NULL DEFAULT '',
    event TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_login_user ON login_log(username, ts);
CREATE INDEX IF NOT EXISTS ix_login_ip ON login_log(ip, ts);
CREATE TABLE IF NOT EXISTS import_log (
    id INTEGER PRIMARY KEY,
    import_id INTEGER NOT NULL REFERENCES imports(id) ON DELETE CASCADE,
    tbl TEXT NOT NULL,
    row_id INTEGER NOT NULL,
    action TEXT NOT NULL,
    before TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS ix_import_log ON import_log(import_id);
"""

# Mavjud bazaga qo'shilgan ustunlar: (jadval, ustun, ta'rif)
MIGRATIONS = [
    ("contracts", "amount_note", "TEXT NOT NULL DEFAULT ''"),
    ("contracts", "credit_contract", "INTEGER NOT NULL DEFAULT 0"),
    # «Davr boshiga qoldiq» (2022 gacha): «old» ga qo'shilgan qism — qayta importda ikki marta qo'shilmasligi uchun
    ("contracts", "opening_applied", "INTEGER NOT NULL DEFAULT 0"),
]


def db_path() -> Path:
    return Path(os.environ.get("UNICONTRACT_DB", DEFAULT_DB))


def connect(path=None) -> sqlite3.Connection:
    p = Path(path or db_path())
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA journal_mode = WAL")
    return con


def init(path=None):
    with closing(connect(path)) as con:
        con.executescript(SCHEMA)
        for table, col, ddl in MIGRATIONS:
            cols = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
            if col not in cols:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
        con.commit()


@contextmanager
def closing(con):
    try:
        yield con
    finally:
        con.close()


def now_label() -> str:
    """Toshkent vaqti: 19.12.2026 14:05:33"""
    return datetime.now(TZ).strftime("%d.%m.%Y %H:%M:%S")


def today() -> str:
    return datetime.now(TZ).strftime("%Y-%m-%d")


def add_history(con, entity, entity_id, action, by, changes=()):
    con.execute(
        "INSERT INTO history(entity, entity_id, action, by, at, ts, changes) VALUES (?,?,?,?,?,?,?)",
        (entity, entity_id, action, by, now_label(), datetime.now(TZ).timestamp(),
         json.dumps(list(changes), ensure_ascii=False)),
    )

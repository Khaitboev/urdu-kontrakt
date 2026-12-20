"""Parol xeshi va sessiyalar."""
import hashlib
import hmac
import secrets
import time

from . import config

ITER = 200_000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), ITER).hex()
    return f"pbkdf2${ITER}${salt}${h}"


def check_password(password: str, stored: str) -> bool:
    try:
        _, it, salt, h = stored.split("$")
    except ValueError:
        return False
    calc = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(it)).hex()
    return hmac.compare_digest(calc, h)


def new_session(con, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    con.execute("DELETE FROM sessions WHERE expires < ?", (time.time(),))
    con.execute("INSERT INTO sessions(token, user_id, expires) VALUES (?,?,?)",
                (token, user_id, time.time() + config.SESSION_HOURS * 3600))
    con.commit()
    return token


def session_user(con, token: str):
    if not token:
        return None
    return con.execute(
        "SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id "
        "WHERE s.token = ? AND s.expires > ? AND u.active = 1", (token, time.time())
    ).fetchone()


def drop_session(con, token: str):
    con.execute("DELETE FROM sessions WHERE token = ?", (token,))
    con.commit()


# ---------- kirishlar jurnali va bloklash ----------
OK, FAIL, LOCKED, LOGOUT, UNLOCK = "ok", "fail", "locked", "logout", "unlock"
EVENT_NAMES = {OK: "Kirdi", FAIL: "Noto‘g‘ri login yoki parol", LOCKED: "Bloklangan — rad etildi",
               LOGOUT: "Chiqdi", UNLOCK: "Blokdan chiqarildi"}


def log_event(con, username, event, user_id=None, ip="", note=""):
    from .db import now_label
    con.execute("INSERT INTO login_log(ts, at, username, user_id, ip, event, note) VALUES (?,?,?,?,?,?,?)",
                (time.time(), now_label(), (username or "").strip().lower()[:80], user_id, ip or "", event, note[:200]))
    con.commit()


def lock_seconds(con, username, ip="", now=None) -> int:
    """Login yoki IP bloklangan bo'lsa — qolgan soniyalar, aks holda 0.
    Login: oxirgi muvaffaqiyatli kirish / blokdan chiqarishdan keyin LOCK_MINUTES ichida LOGIN_MAX_FAILS ta xato.
    IP: LOCK_MINUTES ichida IP_MAX_FAILS ta xato (har xil loginlarga terib ko'rishdan himoya)."""
    now = now or time.time()
    win = config.LOCK_MINUTES * 60
    user = (username or "").strip().lower()
    reset = con.execute("SELECT MAX(ts) FROM login_log WHERE username=? AND event IN (?,?)",
                        (user, OK, UNLOCK)).fetchone()[0] or 0
    fails = [r[0] for r in con.execute(
        "SELECT ts FROM login_log WHERE username=? AND event=? AND ts>? ORDER BY ts DESC",
        (user, FAIL, max(now - win, reset)))]
    left = 0
    if len(fails) >= config.LOGIN_MAX_FAILS:
        left = fails[0] + win - now
    if ip and ip not in ("127.0.0.1", "::1"):  # sayt turgan kompyuterning o'zi IP bo'yicha bloklanmaydi
        ip_fails = [r[0] for r in con.execute(
            "SELECT ts FROM login_log WHERE ip=? AND event=? AND ts>? ORDER BY ts DESC", (ip, FAIL, now - win))]
        if len(ip_fails) >= config.IP_MAX_FAILS:
            left = max(left, ip_fails[0] + win - now)
    return max(0, int(left + 0.999))

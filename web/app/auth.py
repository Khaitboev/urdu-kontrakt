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

"""UniContract veb-ilovasi (FastAPI).

Ishga tushirish:  python -m uvicorn app.main:app --host 127.0.0.1 --port 8000   (web/ papkasidan)
"""
import asyncio
import json
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from urllib.parse import quote

from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response as RawResponse
from fastapi.staticfiles import StaticFiles

from . import auth, config, db, importer, inbox, records, reports
from .roles import ROLES, Scope, split

STATIC = Path(__file__).resolve().parent / "static"
COOKIE = "uc_session"



@asynccontextmanager
async def lifespan(_app):
    db.init()
    task = asyncio.create_task(inbox.watch()) if inbox.enabled() else None
    yield
    if task:
        task.cancel()


app = FastAPI(title="UniContract", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


def get_con():
    con = db.connect()
    try:
        yield con
    finally:
        con.close()


def current_user(request: Request, con=Depends(get_con)):
    u = auth.session_user(con, request.cookies.get(COOKIE, ""))
    if not u:
        raise HTTPException(401, "Tizimga kiring.")
    return u


def actor(u) -> str:
    return f"{u['full_name']} · {ROLES[u['role']]['name']}"


def bad(msg, code=400):
    return JSONResponse({"detail": str(msg)}, status_code=code)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    # O'zgartiruvchi so'rovlar faqat shu saytning o'zidan (JSON fetch) kelishi kerak
    if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.headers.get("x-requested-with") != "UniContract":
        return JSONResponse({"detail": "So‘rov rad etildi."}, status_code=403)
    resp = await call_next(request)
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "same-origin"
    return resp


# ---------- sahifalar ----------

@app.get("/")
def index(request: Request, con=Depends(get_con)):
    if not auth.session_user(con, request.cookies.get(COOKIE, "")):
        return RedirectResponse("/login")
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/login")
def login_page():
    return FileResponse(STATIC / "login.html", headers={"Cache-Control": "no-store"})


# ---------- login ----------

@app.get("/api/setup")
def setup_needed(con=Depends(get_con)):
    return {"needed": con.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0,
            "university": config.UNIVERSITY}


@app.post("/api/setup")
async def setup(request: Request, response: Response, con=Depends(get_con)):
    if con.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
        return bad("Administrator allaqachon yaratilgan.", 409)
    d = await request.json()
    try:
        uid = _create_user(con, {**d, "role": "admin"})
    except records.Invalid as e:
        return bad(e)
    _set_cookie(response, auth.new_session(con, uid))
    return {"ok": True}


@app.post("/api/login")
async def login(request: Request, response: Response, con=Depends(get_con)):
    d = await request.json()
    username, ip = str(d.get("username", "")).strip(), _ip(request)
    left = auth.lock_seconds(con, username, ip)
    if left:
        auth.log_event(con, username, auth.LOCKED, ip=ip)
        return bad(f"Juda ko‘p noto‘g‘ri urinish. {max(1, round(left / 60))} daqiqadan so‘ng qayta urinib ko‘ring "
                   "yoki administratorga murojaat qiling.", 429)
    u = con.execute("SELECT * FROM users WHERE username=? AND active=1", (username,)).fetchone()
    if not u or not auth.check_password(str(d.get("password", "")), u["password_hash"]):
        auth.log_event(con, username, auth.FAIL, u["id"] if u else None, ip)
        return bad("Login yoki parol noto‘g‘ri.", 401)
    auth.log_event(con, username, auth.OK, u["id"], ip)
    _set_cookie(response, auth.new_session(con, u["id"]))
    return {"ok": True}


def _ip(request: Request) -> str:
    return request.client.host if request.client else ""


@app.post("/api/logout")
def logout(request: Request, response: Response, con=Depends(get_con)):
    u = auth.session_user(con, request.cookies.get(COOKIE, ""))
    if u:
        auth.log_event(con, u["username"], auth.LOGOUT, u["id"], _ip(request))
    auth.drop_session(con, request.cookies.get(COOKIE, ""))
    response.delete_cookie(COOKIE)
    return {"ok": True}


@app.post("/api/password")
async def change_password(request: Request, u=Depends(current_user), con=Depends(get_con)):
    d = await request.json()
    if not auth.check_password(str(d.get("old", "")), u["password_hash"]):
        return bad("Joriy parol noto‘g‘ri.")
    new = str(d.get("new", ""))
    if len(new) < 8:
        return bad("Yangi parol kamida 8 belgidan iborat bo‘lsin.")
    con.execute("UPDATE users SET password_hash=? WHERE id=?", (auth.hash_password(new), u["id"]))
    con.commit()
    return {"ok": True}


def _set_cookie(response, token):
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", max_age=int(config.SESSION_HOURS * 3600))


# ---------- asosiy ma'lumotlar ----------

@app.get("/api/data")
def data(u=Depends(current_user), con=Depends(get_con)):
    scope = Scope(u)
    tutors = {r["id"]: r["full_name"] for r in con.execute("SELECT id, full_name FROM users WHERE role='tutor'")}
    students = [s for s in con.execute("SELECT * FROM students ORDER BY faculty, grp, name") if scope.can_read(s)]
    ids = {s["id"] for s in students}
    year = config.CURRENT_YEAR
    contracts = [records.contract_json(c) for c in con.execute("SELECT * FROM contracts WHERE year=? ORDER BY id", (year,))
                 if c["student_id"] in ids]
    payments = [records.payment_json(p) for p in con.execute("SELECT * FROM payments WHERE year=? ORDER BY date, id", (year,))
                if p["student_id"] in ids]
    all_fac = [r[0] for r in con.execute("SELECT DISTINCT faculty FROM students ORDER BY faculty")]
    return {
        "me": {"id": u["id"], "name": u["full_name"], "username": u["username"], "role": u["role"],
               "roleName": scope.role["name"], "scope": scope.describe(), "manage": scope.manage,
               "canImport": scope.can_import, "anyWrite": scope.any_write(),
               "writeFaculties": [f for f in all_fac if scope.can_write_faculty(f)]},
        "university": config.UNIVERSITY, "year": year, "academicYears": config.ACADEMIC_YEARS,
        "loginMaxFails": config.LOGIN_MAX_FAILS, "lockMinutes": int(config.LOCK_MINUTES),
        "today": db.today(), "faculties": all_fac,
        "tutors": [{"id": str(k), "name": v} for k, v in sorted(tutors.items(), key=lambda x: x[1])],
        "choices": config.CHOICES, "paymentSources": config.PAYMENT_SOURCES, "paymentKinds": config.PAYMENT_KINDS,
        "paymentStates": config.PAYMENT_STATES, "modes": config.MODES, "levels": config.LEVELS,
        "students": [records.student_json(s, tutors) for s in students],
        "contracts": contracts, "payments": payments,
        "pendingCount": con.execute("SELECT COUNT(*) FROM pending_payments").fetchone()[0] if scope.role["read"] == "all" else 0,
    }


TABLES = {"s": "students", "c": "contracts", "p": "payments"}


def _readable(con, scope, entity, rid):
    t = TABLES.get(entity)
    if not t:
        return None
    r = con.execute(f"SELECT * FROM {t} WHERE id=?", (rid,)).fetchone()
    if not r:
        return None
    st = r if entity == "s" else con.execute("SELECT * FROM students WHERE id=?", (r["student_id"],)).fetchone()
    return r if st and scope.can_read(st) else None


@app.get("/api/history/{entity}/{rid}")
def history(entity: str, rid: int, u=Depends(current_user), con=Depends(get_con)):
    if not _readable(con, Scope(u), entity, rid):
        raise HTTPException(404, "Yozuv topilmadi.")
    rows = con.execute("SELECT * FROM history WHERE entity=? AND entity_id=? ORDER BY ts", (entity, rid)).fetchall()
    return [records.history_json(r) for r in rows]


@app.get("/api/history/{entity}")
def history_all(entity: str, u=Depends(current_user), con=Depends(get_con)):
    scope = Scope(u)
    t = TABLES.get(entity)
    if not t:
        raise HTTPException(404)
    out = []
    for h in con.execute("SELECT * FROM history WHERE entity=? ORDER BY ts DESC LIMIT 2000", (entity,)):
        if _readable(con, scope, entity, h["entity_id"]):
            out.append({"id": str(h["entity_id"]), **records.history_json(h)})
        if len(out) >= 500:
            break
    return out


async def _save(request, u, con, fn, rid=None):
    try:
        d = await request.json()
        new_id = fn(con, Scope(u), d, rid, by=actor(u))
    except records.Invalid as e:
        con.rollback()
        return bad(e)
    return {"ok": True, "id": str(new_id)}


@app.post("/api/students")
async def add_student(request: Request, u=Depends(current_user), con=Depends(get_con)):
    res = await _save(request, u, con, records.save_student)
    if isinstance(res, dict):
        res["matched"] = importer.match_pending(con, actor(u))
        con.commit()
    return res


@app.put("/api/students/{rid}")
async def edit_student(rid: int, request: Request, u=Depends(current_user), con=Depends(get_con)):
    return await _save(request, u, con, records.save_student, rid)


@app.post("/api/contracts")
async def add_contract(request: Request, u=Depends(current_user), con=Depends(get_con)):
    return await _save(request, u, con, records.save_contract)


@app.put("/api/contracts/{rid}")
async def edit_contract(rid: int, request: Request, u=Depends(current_user), con=Depends(get_con)):
    return await _save(request, u, con, records.save_contract, rid)


@app.post("/api/payments")
async def add_payment(request: Request, u=Depends(current_user), con=Depends(get_con)):
    return await _save(request, u, con, records.save_payment)


@app.put("/api/payments/{rid}")
async def edit_payment(rid: int, request: Request, u=Depends(current_user), con=Depends(get_con)):
    return await _save(request, u, con, records.save_payment, rid)


@app.post("/api/payments/status")
async def payments_status(request: Request, u=Depends(current_user), con=Depends(get_con)):
    """Tekshiruv navbati: belgilangan to'lovlarga bir yo'la holat qo'yish."""
    d = await request.json()
    status = d.get("status")
    if status not in config.PAYMENT_STATES:
        return bad("Holatni tanlang.")
    ids = [int(x) for x in (d.get("ids") or [])][:5000]
    scope, by, n = Scope(u), actor(u), 0
    for pid in ids:
        p = con.execute("SELECT * FROM payments WHERE id=?", (pid,)).fetchone()
        st = p and con.execute("SELECT * FROM students WHERE id=?", (p["student_id"],)).fetchone()
        if not st or not scope.can_write(st):
            con.rollback()
            return bad("Ba’zi to‘lovlarni o‘zgartirishga ruxsat yo‘q.", 403)
        if p["status"] == status:
            continue
        con.execute("UPDATE payments SET status=?, updated_by=?, updated_at=? WHERE id=?", (status, by, db.now_label(), pid))
        db.add_history(con, "p", pid, "Tekshirildi", by, [{"field": "Holat", "old": p["status"], "next": status}])
        n += 1
    con.commit()
    return {"ok": True, "changed": n}


# ---------- kutilayotgan to'lovlar ----------

def _pending_json(r):
    d = json.loads(r["data"])
    return {"id": str(r["id"]), "pin": r["pinfl"], "hemis": r["hemis_id"], "name": r["name"],
            "amount": d.get("amount"), "date": d.get("date"), "source": r["source"], "transaction": r["txn"],
            "purpose": d.get("purpose", ""), "period": d.get("period", ""), "createdBy": r["created_by"],
            "createdAt": r["created_at"]}


@app.get("/api/pending")
def pending(u=Depends(current_user), con=Depends(get_con)):
    # Talabasi noma'lum to'lov fakultetga bog'lanmagan: faqat hammasini ko'radigan rollar uchun
    if Scope(u).role["read"] != "all":
        return []
    return [_pending_json(r) for r in con.execute("SELECT * FROM pending_payments ORDER BY id DESC")]


@app.post("/api/pending/match")
def pending_match(u=Depends(current_user), con=Depends(get_con)):
    if not Scope(u).can_import:
        return bad("Faqat administrator va bosh buxgalter uchun.", 403)
    n = importer.match_pending(con, actor(u))
    con.commit()
    return {"matched": n}


@app.delete("/api/pending/{pid}")
def pending_delete(pid: int, u=Depends(current_user), con=Depends(get_con)):
    if not Scope(u).can_import:
        return bad("Faqat administrator va bosh buxgalter uchun.", 403)
    con.execute("DELETE FROM pending_payments WHERE id=?", (pid,))
    con.commit()
    return {"ok": True}


# ---------- import ----------

@app.post("/api/import/{kind}")
async def import_file(kind: str, file: UploadFile = File(...), u=Depends(current_user), con=Depends(get_con)):
    scope = Scope(u)
    if not scope.can_import:
        return bad("Import faqat administrator va bosh buxgalter uchun.", 403)
    content = await file.read()
    if len(content) > 30 * 1024 * 1024:
        return bad("Fayl 30 MB dan katta.")
    try:
        return importer.run(con, scope, kind, content, actor(u), file.filename or "")
    except importer.ImportError_ as e:
        con.rollback()
        return bad(e)


@app.get("/api/imports")
def imports_list(u=Depends(current_user), con=Depends(get_con)):
    if not Scope(u).can_import:
        return []
    rows = con.execute("SELECT * FROM imports ORDER BY id DESC LIMIT 30").fetchall()
    last = con.execute("SELECT MAX(id) FROM imports WHERE undone_at=''").fetchone()[0]
    return [{"id": str(r["id"]), "kind": importer.KINDS.get(r["kind"], r["kind"]), "filename": r["filename"],
             "by": r["by"], "at": r["at"], "summary": json.loads(r["summary"]), "undoneBy": r["undone_by"],
             "undoneAt": r["undone_at"], "canUndo": r["id"] == last} for r in rows]


@app.get("/api/inbox")
def inbox_status(u=Depends(current_user)):
    if not Scope(u).can_import:
        return {}
    return inbox.status()


@app.post("/api/imports/{iid}/undo")
def import_undo(iid: int, u=Depends(current_user), con=Depends(get_con)):
    if not Scope(u).can_import:
        return bad("Faqat administrator va bosh buxgalter uchun.", 403)
    try:
        return importer.undo(con, iid, actor(u))
    except importer.ImportError_ as e:
        con.rollback()
        return bad(e)


# ---------- hujjatlar ----------

def _download(content: bytes, filename: str, media: str):
    return RawResponse(content, media_type=media, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}", "Cache-Control": "no-store"})


@app.post("/api/export")
async def export_xlsx(request: Request, u=Depends(current_user)):
    """Saytdagi jadvalni (foydalanuvchi ko'rib turgan ruxsat doirasidagi) Excel faylga aylantiradi."""
    d = await request.json()
    rows = d.get("rows") or []
    if not isinstance(rows, list) or not rows or not all(isinstance(r, list) for r in rows):
        return bad("Jadval bo‘sh.")
    name = records.re.sub(r"[^\w\-]+", "_", str(d.get("name") or "hisobot"))[:60]
    return _download(reports.xlsx(name, rows), f"UniContract_{name}_{db.today()}.xlsx",
                     "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.get("/api/students/{sid}/statement.pdf")
def statement(sid: int, u=Depends(current_user), con=Depends(get_con)):
    st = con.execute("SELECT * FROM students WHERE id=?", (sid,)).fetchone()
    if not st or not Scope(u).can_read(st):
        raise HTTPException(404, "Talaba topilmadi.")
    pdf = reports.statement_pdf(con, sid, actor(u))
    safe = records.re.sub(r"[^\w\-]+", "_", st["name"])[:60]
    return _download(pdf, f"Malumotnoma_{safe}.pdf", "application/pdf")


# ---------- foydalanuvchilar ----------

def _require_manage(u):
    if not ROLES[u["role"]]["manage"]:
        raise HTTPException(403, "Faqat administrator uchun.")


def _user_json(r):
    return {"id": str(r["id"]), "username": r["username"], "fullName": r["full_name"], "role": r["role"],
            "roleName": ROLES[r["role"]]["name"], "readFaculties": split(r["read_faculties"]),
            "writeFaculties": split(r["write_faculties"]), "active": bool(r["active"]), "createdAt": r["created_at"]}


def _user_fields(d):
    role = str(d.get("role", ""))
    if role not in ROLES:
        raise records.Invalid("Rolni tanlang.")
    full = records.as_text(d.get("fullName"), "F.I.Sh.", maxlen=120)
    rf = ",".join(str(x).strip() for x in d.get("readFaculties") or [] if str(x).strip())
    wf = ",".join(str(x).strip() for x in d.get("writeFaculties") or [] if str(x).strip())
    return role, full, rf, wf


def _create_user(con, d):
    role, full, rf, wf = _user_fields(d)
    username = records.as_text(d.get("username"), "Login", maxlen=40)
    if not records.re.fullmatch(r"[A-Za-z0-9_.-]{3,40}", username):
        raise records.Invalid("Login: 3–40 ta lotin harfi, raqam, _ . - belgilari.")
    pw = str(d.get("password", ""))
    if len(pw) < 8:
        raise records.Invalid("Parol kamida 8 belgidan iborat bo‘lsin.")
    if con.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
        raise records.Invalid("Bu login band.")
    cur = con.execute("INSERT INTO users(username, full_name, password_hash, role, read_faculties, write_faculties, created_at)"
                      " VALUES (?,?,?,?,?,?,?)", (username, full, auth.hash_password(pw), role, rf, wf, db.now_label()))
    con.commit()
    return cur.lastrowid


@app.get("/api/users")
def users(u=Depends(current_user), con=Depends(get_con)):
    _require_manage(u)
    last = {r[0]: r[1] for r in con.execute(
        "SELECT user_id, at FROM login_log WHERE id IN (SELECT MAX(id) FROM login_log WHERE event=? GROUP BY user_id)",
        (auth.OK,))}
    return {"users": [_user_json(r) | {"lastLogin": last.get(r["id"], ""),
                                       "lockedMinutes": -(-auth.lock_seconds(con, r["username"]) // 60)}
                      for r in con.execute("SELECT * FROM users ORDER BY role, full_name")],
            "roles": {k: v["name"] for k, v in ROLES.items()}}


@app.get("/api/logins")
def logins(u=Depends(current_user), con=Depends(get_con)):
    """Kirishlar jurnali (oxirgi 300 ta) — faqat administrator."""
    _require_manage(u)
    names = {r["id"]: r["full_name"] for r in con.execute("SELECT id, full_name FROM users")}
    return [{"at": r["at"], "username": r["username"], "name": names.get(r["user_id"], ""), "ip": r["ip"],
             "event": r["event"], "eventName": auth.EVENT_NAMES.get(r["event"], r["event"]), "note": r["note"]}
            for r in con.execute("SELECT * FROM login_log ORDER BY id DESC LIMIT 300")]


@app.post("/api/users/{uid}/unlock")
def unlock_user(uid: int, request: Request, u=Depends(current_user), con=Depends(get_con)):
    _require_manage(u)
    t = con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not t:
        return bad("Foydalanuvchi topilmadi.", 404)
    auth.log_event(con, t["username"], auth.UNLOCK, t["id"], _ip(request), note=actor(u))
    return {"ok": True}


@app.post("/api/users")
async def add_user(request: Request, u=Depends(current_user), con=Depends(get_con)):
    _require_manage(u)
    try:
        return {"ok": True, "id": str(_create_user(con, await request.json()))}
    except records.Invalid as e:
        return bad(e)


@app.put("/api/users/{uid}")
async def edit_user(uid: int, request: Request, u=Depends(current_user), con=Depends(get_con)):
    _require_manage(u)
    d = await request.json()
    try:
        role, full, rf, wf = _user_fields(d)
    except records.Invalid as e:
        return bad(e)
    active = 1 if d.get("active", True) else 0
    if uid == u["id"] and (role != "admin" or not active):
        return bad("O‘zingizning administrator huquqingizni o‘chira olmaysiz.")
    con.execute("UPDATE users SET full_name=?, role=?, read_faculties=?, write_faculties=?, active=? WHERE id=?",
                (full, role, rf, wf, active, uid))
    pw = str(d.get("password") or "")
    if pw:
        if len(pw) < 8:
            return bad("Parol kamida 8 belgidan iborat bo‘lsin.")
        con.execute("UPDATE users SET password_hash=? WHERE id=?", (auth.hash_password(pw), uid))
        con.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
    if not active:
        con.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
    con.commit()
    return {"ok": True}


@app.get("/api/random-password")
def random_password(u=Depends(current_user)):
    _require_manage(u)
    return {"password": secrets.token_urlsafe(9)}

"""Kuzatiladigan papka: shu yerga tashlangan Excel fayllar avtomatik import qilinadi.

HEMIS eksporti, Billing DT-KT, shartnomalar yoki to'lovlar reyestrini `data/kiruvchi/` ga qo'yish
yetarli. Fayl turi avval nomidan (masalan «hemis», «billing», «tolov»), topilmasa sarlavhasidan
aniqlanadi. Import odatdagi import bilan bir xil ishlaydi: import tarixida «Avtomatik import (papka)»
nomi bilan ko'rinadi va kerak bo'lsa bekor qilinadi.

Natija:
  data/kiruvchi/bajarildi/  — import qilingan fayllar (sana-vaqt qo'shimchasi bilan) va natija .txt
  data/kiruvchi/xato/       — o'qib bo'lmagan fayllar va sababi .txt
"""
import asyncio
import io
import logging
import os
import shutil
import time
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook

from . import db, importer
from .roles import Scope

log = logging.getLogger("unicontract.inbox")

ACTOR = "Avtomatik import (papka)"
SYSTEM_USER = {"id": 0, "role": "admin", "read_faculties": "", "write_faculties": "", "full_name": ACTOR}
# Fayl nomidagi so'zlar -> import turi (norm() dan keyingi ko'rinishda, birinchi mos kelgani olinadi)
NAME_HINTS = [
    ("billing", "billing"), ("dt kt", "billing"), ("dtkt", "billing"),
    ("tolov", "payments"), ("tulov", "payments"), ("tushum", "payments"), ("payment", "payments"),
    ("shartnoma", "contracts"), ("kontrakt", "contracts"),
    ("tyutor", "tutors"),
    ("hemis", "students"), ("talaba", "students"), ("kontingent", "students"), ("contingent", "students"),
    ("student", "students"),
]
# Sarlavha bo'yicha tekshirish tartibi: aniqroq turlar avval
DETECT_ORDER = ["billing", "payments", "contracts", "tutors", "students"]
SETTLE_SECONDS = 10   # nusxalash tugashini kutish: shuncha soniya o'zgarmagan fayl olinadi


def inbox_dir() -> Path:
    return Path(os.environ.get("UNICONTRACT_INBOX_DIR") or (db.db_path().parent / "kiruvchi"))


def enabled() -> bool:
    return os.environ.get("UNICONTRACT_INBOX", "1").strip().lower() not in ("0", "no", "false", "yoq", "yo'q")


def interval() -> int:
    try:
        return max(10, int(os.environ.get("UNICONTRACT_INBOX_SECONDS", "60")))
    except ValueError:
        return 60


def kind_from_name(name: str):
    n = importer.norm(Path(name).stem.replace("_", " ").replace("-", " "))
    for word, kind in NAME_HINTS:
        if word in n:
            return kind
    return None


def kind_from_header(content: bytes):
    wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    try:
        ws = wb.worksheets[0]
        for kind in DETECT_ORDER:
            try:
                _, mapping = importer._find_header(ws, kind)
            except importer.ImportError_:
                continue
            if kind == "billing" and not ({"dt", "kt", "reference", "credit"} & mapping.keys()):
                continue
            return kind
    finally:
        wb.close()
    return None


def detect_kind(name: str, content: bytes):
    return kind_from_name(name) or kind_from_header(content)


def _stamp():
    return datetime.now(db.TZ).strftime("%Y%m%d-%H%M%S")


def _move(src: Path, folder: Path, note: str):
    folder.mkdir(parents=True, exist_ok=True)
    dst = folder / f"{src.stem} ({_stamp()}){src.suffix}"
    shutil.move(str(src), dst)
    dst.with_suffix(".txt").write_text(note, encoding="utf-8")
    return dst


def _summary(res: dict) -> str:
    lines = [f"Turi: {res['kind']}", f"Import raqami: {res.get('importId')}",
             f"Yangi: {res.get('created', 0)}", f"Yangilangan: {res.get('updated', 0)}",
             f"O‘zgarmagan: {res.get('unchanged', 0)}"]
    for k, t in (("pending", "Kutilayotgan to‘lovlarga"), ("matched", "Kutilayotgandan bog‘langan"),
                 ("undetermined", "Summa aniqlanmagan")):
        if res.get(k):
            lines.append(f"{t}: {res[k]}")
    if res.get("datesFixed"):
        lines.append("Kun va oyi almashgan sanalar tuzatildi (Sheets/Excel eksporti)")
    if res.get("credentials"):
        lines.append("Yangi tyutor loginlari saytdagi import tarixida emas, shu yerda:")
        lines += [f"  {c.get('full_name', '')}: {c.get('username', '')} / {c.get('password', '')}" for c in res["credentials"]]
    if res.get("skipped"):
        lines.append(f"O‘tkazib yuborilgan qatorlar: {len(res['skipped'])}")
        lines += ["  " + s for s in res["skipped"]]
    return "\n".join(lines) + "\n"


def process_once(folder: Path = None, now: float = None) -> list:
    """Papkadagi tayyor fayllarni import qiladi. -> [(fayl nomi, natija yoki xato matni)]"""
    folder = folder or inbox_dir()
    folder.mkdir(parents=True, exist_ok=True)
    now = now or time.time()
    done = []
    for f in sorted(folder.iterdir(), key=lambda p: p.stat().st_mtime):
        if not f.is_file() or f.name.startswith(("~$", ".")) or f.suffix.lower() not in (".xlsx", ".xlsm"):
            continue
        if now - f.stat().st_mtime < SETTLE_SECONDS:
            continue  # hali nusxalanmoqda
        try:
            content = f.read_bytes()
        except OSError:
            continue  # Excel'da ochiq — keyingi safar
        kind = None
        try:
            kind = detect_kind(f.name, content)
            if not kind:
                raise importer.ImportError_("Fayl turi aniqlanmadi: nomiga «hemis», «shartnoma», «billing» "
                                            "yoki «tolov» so‘zini qo‘shing yoki sarlavhalarni tekshiring.")
            con = db.connect()
            try:
                res = importer.run(con, Scope(SYSTEM_USER), kind, content, ACTOR, f.name)
            finally:
                con.close()
            _move(f, folder / "bajarildi", _summary(res))
            log.info("Avtomatik import: %s -> %s (#%s)", f.name, kind, res.get("importId"))
            done.append((f.name, res))
        except Exception as e:  # bitta fayl xatosi boshqalarini to'xtatmaydi
            msg = str(e) if isinstance(e, ValueError) else f"Kutilmagan xato: {e!r}"
            _move(f, folder / "xato", (f"Turi: {importer.KINDS.get(kind, '—')}\n" if kind else "") + msg + "\n")
            log.warning("Avtomatik import xatosi: %s: %s", f.name, msg)
            done.append((f.name, msg))
    return done


async def watch():
    while True:
        try:
            await asyncio.to_thread(process_once)
        except Exception:
            log.exception("Kuzatiladigan papkani o‘qishda xato")
        await asyncio.sleep(interval())


ONLINE_STALE_MINUTES = 10   # yuklash dasturidan shuncha vaqt xabar bo'lmasa — ishlamayapti


def online_status(now: datetime = None) -> dict:
    """integrations/onlayn/yuklash.py yozgan holat (HEMIS/Billing'dan avtomatik yuklash)."""
    import json
    p = db.db_path().parent / "onlayn_holat.json"
    try:
        st = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    now = now or datetime.now()
    try:
        beat = datetime.fromisoformat(st.get("heartbeat", ""))
        running = (now - beat).total_seconds() < ONLINE_STALE_MINUTES * 60
    except ValueError:
        beat, running = None, False
    sources = [{"key": k, "title": v.get("title", k), "lastOk": v.get("last_ok"), "lastTry": v.get("last_try"),
                "result": v.get("result"), "error": v.get("error"), "needsLogin": bool(v.get("needs_login"))}
               for k, v in sorted(st.get("sources", {}).items())]
    return {"running": running, "heartbeat": st.get("heartbeat"), "sources": sources,
            "needsLogin": any(s["needsLogin"] for s in sources)}


def status() -> dict:
    folder = inbox_dir()
    waiting = [p.name for p in folder.glob("*.xls*") if not p.name.startswith("~$")] if folder.exists() else []
    errors = sorted(((folder / "xato").glob("*.txt")), key=lambda p: p.stat().st_mtime, reverse=True)[:5] \
        if (folder / "xato").exists() else []
    return {"enabled": enabled(), "folder": str(folder), "waiting": waiting, "online": online_status(),
            "errors": [{"file": p.stem, "text": p.read_text(encoding="utf-8")[:500]} for p in errors]}


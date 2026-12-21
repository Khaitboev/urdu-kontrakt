"""HEMIS va Billing'dan eksportlarni avtomatik yuklab olish (OneID sessiyasi orqali).

Parol saqlanmaydi. Dastur alohida Chrome oynasini (o'z profili bilan: web/data/brauzer) ochadi,
siz unda OneID orqali HEMIS va Billing'ga o'zingiz kirasiz. Keyin dastur jadval bo'yicha
eksport tugmasini bosib, faylni web/data/kiruvchi/ ga qo'yadi, sayt uni o'zi import qiladi.
Sessiya tugasa, holat «qayta kirish kerak» bo'ladi: sayt Import sahifasida ko'rsatadi va
bot.env dagi administratorlarga Telegram xabar yuboriladi. Oynada qayta kirsangiz, davom etadi.

Buyruqlar (repo papkasidan):
  python integrations/onlayn/yuklash.py            — doimiy ishlash (oyna ochiq turadi)
  python integrations/onlayn/yuklash.py bir-marta  — hamma manbani hozir bir marta yuklash
  python integrations/onlayn/yuklash.py bir-marta billing_tolov
"""
import hashlib
import json
import logging
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
NOTIFY_REPEAT_HOURS = 6     # «qayta kiring» xabari bir manba uchun ko'pi bilan shuncha soatda bir
LOGIN_RETRY_MINUTES = 2     # «qayta kirish kerak» holatida shuncha daqiqada tekshiriladi
ONCE_LOGIN_WAIT_MINUTES = 15   # bir-marta: oynada kirishni shuncha kutadi
LOGIN_WORDS = ("login", "signin", "sign-in", "auth", "oneid", "sso")
log = logging.getLogger("onlayn")


# ---------- sozlamalar ----------
def data_dir() -> Path:
    if os.environ.get("UNICONTRACT_DB"):
        return Path(os.environ["UNICONTRACT_DB"]).parent
    return ROOT / "web" / "data"


def read_env(path: Path) -> dict:
    out = {}
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return out


def load_config(path: Path = None) -> dict:
    cfg = json.loads((path or HERE / "manbalar.json").read_text(encoding="utf-8"))
    local = data_dir() / "onlayn_manbalar.json"   # kompyuterdagi o'zgartirishlar (git'ga tushmaydi)
    if path is None and local.exists():
        cfg.update(json.loads(local.read_text(encoding="utf-8")))
    return cfg


def year_start() -> int:
    env = read_env(ROOT / "web" / ".env")
    v = os.environ.get("UNICONTRACT_YEAR_START") or env.get("UNICONTRACT_YEAR_START")
    try:
        return int(v)
    except (TypeError, ValueError):
        now = datetime.now()
        return now.year if now.month >= 8 else now.year - 1


def build_url(template: str, cfg: dict, today: datetime = None) -> str:
    today = today or datetime.now()
    return template.format(org=cfg.get("org", ""), edu_year=cfg.get("edu_year", ""),
                           dan=f"01.01.{year_start()}", bugun=today.strftime("%d.%m.%Y"))


def is_login_url(url: str, expected_host: str) -> bool:
    """Sahifa kirish oynasiga qaytib ketganmi (sessiya tugagan)."""
    p = urllib.parse.urlparse(url)
    if p.hostname and expected_host and p.hostname != expected_host:
        return True
    low = (p.path + "?" + p.query).lower()
    return any(w in low for w in LOGIN_WORDS)


# ---------- holat fayli (sayt shuni o'qiydi) ----------
def status_path() -> Path:
    return data_dir() / "onlayn_holat.json"


def load_status() -> dict:
    try:
        return json.loads(status_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"sources": {}}


def save_status(st: dict):
    st["heartbeat"] = datetime.now().isoformat(timespec="seconds")
    p = status_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def _slot(src: dict, now: datetime):
    """«vaqtlar» (masalan ["12:00", "18:00"]) bo'lsa — bugungi eng oxirgi o'tgan vaqt, bo'lmasa None."""
    past = []
    for t in src.get("vaqtlar", []):
        h, m = (int(x) for x in t.split(":"))
        at = now.replace(hour=h, minute=m, second=0, microsecond=0)
        if at <= now:
            past.append(at)
    return max(past) if past else None


def is_due(src: dict, st: dict, now: datetime, hours=(0, 24)) -> bool:
    s = st.get("sources", {}).get(src["kalit"], {})
    if src.get("vaqtlar"):   # belgilangan vaqtlarda (masalan 12:00 va 18:00)
        slot = _slot(src, now)
        if slot is None or (s.get("last_ok") and datetime.fromisoformat(s["last_ok"]) >= slot):
            return False
        if not s.get("last_try") or datetime.fromisoformat(s["last_try"]) < slot:
            return True
        wait = LOGIN_RETRY_MINUTES if s.get("needs_login") else 15   # shu vaqtdagi urinish muvaffaqiyatsiz bo'lsa
        return now - datetime.fromisoformat(s["last_try"]) >= timedelta(minutes=wait)
    if not (hours[0] <= now.hour < hours[1]) and s.get("last_ok"):
        return False   # ish vaqtidan tashqari (birinchi yuklash bundan mustasno)
    last = s.get("last_try")
    if not last:
        return True
    wait = src.get("har_daqiqa", 60)
    if s.get("needs_login"):
        wait = min(wait, LOGIN_RETRY_MINUTES)   # oynada qayta kirilishi bilan tez davom etadi
    elif s.get("error"):
        wait = min(wait, 15)   # xato bo'lsa tezroq qayta urinadi
    return now - datetime.fromisoformat(last) >= timedelta(minutes=wait)


def active_sources(cfg: dict, only=()) -> list:
    """«ochiq»: false bo'lgan manbalar (masalan HEMIS — qo'lda eksport) tashlab ketiladi."""
    return [s for s in cfg["manbalar"] if s.get("ochiq", True) and (not only or s["kalit"] in only)]


def drop_inactive(st: dict, cfg: dict):
    """O'chirilgan manbalarning eski holati saytda «qayta kirish kerak» bo'lib turmasin."""
    keep = {s["kalit"] for s in active_sources(cfg)}
    for k in [k for k in st.get("sources", {}) if k not in keep]:
        del st["sources"][k]


def reset_login_state(st: dict):
    """Dastur ishga tushganda eski «qayta kirish kerak» holatini tozalaydi: hammasi darhol tekshiriladi."""
    for s in st.get("sources", {}).values():
        if s.get("needs_login"):
            s.update(needs_login=False, error=None, last_try=None)


def file_name(src: dict, now: datetime) -> str:
    # Nomidagi so'z sayt importida turini belgilaydi: «tolov», «shartnoma», «hemis» («billing» so'zi bo'lmasin: u DT-KT deb olinadi)
    return f"{src['fayl']}_{now.strftime('%Y%m%d-%H%M')}.xlsx"


def deliver(content: bytes, src: dict, st: dict, inbox: Path, now: datetime) -> str:
    """Faylni kiruvchi papkaga qo'yadi; oldingisi bilan bir xil bo'lsa tashlamaydi."""
    if not content.startswith(b"PK"):
        raise ValueError("Yuklangan fayl Excel (.xlsx) emas")
    digest = hashlib.sha256(content).hexdigest()
    s = st.setdefault("sources", {}).setdefault(src["kalit"], {})
    if s.get("sha") == digest:
        return "o‘zgarmagan"
    inbox.mkdir(parents=True, exist_ok=True)
    tmp = inbox / f".{src['kalit']}.part"
    tmp.write_bytes(content)
    os.replace(tmp, inbox / file_name(src, now))
    s["sha"] = digest
    return "yangi fayl"


def mark(st: dict, src: dict, now: datetime, *, ok=None, error=None, needs_login=False):
    """Natijani yozadi. True — Telegram'ga «qayta kiring» xabarini yuborish kerak: manba muvaffaqiyatli
    yuklangandan keyin bir marta, keyin xabar takrorlanmaydi (NOTIFY_REPEAT_HOURS o'tsa bir eslatma)."""
    s = st.setdefault("sources", {}).setdefault(src["kalit"], {})
    s.update(title=src["nomi"], last_try=now.isoformat(timespec="seconds"),
             error=error, needs_login=needs_login)
    if ok is not None:
        s.update(last_ok=s["last_try"], result=ok)
        s.pop("login_notified", None)
    if not needs_login:
        return False
    sent = s.get("login_notified")
    if sent and now - datetime.fromisoformat(sent) < timedelta(hours=NOTIFY_REPEAT_HOURS):
        return False
    s["login_notified"] = s["last_try"]
    return True


# ---------- Telegram ogohlantirish ----------
def notify(text: str):
    env = read_env(ROOT / "bot" / ".env")
    token = env.get("BOT_TOKEN")
    ids = [x for x in env.get("ADMIN_IDS", "").replace(" ", "").split(",") if x.isdigit()]
    for chat in ids if token else []:
        try:
            data = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
            urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data, timeout=15)
        except Exception as e:
            log.warning("Telegram xabar yuborilmadi: %s", e)


# ---------- brauzer ----------
def open_browser(pw):
    profile = data_dir() / "brauzer"
    profile.mkdir(parents=True, exist_ok=True)
    kw = dict(user_data_dir=str(profile), headless=False, accept_downloads=True,
              viewport=None, args=["--start-maximized"],
              ignore_default_args=["--no-sandbox"])   # Chrome himoya muhiti (sandbox) yoqiq qolsin
    try:
        return pw.chromium.launch_persistent_context(channel="chrome", **kw)   # o'rnatilgan Chrome
    except Exception:
        return pw.chromium.launch_persistent_context(**kw)


# Yozuvsiz (faqat ikonkali) tugmalar, sahifaning yuqori o'ng qismida, chapdan o'ngga
_ICON_BUTTONS_JS = """() => {
  const W = window.innerWidth;
  return [...document.querySelectorAll('button, a.btn, [role=button]')].filter(b => {
    const r = b.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && r.left > W * 0.6 && r.top < 400
      && !(b.innerText || '').trim() && b.querySelector('svg, i, img, span');
  }).sort((a, b) => a.getBoundingClientRect().left - b.getBoundingClientRect().left);
}"""


def _locate(page, sel):
    """«@ikonka:N» — yuqori o'ngdagi N-chi ikonkali tugma (Billing to'lovlar: 1 = Excel, 2 = chop etish)."""
    if sel.startswith("@ikonka:"):
        n = int(sel.split(":", 1)[1])
        page.evaluate("(n) => { document.querySelectorAll('[data-uc-pick]').forEach(e => e.removeAttribute('data-uc-pick'));"
                      " const b = (" + _ICON_BUTTONS_JS + ")()[n - 1]; if (b) b.setAttribute('data-uc-pick', '1'); }", n)
        return page.locator("[data-uc-pick='1']").first
    return page.locator(sel).first


def _dump_buttons(page, path: Path):
    """Tugma topilmasa: sahifadagi tugmalar ro'yxati (selektorni tuzatish uchun)."""
    try:
        rows = page.evaluate(r"""() => [...document.querySelectorAll('button, a.btn, [role=button]')].map(b => {
          const r = b.getBoundingClientRect();
          return Math.round(r.left) + ',' + Math.round(r.top) + '  ' + b.outerHTML.slice(0, 400).replace(/\s+/g, ' ');
        })""")
        path.write_text("\n".join(rows), encoding="utf-8")
    except Exception:
        pass


def _click_download(page, selectors, timeout_ms, api_part=None):
    """Birinchi ko'rinadigan tugmani bosib, faylni kutadi. -> bytes | None (bosildi, fayl yo'q) | False (tugma yo'q).

    Fayl ikki yo'l bilan kelishi mumkin: brauzer yuklashi (download) yoki api_part bo'lgan
    so'rovning javobi (Billing to'lovlari: POST billing-api.edu.uz/StudentPayment/Download)."""
    for sel in selectors:
        try:
            loc = _locate(page, sel)
            if not loc.is_visible(timeout=1500):
                continue
        except Exception:
            continue
        downloads, responses = [], []
        on_dl = downloads.append
        def on_resp(r):
            if api_part and api_part.lower() in r.url.lower():
                responses.append(r)
        page.on("download", on_dl)
        page.on("response", on_resp)
        try:
            loc.click()
            deadline, seen = time.time() + timeout_ms / 1000, 0
            while time.time() < deadline:
                if downloads:
                    return Path(downloads[0].path()).read_bytes()
                for r in responses[seen:]:
                    seen += 1
                    try:
                        body = r.body()
                    except Exception:
                        continue
                    if body[:2] == b"PK":
                        return body
                page.wait_for_timeout(500)
            return None   # bosildi, lekin fayl kelmadi — ikkinchi tugmani tekshiramiz
        finally:
            page.remove_listener("download", on_dl)
            page.remove_listener("response", on_resp)
    return False


def fetch(ctx, src: dict, cfg: dict) -> bytes:
    """Bitta manbadan .xlsx oladi. Sessiya tugagan bo'lsa PermissionError."""
    url = build_url(src["url"], cfg)
    host = urllib.parse.urlparse(url).hostname
    if src.get("yuklash_url"):   # to'g'ridan-to'g'ri fayl manzili (sessiya cookie'lari bilan)
        r = ctx.request.get(build_url(src["yuklash_url"], cfg), timeout=600_000)
        if is_login_url(r.url, host):
            raise PermissionError
        if r.ok and r.body()[:2] == b"PK":
            return r.body()
    page = ctx.new_page()
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=120_000)
        try:
            page.wait_for_load_state("networkidle", timeout=60_000)
        except Exception:
            pass
        if is_login_url(page.url, host):
            raise PermissionError
        wait = src.get("kutish_daqiqa", 3) * 60_000
        dl = _click_download(page, src.get("tugma", []), wait, src.get("javob_url"))
        if not dl:
            dl = _click_download(page, src.get("ikkinchi_tugma", []), 600_000, src.get("javob_url"))
        if not dl:
            shot = data_dir() / "onlayn" / f"{src['kalit']}.png"
            shot.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(shot), full_page=False)
            _dump_buttons(page, shot.with_suffix(".txt"))
            if is_login_url(page.url, host):
                raise PermissionError
            raise RuntimeError(f"Eksport tugmasi topilmadi yoki fayl kelmadi (rasm va tugmalar ro‘yxati: {shot.with_suffix('')}.png/.txt)")
        return dl
    finally:
        page.close()


def run_source(ctx, src, cfg, st, inbox, now=None):
    now = now or datetime.now()
    try:
        res = deliver(fetch(ctx, src, cfg), src, st, inbox, now)
        mark(st, src, now, ok=res)
        log.info("%s: %s", src["nomi"], res)
    except PermissionError:
        if mark(st, src, now, error="Sessiya tugagan: oynada qayta kiring", needs_login=True):
            notify(f"UniContract: {src['nomi']} uchun sessiya tugadi. Sayt kompyuteridagi "
                   f"«UniContract onlayn» oynasida OneID orqali qayta kiring.")
        log.warning("%s: qayta kirish kerak", src["nomi"])
    except Exception as e:
        mark(st, src, now, error=str(e)[:300])
        log.warning("%s: %s", src["nomi"], e)
    save_status(st)


def main(argv):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s",
                        handlers=[logging.StreamHandler(),
                                  logging.FileHandler(data_dir() / "onlayn.log", encoding="utf-8")])
    from playwright.sync_api import sync_playwright
    cfg = load_config()
    once = argv[:1] == ["bir-marta"]
    only = set(argv[1:]) if once else set()
    sources = active_sources(cfg, only)
    if not sources:
        print("Yoqilgan manba yo'q (manbalar.json, «ochiq»).")
        return
    inbox = Path(os.environ.get("UNICONTRACT_INBOX_DIR") or data_dir() / "kiruvchi")
    st = load_status()
    drop_inactive(st, cfg)
    reset_login_state(st)
    st["pid"] = os.getpid()
    with sync_playwright() as pw:
        ctx = open_browser(pw)
        start = ctx.pages[0] if ctx.pages else ctx.new_page()
        start.goto(build_url(sources[0]["url"], cfg), wait_until="domcontentloaded")
        if once:
            for src in sources:
                run_source(ctx, src, cfg, st, inbox)
                deadline = time.time() + ONCE_LOGIN_WAIT_MINUTES * 60
                while st["sources"][src["kalit"]].get("needs_login") and time.time() < deadline:
                    # oynani yopganda sessiya cookie'lari yo'qoladi, shuning uchun shu yerda kirishni kutamiz
                    print(f"{src['nomi']}: oynada OneID orqali kiring, kutyapman...")
                    try:
                        start.wait_for_timeout(20_000)
                    except Exception:
                        break   # oyna yopildi
                    run_source(ctx, src, cfg, st, inbox)
                print(f"{src['nomi']}: {st['sources'][src['kalit']].get('result') or st['sources'][src['kalit']].get('error')}")
            ctx.close()
            return
        print("Oyna ochildi. HEMIS va Billing'ga OneID orqali kiring; dastur jadval bo'yicha yuklab turadi.")
        hours = tuple(cfg.get("ish_soatlari", [0, 24]))
        while True:
            now = datetime.now()
            for src in sources:
                if is_due(src, st, now, hours):
                    run_source(ctx, src, cfg, st, inbox, now)
            save_status(st)
            try:
                start.wait_for_timeout(60_000)
            except Exception:   # oyna yopildi
                log.info("Oyna yopildi, dastur to‘xtadi")
                return


if __name__ == "__main__":
    main(sys.argv[1:])

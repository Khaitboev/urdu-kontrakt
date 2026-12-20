"""Google Sheets -> bot bazasi sinxronlash (faqat o'qish).

Manbalar:
  * Fakultet ishchi fayllari («<Fakultet> 2026-2027»), papkadan avtomatik topiladi:
      - Jami   : talabalar ro'yxati, yillar bo'yicha shartnoma summalari, kredit, qarzdorlik
      - Tushum : to'lovlar (To'lov shakli = Kontrakt/Kredit, Holat = «Noto'g'ri» bo'lsa hisobga olinmaydi)
  * «Shartnoma 2026-2027» (ixtiyoriy): tasdiqlangan shartnomalar raqami va sanasi.

Hisob Jami varag'idagi formulalar bilan bir xil:
  Jami shartnoma = yillar yig'indisi; Kontrakt to'lov = SUMIFS(Tushum; Kontrakt to'lov; Holat<>Noto'g'ri);
  Qarzdorlik (kontrakt) = Jami shartnoma − Kontrakt to'lov.
Ustunlar harf bo'yicha emas, 1-qator sarlavhasi bo'yicha aniqlanadi.
"""
import asyncio
import datetime as dt
import html
import logging
import re
from dataclasses import dataclass, field

import config
from excel_io import cell_amount, cell_jshshir, cell_str

log = logging.getLogger(__name__)

APPROVED = "тасдиқланган"
WRONG = "notogri"


# 429 (limit) va 5xx xatolarida Google so'rovi kutib, qayta yuboriladi (eksponensial kutish)
RETRIES = 5


def explain_error(e):
    """Google xatosini qisqa va tushunarli matnga aylantiradi (HTML belgilarsiz)."""
    status = getattr(getattr(e, "resp", None), "status", None)
    txt = str(e)
    hint = {403: "ruxsat yo'q — fayl service account'ga Viewer sifatida ulashilmagan yoki yuklab olish taqiqlangan",
            404: "fayl topilmadi — o'chirilgan yoki ko'chirilgan",
            429: "Google so'rovlar limiti oshib ketdi — bir necha daqiqadan so'ng qayta urinib ko'ring",
            500: "Google serverida vaqtinchalik xato — keyinroq qayta urinib ko'ring",
            503: "Google serveri vaqtincha javob bermayapti — keyinroq qayta urinib ko'ring"}.get(status)
    if not hint and "Unable to parse range" in txt:
        m = re.search(r"Unable to parse range: '?([^'!]+)", txt)
        hint = f"«{m.group(1)}» varag'i topilmadi" if m else "kerakli varaq topilmadi"
    if not hint:
        m = re.search(r'returned "([^"]+)"', txt)
        hint = m.group(1) if m else txt
    return (f"HTTP {status}: " if status else "") + hint[:200]


def hnorm(s):
    """Sarlavhani solishtirish uchun: kichik harf, apostroflarsiz, belgilar -> _."""
    s = str(s or "").strip().lower()
    s = re.sub(r"[\'`‘’ʻʼ\.]", "", s)
    s = re.sub(r"[^\w]+", "_", s)
    return s.strip("_")


JAMI_FIELDS = {
    "jshshir": ["jshshir", "жшшир", "pinfl"],
    "hemis_id": ["talaba_id", "hemis_id"],
    "name": ["toliq_ismi", "fish", "talaba_fish"],
    "group": ["guruh"],
    "edu_form": ["talim_shakli"],
    "course": ["kurs"],
    "status": ["talaba_statusi"],
    "credit_contract": ["kredit_shartnoma"],
    "credit_paid": ["kredit_tolov"],
    "debt": ["qarzdorlik_kontrakt"],
    # Boshlang'ich qoldiq (ba'zi fakultet fayllarida): Fizika-matematika «давр боши» — shartnomaga qo'shiladi,
    # Intellektual ilmlar «Davr boshiga qoldiq» — qarzdan ayiriladi. Qaysi usul — apply_sync faylning o'zidan aniqlaydi.
    "opening": ["davr_boshiga_qoldiq", "davr_boshi_qoldigi", "davr_boshi_qoldiq", "davr_boshi", "давр_боши",
                "давр_бошига_қолдиқ", "давр_боши_қолдиғи"],
    "tutor": ["tyutor_jshshir", "tyutor"],
}
JAMI_REQUIRED = ["jshshir", "name"]

TUSHUM_FIELDS = {
    "jshshir": ["жшшир", "jshshir"],
    "date": ["sana", "сана"],
    "amount": ["сумма", "summa"],
    "system": ["тулов_тизими", "тўлов_тизими", "tolov_tizimi"],
    "tx": ["транзаксия_id", "tranzaksiya_id"],
    "shakl": ["tolov_shakli"],
    "holat": ["holat"],
    "purpose": ["тўлов_мақсади", "тулов_максади", "тулов_мақсади", "tolov_maqsadi", "maqsad"],
}
# sarlavha topilmasa — skill'da qayd etilgan standart joylashuv
TUSHUM_FALLBACK = {"jshshir": 0, "date": 2, "amount": 3, "system": 4, "tx": 5, "purpose": 6, "shakl": 11, "holat": 12}

CONTRACT_RE = re.compile(r"[BMВМ]\s?-?\s?\d{8,12}\s?/\s?[KTКТktкт]")  # B… bakalavr, M… magistratura (lotin/kirill)


def clean_purpose(text):
    """Bank yozgan to'lov maqsadidan texnik qismlarni olib tashlaydi:
    'PaymentID …~2-курс талабаси … шартнома B34126147425/K … тўлов контракти' -> ma'noli matn.
    -> (tozalangan matn, shartnoma raqami yoki '')"""
    if text is None:
        return "", ""
    s = str(text)
    m = CONTRACT_RE.search(s)
    number = (re.sub(r"[\s\-]", "", m.group()).upper().replace("К", "K").replace("Т", "T")
              .replace("В", "B").replace("М", "M") if m else "")
    s = re.sub(r"#(?:CID|FID|ACC)=[^#]*", " ", s)                 # #CID=…#ACC=…
    parts = [p for p in s.split("~") if len(re.findall(r"[A-Za-zА-Яа-яЎўҚқҒғҲҳ‘’ʻʼ']", p)) >= 8]
    s = parts[-1] if parts else s                                  # oxirgi ma'noli qism
    s = re.sub(r"PaymentID\s+[0-9a-fA-F\- ]{20,}", " ", s)
    s = re.sub(r"\d[\d ]{18,}\d", " ", s)                         # 20+ xonali hisob raqamlari
    s = re.sub(r"^\s*(?:КАЗНАЧЕЙСТВО|KAZNACHEYSTVO|G'AZNA)\s*,?", " ", s, flags=re.I)
    s = re.sub(r"(?:\s*,\s*){2,}", ", ", s)
    s = re.sub(r"\s+", " ", s).strip(" ,.;~")
    return (s[:240] + "…" if len(s) > 240 else s), number
TUSHUM_REQUIRED = ["jshshir", "date", "amount"]

SHARTNOMA_FIELDS = {
    "number": ["шартнома_рақами"],
    "date": ["шартнома_санаси"],
    "jshshir": ["талаба_жшшири", "жшшир"],
    "amount": ["шартнома_суммаси"],
    "status": ["шартнома_ҳолати"],
    "kind": ["асосий_қўшимча_келишув"],
}
SHARTNOMA_REQUIRED = ["number", "jshshir", "status"]


def col_letter(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def map_header(header, fields, fallback=None):
    h = [hnorm(x) for x in header]
    idx = {}
    for key, aliases in fields.items():
        for i, name in enumerate(h):
            if name in aliases:
                idx[key] = i
                break
        else:
            if fallback and key in fallback:
                idx[key] = fallback[key]
    return idx


def year_columns(header):
    return {i: str(x).strip() for i, x in enumerate(header) if re.fullmatch(r"\d{4}-\d{4}", str(x).strip())}


def parse_date(v):
    """Sheets FORMATTED_STRING sanalari: «16.09.2019» (ru) yoki «11/19/2026» (en-US)."""
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):  # seriya raqam (1899-12-30 dan kunlar)
        return (dt.date(1899, 12, 30) + dt.timedelta(days=int(v))).isoformat()
    s = str(v).strip().split(" ")[0]
    fmts = ("%m/%d/%Y", "%d/%m/%Y") if "/" in s else ("%d.%m.%Y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%y")
    for f in fmts:
        try:
            return dt.datetime.strptime(s, f).date().isoformat()
        except ValueError:
            pass
    return None


def academic_year_of(iso):
    y, m = int(iso[:4]), int(iso[5:7])
    y = y if m >= 9 else y - 1
    return f"{y}-{y + 1}"


def num(v):
    try:
        return cell_amount(v) or 0.0
    except (ValueError, TypeError):
        return 0.0


def course_of(v):
    m = re.search(r"\d+", str(v or ""))
    return int(m.group()) if m else None


# ======================= Parserlar (sof funksiyalar, test qilinadi) =======================
def parse_jami(header, cols):
    """cols: {ustun_indeksi: [qiymatlar 2-qatordan]} -> talabalar ro'yxati"""
    idx = map_header(header, JAMI_FIELDS)
    missing = [k for k in JAMI_REQUIRED if k not in idx]
    if missing:
        raise ValueError(f"Jami: ustun topilmadi — {', '.join(missing)}")
    years = year_columns(header)
    n = max((len(v) for v in cols.values()), default=0)
    get = lambda i, r: cols.get(i, [])[r] if r < len(cols.get(i, [])) else None
    out = []
    for r in range(n):
        j = cell_jshshir(get(idx["jshshir"], r))
        if len(j) != 14:
            continue
        out.append({
            "row": r + 2,
            "jshshir": j,
            "name": cell_str(get(idx["name"], r)) or "",
            "hemis_id": cell_str(get(idx["hemis_id"], r)) if "hemis_id" in idx else None,
            "group": cell_str(get(idx["group"], r)) if "group" in idx else None,
            "edu_form": cell_str(get(idx["edu_form"], r)) if "edu_form" in idx else None,
            "course": course_of(get(idx["course"], r)) if "course" in idx else None,
            "status": cell_str(get(idx["status"], r)) if "status" in idx else None,
            "credit_contract": num(get(idx["credit_contract"], r)) if "credit_contract" in idx else 0.0,
            "credit_paid": num(get(idx["credit_paid"], r)) if "credit_paid" in idx else 0.0,
            "sheet_debt": num(get(idx["debt"], r)) if "debt" in idx else None,
            "opening": num(get(idx["opening"], r)) if "opening" in idx else 0.0,
            "tutor": cell_jshshir(get(idx["tutor"], r)) if "tutor" in idx else "",
            "years": {y: num(get(i, r)) for i, y in years.items()},
        })
    return out, idx, years


def parse_tushum(header, cols):
    idx = map_header(header, TUSHUM_FIELDS, TUSHUM_FALLBACK)
    n = max((len(v) for v in cols.values()), default=0)
    get = lambda k, r: (cols.get(idx[k], [])[r] if k in idx and r < len(cols.get(idx[k], [])) else None)
    out, bad = [], 0
    for r in range(n):
        j = cell_jshshir(get("jshshir", r))
        if len(j) != 14:
            continue
        date = parse_date(get("date", r))
        try:
            amount = cell_amount(get("amount", r))
        except (ValueError, TypeError):
            amount = None
        if not date or amount is None:
            bad += 1
            continue
        holat = hnorm(get("holat", r))
        if holat == WRONG:  # bekor qilingan / noto'g'ri — Jami formulasi ham hisobga olmaydi
            continue
        shakl = hnorm(get("shakl", r))
        kind = "kredit" if shakl.startswith("kredit") else "kontrakt" if shakl.startswith("kontrakt") else "boshqa"
        tx = cell_str(get("tx", r)) or f"r{r + 2}"
        purpose, number = clean_purpose(get("purpose", r))
        out.append({"jshshir": j, "date": date, "amount": amount, "kind": kind,
                    "system": cell_str(get("system", r)), "tx": tx, "purpose": purpose, "contract_no": number})
    return out, bad


def parse_shartnoma(header, cols):
    """-> {jshshir: [(raqam, sana, turi, summa), ...]} faqat «Тасдиқланган»."""
    idx = map_header(header, SHARTNOMA_FIELDS)
    if any(k not in idx for k in SHARTNOMA_REQUIRED):
        raise ValueError("Shartnoma: sarlavha mos emas")
    n = max((len(v) for v in cols.values()), default=0)
    get = lambda k, r: (cols.get(idx[k], [])[r] if k in idx and r < len(cols.get(idx[k], [])) else None)
    res = {}
    for r in range(n):
        if str(get("status", r) or "").strip().lower() != APPROVED:
            continue
        j = cell_jshshir(get("jshshir", r))
        if len(j) != 14:
            continue
        res.setdefault(j, []).append((cell_str(get("number", r)), parse_date(get("date", r)),
                                      cell_str(get("kind", r)), num(get("amount", r))))
    return res


# ======================= Google API mijozi =======================
class GoogleClient:
    SCOPES = ["https://www.googleapis.com/auth/spreadsheets.readonly",
              "https://www.googleapis.com/auth/drive.readonly"]

    def __init__(self, cred_path):
        import threading
        from google.oauth2 import service_account
        self._creds = service_account.Credentials.from_service_account_file(cred_path, scopes=self.SCOPES)
        # httplib2 ulanishi bir vaqtda faqat bitta so'rovga mo'ljallangan. Sinxronlash, PDF va jamlanma
        # parallel (turli oqimlarda) ishlagani uchun har bir oqim o'z ulanishiga ega bo'ladi — aks holda
        # so'rovlar javoblari aralashib ketadi (SSL xatolari, boshqa faylning sarlavhasi kelishi).
        self._local = threading.local()

    def _service(self, name, version):
        key = f"{name}_{version}"
        svc = getattr(self._local, key, None)
        if svc is None:
            import google_auth_httplib2
            import httplib2
            from googleapiclient.discovery import build
            http = google_auth_httplib2.AuthorizedHttp(self._creds, http=httplib2.Http(timeout=180))
            svc = build(name, version, http=http, cache_discovery=False)
            setattr(self._local, key, svc)
        return svc

    @property
    def sheets(self):
        return self._service("sheets", "v4")

    @property
    def drive(self):
        return self._service("drive", "v3")

    def list_folder(self, folder_id):
        files, token = [], None
        while True:
            r = self.drive.files().list(
                q=f"'{folder_id}' in parents and mimeType='application/vnd.google-apps.spreadsheet' and trashed=false",
                fields="nextPageToken, files(id,name)", pageToken=token, pageSize=200,
                supportsAllDrives=True, includeItemsFromAllDrives=True).execute(num_retries=RETRIES)
            files += [(f["id"], f["name"]) for f in r.get("files", [])]
            token = r.get("nextPageToken")
            if not token:
                return files

    def sheet_gid(self, sid, title):
        """Varaq nomi bo'yicha uning gid (sheetId) raqami; apostrof turlari farq qilsa ham topadi."""
        r = self.sheets.spreadsheets().get(spreadsheetId=sid, fields="sheets.properties.sheetId,sheets.properties.title").execute(num_retries=RETRIES)
        want = hnorm(title)
        for sh in r.get("sheets", []):
            if hnorm(sh["properties"]["title"]) == want:
                return sh["properties"]["sheetId"]
        return None

    def export_pdf(self, sid, gid):
        """Bitta varaqni Google'ning o'z PDF eksporti orqali oladi (formatlash saqlanadi)."""
        import google_auth_httplib2
        import httplib2
        params = ("format=pdf&gid={gid}&size=A4&portrait=false&fitw=true&gridlines=false&printtitle=false"
                  "&sheetnames=false&pagenum=CENTER&fzr=true&top_margin=0.4&bottom_margin=0.4"
                  "&left_margin=0.3&right_margin=0.3&horizontal_alignment=CENTER").format(gid=gid)
        url = f"https://docs.google.com/spreadsheets/d/{sid}/export?{params}"
        http = google_auth_httplib2.AuthorizedHttp(self._creds, http=httplib2.Http(timeout=180))
        resp, content = http.request(url, "GET")
        if resp.status != 200 or not content.startswith(b"%PDF"):
            raise RuntimeError(f"PDF eksport xatosi (HTTP {resp.status})")
        return content

    def sheet_titles(self, sid):
        r = self.sheets.spreadsheets().get(spreadsheetId=sid, fields="sheets.properties.title").execute(num_retries=RETRIES)
        return [sh["properties"]["title"] for sh in r.get("sheets", [])]

    def title(self, sid):
        return self.sheets.spreadsheets().get(spreadsheetId=sid, fields="properties.title").execute(num_retries=RETRIES)["properties"]["title"]

    def header(self, sid, sheet):
        r = self.sheets.spreadsheets().values().get(spreadsheetId=sid, range=f"'{sheet}'!1:1").execute(num_retries=RETRIES)
        return (r.get("values") or [[]])[0]

    def columns(self, sid, sheet, indexes):
        """Faqat kerakli ustunlarni 2-qatordan oxirigacha o'qiydi -> {indeks: [qiymatlar]}"""
        indexes = sorted(set(indexes))
        if not indexes:
            return {}
        ranges = [f"'{sheet}'!{col_letter(i)}2:{col_letter(i)}" for i in indexes]
        r = self.sheets.spreadsheets().values().batchGet(
            spreadsheetId=sid, ranges=ranges, majorDimension="COLUMNS",
            valueRenderOption="UNFORMATTED_VALUE", dateTimeRenderOption="FORMATTED_STRING").execute(num_retries=RETRIES)
        out = {}
        for i, vr in zip(indexes, r.get("valueRanges", [])):
            out[i] = (vr.get("values") or [[]])[0]
        return out


# ======================= O'qish (sinxron, alohida oqimda ishlaydi) =======================
@dataclass
class FacultyData:
    sheet_id: str
    name: str
    students: list = field(default_factory=list)
    payments: list = field(default_factory=list)
    bad_payments: int = 0
    error: str = ""


def faculty_name_from_title(title):
    return re.sub(r"\s*\d{4}\s*-\s*\d{4}\s*$", "", title).strip() or title


def fetch_all(client):
    if config.GSHEETS_FILE_IDS:
        files = [(sid, client.title(sid)) for sid in config.GSHEETS_FILE_IDS]
    else:
        files = client.list_folder(config.GSHEETS_FOLDER_ID)
    files = [(sid, t) for sid, t in files if not any(w in t.lower() for w in config.SKIP_FILE_WORDS)]
    result = []
    for sid, title in sorted(files, key=lambda x: x[1]):
        fd = FacultyData(sid, faculty_name_from_title(title))
        if hasattr(client, "sheet_titles"):
            try:
                names = {hnorm(t) for t in client.sheet_titles(sid)}
            except Exception as e:
                log.warning("Fayl ochilmadi: %s (%s)", title, str(e)[:150])
                fd.error = explain_error(e)
                result.append(fd)
                continue
            if "jami" not in names or "tushum" not in names:
                log.info("Fakultet fayli emas (Jami/Tushum varag'i yo'q) — o'tkazib yuborildi: %s", title)
                continue
        try:
            jh = client.header(sid, "Jami")
            jidx = map_header(jh, JAMI_FIELDS)
            need = list(jidx.values()) + list(year_columns(jh))
            fd.students, _, _ = parse_jami(jh, client.columns(sid, "Jami", need))
            th = client.header(sid, "Tushum")
            tidx = map_header(th, TUSHUM_FIELDS, TUSHUM_FALLBACK)
            fd.payments, fd.bad_payments = parse_tushum(th, client.columns(sid, "Tushum", tidx.values()))
        except Exception as e:  # bitta fayl xatosi boshqalarini to'xtatmaydi
            log.warning("Fayl o'qilmadi: %s (%s)", title, str(e)[:200])
            fd.error = explain_error(e)
        result.append(fd)
    contracts = {}
    if config.SHARTNOMA_SHEET_ID:
        try:
            sh = client.header(config.SHARTNOMA_SHEET_ID, config.SHARTNOMA_SHEET_NAME)
            sidx = map_header(sh, SHARTNOMA_FIELDS)
            contracts = parse_shartnoma(sh, client.columns(config.SHARTNOMA_SHEET_ID,
                                                           config.SHARTNOMA_SHEET_NAME, sidx.values()))
        except Exception:
            log.exception("Shartnoma fayli o'qilmadi")
    return result, contracts


# ======================= Bazaga yozish =======================
def apply_sync(db, faculties, contracts_map, now=None, title="Google Sheets sinxronlash", contracts_note=True):
    """Bazani Sheets ma'lumoti bilan almashtiradi. -> (hisobot matni, yangi to'lovlar ro'yxati)"""
    now = now or dt.datetime.now()
    conn = db.conn
    first = db.get_meta("last_sync") is None
    old_keys = {(r[0], r[1]) for r in conn.execute("SELECT jshshir, doc_number FROM payments WHERE source='sheets'")}
    seen = {}
    lines, new_payments = [], []
    recent = (now.date() - dt.timedelta(days=30)).isoformat()
    tutors = {r["jshshir"]: r["faculty_id"] for r in db.all("SELECT jshshir, faculty_id FROM staff WHERE role='tutor'")}

    with conn:  # bitta tranzaksiya
        for fd in faculties:
            f = db.one("SELECT * FROM faculties WHERE sheet_id=?", (fd.sheet_id,)) or db.faculty_by_name(fd.name)
            if fd.error and not f:
                lines.append(f"❌ {html.escape(fd.name, quote=False)}: o'qilmadi ({html.escape(fd.error, quote=False)})")
                continue
            if f:
                conn.execute("UPDATE faculties SET sheet_id=?, name=? WHERE id=?", (fd.sheet_id, fd.name, f["id"]))
                fid = f["id"]
            else:
                fid = conn.execute("INSERT INTO faculties(name, sheet_id) VALUES(?,?)", (fd.name, fd.sheet_id)).lastrowid
            if fd.error:
                lines.append(f"❌ {html.escape(fd.name, quote=False)}: o'qilmadi ({html.escape(fd.error, quote=False)}) — eski ma'lumot saqlandi")
                continue

            new_js = []
            dup = 0
            for s in fd.students:
                if s["jshshir"] in seen and seen[s["jshshir"]] != fid:
                    dup += 1
                    continue
                seen[s["jshshir"]] = fid
                new_js.append(s["jshshir"])
            new_set = set(new_js)
            old_js = {r[0] for r in conn.execute(
                "SELECT jshshir FROM students WHERE faculty_id=? AND source='sheets'", (fid,))}
            affected = list(old_js | new_set)
            conn.executemany("DELETE FROM contracts WHERE source='sheets' AND jshshir=?", [(j,) for j in affected])
            conn.executemany("DELETE FROM payments WHERE source='sheets' AND jshshir=?", [(j,) for j in affected])
            conn.executemany("DELETE FROM students WHERE jshshir=? AND source='sheets'",
                             [(j,) for j in old_js - new_set])

            mismatch = []
            for s in fd.students:
                if s["jshshir"] not in new_set or seen.get(s["jshshir"]) != fid:
                    continue
                tutor = s["tutor"] if s["tutor"] and tutors.get(s["tutor"]) == fid else None
                conn.execute(
                    "INSERT INTO students(jshshir,full_name,faculty_id,group_name,course,tutor_jshshir,hemis_id,status,"
                    "edu_form,credit_contract,credit_paid,sheet_debt,site_paid,site_debt,site_prior,source) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'sheets') "
                    "ON CONFLICT(jshshir) DO UPDATE SET full_name=excluded.full_name, faculty_id=excluded.faculty_id, "
                    "group_name=excluded.group_name, course=excluded.course, "
                    "tutor_jshshir=CASE WHEN excluded.tutor_jshshir IS NOT NULL THEN excluded.tutor_jshshir "
                    "  WHEN students.faculty_id=excluded.faculty_id THEN students.tutor_jshshir END, "
                    "hemis_id=excluded.hemis_id, status=excluded.status, edu_form=excluded.edu_form, "
                    "credit_contract=excluded.credit_contract, credit_paid=excluded.credit_paid, "
                    "sheet_debt=excluded.sheet_debt, site_paid=excluded.site_paid, site_debt=excluded.site_debt, "
                    "site_prior=excluded.site_prior, source='sheets'",
                    (s["jshshir"], s["name"], fid, s["group"], s["course"], tutor, s["hemis_id"], s["status"],
                     s["edu_form"], s["credit_contract"], s["credit_paid"], s["sheet_debt"],
                     *(s.get("site") or (None, None, None))))
                for year, amount in s["years"].items():
                    if not amount:
                        continue
                    number, cdate, kind = "—", None, None
                    found = contracts_map.get(s["jshshir"]) if year == config.ACADEMIC_YEAR else None
                    if found:
                        number = ", ".join(c[0] for c in found if c[0])
                        cdate = found[0][1]
                        kind = ", ".join(sorted({c[2] for c in found if c[2]})) or None
                    conn.execute("INSERT OR REPLACE INTO contracts(jshshir,number,academic_year,amount,contract_date,"
                                 "kind,source) VALUES(?,?,?,?,?,?,'sheets')",
                                 (s["jshshir"], number, year, amount, cdate, kind))

            pay_rows, orphan, kontrakt_sum = [], 0, {}
            for p in fd.payments:
                if p["jshshir"] not in new_set or seen.get(p["jshshir"]) != fid:
                    orphan += 1
                    continue
                pay_rows.append((p["jshshir"], academic_year_of(p["date"]), p["amount"], p["date"], p["tx"],
                                 p["kind"], p["system"], p.get("purpose") or "", p.get("contract_no") or ""))
                if p["kind"] == "kontrakt":
                    kontrakt_sum[p["jshshir"]] = kontrakt_sum.get(p["jshshir"], 0) + p["amount"]
                if not first and (p["jshshir"], p["tx"]) not in old_keys and p["date"] >= recent and p["amount"] > 0:
                    new_payments.append((p["jshshir"], p["amount"], p["date"], p["kind"]))
            # bir xil tranzaksiya ID ikki qatorda bo'lsa ham yo'qolmasin
            used, rows2 = set(), []
            for r in pay_rows:
                key = (r[0], r[3], r[2], r[4])
                doc = r[4]
                k = 1
                while key in used:
                    k += 1
                    doc = f"{r[4]}#{k}"
                    key = (r[0], r[3], r[2], doc)
                used.add(key)
                rows2.append((r[0], r[1], r[2], r[3], doc, r[5], r[6], r[7], r[8]))
            conn.executemany("INSERT INTO payments(jshshir,academic_year,amount,pay_date,doc_number,kind,system,"
                             "purpose,contract_no,source) VALUES(?,?,?,?,?,?,?,?,?,'sheets')", rows2)

            # Boshlang'ich qoldiq: faylning o'z «Qarzdorlik (kontrakt)» ustuniga qaysi usul mos kelsa — o'shani olamiz:
            #   "contract" — qoldiq shartnomaga qo'shiladi (Jami shartnoma = SUM(qoldiq … 2026-2027));
            #   "credit"   — qoldiq qarzdan ayiriladi (Qarzdorlik = Jami shartnoma − To'lov − qoldiq).
            ops = {s["jshshir"]: s["opening"] for s in fd.students
                   if s.get("opening") and seen.get(s["jshshir"]) == fid}
            op_mode = None
            if ops:
                fit_a = fit_b = 0
                for s in fd.students:
                    op = ops.get(s["jshshir"])
                    if not op or s["sheet_debt"] is None:
                        continue
                    base = sum(s["years"].values()) - kontrakt_sum.get(s["jshshir"], 0)
                    fit_a += abs(base + op - s["sheet_debt"]) <= 1
                    fit_b += abs(base - op - s["sheet_debt"]) <= 1
                op_mode = "contract" if fit_a >= fit_b else "credit"
                if op_mode == "contract":
                    conn.executemany("INSERT OR REPLACE INTO contracts(jshshir,number,academic_year,amount,contract_date,"
                                     "kind,source) VALUES(?,'—','Davr boshi',?,NULL,'Davr boshi qoldig''i','sheets')",
                                     [(j, op) for j, op in ops.items()])
                else:
                    conn.executemany("INSERT OR IGNORE INTO payments(jshshir,academic_year,amount,pay_date,doc_number,"
                                     "kind,system,purpose,contract_no,source) VALUES(?,'2022-2023',?,'2022-09-01',"
                                     "'davr-boshi','kontrakt','Davr boshiga qoldiq','Davr boshiga qoldiq (o''tgan davrdan)',"
                                     "'','sheets')", [(j, op) for j, op in ops.items()])
                    for j, op in ops.items():
                        kontrakt_sum[j] = kontrakt_sum.get(j, 0) + op

            # Nazorat: bot hisobi Jami!«Qarzdorlik (kontrakt)» bilan mos kelishi kerak
            for s in fd.students:
                if s["sheet_debt"] is None or seen.get(s["jshshir"]) != fid:
                    continue
                calc = sum(s["years"].values()) - kontrakt_sum.get(s["jshshir"], 0)
                if op_mode == "contract":
                    calc += ops.get(s["jshshir"], 0)
                if abs(calc - s["sheet_debt"]) > 1:
                    mismatch.append(s["row"])
            extra = []
            if dup:
                extra.append(f"boshqa faylda ham bor: {dup}")
            if orphan:
                extra.append(f"Jami'da yo'q JSHSHIR to'lovlari: {orphan}")
            if fd.bad_payments:
                extra.append(f"sana/summasi o'qilmagan to'lov: {fd.bad_payments}")
            if ops:
                extra.append(f"davr boshi qoldig'i: {len(ops)} talaba "
                             + ("(shartnomaga qo'shildi)" if op_mode == "contract" else "(qarzdan ayirildi)"))
            if mismatch:
                rows_txt = ", ".join(map(str, mismatch[:10])) + (" …" if len(mismatch) > 10 else "")
                extra.append(f"⚠️ «Qarzdorlik (kontrakt)» bot hisobidan farq qiladi: {len(mismatch)} talaba, "
                             f"Jami qatorlari: {rows_txt} — odatda summa katakda matn sifatida yozilgan bo'ladi")
            lines.append(f"✅ {html.escape(fd.name, quote=False)}: {len(new_set)} talaba, {len(rows2)} to'lov"
                         + (f" ({'; '.join(extra)})" if extra else ""))

        # Sheets fayli endi ro'yxatda yo'q va talaba/xodimi bo'lmagan fakultetlarni olib tashlash
        # (masalan, papkaga qo'yilgan jamlanma fayl tufayli xato yaratilgan bo'sh yozuv)
        keep = {fd.sheet_id for fd in faculties}
        for f in db.all("SELECT id, name, sheet_id FROM faculties WHERE sheet_id IS NOT NULL"):
            if f["sheet_id"] in keep:
                continue
            used = conn.execute("SELECT (SELECT COUNT(*) FROM students WHERE faculty_id=?) + "
                                "(SELECT COUNT(*) FROM staff WHERE faculty_id=?)", (f["id"], f["id"])).fetchone()[0]
            if not used:
                conn.execute("DELETE FROM faculties WHERE id=?", (f["id"],))
                lines.append(f"🧹 «{html.escape(f['name'], quote=False)}» fakultetlar ro'yxatidan olib tashlandi (fakultet fayli emas)")
        db.set_meta("last_sync", now.strftime("%d.%m.%Y %H:%M"))
    report = (f"🔄 <b>{title}</b> — {now.strftime('%d.%m.%Y %H:%M')}\n"
              + ("\n".join(lines) or "Fakultet fayllari topilmadi.")
              + (f"\n📄 «Shartnoma» faylidan tasdiqlangan: {len(contracts_map)} talaba" if contracts_map and contracts_note else ""))
    db.set_meta("last_sync_report", report)
    return report, new_payments


# ======================= Asinxron ishga tushirish =======================
_lock = asyncio.Lock()
_client = None
_pdf_cache = {}  # sheet_id -> (vaqt, pdf baytlar)
_pdf_lock = asyncio.Lock()


async def get_client():
    global _client
    if _client is None:
        _client = await asyncio.to_thread(GoogleClient, config.GOOGLE_CREDENTIALS)
    return _client


async def summary_pdf(sheet_id):
    """Fakultet faylidagi «Umumiy ma'lumot» varag'ining PDF nusxasi (keshlangan)."""
    import time
    async with _pdf_lock:
        hit = _pdf_cache.get(sheet_id)
        if hit and time.monotonic() - hit[0] < config.SUMMARY_PDF_CACHE_MIN * 60:
            return hit[1]
        client = await get_client()
        gid = await asyncio.to_thread(client.sheet_gid, sheet_id, config.SUMMARY_SHEET_NAME)
        if gid is None:
            raise LookupError(f"«{config.SUMMARY_SHEET_NAME}» varag'i fakultet faylida topilmadi")
        pdf = await asyncio.to_thread(client.export_pdf, sheet_id, gid)
        _pdf_cache[sheet_id] = (time.monotonic(), pdf)
        return pdf


async def run_sync(db, bot=None):
    """Sinxronlashni bajaradi; bir vaqtda faqat bittasi ishlaydi."""
    if _lock.locked():
        return "⏳ Sinxronlash allaqachon ketmoqda, birozdan so'ng qayta urinib ko'ring."
    async with _lock:
        try:
            client = await get_client()
            faculties, contracts = await asyncio.to_thread(fetch_all, client)
        except Exception as e:
            log.exception("Sinxronlash xatosi")
            return f"❌ Google Sheets'dan o'qib bo'lmadi: {html.escape(explain_error(e), quote=False)}"
        report, new_payments = apply_sync(db, faculties, contracts)
    if bot and new_payments:
        from handlers.data_entry import notify_payments
        asyncio.create_task(notify_payments(bot, db, [(j, a, d, "kredit to'lovi" if k == "kredit" else "")
                                                      for j, a, d, k in new_payments]))
    return report


async def sync_loop(db, bot):
    while True:
        report = await run_sync(db, bot)
        log.info(re.sub(r"<[^>]+>", "", report))
        await asyncio.sleep(config.SYNC_INTERVAL_MIN * 60)

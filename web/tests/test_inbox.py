"""5-band: kuzatiladigan papkadan avtomatik import."""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests.test_api import H, client, setup_admin, xlsx  # noqa: E402,F401


def put(folder, name, rows, age=60):
    p = folder / name
    p.write_bytes(xlsx(rows))
    t = time.time() - age
    os.utime(p, (t, t))
    return p


def test_inbox_imports_and_sorts(client, tmp_path):  # noqa: F811
    from app import inbox
    setup_admin(client)
    folder = inbox.inbox_dir()
    assert folder == tmp_path / "kiruvchi"
    folder.mkdir(exist_ok=True)
    # nomida tur yo'q — sarlavhadan aniqlanadi (HEMIS)
    put(folder, "eksport 20.12.xlsx", [["F.I.Sh.", "JSHSHIR", "Fakultet", "Guruh"],
                                       ["A", "11111111111111", "Tarix va huquq", "TH-1"]])
    put(folder, "Shartnoma_2026.xlsx", [["JSHSHIR", "2026-2027"], ["11111111111111", 9800000]])
    put(folder, "z_tolovlar.xlsx", [["JSHSHIR", "Sana", "Summa", "Tranzaksiya ID"],
                                    ["11111111111111", "2026-10-01", 3000000, "TX1"]])
    put(folder, "nimadir.xlsx", [["Ustun1", "Ustun2"], [1, 2]])
    (folder / "eslatma.txt").write_text("e'tiborsiz")
    put(folder, "yangi_hemis.xlsx", [["F.I.Sh.", "JSHSHIR", "Fakultet"], ["B", "22222222222222", "Filologiya"]], age=0)

    done = dict(inbox.process_once())
    assert set(done) == {"eksport 20.12.xlsx", "Shartnoma_2026.xlsx", "z_tolovlar.xlsx", "nimadir.xlsx"}
    assert "aniqlanmadi" in done["nimadir.xlsx"]
    d = client.get("/api/data").json()
    assert len(d["students"]) == 1 and d["contracts"][0]["amount"] == 9800000 and len(d["payments"]) == 1
    # yangi nusxalanayotgan fayl kutadi, .txt tegilmaydi
    assert sorted(p.name for p in folder.iterdir() if p.is_file()) == ["eslatma.txt", "yangi_hemis.xlsx"]
    assert len(list((folder / "bajarildi").glob("*.xlsx"))) == 3
    assert len(list((folder / "xato").glob("*.txt"))) == 1
    imports = client.get("/api/imports").json()
    assert {i["by"] for i in imports} == {inbox.ACTOR} and len(imports) == 3
    st = client.get("/api/inbox").json()
    assert st["waiting"] == ["yangi_hemis.xlsx"] and "aniqlanmadi" in st["errors"][0]["text"]


def test_detect_kind_by_header():
    from app import inbox
    from tests.test_api import xlsx as mk
    assert inbox.kind_from_header(mk([["JSHSHIR", "DT", "KT"], ["1", 1, 2]])) == "billing"
    assert inbox.kind_from_header(mk([["ЖШШИР", "Сана", "Сумма"], ["1", "2026-10-01", 5]])) == "payments"
    assert inbox.kind_from_header(mk([["JSHSHIR", "Shartnoma summasi"], ["1", 5]])) == "contracts"
    assert inbox.kind_from_header(mk([["Tyutor", "Guruh"], ["X", "G"]])) == "tutors"
    assert inbox.kind_from_name("Billing DT-KT 20.12.xlsx") == "billing"
    assert inbox.kind_from_name("HEMIS talabalar.xlsx") == "students"

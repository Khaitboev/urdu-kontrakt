"""Billing (billing.edu.uz) eksportlari: «Тўлов шартномаси» va to'lovlar ro'yxati, sarlavhalari asl fayldagidek."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests.test_api import H, client, setup_admin, upload, xlsx  # noqa: E402,F401

CONTRACT_HEAD = ["№", "Id", "Шартнома рақами", "Шартнома санаси", "OTM NOMI", "Талаба Ф.И.Ш", "Талаба ЖШШИРи",
                 "Hemis ID", "Мутахассислик", "Талаба ҳолати", "Таълим шакли", "Шартнома суммаси тури", "Шартнома тури",
                 "Таълим босқичи", "ШҒҲ", "Шартнома суммаси", "Тўланиши керак бўлган сумма", "Шартнома ҳолати",
                 "Шартнома ҳолати(ташқи)", "Асосий / қўшимча келишув"]
PAY_HEAD = ["Ҳужжат санаси", "Факултет номи", "Мутахассислик номи", "Талаба Ф.И.Ш", "Сумма", "Тўлов харакати",
            "Тулов тизими ", "Транзаксия ID", " Тўлов мақсади ", "Банк ҳизмати учун олган пул", "Банкдан ўтган пул",
            "Мунисдан пулни текширган вақти", "Текширилган\t", "Бид", "ОТМ ҳисоб рақами", "Сумма тушган сана",
            "Ўтказилганлик", "G'azna Id", "G'azna sanasi", "Ҳолати"]


def c_row(n, number, date, pin, amount, state="Тасдиқланган", agreement="Asosiy shartnoma"):
    return [n, 1000 + n, number, date, "URGANCH DAVLAT UNIVERSITETI", "TALABA", pin, "3412", "Iqtisodiyot", "O‘qimoqda",
            "Кундузги таълим", "Стипендиясиз", "Базовый шартнома", "2-курс", "4009", amount, "", state, "Қабул қилинди",
            agreement]


def p_row(date, pin, amount, txn, action="Қабул қилинган", system="Munis", state="Тасдиқланган", gdate="-"):
    return [date, "Iqtisodiyot fakulteti", "Iqtisodiyot", f"{pin} ALIYEV ALI", str(amount), action, system, txn,
            "PaymentID x", "100", str(amount - 100), date, "Ha", "BID", None, None, "O'tkazildi", "G1", gdate, state]


def test_billing_exports(client, tmp_path):  # noqa: F811
    from app import inbox
    setup_admin(client)
    upload(client, "students", [["F.I.Sh.", "JSHSHIR", "Fakultet"], ["Aliyev Ali", "11111111111111", "Iqtisodiyot"],
                                ["Vali", "22222222222222", "Iqtisodiyot"]])
    folder = inbox.inbox_dir()
    folder.mkdir(exist_ok=True)
    (folder / "Shartnomalar (2).xlsx").write_bytes(xlsx([[None, None, "Тўлов шартномаси"], CONTRACT_HEAD,
        c_row(1, "B34126168076/K", "12/17/2026", "11111111111111", "9485300.00"),
        c_row(2, "B34126158455/K", "12/07/2026", "11111111111111", "0.00", agreement="Qo`shimcha shartnoma"),
        c_row(3, "B34126100000/K", "10/23/2026", "22222222222222", "9000000.00", state="Бекор килинди")]))
    (folder / "Tolov.xlsx").write_bytes(xlsx([[None] * 20, PAY_HEAD,
        p_row("20.12.2026", "11111111111111", 1588000, "T1", gdate="20.12.2026"),
        p_row("18.12.2026", "11111111111111", 300000, "T2", action="Қайтарилган"),
        p_row("03.12.2026", "11111111111111", 3000000, "T3", state="Рад этилган", system="UzAsbo"),
        p_row("03.12.2026", "99999999999999", 500000, "T4")]))
    import os, time
    for f in folder.glob("*.xlsx"):
        os.utime(f, (time.time() - 60, time.time() - 60))
    done = dict(inbox.process_once())
    assert done["Shartnomalar (2).xlsx"]["kind"] == "Shartnomalar reyestri"
    assert done["Tolov.xlsx"]["kind"] == "To‘lovlar reyestri" and done["Tolov.xlsx"]["pending"] == 1
    d = client.get("/api/data").json()
    c = d["contracts"]
    assert len(c) == 1 and c[0]["amount"] == 9485300 and c[0]["date"] == "2026-12-17" and c[0]["number"] == "B34126168076/K"
    ps = {p["transaction"]: p for p in d["payments"]}
    assert ps["T1"]["amount"] == 1588000 and ps["T1"]["date"] == "2026-12-20" and ps["T1"]["source"] == "Munis"
    assert ps["T2"]["amount"] == -300000  # qaytarilgan
    assert ps["T3"]["status"] == "Noto‘g‘ri" and ps["T3"]["source"] == "UzASBO"
    # buxgalter tekshiruvi qayta importda o'chmaydi
    client.post("/api/payments/status", json={"ids": [ps["T1"]["id"]], "status": "To‘g‘ri"}, headers=H)
    r = upload(client, "payments", [[None] * 20, PAY_HEAD, p_row("20.12.2026", "11111111111111", 1588000, "T1", gdate="20.12.2026")])
    assert r.json()["unchanged"] == 1
    t1 = next(p for p in client.get("/api/data").json()["payments"] if p["transaction"] == "T1")
    assert t1["status"] == "To‘g‘ri"


def test_dates():
    from app.importer import _date
    assert _date("12/17/2026") == "2026-12-17"
    assert _date("17/12/2026") == "2026-12-17"
    assert _date("03.12.2026") == "2026-12-03"
    assert _date("5/6/2026") == "2026-05-06"


def test_sheets_swapped_contract_dates(client):  # noqa: F811
    """Sheets kun.oy tilida o'qigan Billing fayli: «12/05/2026» sana bo'lib 2026-05-12 ga aylangan."""
    from datetime import datetime
    setup_admin(client)
    upload(client, "students", [["F.I.Sh.", "JSHSHIR", "Fakultet"], ["A", "11111111111111", "Iqtisodiyot"],
                                ["B", "22222222222222", "Iqtisodiyot"], ["C", "33333333333333", "Iqtisodiyot"]])
    r = upload(client, "contracts", [CONTRACT_HEAD,
        c_row(1, "N1", datetime(2026, 5, 12), "11111111111111", "9000000"),   # asli 12/05/2026
        c_row(2, "N2", "12/17/2026", "22222222222222", "9000000"),
        c_row(3, "N3", datetime(2026, 7, 9), "33333333333333", "9000000")]).json()   # asli 09/07/2026
    assert r["datesFixed"] is True
    dates = {c["number"]: c["date"] for c in client.get("/api/data").json()["contracts"]}
    assert dates == {"N1": "2026-12-05", "N2": "2026-12-17", "N3": "2026-09-07"}


def test_real_dates_not_swapped(client):  # noqa: F811
    from datetime import datetime
    setup_admin(client)
    upload(client, "students", [["F.I.Sh.", "JSHSHIR", "Fakultet"], ["A", "11111111111111", "Iqtisodiyot"],
                                ["B", "22222222222222", "Iqtisodiyot"]])
    # faqat haqiqiy sanalar (oddiy Excel) yoki faqat matn (Billing eksporti) — o'zgarmaydi
    r = upload(client, "contracts", [CONTRACT_HEAD,
        c_row(1, "N1", datetime(2026, 10, 5), "11111111111111", "9000000"),
        c_row(2, "N2", "17.12.2026", "22222222222222", "9000000")]).json()
    assert "datesFixed" not in r
    dates = {c["number"]: c["date"] for c in client.get("/api/data").json()["contracts"]}
    assert dates == {"N1": "2026-10-05", "N2": "2026-12-17"}

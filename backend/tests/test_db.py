from conftest import YEAR

from kontrakt import calc
from kontrakt.reports import debtors, payments, student_statement


def by_j(rows):
    return {r["jshshir"]: r for r in rows}


def test_scope_rows_current_year(db):
    rows = by_j(db.scope_rows("faculty", 1, YEAR))
    a, b = rows["50000000000001"], rows["50000000000002"]
    assert (a["contract"], a["paid"], a["debt"], a["prior"]) == (10_000_000, 3_000_000, 7_000_000, 0)
    assert (b["contract"], b["paid"], b["debt"]) == (12_000_000, 12_000_000, 0)   # kredit hisoblanmaydi
    assert "50000000000003" not in rows


def test_scope_rows_all_years(db):
    a = by_j(db.scope_rows("all", None, None))["50000000000001"]
    assert (a["contract"], a["paid"], a["debt"]) == (15_000_000, 8_000_000, 7_000_000)


def test_scope_kinds(db):
    assert [r["jshshir"] for r in db.scope_rows("tutor", "30000000000001", YEAR)] == ["50000000000001"]
    assert [r["jshshir"] for r in db.scope_rows("unassigned", 1, YEAR)] == ["50000000000002"]


def test_student_balance(db):
    b = calc.student_balance(db, "50000000000001", YEAR)
    assert (b["total"], b["paid"], b["cur_paid"], b["cur_left"], b["prior"]) == (
        15_000_000, 8_000_000, 3_000_000, 7_000_000, 0)
    assert db.contract_paid("50000000000002") == 13_000_000


def test_percent_lists(db):
    rows = debtors.year_rows(db, 1, YEAR)
    assert {r["jshshir"]: round(r["pct"]) for r in rows} == {"50000000000001": 30, "50000000000002": 100}
    ov = debtors.overview(rows)
    assert ov[25] == (0, 0) and ov[50] == (1, 2_000_000) and ov[100] == (1, 7_000_000)


def test_report_files_build(db):
    for kind, magic in (("pdf", b"%PDF"), ("xlsx", b"PK")):
        name, data, n, need = debtors.build(db, 1, 50, kind, stamp="18.12.2026 10:00")
        assert data.startswith(magic) and n == 1 and need == 2_000_000 and name.endswith(kind)
    name, data = student_statement.build(db, "50000000000001")
    assert data.startswith(b"%PDF")


def test_payments_report(db):
    import datetime as dt
    rows = {r["name"]: r for r in payments.by_faculty(db, "2026-12-17", "2026-12-17")}
    assert rows["Fizika"]["paid"] == 13_000_000 and rows["Tarix"]["paid"] == 0
    assert "13 000 000" in payments.university_text(db, 1, dt.date(2026, 12, 18))

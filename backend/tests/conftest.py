import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from kontrakt.db import DB  # noqa: E402

YEAR = "2026-2027"


@pytest.fixture
def db(tmp_path):
    d = DB(str(tmp_path / "test.db"))
    d.upsert_faculty(1, "Fizika")
    d.upsert_faculty(2, "Tarix")
    d.upsert_staff("30000000000001", "Tyutor A", "tutor", 1, None)
    d.upsert_staff("40000000000001", "Dekan o'rinbosari", "dean", 1, None)
    # A: o'tgan yil qarzi 5 mln, joriy shartnoma 10 mln, to'lov 8 mln -> avval o'tgan yil yopiladi
    d.upsert_student("50000000000001", "Aliyev Ali", 1, "F-1", 2, "30000000000001", None)
    d.upsert_contract("50000000000001", "B1", "2025-2026", 5_000_000, None, None)
    d.upsert_contract("50000000000001", "B2", YEAR, 10_000_000, None, None)
    d.add_payment("50000000000001", YEAR, 8_000_000, "2026-10-01", "P1", None, None)
    # B: to'liq to'lagan + ortiqcha; kredit to'lovi hisobga olinmaydi
    d.upsert_student("50000000000002", "Valiyeva Vali", 1, "F-2", 1, None, None)
    d.upsert_contract("50000000000002", "B3", YEAR, 12_000_000, None, None)
    d.add_payment("50000000000002", YEAR, 13_000_000, "2026-12-17", "P2", None, None)
    d.add_payment("50000000000002", YEAR, 4_000_000, "2026-12-17", "P3", None, None)
    d.conn.execute("UPDATE payments SET kind='kredit' WHERE doc_number='P3'")
    # C: boshqa fakultet, umuman to'lamagan
    d.upsert_student("50000000000003", "Karimov Karim", 2, "T-1", 3, None, None)
    d.upsert_contract("50000000000003", "B4", YEAR, 9_000_000, None, None)
    d.conn.commit()
    return d

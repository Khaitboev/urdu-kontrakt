import pytest

from kontrakt import calc


def test_split_year_prior_debt_closed_first():
    s = calc.split_year(total=15_000_000, paid_all=8_000_000, cur=10_000_000)
    assert s["diff"] == 7_000_000
    assert s["cur_left"] == 7_000_000          # joriy yil qarzi
    assert s["cur_paid"] == 3_000_000          # 8 mln dan 5 mln o'tgan yilga ketdi
    assert s["prior"] == 0


def test_split_year_prior_debt_remains():
    s = calc.split_year(total=15_000_000, paid_all=2_000_000, cur=10_000_000)
    assert s["cur_left"] == 10_000_000 and s["cur_paid"] == 0
    assert s["prior"] == 3_000_000 and s["total_debt"] == 13_000_000


def test_split_year_overpayment():
    s = calc.split_year(total=12_000_000, paid_all=13_000_000, cur=12_000_000)
    assert s["diff"] == -1_000_000 and s["total_debt"] == 0
    assert s["cur_paid"] == 12_000_000 and s["cur_left"] == 0


@pytest.mark.parametrize("threshold,expected_need", [(25, 4_500_000), (50, 7_000_000), (100, 12_000_000)])
def test_debtors_need(threshold, expected_need):
    # joriy 10 mln, o'tgan yil 2 mln qarz, to'lov 0 -> 0%
    r = calc.percent_row({"cur": 10_000_000, "total": 12_000_000, "paid": 0, "course": 1})
    assert r["pct"] == 0 and r["prior"] == 2_000_000
    (d,) = calc.debtors([r], threshold)
    assert d["need"] == expected_need


def test_debtors_threshold_edge():
    r = calc.percent_row({"cur": 10_000_000, "total": 10_000_000, "paid": 5_000_000, "course": 1})
    assert calc.debtors([r], 50) == []          # 50% ga yetgan
    assert len(calc.debtors([r], 75)) == 1


def test_pct_floor():
    assert calc.pct_floor(24.99) == 24.9
    assert calc.pct_floor(25.0) == 25.0


def test_summarize_and_groups():
    rows = [
        {"contract": 10, "paid": 10, "debt": 0, "prior": 0, "total_debt": 0, "course": 1},
        {"contract": 10, "paid": 4, "debt": 6, "prior": 2, "total_debt": 8, "course": 1},
        {"contract": 10, "paid": 0, "debt": 10, "prior": 0, "total_debt": 10, "course": 2},
        {"contract": 0, "paid": 0, "debt": 0, "prior": 3, "total_debt": 3, "course": 3},
    ]
    m = calc.summarize(rows)
    assert (m["students"], m["no_contract"], m["full"], m["partial"], m["zero"]) == (3, 1, 1, 1, 1)
    assert (m["contract"], m["paid"], m["debt"], m["prior"], m["total_debt"]) == (30, 14, 16, 5, 21)
    g = calc.group_totals(rows, "course")
    assert list(g) == [1, 2]                     # 3-kursda shartnoma yo'q — tashlanadi
    assert g[1] == {"n": 2, "contract": 20, "paid": 14, "debt": 6}

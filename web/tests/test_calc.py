"""Yagona hisob yadrosi: app/calc.py va static/calc.js bir xil misollarda bir xil natija beradi."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WEB))

from app import calc  # noqa: E402

CASES = json.loads((WEB / "tests" / "calc_cases.json").read_text(encoding="utf-8"))


def _check(got, expect, where):
    for k, v in expect.items():
        g = got[k]
        if isinstance(v, dict):
            g = {str(kk): vv for kk, vv in g.items()}
            _check(g, v, f"{where}.{k}")
        elif isinstance(v, float) or k == "percent":
            assert abs(g - v) < 1e-6, (where, k, g, v)
        else:
            assert g == v, (where, k, g, v)


def compute(lib):
    """lib: Python calc moduli; JS uchun xuddi shu natijalar node orqali olinadi."""
    return {
        "payments": [lib.paid_sums(c["items"]) for c in CASES["payments"]],
        "contracts": [lib.figures(c["contract"], c["cur"], c["old"]) for c in CASES["contracts"]],
        "billing": [lib.billing(c["contract"]) for c in CASES["billing"]],
    }


def check_all(res):
    for sect in ("payments", "contracts", "billing"):
        for case, got in zip(CASES[sect], res[sect]):
            _check(got, case["expect"], f"{sect}:{case.get('name', '')}")


def test_python_core():
    check_all(compute(calc))


JS = """
const UC=require(process.argv[1]);const C=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8'));
console.log(JSON.stringify({payments:C.payments.map(c=>UC.paidSums(c.items)),
 contracts:C.contracts.map(c=>UC.figures(c.contract,c.cur,c.old)),billing:C.billing.map(c=>UC.billing(c.contract))}));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node o'rnatilmagan")
def test_js_core_matches():
    out = subprocess.run(["node", "-e", JS, str(WEB / "app" / "static" / "calc.js"),
                          str(WEB / "tests" / "calc_cases.json")], capture_output=True, text=True, check=True).stdout
    js = json.loads(out)
    check_all(js)
    py = json.loads(json.dumps(compute(calc)))
    assert js == py  # barcha maydonlar (kutilmaganlari ham) bir xil

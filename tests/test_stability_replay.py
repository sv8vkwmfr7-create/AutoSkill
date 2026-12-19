"""Offline repair plumbing only. Scripted answers are not a model benchmark."""
from pathlib import Path

import pytest

from autoskill import service

from .conftest import FakeLLM

# Oracle for the masked failure, candidate expression, and candidate's own self-tests.
REPLIES = {
    "freight_discount": (149, "(x['net']+(100 if x['net']>=100 else 50))*(1-x.get('off',0)/100)",
                         [({"net": 0}, 50), ({"net": 150}, 250), ({"net": 30, "off": 50}, 40)]),
    "ledger_balance": (True, "sum(r.get('debit',0)-r.get('credit',0) for r in x)==0",
                       [([{"debit": 2}], False), ([{"credit": 1}], False), ([{"debit": 1, "credit": 1}], True)]),
    "pos_reserved": (0, "sum(r['qty'] for r in x if r['wh']==1 and r.get('lot')==2)",
                     [([], 0), ([{"wh": 1, "lot": 2, "qty": 4}], 4), ([{"wh": 1, "qty": 2}], 0)]),
    "order_floor": (False, "x['total']>=0 or x.get('allow')==1",
                    [({"total": 5}, True), ({"total": -3}, False), ({"total": -2, "allow": 1}, True)]),
    "bundle_request": (12, "max(0,x['per']*x['qty']-x.get('requested',0))",
                       [({"per": 1, "qty": 2}, 2), ({"per": 1, "qty": 1}, 1), ({"per": 2, "qty": 4}, 8)]),
    "vanity_number": (list("0100 9992223"),
                      "''.join(dict(zip('ABCDEFGHIJKLMNOPQRSTUVWXYZ','22233344455566677778889999')).get(c.upper(),c) for c in x)",
                      [("A", "2"), ("b9", "29"), ("Z", "9")]),
    "editor_newlines": ("x\ny", r"x.replace('\r\n','\n').replace('\r','\n')",
                        [("", ""), ("a\rb\r", "a\nb\n"), ("c\n", "c\n")]),
    "relative_hours": ("in 2 hours", "('in ' if int(x)>=0 else '')+str(abs(int(x)))+"
                       "(' hour' if abs(int(x))==1 else ' hours')+(' ago' if int(x)<0 else '')",
                       [("0", "in 0 hours"), ("4", "in 4 hours"), ("-5", "5 hours ago")]),
}


@pytest.mark.parametrize("name", REPLIES)
def test_scripted_repair_promotes_and_passes_external_checks(name, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    from bench_repairs import Settings, run
    from business_independent import INDEPENDENT

    case = next(c for c in INDEPENDENT if c[0] == name)
    expected, expr, checks = REPLIES[name]
    candidate = {"description": case[1], "impl_code": f"def run(params):\n    x=params['x']\n    return {expr}\n",
                 "tests": [{"input": {"x": x}, "expected": y} for x, y in checks]}
    model = FakeLLM([{"expected": expected}, candidate])
    model.snapshot_usage = model.usage.copy
    monkeypatch.setattr(service, "LLMClient", lambda settings: model)
    settings = Settings(llm_base_url="http://localhost:9", llm_api_key="offline",
                        embedding_backend="local", vector_store="local")
    row = run(settings, case)
    assert row["status"] == "pass", row
    assert len(model.calls) == 2

"""Application-level API spending limit (tools/api_budget.py)."""
import json
import os
import sys

import pytest

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(TESTS), "tools"))
import api_budget as AB  # noqa: E402
import matching  # noqa: E402

CFG = json.load(open(os.path.join(TESTS, "fixtures", "candidate", "matching.json"), encoding="utf-8"))


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(AB, "LEDGER", str(tmp_path / "api-usage.csv"))
    monkeypatch.setattr(matching, "load", lambda *a, **k: CFG)       # budget $1.00


def test_cost_uses_the_configured_prices():
    assert AB.cost("gpt-4o-mini", 1_000_000, 1_000_000) == pytest.approx(0.75)
    with pytest.raises(KeyError):
        AB.cost("unpriced-model", 10)


def test_an_operation_over_the_remaining_budget_is_refused():
    assert AB.allow("query", 0.50)
    AB.record("index", "gpt-4o-mini", 4_000_000, 400_000, estimated=True)   # $0.84
    assert AB.spent() == pytest.approx(0.84)
    with pytest.raises(AB.BudgetExceeded, match="Not started"):
        AB.allow("query", 0.50)
    assert AB.allow("query", 0.10)


def test_usage_is_logged_with_its_estimate_flag(tmp_path):
    AB.record("query:local", "gpt-4o-mini", 10_000, 1_000, estimated=True)
    rows = open(AB.LEDGER, encoding="utf-8").read().splitlines()
    assert rows[0].startswith("time,operation,model")
    assert rows[1].split(",")[6] == "yes"


def test_index_estimate_counts_the_corpus(tmp_path):
    (tmp_path / "in").mkdir()
    (tmp_path / "in" / "a.txt").write_text("word " * 4000, encoding="utf-8")
    tok, est, cin, cout = AB.estimate_index(str(tmp_path / "in"), "gpt-4o-mini", "text-embedding-3-small")
    assert 3000 < tok < 6000 and cin == tok * AB.INDEX_PASSES and est > 0

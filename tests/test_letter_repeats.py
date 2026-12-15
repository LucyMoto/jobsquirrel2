"""Letter repeats: duplicated logistics fail; other repeated phrases are warnings for review."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import check_documents  # noqa: E402

HEADER = ["", "", "", ""]   # the letterhead paragraphs, skipped as render_letter.py does


def _check(*prose):
    errors, warnings = [], []
    check_documents.check_duplication(HEADER + list(prose), errors, warnings)
    return errors, warnings


def test_a_repeated_phrase_is_a_warning_not_a_failure():
    errors, warnings = _check(
        "I built quarterly forecasting models for the finance committee.",
        "Those quarterly forecasting models guided several spending decisions.")
    assert errors == []
    assert any("quarterly forecasting models" in w for w in warnings)


def test_duplicated_logistics_still_fail():
    errors, _ = _check(
        "I am available immediately for this position.",
        "Should you wish, I am available immediately for an interview.")
    assert any("duplicated logistics" in e for e in errors)

"""One page rules for every caller; a light last page is not a failure when configured."""
import json
import os
import re
import sys

import pytest

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
sys.path.insert(0, TESTS)
sys.path.insert(0, os.path.join(ROOT, "tools"))
from _candidate import have_pdf_tools, make_config, run_tool  # noqa: E402
import cv_fill  # noqa: E402

needs_pdf = pytest.mark.skipif(not have_pdf_tools(), reason="LibreOffice and Poppler are needed")


def _pdf(tmp_path, paragraphs, name):
    from docx import Document
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import cv_target
    d = Document()
    for i in range(paragraphs):
        d.add_paragraph(f"Line {i} of filler text for a page-count test.")
    p = tmp_path / f"{name}.docx"
    d.save(p)
    return cv_target.to_pdf(str(p))


def test_limits_come_from_the_active_config(tmp_path):
    cfg = make_config(tmp_path)
    code = "import sys; sys.path.insert(0, 'tools'); import cv_fill, json; print(json.dumps(cv_fill.limits()))"
    import subprocess
    from _candidate import env_for
    own = json.loads(subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env_for(cfg),
                                    capture_output=True, text=True).stdout)
    assert own == {"min_pages": 1, "max_pages": 2, "min_fill": 0.0, "light_last_page": "info"}
    original = cv_fill.limits()      # the test session runs on the public example config
    assert original == {"min_pages": 2, "max_pages": 2, "min_fill": 0.7, "light_last_page": "fail"}


def test_no_caller_hard_codes_page_limits():
    for tool in ("cv_target.py", "check_documents.py", "finalise_docs.py"):
        src = open(os.path.join(ROOT, "tools", tool), encoding="utf-8").read()
        assert not re.search(r"assess\([^)]*(min_pages|max_pages)\s*=", src), tool
        assert "DEFAULT_MIN_FILL" not in src.replace("cv_fill.DEFAULT_MIN_FILL", "") or tool == "cv_fill.py"


@needs_pdf
def test_one_and_two_pages_pass_three_fail(tmp_path):
    rules = dict(min_pages=1, max_pages=2, min_fill=0.0, light_last_page="info")
    one = _pdf(tmp_path, 20, "one")
    light_two = _pdf(tmp_path, 32, "two")       # spills a few lines onto page 2
    three = _pdf(tmp_path, 70, "three")
    assert cv_fill.assess(one, **rules)[0]
    ok, problems, m = cv_fill.assess(light_two, **rules)
    assert m["pages"] == 2 and m["page"][-1]["fill"] < 0.5 and ok, problems
    ok, problems, m = cv_fill.assess(three, **rules)
    assert m["pages"] == 3 and not ok and "trim to 2" in problems[0]


@needs_pdf
def test_original_rules_still_reject_a_thin_cv(tmp_path):
    one = _pdf(tmp_path, 20, "one")
    ok, problems, _ = cv_fill.assess(one, min_pages=2, max_pages=2, min_fill=0.7, light_last_page="fail")
    assert not ok and "only 1 page" in problems[0]

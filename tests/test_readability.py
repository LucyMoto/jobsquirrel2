"""Independent DOCX/PDF readability against the content pack (tools/check_readability.py)."""
import json
import os
import sys

import pytest

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
sys.path.insert(0, TESTS)
sys.path.insert(0, os.path.join(ROOT, "tools"))
from _candidate import have_pdf_tools, make_config, run_tool  # noqa: E402
import check_readability as CR  # noqa: E402

needs_pdf = pytest.mark.skipif(not have_pdf_tools(), reason="LibreOffice and Poppler are needed")
IDENTITY = {"name": "Ada Example", "email": "ada@example.test", "phone": "+39 000 0000000"}
PACK = {
    "key": "t", "lang": "en",
    "profile": {"text": "Analyst who turns operational data into forecasts and reports.", "facts": ["profile"]},
    "experience": [
        {"id": "acme", "employer": "Acme Analytics", "title": "Freelance Data Analyst", "dates": "2025 - present",
         "bullets": [{"text": "Reduced a product taxonomy from 120 categories to 15 groups (87.5% reduction).",
                      "facts": ["acme-taxonomy"]}]},
        {"id": "shop", "employer": "Example Shop", "title": "Finance Officer", "dates": "2015 - 2024",
         "bullets": [{"text": "Grew cash reserves from €40K to €200K (+400%).", "facts": ["shop-growth"]}]},
    ],
}


def test_normalisation():
    assert CR.normalise("•  Fore-\ncasting   ’models’­") == "forecasting 'models'"


@pytest.fixture(scope="module")
def rendered(tmp_path_factory):
    if not have_pdf_tools():
        pytest.skip("LibreOffice and Poppler are needed")
    tmp = tmp_path_factory.mktemp("read")
    cfg = make_config(tmp)
    src = tmp / "pack.json"
    src.write_text(json.dumps(PACK), encoding="utf-8")
    r = run_tool(cfg, "cv_target.py", "--key", "t", "--content", src, "--out", tmp / "out")
    assert r.returncode == 0, r.stdout + r.stderr
    return cfg, str(tmp / "out" / "Ada_Example_CV_t.docx"), str(tmp / "out" / "Ada_Example_CV_t.pdf"), src


@needs_pdf
def test_matching_docx_and_pdf_pass(rendered):
    cfg, docx, pdf, src = rendered
    r = run_tool(cfg, "check_readability.py", "--cv", docx, "--pack", src)
    assert r.returncode == 0 and "RESULT: PASS" in r.stdout, r.stdout


@needs_pdf
def test_a_dropped_bullet_fails_despite_high_similarity(rendered):
    cfg, docx, pdf, _ = rendered
    pack = json.loads(json.dumps(PACK))
    pack["experience"][1]["bullets"].append({"text": "Prepared quarterly board reports on cash flow.",
                                             "facts": ["shop-budget"]})
    errors, _, ratio = CR.check(docx, pdf, pack, IDENTITY)
    assert ratio > 0.95
    assert any("missing bullet" in e for e in errors)


@needs_pdf
def test_a_dropped_employer_fails(rendered):
    cfg, docx, pdf, _ = rendered
    pack = json.loads(json.dumps(PACK))
    pack["experience"].append({"employer": "Missing Employer Ltd", "title": "Analyst", "dates": "2010 - 2011"})
    errors, _, _ = CR.check(docx, pdf, pack, IDENTITY)
    assert any("missing employer" in e for e in errors)


@needs_pdf
def test_scrambled_order_fails(rendered):
    cfg, docx, pdf, _ = rendered
    pack = json.loads(json.dumps(PACK))
    pack["experience"].reverse()
    errors, _, _ = CR.check(docx, pdf, pack, IDENTITY)
    assert any("reading order" in e for e in errors)


@needs_pdf
def test_original_owner_marker_fails(rendered, monkeypatch):
    cfg, docx, pdf, _ = rendered
    import canonical
    monkeypatch.setattr(canonical, "RULES", {"forbidden": [{"pattern": r"\bAcme\b", "reason": "marker"}]})
    errors, _, _ = CR.check(docx, pdf, PACK, IDENTITY)
    assert any("forbidden content" in e for e in errors)


def test_roles_under_one_employer_are_ordered_by_title():
    pack = {"lang": "en", "experience": [
        {"employer": "Acme", "title": "Lead", "dates": "2010", "bullets": []},
        {"employer": "Acme", "title": "Analyst", "dates": "2005", "bullets": []},
        {"employer": "Other", "title": "Clerk", "dates": "2001", "bullets": []}]}
    seq = [x for x in CR.expected(pack, {})[1] if x[0] != "heading"]
    assert seq == [("employer", "Acme"), ("title", "Analyst"), ("employer", "Other")]

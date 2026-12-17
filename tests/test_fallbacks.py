"""Field fallbacks come only from the candidate's own cv.json; [] means 'leave out'."""
import json
import os
import sys

import pytest
from docx import Document

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS)
sys.path.insert(0, os.path.join(os.path.dirname(TESTS), "tools"))
from _candidate import make_config, run_tool  # noqa: E402


@pytest.fixture
def CT(tmp_path, monkeypatch):
    import cv_target
    import cvdata
    cfg = make_config(tmp_path)
    monkeypatch.setattr(cvdata, "CONFIG_DIR", str(cfg))
    cv_target._VIEWS.clear()
    yield cv_target
    cv_target._VIEWS.clear()


def test_missing_field_uses_the_candidates_own_value(CT):
    edu = CT.field({"lang": "en"}, "education")
    assert [e["text"] for e in edu][0].startswith("BSc Statistics")
    assert CT.field({"lang": "en"}, "headline") == "Data Analyst  ·  Forecasting"


def test_explicit_empty_list_renders_nothing(CT):
    assert CT.field({"certifications": []}, "certifications") == []
    assert CT.field({"profile": ""}, "profile") == ""


def test_required_field_without_data_is_a_clear_error(CT):
    with pytest.raises(ValueError, match="experience"):
        CT.field({"experience": []}, "experience")
    with pytest.raises(ValueError, match="email"):
        CT.field({"email": ""}, "email")


def test_missing_email_stops_rendering(tmp_path):
    cfg = make_config(tmp_path)
    (cfg / "profile.md").write_text("- full name: Ada Example\n", encoding="utf-8")
    r = run_tool(cfg, "cv_target.py", "--key", "t", "--out", tmp_path / "out", "--no-pdf")
    assert r.returncode == 3 and "email" in r.stdout


def test_no_original_owner_or_example_text_in_a_default_cv(tmp_path):
    cfg = make_config(tmp_path)
    r = run_tool(cfg, "cv_target.py", "--key", "t", "--out", tmp_path / "out", "--no-pdf")
    assert r.returncode == 0, r.stdout + r.stderr
    doc = Document(str(tmp_path / "out" / "Ada_Example_CV_t.docx"))
    text = "\n".join(p.text for p in doc.paragraphs)
    for bad in ("Hollas", "Engineering Leader", "Platform architecture", "Most Recent Employer",
                "Your Name", "Senior Engineer"):
        assert bad not in text
    assert "Acme Analytics" in text and "Ada Example" in text

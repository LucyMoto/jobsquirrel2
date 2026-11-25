"""The built-in ATS CV: separate Education / Training / Languages, EN + IT headings."""
import json
import os
import sys

from docx import Document

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _candidate import make_config, run_tool  # noqa: E402


def _render(tmp_path, pack, lang_env="en"):
    cfg = make_config(tmp_path)
    src = tmp_path / "pack.json"
    src.write_text(json.dumps(pack), encoding="utf-8")
    out = tmp_path / "out"
    r = run_tool(cfg, "cv_target.py", "--key", "t", "--content", src, "--out", out, "--no-pdf",
                 CV_LANG=lang_env)
    assert r.returncode == 0, r.stdout + r.stderr
    doc = Document(str(out / "Ada_Example_CV_t.docx"))
    return [p.text for p in doc.paragraphs if p.text.strip()]


def _headings(lines):
    return [l for l in lines if l.isupper() and len(l) > 3]


def test_separate_education_training_and_languages(tmp_path):
    lines = _render(tmp_path, {"key": "t", "lang": "en"})
    heads = _headings(lines)
    assert heads[-3:] == ["EDUCATION", "TRAINING AND CERTIFICATIONS", "LANGUAGES"]
    edu = lines[lines.index("EDUCATION") + 1]
    train = lines[lines.index("TRAINING AND CERTIFICATIONS") + 1]
    assert "BSc Statistics" in edu and "Bootcamp" not in edu
    assert "SQL Bootcamp" in train
    assert any("English - fluent (C1)" in l for l in lines)
    assert "EDUCATION AND CERTIFICATIONS" not in heads


def test_italian_headings_and_content(tmp_path):
    lines = _render(tmp_path, {"key": "t", "lang": "it"})
    heads = _headings(lines)
    for h in ("PROFILO PROFESSIONALE", "ESPERIENZA PROFESSIONALE", "ISTRUZIONE",
              "FORMAZIONE E CERTIFICAZIONI", "LINGUE"):
        assert h in heads
    assert any("2025 - presente" in l for l in lines)
    assert any("Laurea in Statistica" in l for l in lines)


def test_empty_sections_are_omitted(tmp_path):
    lines = _render(tmp_path, {"key": "t", "lang": "en", "certifications": [], "selected_work": [],
                               "skills": []})
    heads = _headings(lines)
    assert "TRAINING AND CERTIFICATIONS" not in heads
    assert "SELECTED WORK" not in heads and "CORE SKILLS" not in heads
    assert "EDUCATION" in heads and "LANGUAGES" in heads


def test_fact_ids_are_never_rendered(tmp_path):
    lines = _render(tmp_path, {"key": "t", "lang": "en"})
    text = "\n".join(lines)
    for fid in ("acme-taxonomy", "shop-growth", "q-bsc", "lang-en", "proj-demand"):
        assert fid not in text


def test_language_marked_not_default_is_left_out_but_still_citable():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
    import cvdata
    doc = {"facts": {"languages": [
        {"id": "lang-en", "language": {"en": "English"}, "level": {"en": "native"}},
        {"id": "lang-fr", "language": {"en": "French"}, "level": {"en": "basic"}, "default": False}]},
        "wording": {}}
    view = cvdata.legacy(doc, "en")
    assert view["languages"] == ["English - native"]
    assert "lang-fr" in cvdata.index(doc)
    assert "only if relevant" in cvdata.context_markdown(doc)

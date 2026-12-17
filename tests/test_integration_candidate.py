"""Integration: one English and one Italian application from the REAL candidate config.

Skipped unless config/ holds a structured cv.json (a configured installation).
Everything is written to a temporary directory; nothing is committed. A test
email is supplied through CV_EMAIL only if profile.md has none yet.
"""
import json
import os
import subprocess
import sys

import pytest

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
REAL = os.path.join(ROOT, "config")
sys.path.insert(0, TESTS)
from _candidate import have_pdf_tools  # noqa: E402


def _structured():
    try:
        return "facts" in json.load(open(os.path.join(REAL, "cv.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return False


pytestmark = [pytest.mark.skipif(not _structured(), reason="no configured candidate in config/"),
              pytest.mark.skipif(not have_pdf_tools(), reason="LibreOffice and Poppler are needed")]


def _env():
    env = dict(os.environ, JOBSQUIRREL_CONFIG_DIR=REAL, PYTHONUTF8="1")
    env.setdefault("CV_EMAIL", "integration@test.invalid")
    return env


def _tool(*args):
    return subprocess.run([sys.executable, *map(str, args)], cwd=ROOT, env=_env(), capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=300)


def _pack(lang):
    code = ("import sys, json; sys.path.insert(0, 'tools'); import cvdata; "
            f"print(json.dumps(cvdata.legacy(cvdata.raw(), '{lang}', with_ids=True)))")
    view = json.loads(_tool("-c", code).stdout)
    exp = view["experience"]
    keep = {e["id"]: e["bullets"][:3] for e in exp[:3]}           # most recent roles, top bullets
    return {"key": f"it-{lang}", "lang": lang, "profile": view["profile_default"],
            "skills": view["skills"][:5],
            "experience": [dict(e, bullets=keep.get(e["id"], e["bullets"][:1])) for e in exp[:6]],
            "selected_work": view["projects"][:2], "education": view["education"],
            "certifications": view["certifications"][:2], "languages": view["sidebar"]["languages"]}


@pytest.mark.parametrize("lang", ["en", "it"])
def test_application_renders_and_passes_every_document_check(tmp_path, lang):
    pack = _pack(lang)
    src = tmp_path / "pack.json"
    src.write_text(json.dumps(pack, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "out"
    r = _tool("tools/cv_target.py", "--key", f"it-{lang}", "--content", src, "--out", out, "--require-fill")
    assert r.returncode == 0 and "RESULT: FILL PASS" in r.stdout, r.stdout + r.stderr
    docx = next(out.glob(f"*_CV_it-{lang}.docx"))
    r = _tool("tools/claims.py", "--pack", src)
    assert r.returncode == 0, r.stdout
    r = _tool("tools/check_readability.py", "--cv", docx, "--pack", src)
    assert r.returncode == 0, r.stdout
    text = _tool("-c", f"import docx; print('\\n'.join(p.text for p in docx.Document(r'{docx}').paragraphs))").stdout
    heads = ("ISTRUZIONE", "LINGUE") if lang == "it" else ("EDUCATION", "LANGUAGES")
    for h in heads:
        assert h in text
    for bad in ("Hollas", "Engineering Leader"):
        assert bad not in text

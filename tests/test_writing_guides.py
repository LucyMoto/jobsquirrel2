"""The CV and letter guides: the candidate's private guide wins over the public one, and stays out of git."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import prepare_role  # noqa: E402


def test_the_public_guide_is_used_when_there_is_no_private_one(tmp_path):
    assert prepare_role.guide("cv", root=str(tmp_path)) == "docs/CV-CONTENT.md"
    assert prepare_role.guide("letter", root=str(tmp_path)) == "docs/COVER-LETTER.md"


def test_the_private_guide_wins_when_it_exists(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "cv-guide.md").write_text("# CV guide\n", encoding="utf-8")
    assert prepare_role.guide("cv", root=str(tmp_path)) == "config/cv-guide.md"
    assert prepare_role.guide("letter", root=str(tmp_path)) == "docs/COVER-LETTER.md"
    (tmp_path / "config" / "cover-letter.md").write_text("# Letter guide\n", encoding="utf-8")
    assert prepare_role.guide("letter", root=str(tmp_path)) == "config/cover-letter.md"


def test_private_guides_are_never_committed():
    ignored = open(os.path.join(ROOT, ".gitignore"), encoding="utf-8").read().splitlines()
    for kind in ("cv", "letter"):
        assert prepare_role.GUIDES[kind][0] in ignored

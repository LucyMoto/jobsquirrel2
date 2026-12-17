"""tools/cv_prefix.sh resolves the CV/letter filename prefix like cv_builder._filename_prefix()."""
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import cv_builder  # noqa: E402

PY = sys.executable.replace(os.sep, "/")


def _shell_prefix(tmp_path, profile, env):
    p = tmp_path / "profile.md"
    p.write_bytes(profile.encode("utf-8"))
    script = f'set -- a b; PY="{PY}"; PROFILE="{p.as_posix()}"; CV_PREFIX="{env}"; ' \
             f'. "{os.path.join(ROOT, "tools", "cv_prefix.sh").replace(os.sep, "/")}"; ' \
             'echo "$CV_PREFIX|$#"; bash -c \'echo "$CV_PREFIX"\''
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    return r.stdout.split(), r.stderr


@pytest.mark.parametrize("profile, env, expected", [
    ("- full name: Jane Q Doe\n- file name prefix: DOE_Jane\n", "", "DOE_Jane"),
    ("- full name: Jane Q Doe\n- file name prefix:\n", "", "Jane_Doe"),
    ("- full name: Jane\n", "", "Jane"),
    ("- email: x@example.com\n", "", "CV"),
    ("- file name prefix: DOE_Jane\n", "OVERRIDE", "OVERRIDE"),
    ("- full name: Niccolò D'Amico\n", "", "Niccolo_DAmico"),          # accents folded, quote dropped
    ("- file name prefix: DOE/Jane: CV\n", "", "DOEJane_CV"),           # never a path separator
])
def test_cv_prefix_matches_cv_builder_order(tmp_path, profile, env, expected):
    out, err = _shell_prefix(tmp_path, profile, env)
    # the caller's arguments survive, and the prefix is exported to child processes
    assert out == [f"{expected}|2", expected], err


@pytest.mark.parametrize("raw, expected", [
    ("Niccolò_D'Amico", "Niccolo_DAmico"), ("DOE/Jane: CV", "DOEJane_CV"), ("SURNAME_First", "SURNAME_First"),
])
def test_python_prefix_uses_the_same_rule(raw, expected):
    assert cv_builder._safe_prefix(raw) == expected

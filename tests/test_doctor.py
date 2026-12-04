"""doctor.py emits a machine-readable health report, and its exit code tracks it."""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCTOR = os.path.join(ROOT, "tools", "doctor.py")


def test_doctor_json_shape_and_exit_code():
    r = subprocess.run([sys.executable, DOCTOR, "--json"],
                       capture_output=True, text=True, timeout=60)
    data = json.loads(r.stdout)
    assert isinstance(data.get("ok"), bool)
    assert isinstance(data.get("checks"), list) and data["checks"]
    for c in data["checks"]:
        assert {"name", "status", "detail"} <= set(c)
        assert c["status"] in ("pass", "warn", "fail")
    # exit code must agree with the reported result
    assert r.returncode == (0 if data["ok"] else 1)


def test_the_word_example_in_a_real_sentence_is_not_a_placeholder(tmp_path):
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import doctor
    real = tmp_path / "profile.md"
    real.write_text("# Profile\nCleaned survey data with unreliable fields (for example dates in the future).\n",
                    encoding="utf-8")
    assert doctor.config_problems(str(real)) == []
    template = tmp_path / "template" / "profile.md"
    template.parent.mkdir()
    template.write_text("# Profile\nName: Your Name\n", encoding="utf-8")
    assert doctor.config_problems(str(template))

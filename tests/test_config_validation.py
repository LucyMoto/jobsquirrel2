"""A configured candidate needs a valid matching.json; the original rules are never substituted."""
import json
import os
import sys

import pytest

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS)
sys.path.insert(0, os.path.join(os.path.dirname(TESTS), "tools"))
from _candidate import make_config, run_tool  # noqa: E402
import init_config  # noqa: E402
import matching  # noqa: E402


def test_valid_candidate_config_passes(tmp_path):
    cfg = make_config(tmp_path)
    assert init_config.validate_config(str(cfg)) == []


def test_missing_matching_json_is_an_error_not_a_fallback(tmp_path):
    cfg = make_config(tmp_path)
    (cfg / "matching.json").unlink()
    problems = init_config.validate_config(str(cfg))
    assert any("matching.json is required" in p for p in problems)
    with pytest.raises(matching.ConfigError):
        matching.config_path(str(cfg))


def test_invalid_matching_json_is_an_error(tmp_path):
    cfg = make_config(tmp_path)
    data = json.loads((cfg / "matching.json").read_text(encoding="utf-8"))
    data["alignment"]["match"] = "fuzzy"
    data["cv"]["min_pages"] = 3
    (cfg / "matching.json").write_text(json.dumps(data), encoding="utf-8")
    problems = " ".join(init_config.validate_config(str(cfg)))
    assert "alignment.match" in problems and "min_pages" in problems


def test_unconfigured_install_may_use_the_example_rules(tmp_path):
    cfg = tmp_path / "config"
    cfg.mkdir()
    example = os.environ["JOBSQUIRREL_CONFIG_DIR"]
    for name in os.listdir(example):
        (cfg / name).write_bytes(open(os.path.join(example, name), "rb").read())
    assert not matching.candidate_configured(str(cfg))
    assert matching.config_path(str(cfg)).endswith("matching.example.json")
    assert init_config.validate_config(str(cfg)) == []


def test_tools_refuse_to_run_on_an_invalid_config(tmp_path):
    cfg = make_config(tmp_path)
    (cfg / "matching.json").unlink()
    r = run_tool(cfg, "fit_report.py", "--jd", os.path.join(TESTS, "fixtures", "jd", "en_data_scientist.md"))
    assert r.returncode == 2 and "matching.json is required" in r.stdout
    r = run_tool(cfg, "check_alignment.py", "--cv", "x.docx", "--jd", "y.md")
    assert r.returncode == 2 and "configuration" in r.stdout

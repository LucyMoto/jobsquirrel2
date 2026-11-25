"""A synthetic, fully configured candidate for tests (no real person's data)."""
import os
import shutil
import subprocess
import sys

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
FIXTURE = os.path.join(TESTS, "fixtures", "candidate")
JD = os.path.join(TESTS, "fixtures", "jd")


def make_config(tmp_path):
    """A config/ directory for the synthetic candidate 'Ada Example'."""
    cfg = tmp_path / "config"
    cfg.mkdir()
    for name in os.listdir(FIXTURE):
        shutil.copyfile(os.path.join(FIXTURE, name), cfg / name)
    example_dir = os.environ.get("JOBSQUIRREL_CONFIG_DIR") or os.path.join(ROOT, "config")
    for name in os.listdir(example_dir):
        if ".example." in name and not (cfg / name).exists():
            shutil.copyfile(os.path.join(example_dir, name), cfg / name)
    (cfg / "canonical-facts.json").write_text(
        '{"replace": [], "forbidden": [{"pattern": "\\\\bHollas\\\\b", "reason": "not this candidate"},'
        ' {"pattern": "\\\\bEngineering Leader\\\\b", "reason": "not this candidate"}]}', encoding="utf-8")
    return cfg


def env_for(cfg, **extra):
    env = dict(os.environ, JOBSQUIRREL_CONFIG_DIR=str(cfg), PYTHONUTF8="1")
    env.update(extra)
    return env


def run_tool(cfg, tool, *args, **extra_env):
    return subprocess.run([sys.executable, os.path.join(ROOT, "tools", tool), *map(str, args)],
                          cwd=ROOT, env=env_for(cfg, **extra_env), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=300)


def have_pdf_tools():
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import sysbin
    return bool(sysbin.find_exe("soffice") and sysbin.find_exe("pdftotext") and sysbin.find_exe("pdfinfo"))

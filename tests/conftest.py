"""Run the test suite against the public example configuration.

A configured installation keeps a real candidate's files in config/ (profile.md,
cv.json, matching.json, ...). Tests must never read or depend on those, so the
whole session points JOBSQUIRREL_CONFIG_DIR at a temporary copy of the
*.example.* files: the tools then behave exactly as an unconfigured install.
Tests that need a configured candidate build their own config directory.
Sandbox tests that copy tools/ into their own ROOT drop the variable from the
environment they pass to subprocesses, so they keep using their own config/.

This runs before any test module imports a tool, because the tools resolve the
config directory at import time.
"""
import os
import shutil
import tempfile

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_CFG = tempfile.mkdtemp(prefix="jobsquirrel-example-config-")
for _name in os.listdir(os.path.join(_ROOT, "config")):
    if ".example." in _name or _name == "ontology.json":
        shutil.copyfile(os.path.join(_ROOT, "config", _name), os.path.join(_CFG, _name))
os.environ["JOBSQUIRREL_CONFIG_DIR"] = _CFG


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_CFG, ignore_errors=True)

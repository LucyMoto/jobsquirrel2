"""The "readonly" setting limits the Google permissions to reading mail."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import google_config as GC  # noqa: E402

READ = ["https://www.googleapis.com/auth/gmail.readonly"]


@pytest.mark.parametrize("cfg,only_read", [({"readonly": True}, True), ({"readonly": False}, False), ({}, False)])
def test_scopes_follow_the_setting(tmp_path, monkeypatch, cfg, only_read):
    path = tmp_path / "google.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    monkeypatch.setattr(GC, "CONFIG", str(path))
    got = GC.scopes()
    assert (got == READ) is only_read
    assert got[0] == READ[0]


def test_saving_paths_keeps_the_setting(tmp_path, monkeypatch):
    path = tmp_path / "google.json"
    path.write_text(json.dumps({"readonly": True}), encoding="utf-8")
    monkeypatch.setattr(GC, "CONFIG", str(path))
    monkeypatch.setattr(GC, "load", lambda: {})
    GC.save({"token": "t.json"})
    assert json.loads(path.read_text(encoding="utf-8"))["readonly"] is True
    assert GC.scopes() == READ

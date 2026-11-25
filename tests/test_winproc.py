"""Background processes: liveness without signals, and stopping a whole tree."""
import os
import subprocess
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import sysbin  # noqa: E402
import winproc  # noqa: E402

SLEEP = [sys.executable, "-c", "import time; time.sleep(60)"]


def _wait(cond, seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.1)
    return False


def test_alive_does_not_disturb_the_process_and_sees_it_end():
    p = winproc.popen(SLEEP)
    try:
        for _ in range(5):
            assert winproc.alive(p.pid)
        assert p.poll() is None          # checking must never interrupt it
    finally:
        p.kill()
        p.wait()
    if os.name == "nt":                  # a POSIX child is reaped by wait()
        assert not winproc.alive(p.pid)


@pytest.mark.parametrize("bad", [0, -1, None, "", "abc"])
def test_alive_rejects_invalid_pids(bad):
    assert not winproc.alive(bad)


@pytest.mark.skipif(os.name != "nt", reason="start times are only checked on Windows")
def test_reused_pid_is_not_ours():
    p = winproc.popen(SLEEP)
    try:
        assert winproc.alive(p.pid, time.time())
        hour_ago = time.time() - 3600
        assert not winproc.alive(p.pid, hour_ago)
        winproc._JOBS.pop(p.pid)         # as after a dashboard restart
        assert not winproc.stop(p.pid, hour_ago)
        assert p.poll() is None
        assert winproc.stop(p.pid, time.time())
    finally:
        p.kill()
        p.wait()


def _bash_tree(tmp_path):
    """A script whose timeout-wrapped, piped grandchild writes its own pid."""
    (tmp_path / "inner.sh").write_bytes(
        b'#!/usr/bin/env bash\n"$PYX" -c "import os,sys,time;'
        b"open(sys.argv[1],'w').write(str(os.getpid()));time.sleep(60)\" \"$1\" 2>&1 | tee /dev/null\n")
    (tmp_path / "outer.sh").write_bytes(
        b'#!/usr/bin/env bash\nw() { bash "$1/inner.sh" "$1/$2"; }\nw "$1" a & w "$1" b & wait\n')
    env = dict(os.environ, PYX=sys.executable.replace("\\", "/"))
    root = str(tmp_path).replace("\\", "/")
    p = winproc.popen(["bash", root + "/outer.sh", root], env=env, stdout=subprocess.DEVNULL)
    files = [tmp_path / "a", tmp_path / "b"]
    assert _wait(lambda: all(f.exists() and f.read_text().strip() for f in files), 30)
    return p, [int(f.read_text()) for f in files]


@pytest.mark.skipif(not sysbin.find_exe("bash"), reason="bash not found")
def test_stop_ends_every_grandchild(tmp_path):
    p, pids = _bash_tree(tmp_path)
    assert all(winproc.alive(x) for x in pids)
    assert winproc.stop(p.pid)
    assert _wait(lambda: not any(winproc.alive(x) for x in pids))
    p.wait(timeout=10)


@pytest.mark.skipif(os.name != "nt", reason="Windows only")
def test_bash_is_git_bash_never_wsl(monkeypatch):
    monkeypatch.setenv("PATH", r"C:\Windows\System32")   # as from PowerShell
    exe = sysbin.find_exe("bash")
    assert exe and "system32" not in exe.lower() and "windowsapps" not in exe.lower()
    assert winproc.command(["bash", "-c", "x"])[0] == exe
    assert winproc.command(["python", "x"]) == ["python", "x"]

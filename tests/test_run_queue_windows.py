"""run_queue.sh on Windows: prepare-only, one role at a time, with a stub agent."""
import json
import os
import subprocess
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from _links import link_dir  # noqa: E402
import sysbin  # noqa: E402
import winproc  # noqa: E402

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows (Git Bash) only")

# A native program, as Claude Code is: it records the prompt exactly as received.
STUB = '''\
import os, re, subprocess, sys, time
p = sys.argv[1]
company = re.search(r"^Company[^:]*: (.*)$", p, re.M).group(1)
role = re.search(r"^Role: (.*)$", p, re.M).group(1)
box = os.environ["BOX"]
with open(os.path.join(box, "calls"), "a", encoding="utf-8") as fh:
    fh.write(f"{company}|{role}\\n")
with open(os.path.join(box, company + ".prompt"), "w", encoding="utf-8", newline="") as fh:
    fh.write(p)
if role.startswith("Slow"):
    c = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(90)"])
    with open(os.path.join(box, "child.pid"), "w") as fh:
        fh.write(str(c.pid))
    time.sleep(90)
print(f"STATUS {company} | {role} | PREPARED | stub")
'''


def _posix(p):
    return str(p).replace("\\", "/")


def _sandbox(tmp_path, rows, newline="\r\n"):
    root = tmp_path / "root"
    (root / "state").mkdir(parents=True)
    link_dir(os.path.join(ROOT, "tools"), root / "tools")
    (root / "state" / "queue.tsv").write_bytes(
        "".join("\t".join(r) + newline for r in rows).encode("utf-8"))
    box = tmp_path / "box"
    box.mkdir()
    stub = tmp_path / "stub.py"
    stub.write_text(STUB, encoding="utf-8")
    env = dict(os.environ, ROOT=_posix(root), REVIEW="1", RETRY_LIMIT="0", PRIORITISE="0",
               AGENT_CFG=_posix(tmp_path / "no-agent.json"), BOX=str(box),
               AGENT=f"{_posix(sys.executable)} {_posix(stub)}",
               VIRTUAL_ENV=os.path.dirname(os.path.dirname(sys.executable)),
               SUMMARY_FILE=_posix(tmp_path / "summary.md"))
    for k in ("QUEUE", "DONE", "LIGHT", "PREPARED", "PARALLEL"):
        env.pop(k, None)
    return root, box, env


def _run(env, timeout=120):
    return subprocess.run([sysbin.find_exe("bash"), _posix(os.path.join(ROOT, "tools", "run_queue.sh"))],
                          env=env, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)


def _calls(box):
    f = box / "calls"
    return f.read_text(encoding="utf-8").splitlines() if f.exists() else []


ROWS = [(f"Società {i}", f"Responsabile {i}", f"https://example.test/{i}", "cv.docx", "ats", f"k{i}")
        for i in range(3)]


def test_roles_run_once_in_order_even_from_a_crlf_queue(tmp_path):
    root, box, env = _sandbox(tmp_path, ROWS)
    (root / "state" / "queue.done").write_bytes(b"k1\r\n")        # as Python rewrites it
    env["PARALLEL"] = "3"
    r = _run(env)
    assert r.returncode == 0, r.stderr
    assert "command not found" not in r.stderr, r.stderr
    assert _calls(box) == ["Società 0|Responsabile 0", "Società 2|Responsabile 2"]
    done = (root / "state" / "queue.done").read_bytes().decode().split("\n")
    assert done == ["k1", "k0", "k2", ""]                          # keys without a stray \r
    assert "one role at a time" in r.stdout
    assert not (root / "state" / "run.lock.d").exists()

    prompt = (box / "Società 0.prompt").read_text(encoding="utf-8")
    assert "REVIEW MODE (do NOT submit)" in prompt and "--key k0 " in prompt
    assert "Apply via the Camoufox browser" not in prompt
    assert "32-38" not in prompt and "150-180" not in prompt
    assert "config/matching.json" in prompt and "Exit code 5" in prompt
    sets = [x for x in prompt.split("register.py --set ")[1:] if not x.startswith("for PREPARED")]
    assert sets and all(x.startswith('--key "k0" ') for x in sets)   # one identity per role
    assert "Repo: " + _posix(root) in prompt
    assert "`python3 tools/finalise_docs.py --key k0 " in prompt
    assert len(subprocess.list2cmdline(["claude", "-p", prompt])) < 31000


def test_a_role_with_a_pipe_keeps_its_outcome(tmp_path):
    rows = [("Società P", "Consultant | Logistics | Milan", "", "cv.docx", "", "p-consultant")]
    root, box, env = _sandbox(tmp_path, rows)
    r = _run(env)
    assert r.returncode == 0, r.stderr
    run = json.loads((root / "state" / "logs" / "runs.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert run["role"] == rows[0][1] and run["outcome"] == "PREPARED"
    assert "Consultant | Logistics | Milan: PREPARED" in (tmp_path / "summary.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("change", [{"REVIEW": "0"}, {"LIGHT": "1"}, {"PREPARED": "1"}])
def test_anything_that_would_submit_is_refused(tmp_path, change):
    root, box, env = _sandbox(tmp_path, ROWS)
    env.update(change)
    r = _run(env)
    assert r.returncode == 2 and "REVIEW=1" in r.stderr
    assert _calls(box) == [] and not (root / "state" / "run.lock.d").exists()


def test_a_second_run_is_refused_and_leaves_the_first_lock(tmp_path):
    root, box, env = _sandbox(tmp_path, ROWS)
    lock = root / "state" / "run.lock.d"
    lock.mkdir()
    (lock / "pid").write_text(str(os.getpid()))
    r = _run(env)
    assert r.returncode == 3 and "already active" in r.stderr
    assert _calls(box) == [] and (lock / "pid").exists()


def test_a_stale_lock_is_reclaimed(tmp_path):
    root, box, env = _sandbox(tmp_path, ROWS[:1])
    ended = subprocess.Popen([sys.executable, "-c", ""])
    ended.wait()
    lock = root / "state" / "run.lock.d"
    lock.mkdir()
    (lock / "pid").write_text(str(ended.pid))
    r = _run(env)
    assert r.returncode == 0, r.stderr
    assert len(_calls(box)) == 1 and not lock.exists()


def test_a_task_over_its_time_limit_is_ended_with_its_children(tmp_path):
    root, box, env = _sandbox(tmp_path, [("Lenta", "Slow Role", "u", "cv", "ats", "ks"), ROWS[0]])
    env["TASK_TIMEOUT"] = "6"
    r = _run(env)
    assert r.returncode == 0, r.stderr
    assert _calls(box) == ["Lenta|Slow Role", "Società 0|Responsabile 0"]
    child = int((box / "child.pid").read_text())
    assert not winproc.alive(child)
    assert "timeout with no model output" in r.stdout
    assert (root / "state" / "queue.done").read_text().split() == ["k0"]


def test_stopping_the_runner_ends_the_agent_and_shows_the_task_meanwhile(tmp_path):
    root, box, env = _sandbox(tmp_path, [("Lenta", "Slow Role", "u", "cv", "ats", "ks")])
    p = winproc.popen(["bash", _posix(os.path.join(ROOT, "tools", "run_queue.sh"))], env=env,
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.time() + 60
    while time.time() < end and not (box / "child.pid").exists():
        time.sleep(0.2)
    time.sleep(0.5)
    child = int((box / "child.pid").read_text())
    lock = root / "state" / "run.lock.d"
    assert winproc.alive(child) and winproc.pidfile_alive(str(lock / "pid"))
    assert (lock / "task").read_text(encoding="utf-8") == "Lenta|Slow Role"
    assert winproc.stop(p.pid)
    p.wait(timeout=10)
    end = time.time() + 10
    while time.time() < end and winproc.alive(child):
        time.sleep(0.1)
    assert not winproc.alive(child)
    assert not winproc.pidfile_alive(str(lock / "pid"))            # the next run reclaims it


def test_a_long_prompt_reaches_the_agent_unchanged(tmp_path):
    _, box, env = _sandbox(tmp_path, [])
    prompt = ("Company: Acme\nRole: Dev\nC:\\dir\\ end\\\\ \"q\" 'q' `x` $HOME * /c/x è € \n"
              + "riga /a/b=c;d\n" * 900 + "fine")
    argv = winproc.agent_command(os.path.join(ROOT, "tools", "agent_run.sh"), prompt)
    p = winproc.popen(argv, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = p.communicate(timeout=60)[0].decode("utf-8", "replace")
    assert p.returncode == 0, out
    assert (box / "Acme.prompt").read_text(encoding="utf-8") == prompt
    assert not os.path.exists(argv[3])                              # the prompt file is deleted

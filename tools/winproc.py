"""Start, check and stop background processes on Windows, Linux and macOS.

POSIX uses process groups, as the dashboard always did. Windows has none, and
``taskkill /T`` loses most of a Git Bash tree (an exec breaks the parent links),
so each process started here goes into its own job object and :func:`stop` ends
the whole job. ``os.kill(pid, 0)`` is not a liveness check on Windows: signal 0
is ``CTRL_C_EVENT`` there.
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
import webbrowser

WINDOWS = os.name == "nt"
_JOBS: dict = {}        # pid -> (process handle, job handle), Windows only

if WINDOWS:
    import ctypes
    from ctypes import wintypes as W

    _K = ctypes.WinDLL("kernel32", use_last_error=True)
    _K.CreateJobObjectW.restype = W.HANDLE
    _K.CreateJobObjectW.argtypes = (W.LPVOID, W.LPCWSTR)
    _K.AssignProcessToJobObject.argtypes = (W.HANDLE, W.HANDLE)
    _K.SetInformationJobObject.argtypes = (W.HANDLE, ctypes.c_int, W.LPVOID, W.DWORD)
    _K.TerminateJobObject.argtypes = (W.HANDLE, W.UINT)
    _K.OpenProcess.restype = W.HANDLE
    _K.OpenProcess.argtypes = (W.DWORD, W.BOOL, W.DWORD)
    _K.GetExitCodeProcess.argtypes = (W.HANDLE, ctypes.POINTER(W.DWORD))
    _K.GetProcessTimes.argtypes = (W.HANDLE,) + (ctypes.POINTER(W.FILETIME),) * 4
    _K.CloseHandle.argtypes = (W.HANDLE,)
    _QUERY, _STILL_ACTIVE = 0x1000, 259
    _EPOCH = 11644473600        # seconds between 1601 (FILETIME) and 1970

    class _JobLimits(ctypes.Structure):
        """JOBOBJECT_EXTENDED_LIMIT_INFORMATION; only LimitFlags is set."""
        _fields_ = [("times", ctypes.c_int64 * 2), ("LimitFlags", W.DWORD),
                    ("sizes", ctypes.c_size_t * 2), ("active", W.DWORD),
                    ("affinity", ctypes.c_size_t), ("priority", W.DWORD * 2),
                    ("io", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]

    _KILL_ON_JOB_CLOSE, _EXTENDED_LIMITS = 0x2000, 9


def popen(argv, end_with_us=False, **kw):
    """``subprocess.Popen`` for a detached task that :func:`stop` can end whole.

    Parameters
    ----------
    argv : list of str
        Command. A leading ``"bash"`` becomes Git Bash on Windows.
    end_with_us : bool
        Windows: end the task when this process ends, however it ends.
    **kw
        Passed to ``subprocess.Popen``.
    """
    argv = command(argv)
    if not WINDOWS:
        return subprocess.Popen(argv, start_new_session=True, **kw)
    proc = subprocess.Popen(argv, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP, **kw)
    for pid in [p for p, (old, _) in _JOBS.items() if old.poll() is not None]:
        _K.CloseHandle(_JOBS.pop(pid)[1])
    job = _K.CreateJobObjectW(None, None)
    if job and end_with_us:
        limits = _JobLimits(LimitFlags=_KILL_ON_JOB_CLOSE)
        _K.SetInformationJobObject(job, _EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits))
    if job:
        if _K.AssignProcessToJobObject(job, int(proc._handle)):
            _JOBS[proc.pid] = (proc, job)
        else:
            _K.CloseHandle(job)
    return proc


def command(argv):
    """``argv`` with a leading ``"bash"`` resolved to Git Bash on Windows."""
    if WINDOWS and argv and argv[0] == "bash":
        import sysbin
        return [sysbin.find_exe("bash") or "bash", *argv[1:]]
    return list(argv)


def agent_command(script, prompt):
    """Command that runs ``script`` (tools/agent_run.sh) on ``prompt``.

    Git Bash truncates a long argument from a Windows program and changes its
    backslashes, so there the prompt travels in a file that the script deletes.
    """
    if not WINDOWS:
        return ["bash", script, prompt]
    fd, path = tempfile.mkstemp(prefix="agent-prompt-", suffix=".txt")
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
        fh.write(prompt)
    return ["bash", script, "--prompt-file", path]


def alive(pid, recorded_at=None):
    """True while ``pid`` is running.

    Parameters
    ----------
    pid : int or str
        Process id; anything invalid is not alive.
    recorded_at : float, optional
        When the pid was written down (e.g. its file's mtime). A process that
        started later only reuses the number, so it does not count (Windows).
    """
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if not WINDOWS:
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    handle = _K.OpenProcess(_QUERY, False, pid)
    if not handle:
        # Another user's process exists but is never one of ours.
        return False
    try:
        code = W.DWORD()
        if not _K.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value != _STILL_ACTIVE:
            return False
        if recorded_at is None:
            return True
        t = [W.FILETIME() for _ in range(4)]
        if not _K.GetProcessTimes(handle, *(ctypes.byref(x) for x in t)):
            return True
        started = ((t[0].dwHighDateTime << 32) | t[0].dwLowDateTime) / 1e7 - _EPOCH
        return started <= recorded_at + 2
    finally:
        _K.CloseHandle(handle)


def pidfile_alive(path):
    """True while the process whose pid is in ``path`` is running."""
    try:
        with open(path, encoding="utf-8") as fh:
            return alive(fh.read().strip(), os.path.getmtime(path))
    except OSError:
        return False


def stop(pid, recorded_at=None):
    """Stop ``pid`` and everything it started. True if there was something to stop.

    After a dashboard restart the job is gone, so on Windows only the processes
    still linked to ``pid`` are stopped (``taskkill /T``).
    """
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if not WINDOWS:
        try:
            os.killpg(os.getpgid(pid), signal.SIGTERM)
            return True
        except OSError:
            try:
                os.kill(pid, signal.SIGTERM)
                return True
            except OSError:
                return False
    if pid in _JOBS:
        proc, job = _JOBS.pop(pid)
        # The job outlives its first process: children may still be running.
        ended = bool(_K.TerminateJobObject(job, 1))
        _K.CloseHandle(job)
        return ended
    if not alive(pid, recorded_at):
        return False
    r = subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    return r.returncode == 0


def open_url(url):
    """Open ``url`` in the user's own browser. True when a browser was started."""
    if WINDOWS:
        return webbrowser.open(url)
    import shutil
    opener = "open" if sys.platform == "darwin" else "xdg-open"
    if not shutil.which(opener):
        return False
    subprocess.Popen([opener, url], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


def main(argv):
    """``alive <pidfile>`` (exit 0 = running) or ``timeout <seconds> <command...>`` (124 = timed out)."""
    if len(argv) == 2 and argv[0] == "alive":
        return 0 if pidfile_alive(argv[1]) else 1
    if len(argv) > 2 and argv[0] == "timeout":
        proc = popen(argv[2:], end_with_us=True, stdin=subprocess.DEVNULL)
        try:
            return proc.wait(timeout=float(argv[1]))
        except subprocess.TimeoutExpired:
            return 124
        finally:
            if proc.poll() is None:
                stop(proc.pid)
    print(main.__doc__, file=sys.stderr)
    return 64


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

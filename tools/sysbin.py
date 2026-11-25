"""Locate external executables (LibreOffice, Poppler, Git Bash) across platforms.

``shutil.which`` alone misses the common Windows install locations, which are
usually not on PATH. Each lookup tries, in order: an explicit environment
override, PATH, then known install directories.
"""
from __future__ import annotations

import glob
import os
import shutil
import sys

_WIN = os.name == "nt"

# Known Windows install locations, as glob patterns (newest version wins).
_WIN_DIRS = {
    "soffice": [r"C:\Program Files\LibreOffice\program",
                r"C:\Program Files (x86)\LibreOffice\program"],
    "pdftotext": [os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\oschwartz10612.Poppler*\poppler-*\Library\bin"),
                  r"C:\Program Files\poppler*\Library\bin",
                  r"C:\Program Files\poppler*\bin",
                  r"C:\ProgramData\chocolatey\lib\poppler\tools\Library\bin"],
}
_WIN_DIRS["pdfinfo"] = _WIN_DIRS["pdftotext"]
# Git for Windows. Its Git\cmd is on PATH but bash is not, and the bash.exe in
# System32 or WindowsApps is WSL, which cannot run this repository's scripts.
_WIN_DIRS["bash"] = [r"C:\Program Files\Git\bin", r"C:\Program Files (x86)\Git\bin",
                     os.path.expandvars(r"%LOCALAPPDATA%\Programs\Git\bin")]
_ENV = {"soffice": "SOFFICE_BIN", "pdftotext": "POPPLER_BIN", "pdfinfo": "POPPLER_BIN",
        "bash": "GIT_BASH"}


def venv_exe(name: str, venvs=(".venv-graphrag", ".venv")) -> str | None:
    """Executable ``name`` from a project venv (Windows ``Scripts`` or Unix ``bin``).

    Falls back to the directory of the running interpreter, so a single venv
    holding every dependency works without a separate GraphRAG venv.
    """
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    exe = name + (".exe" if _WIN else "")
    dirs = [os.path.join(root, v, sub) for v in venvs for sub in ("Scripts", "bin")]
    dirs.append(os.path.dirname(sys.executable))
    for d in dirs:
        cand = os.path.join(d, exe)
        if os.path.isfile(cand):
            return cand
    return None


def find_exe(name: str) -> str | None:
    """Return the full path to ``name`` (e.g. 'soffice', 'pdftotext'), or None.

    Parameters
    ----------
    name : str
        Executable name without extension.

    Notes
    -----
    ``SOFFICE_BIN`` may point at the soffice executable; ``POPPLER_BIN`` at the
    directory holding pdftotext/pdfinfo; ``GIT_BASH`` at bash.exe.
    """
    exe = name + (".exe" if _WIN else "")
    override = os.environ.get(_ENV.get(name, ""), "")
    if override:
        cand = os.path.join(override, exe) if os.path.isdir(override) else override
        if os.path.isfile(cand):
            return cand
    known = []
    if _WIN:
        # soffice.com is LibreOffice's console launcher: it waits and reports an
        # exit status, where the GUI soffice.exe can hang on --version.
        exes = [name + ".com", exe] if name == "soffice" else [exe]
        for pattern in _WIN_DIRS.get(name, []):
            for d in sorted(glob.glob(pattern), reverse=True):
                known += [os.path.join(d, e) for e in exes]
        known = [c for c in known if os.path.isfile(c)]
    # Poppler tools must come from one install (Git for Windows bundles an old
    # pdftotext but no pdfinfo), so a known Poppler install wins over PATH.
    if known and name in ("pdftotext", "pdfinfo", "bash"):
        return known[0]
    if _WIN and name == "bash":     # an unusual Git location: next to git.exe, never WSL
        git = shutil.which("git")
        cand = os.path.join(os.path.dirname(os.path.dirname(git)), "bin", exe) if git else ""
        return cand if os.path.isfile(cand) else None
    found = shutil.which(name) or (shutil.which("libreoffice") if name == "soffice" else None)
    return found or (known[0] if known else None)

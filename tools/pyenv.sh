# Source this from a tool script to use the project's Python on Linux, macOS or
# Windows (Git Bash). It sets PY to the interpreter (an active virtualenv, else
# ./.venv with Windows Scripts/ or Unix bin/, else python3/python on PATH),
# activates ./.venv when none is active, and appends tools/compat to PATH so
# `python3` resolves to $PY where no real python3 exists (Windows).
_pyenv_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY=""
for _d in "${VIRTUAL_ENV:-}" "$_pyenv_root/.venv"; do
  [ -n "$_d" ] || continue
  for _c in "$_d/Scripts/python.exe" "$_d/bin/python"; do
    if [ -x "$_c" ]; then
      PY="$_c"
      if [ -z "${VIRTUAL_ENV:-}" ]; then
        VIRTUAL_ENV="$_d"; PATH="$(dirname "$_c"):$PATH"; export VIRTUAL_ENV
      fi
      break 2
    fi
  done
done
if [ -z "$PY" ]; then   # no venv: a real python3/python on PATH (never our own shim)
  for _c in $(type -ap python3 python 2>/dev/null); do
    case "$_c" in */tools/compat/python3) continue ;; esac
    PY="$_c"; break
  done
fi
case ":$PATH:" in *":$_pyenv_root/tools/compat:"*) ;; *) PATH="$PATH:$_pyenv_root/tools/compat" ;; esac
export PY PATH PYTHONUTF8=1
unset _d _c _pyenv_root

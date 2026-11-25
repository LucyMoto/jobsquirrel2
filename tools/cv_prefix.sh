# Source this to set and export CV_PREFIX, the CV/letter filename prefix, in the
# same order as cv_builder._filename_prefix(): env CV_PREFIX, else the profile's
# "file name prefix" (e.g. SURNAME_First), else First_Last from its "full name",
# else "CV". Files are named <prefix>_CV_<key>.docx / <prefix>_Motivation_<key>.docx.
# Exporting it means the Python tools a batch run starts use exactly this prefix.
# Reads $PROFILE (default config/profile.md next to this script).
_cvp_profile="${PROFILE:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/config/profile.md}"
_cvp_answer() {   # value of "- <key>: value" in the profile, or empty
  grep -iE "^[[:space:]]*[-*][[:space:]]*$1[[:space:]]*:" "$_cvp_profile" 2>/dev/null | head -n1 \
    | sed 's/^[^:]*:[[:space:]]*//' | tr -d '\r'
}
_cvp_safe() {     # cv_builder._safe_prefix: spaces -> _, accents folded (via $PY), only A-Za-z0-9_-
  _cvp_s="$(printf '%s' "$1" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//' | tr ' ' '_')"
  if [ -n "${PY:-}" ]; then
    _cvp_f="$(printf '%s' "$_cvp_s" | "$PY" -c 'import sys, unicodedata
s = sys.stdin.buffer.read().decode("utf-8", "ignore")
sys.stdout.write(unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode())' 2>/dev/null)" \
      && _cvp_s="$_cvp_f"
  fi
  printf '%s' "$_cvp_s" | tr -cd 'A-Za-z0-9_-'
}
if [ -n "${CV_PREFIX:-}" ]; then
  CV_PREFIX="$(_cvp_safe "$CV_PREFIX")"
elif [ -f "$_cvp_profile" ]; then
  CV_PREFIX="$(_cvp_safe "$(_cvp_answer 'file name prefix')")"
  if [ -z "$CV_PREFIX" ]; then
    # First_Last, like cv_builder: the first and last word of the full name
    # (awk, not `set --`, so a sourcing script keeps its own arguments).
    CV_PREFIX="$(_cvp_safe "$(_cvp_answer 'full name' \
      | awk '{ if (NF >= 2) print $1 "_" $NF; else if (NF == 1) print $1 }')")"
  fi
fi
CV_PREFIX="${CV_PREFIX:-CV}"
export CV_PREFIX
unset -f _cvp_answer _cvp_safe
unset _cvp_profile _cvp_s _cvp_f

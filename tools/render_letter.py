#!/usr/bin/env python3
"""Render a cover letter from a small JSON brief.

The agent writes the role-specific prose once, then this command renders the
standard letter (header, date, salutation, practical details, signature) so it
does not have to inspect or re-implement cv_builder for every role.

Usage:
  python3 tools/render_letter.py --key <key> --json state/letters/<key>.json
"""
from __future__ import annotations

import argparse
import canonical
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import cv_builder as B
import check_documents


ITALY = re.compile(r"\b(Italia|Italy|Roma|Rome|Milano|Milan|Torino|Turin|Napoli|Naples|Bologna|Firenze|"
                   r"Florence|Bari|Genova|Genoa|Padova|Verona|Venezia|Venice|Catania|Palermo|Cagliari)\b",
                   re.I)


def employer_in_italy(key):
    """Default for the letter's 'employer_in_italy' when the JSON does not set it:
    the saved advert names a place in Italy. Returns (bool, reason). The advert
    may be packed by storage.py, so it is read through stateio."""
    import stateio
    text = stateio.read_text(os.path.join(ROOT, "state", "job-descriptions", f"{key}.md"))
    if not text:
        return False, "no saved advert"
    m = ITALY.search(text)
    return (True, f"advert mentions {m.group(0)!r}") if m else (False, "advert names no place in Italy")


LETTER_WORDS = (250, 400)        # docs/COVER-LETTER.md §12: 250-350, up to ~400 for senior roles


def length_warning(paragraphs):
    """An advisory note when the letter prose is outside the target length (never a failure)."""
    n = len(" ".join(paragraphs).split())
    lo, hi = LETTER_WORDS
    if n < lo or n > hi:
        return f"LETTER WARN: prose is {n} words; target {lo}-{hi} (docs/COVER-LETTER.md)"
    return ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", required=True)
    ap.add_argument("--json", required=True)
    ap.add_argument("--out", default=os.path.join(ROOT, "documents", "applications"))
    args = ap.parse_args()
    data = json.load(open(args.json, encoding="utf-8"))
    data = canonical.normalize_data(data)          # canonical facts before rendering
    role = dict(data)
    role["key"] = args.key
    for field in ("headline", "title", "opening", "fit"):
        if not str(role.get(field) or "").strip():
            print(f"LETTER FAIL: missing {field}", file=sys.stderr)
            return 2
    # Reject duplicated logistics before rendering: the gate would fail the
    # document anyway, and the agent should fix the prose, not the file.
    # Other repeated phrases only warn (the gate reports them for review).
    prose = [str(role.get("opening") or "")] + B.letter_paragraphs(role.get("fit")) + \
        [str(role.get("close") or "")]
    errs, warns = [], []
    check_documents.check_duplication(["", "", "", ""] + prose, errs, warns)
    if errs:
        print("LETTER FAIL: " + "; ".join(errs), file=sys.stderr)
        print("State the logistics once in opening/fit/close, then render again.", file=sys.stderr)
        return 2
    warning = length_warning(prose)
    if warning:
        print(warning, file=sys.stderr)
    if "employer_in_italy" not in role:
        role["employer_in_italy"], why = employer_in_italy(args.key)
        print(f"LETTER employer_in_italy={str(role['employer_in_italy']).lower()} ({why}); "
              "set it in the letter JSON to override", file=sys.stderr)
    B.OUT = args.out
    B.render_motivation(role)
    path = os.path.join(args.out, f"{B.CV_PREFIX}_Motivation_{args.key}.docx")
    print("LETTER", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())

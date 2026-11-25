#!/usr/bin/env python3
"""Independent ATS-readability check of a generated CV: DOCX vs PDF vs pack.

The expected content comes from the application's own content pack (what the
CV is meant to say), not from everything in config/cv.json. The text is
extracted independently from the .docx (python-docx, table cells included) and
from the PDF (pdftotext), normalised (Unicode NFKC, whitespace and line breaks,
hyphenated line wraps, bullet glyphs), and then:

FAIL when either file is missing any essential item: the name, email/phone,
  each employer / title / dates, education, training, languages and skill lines,
  the section headings in the pack's language, or any substantive bullet;
FAIL when the order of headings, employers or bullets differs between the files
  or from the pack;
FAIL when a forbidden marker from config/canonical-facts.json appears.

A difflib similarity ratio is printed as a diagnostic only, never a pass/fail
criterion: a document that loses one bullet fails even at 0.99 similarity.

Usage:
  python3 tools/check_readability.py --cv documents/applications/X_CV_<key>.docx \
      --pack state/cv-content/<key>.json [--pdf <pdf>]   (default: cv_fill.pdf_for(--cv))
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import subprocess
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import canonical
import cv_fill
import i18n
import sysbin

BULLETS = "•▪◦‣·●○■□–—-*"


def normalise(text):
    """NFKC, de-hyphenated wraps, no bullet glyphs, single spaces, lower case."""
    t = unicodedata.normalize("NFKC", text or "")
    t = t.replace("­", "")                          # soft hyphen
    t = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", t)          # hyphenated line wrap
    t = re.sub(r"[" + re.escape(BULLETS) + r"](?=\s)", " ", t)
    t = re.sub(r"[‘’]", "'", t)
    t = re.sub(r"[“”]", '"', t)
    t = re.sub(r"\s+", " ", t)
    return t.strip().lower()


def docx_text(path):
    from docx import Document
    d = Document(path)
    out = [p.text for p in d.paragraphs]

    def walk(table):
        for row in table.rows:
            for cell in row.cells:
                out.extend(p.text for p in cell.paragraphs)
                for inner in cell.tables:
                    walk(inner)
    for t in d.tables:
        walk(t)
    return "\n".join(out)


def pdf_text(path):
    exe = sysbin.find_exe("pdftotext")
    if not exe:
        raise RuntimeError("pdftotext (Poppler) not found: cannot read the PDF independently")
    r = subprocess.run([exe, "-enc", "UTF-8", path, "-"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"pdftotext failed: {r.stderr.strip()[:200]}")
    return r.stdout


def _t(x):
    return str(x.get("text", "")) if isinstance(x, dict) else str(x or "")


def expected(pack, identity):
    """(essentials, ordered sequence) from the content pack."""
    lang = i18n.norm(pack.get("lang"))
    ess, seq = [], []
    for k in ("name", "email", "phone"):
        if identity.get(k):
            ess.append((k, identity[k]))
    heads = []
    if pack.get("profile"):
        heads.append("summary")
    if pack.get("skills"):
        heads.append("skills")
    heads.append("experience")
    if pack.get("selected_work"):
        heads.append("selected_work")
    for key, h in (("education", "education"), ("certifications", "training"), ("languages", "languages")):
        if pack.get(key):
            heads.append(h)
    for h in heads:
        ess.append(("heading", i18n.heading(h, lang)))
    # Rendered order: summary, skills, experience heading, the entries, then the rest.
    for h in heads[: heads.index("experience") + 1]:
        seq.append(("heading", i18n.heading(h, lang)))
    previous = None
    for e in pack.get("experience", []) or []:
        for k in ("employer", "title", "dates"):
            if e.get(k):
                ess.append((k, e[k]))
        # The employer is printed once above consecutive roles (cv_target), so the
        # later ones are placed by their title.
        if e.get("employer") and e["employer"] != previous:
            seq.append(("employer", e["employer"]))
        elif e.get("title"):
            seq.append(("title", e["title"]))
        previous = e.get("employer")
        bullets = list(e.get("bullets", []) or [])
        for g in e.get("groups", []) or []:
            bullets += list(g.get("bullets", []) or [])
        for b in bullets:
            if len(_t(b).split()) >= 4:
                ess.append(("bullet", _t(b)))
                seq.append(("bullet", _t(b)))
    for key in ("skills", "selected_work", "education", "certifications", "languages"):
        for x in pack.get(key, []) or []:
            if _t(x).strip():
                ess.append((key, _t(x)))
    for h in heads[heads.index("experience") + 1:]:
        seq.append(("heading", i18n.heading(h, lang)))
    return ess, seq


def _probe(text):
    """A distinctive, layout-robust probe of an expected item (its first 12 words)."""
    words = normalise(text).split()
    return " ".join(words[:12])


def check(cv_docx, pdf, pack, identity):
    """(errors, warnings, ratio)."""
    errors, warnings = [], []
    dtext, ptext = normalise(docx_text(cv_docx)), normalise(pdf_text(pdf))
    ess, seq = expected(pack, identity)
    for kind, value in ess:
        probe = _probe(value)
        if not probe:
            continue
        for label, text in (("DOCX", dtext), ("PDF", ptext)):
            if probe not in text:
                errors.append(f"{label} is missing {kind}: \"{value[:80]}\"")
    for label, text in (("DOCX", dtext), ("PDF", ptext)):
        pos, last = 0, None
        for kind, value in seq:
            probe = _probe(value)
            i = text.find(probe, pos)
            if i < 0:
                if probe in text:
                    errors.append(f"{label} reading order differs at {kind} \"{value[:60]}\" "
                                  f"(after \"{last[:40] if last else 'start'}\")")
                continue
            pos, last = i + len(probe), value
    for label, raw in (("DOCX", dtext), ("PDF", ptext)):
        for found, reason in canonical.forbidden(raw):
            errors.append(f"{label} contains forbidden content '{found}': {reason}")
    ratio = difflib.SequenceMatcher(None, dtext, ptext, autojunk=False).ratio()
    if ratio < 0.9:
        warnings.append(f"DOCX and PDF text differ more than usual (similarity {ratio:.2f}); "
                        "review the PDF layout")
    seen = set()
    errors = [e for e in errors if not (e in seen or seen.add(e))]
    return errors, warnings, ratio


def _identity():
    import cv_builder as B
    return {"name": B.CVD_NAME, "email": B._EMAIL, "phone": B._PHONE}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cv", required=True, help="the application .docx")
    ap.add_argument("--pdf", default="", help="default: cv_fill.pdf_for(--cv)")
    ap.add_argument("--pack", required=True, help="the content pack the CV was rendered from")
    args = ap.parse_args()
    pdf = args.pdf or cv_fill.pdf_for(args.cv)
    for p in (args.cv, pdf, args.pack):
        if not os.path.isfile(p):
            print(f"RESULT: FAIL - not found: {p}")
            return 1
    pack = json.load(open(args.pack, encoding="utf-8"))
    try:
        errors, warnings, ratio = check(args.cv, pdf, pack, _identity())
    except RuntimeError as exc:
        print(f"RESULT: FAIL - {exc}")
        return 1
    print(f"  DOCX/PDF similarity (diagnostic only): {ratio:.3f}")
    for w in warnings:
        print("WARN", w)
    for e in errors:
        print("FAIL", e)
    print("RESULT:", "FAIL - readability" if errors else "PASS - readability (DOCX and PDF carry the pack, in order)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

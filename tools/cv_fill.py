#!/usr/bin/env python3
"""Measure whether a rendered CV fits its page rules (config/matching.json cv.*).

A CV can be two pages and still look thin: the second page stops halfway down
and both columns go blank. This reads the rendered PDF and reports where the
last page's text ends, so the generator (and the pre-submit gate) can tell the
difference between "two pages" and "two full pages".

Usage:
  python3 tools/cv_fill.py <prefix>_CV_<key>.pdf      # path: cv_fill.pdf_for(<the .docx>)
  python3 tools/cv_fill.py <pdf> --min-fill 0.75 --quiet   # exit 2 when thin

Exit codes: 0 full enough, 2 thin (or the wrong number of pages), 3 could not
measure (no poppler / unreadable file). Never edits a document.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys

import sysbin

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PDF_CHECK_DIR = os.path.join(ROOT, "state", "pdf-check")

DEFAULT_MIN_FILL = 0.70   # last page must reach at least here (fraction of height)
DEFAULT_MIN_PAGES = 2
DEFAULT_MAX_PAGES = 2


def available() -> bool:
    return bool(sysbin.find_exe("pdftotext") and sysbin.find_exe("pdfinfo"))


def _run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=60).stdout


def measure(pdf_path: str) -> dict | None:
    """Page count, words, and how far down each page the text reaches."""
    if not available():
        return None
    try:
        bbox = _run([sysbin.find_exe("pdftotext"), "-enc", "UTF-8", "-bbox", "-layout", pdf_path, "-"])
    except Exception:
        return None
    pages = re.findall(r'<page width="([\d.]+)" height="([\d.]+)">(.*?)</page>',
                       bbox, re.S)
    if not pages:
        return None
    out = []
    for width, height, body in pages:
        ys = [float(y) for y in re.findall(r'yMax="([\d.]+)"', body)]
        words = len(re.findall(r"<word ", body))
        h = float(height) or 1.0
        out.append({
            "height": h,
            "bottom": max(ys) if ys else 0.0,
            "fill": min(1.0, (max(ys) / h) if ys else 0.0),
            "words": words,
        })
    return {"pages": len(out), "page": out,
            "words": sum(p["words"] for p in out)}


def limits() -> dict:
    """Page rules for this install, from config/matching.json (cv.*).

    Every caller (cv_target, check_documents, finalise_docs) uses these, so a
    document cannot pass one gate and fail another on different defaults. The
    original defaults (exactly 2 pages, last page >= 70%) apply only to an
    unconfigured install; a configuration error propagates.
    """
    import matching
    cv = matching.load().get("cv", {})
    return {"min_pages": int(cv.get("min_pages", DEFAULT_MIN_PAGES)),
            "max_pages": int(cv.get("max_pages", DEFAULT_MAX_PAGES)),
            "min_fill": float(cv.get("min_fill", DEFAULT_MIN_FILL)),
            "light_last_page": cv.get("light_last_page", "fail")}


def deliver_pdf() -> bool:
    """config/matching.json cv.deliver_pdf (default true): put a PDF beside the CV .docx.

    Without a readable config this keeps the original layout (PDF beside the
    .docx); the page limits themselves (:func:`limits`) still fail loudly."""
    import matching
    try:
        cfg = matching.load()
    except matching.ConfigError:
        return True
    return bool(cfg.get("cv", {}).get("deliver_pdf", True))


def pdf_for(docx_path: str) -> str:
    """The PDF rendered from a CV .docx: beside it when PDFs are delivered, otherwise
    in state/pdf-check/, where it serves only the page and readability checks."""
    if deliver_pdf():
        return os.path.splitext(docx_path)[0] + ".pdf"
    return os.path.join(PDF_CHECK_DIR, os.path.splitext(os.path.basename(docx_path))[0] + ".pdf")


def assess(pdf_path: str, min_pages: int | None = None,
           max_pages: int | None = None,
           min_fill: float | None = None,
           light_last_page: str | None = None) -> tuple[bool, list[str], dict | None]:
    """(ok, problems, measurement). Unset limits come from :func:`limits`.

    More pages than max_pages is always a problem (genuine overflow). Fewer than
    min_pages, or a lightly filled last page, is a problem only when
    light_last_page is 'fail' (the original rule); with 'info' a short but
    complete CV passes and the fill is merely reported.
    """
    lim = limits() if None in (min_pages, max_pages, min_fill, light_last_page) else {}
    min_pages = lim.get("min_pages", min_pages) if min_pages is None else min_pages
    max_pages = lim.get("max_pages", max_pages) if max_pages is None else max_pages
    min_fill = lim.get("min_fill", min_fill) if min_fill is None else min_fill
    light_last_page = lim.get("light_last_page", "fail") if light_last_page is None else light_last_page
    m = measure(pdf_path)
    if not m:
        return False, ["could not measure the PDF (poppler-utils missing?)"], None
    problems = []
    if m["pages"] > max_pages:
        problems.append(f"{m['pages']} pages; trim to {max_pages} (layout overflow: tighten "
                        "spacing or wording, or leave out the least relevant items)")
    if m["pages"] < min_pages:
        problems.append(f"only {m['pages']} page(s); the CV should use {min_pages}")
    last = m["page"][-1]
    if light_last_page == "fail" and m["pages"] >= min_pages and last["fill"] < min_fill:
        problems.append(
            f"the last page is only {last['fill']:.0%} full "
            f"(needs {min_fill:.0%}); add evidenced detail, do not pad")
    return (not problems), problems, m


def summary(m: dict) -> str:
    bits = [f"{m['pages']} page" + ("s" if m["pages"] != 1 else ""),
            f"{m['words']:,} words"]
    for i, p in enumerate(m["page"], 1):
        bits.append(f"p{i} {p['fill']:.0%}")
    return " · ".join(bits)


def main() -> int:
    ap = argparse.ArgumentParser(description="Check that a rendered CV fills two pages.")
    ap.add_argument("pdf")
    ap.add_argument("--min-pages", type=int, default=None, help="default: config/matching.json cv.min_pages")
    ap.add_argument("--max-pages", type=int, default=None, help="default: config/matching.json cv.max_pages")
    ap.add_argument("--min-fill", type=float, default=None,
                    help="minimum fill of the last page, as a fraction (default: cv.min_fill)")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    ok, problems, m = assess(args.pdf, args.min_pages, args.max_pages, args.min_fill)
    if m and not args.quiet:
        print(f"FILL  {summary(m)}")
    if ok:
        if not args.quiet:
            print("RESULT: FILL PASS - the CV fills its pages")
        return 0
    for p in problems:
        print(f"  THIN  {p}")
    print("RESULT: FILL FAIL - a thin CV is rejected before it is sent")
    return 2 if m else 3


if __name__ == "__main__":
    sys.exit(main())

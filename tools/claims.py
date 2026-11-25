#!/usr/bin/env python3
"""Fact-level validation of a CV content pack against config/cv.json.

Each generated claim (profile, experience bullet, selected-work item, education
or language line) carries the ids of the facts that support it:

    {"text": "Redesigned ... 120 ... 15 groups (87.5% reduction) ...", "facts": ["acme-taxonomy"]}

and is validated against THOSE facts only:

* every cited id exists;
* every number and year in the text is a quantity or date of a cited fact, or an
  unambiguous equivalent computed from two cited quantities (a change in percent,
  e.g. 120 -> 15 is an 87.5% reduction; a ratio, e.g. 20K -> 80K is 4x);
* a cited estimate keeps its qualifier ("estimated" / "stimato");
* freelance work is never described as employment, and no team management is
  claimed where the facts record none;
* an experience entry's employer, dates and title match the fact exactly.

Anything that cannot be verified is a FAIL that names the claim, for a human to
review. Fact ids are internal metadata: the renderers print only the text.
A legacy (unstructured) cv.json has no fact ids, so the check is skipped.

Usage:
  python3 tools/claims.py --pack state/cv-content/<key>.json
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cvdata

UNITS = {"k": 1e3, "m": 1e6, "mila": 1e3, "million": 1e6, "millions": 1e6, "milioni": 1e6,
         "milione": 1e6, "mln": 1e6, "bn": 1e9, "billion": 1e9, "miliardi": 1e9}
NUM = re.compile(
    r"(?<![A-Za-z\d.,])(?P<sign>[+><~≈]?)\s*(?P<cur>[€$£])?\s*(?P<num>\d{1,3}(?:[.,]\d{3})+(?!\d)|\d+(?:[.,]\d+)?)"
    r"\s*(?P<unit>%|×|x\b|k\b|m\b|bn\b|mila\b|million[s]?\b|milion[ie]\b|mln\b|billion\b|miliardi\b)?",
    re.I)
ROLE_WORDS = re.compile(r"\b(employed|employee|staff member|dipendente|assunt[oa])\b", re.I)
TEAM_MGMT = re.compile(r"\b(managed|line[- ]managed|led|headed|gestito|guidato|diretto)\s+(?:a\s+|the\s+|il\s+|un\s+)?"
                       r"(?:team|squadra|gruppo)\b", re.I)
ESTIMATE = re.compile(r"\bestimat|\bstimat|\bcirca\b|\bapprox", re.I)


def _to_float(s):
    """'44,000' / '44.000' -> 44000; '12.5' / '12,5' -> 12.5."""
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", s):
        return float(re.sub(r"[.,]", "", s))
    return float(s.replace(",", "."))


def numbers(text):
    """[(value, kind, raw)] with kind in pct|mult|money|year|plain."""
    out = []
    for m in NUM.finditer(text or ""):
        raw = m.group(0).strip()
        try:
            v = _to_float(m.group("num"))
        except ValueError:
            continue
        unit = (m.group("unit") or "").lower()
        if unit == "%":
            kind = "pct"
        elif unit in ("×", "x"):
            kind = "mult"
        else:
            v *= UNITS.get(unit, 1)
            kind = "money" if m.group("cur") else ("year" if 1900 <= v <= 2100 and v == int(v) and not unit
                                                    else "plain")
        out.append((v, kind, raw))
    return out


def _close(a, b, rel=0.005, abs_=0.05):
    return abs(a - b) <= max(abs_, rel * max(abs(a), abs(b)))


def _derived(values):
    """Percent changes and ratios between pairs of cited quantities."""
    pcts, mults = [], []
    plain = [v for v, k in values if k in ("plain", "money")]
    for a in plain:
        for b in plain:
            if a and a != b:
                pcts.append(abs(b - a) / a * 100)
                if b > a:
                    mults.append(b / a)
    return pcts, mults


def _fact_numbers(fid, ids, doc):
    """Quantities, dates and years that a cited fact (and its entry) supports."""
    fact = ids.get(fid, {})
    vals, years = [], set()
    for q in fact.get("quantities", []) or []:
        vals += [(v, k) for v, k, _ in numbers(q)]
    for src in (fact, ids.get(fact.get("entry", ""), {})):
        for key in ("dates", "year"):
            years |= {int(y) for y in re.findall(r"\b(19\d\d|20\d\d)\b", str(src.get(key, "")))}
    if fid == "profile":
        for lang in cvdata.LANGS:
            vals += [(v, k) for v, k, _ in numbers(cvdata.pick(doc.get("profile"), lang))]
    # Numbers already present in the approved wording of the fact are supported too
    # (e.g. ages 11-18 in a teaching bullet).
    for lang in cvdata.LANGS:
        vals += [(v, k) for v, k, _ in numbers(cvdata.text(fid, lang, doc))]
        years |= {int(y) for y in re.findall(r"\b(19\d\d|20\d\d)\b", cvdata.text(fid, lang, doc))}
    return vals, years


def check_claim(text, fact_ids, ids, doc, where):
    """Errors for one claim (empty list = supported)."""
    errors = []
    if not fact_ids:
        return [f"{where}: no supporting fact ids for claim \"{text[:90]}\""]
    unknown = [f for f in fact_ids if f not in ids and f != "profile"]
    if unknown:
        return [f"{where}: unknown fact id(s) {unknown}"]
    vals, years = [], set()
    estimated = False
    for f in fact_ids:
        v, y = _fact_numbers(f, ids, doc)
        vals += v
        years |= y
        estimated |= ids.get(f, {}).get("evidence") == "estimated"
        entry = ids.get(ids.get(f, {}).get("entry", ""), {}) if f in ids else {}
        for e in (ids.get(f, {}), entry):
            if e.get("_group") == "experience" and e.get("relationship") == "freelance" and ROLE_WORDS.search(text):
                errors.append(f"{where}: describes freelance work ({e['id']}) as employment: \"{text[:90]}\"")
    if TEAM_MGMT.search(text):
        errors.append(f"{where}: claims team management, which no fact records: \"{text[:90]}\"")
    if estimated and not ESTIMATE.search(text):
        errors.append(f"{where}: cites an estimated figure but drops 'estimated': \"{text[:90]}\"")
    pcts, mults = _derived(vals)
    for v, kind, raw in numbers(text):
        if kind == "year":
            if int(v) not in years:
                errors.append(f"{where}: year {raw} is not a date of the cited facts (needs review)")
            continue
        same = [x for x, k in vals if _close(x, v) and (k == kind or "plain" in (k, kind) or
                                                        {k, kind} <= {"plain", "money"})]
        if same:
            continue
        if kind == "pct" and any(abs(p - v) <= 1.0 for p in pcts):
            continue
        if kind in ("mult", "plain") and any(_close(m, v, rel=0.01) for m in mults):
            continue
        errors.append(f"{where}: number '{raw}' is not supported by the cited facts "
                      f"{fact_ids} or is an ambiguous calculation (needs review)")
    return errors


def _item(x):
    if isinstance(x, dict):
        return str(x.get("text", "")), list(x.get("facts", []) or [])
    return str(x or ""), []


def check_pack(pack, doc=None):
    """All claim errors in a content pack (empty list = every claim supported)."""
    doc = cvdata.raw() if doc is None else doc
    if not cvdata.is_structured(doc):
        return []
    ids = cvdata.index(doc)
    errors = []
    entries = {e["id"]: e for e in doc["facts"].get("experience", [])}
    prof = pack.get("profile")
    if prof:
        t, f = _item(prof)
        errors += check_claim(t, f, ids, doc, "profile")
    for i, e in enumerate(pack.get("experience", []) or []):
        where = f"experience[{i}] {e.get('employer', '')}"
        fact = entries.get(e.get("id", ""))
        if not fact:
            match = [x for x in entries.values()
                     if cvdata.pick(x.get("employer")) == e.get("employer")
                     or cvdata.pick(x.get("employer"), "it") == e.get("employer")]
            match = [x for x in match if x.get("dates") == e.get("dates")
                     or cvdata.display_dates(x.get("dates"), "it") == e.get("dates")]
            fact = match[0] if len(match) == 1 else None
        if not fact:
            errors.append(f"{where}: employer/dates do not match exactly one fact in config/cv.json")
        else:
            titles = {cvdata.pick(fact.get("title"), l) for l in cvdata.LANGS} | {cvdata.pick(fact.get("title_alt"))}
            if e.get("title") and e["title"] not in titles:
                errors.append(f"{where}: title '{e['title']}' differs from the fact ({sorted(t for t in titles if t)})")
            if e.get("dates") not in (fact.get("dates"), cvdata.display_dates(fact.get("dates"), "it")):
                errors.append(f"{where}: dates '{e.get('dates')}' differ from the fact '{fact.get('dates')}'")
        bullets = list(e.get("bullets", []) or [])
        for g in e.get("groups", []) or []:
            bullets += list(g.get("bullets", []) or [])
        for j, b in enumerate(bullets):
            t, f = _item(b)
            errors += check_claim(t, f, ids, doc, f"{where} bullet {j + 1}")
    for i, s in enumerate(pack.get("selected_work", []) or []):
        t, f = _item(s)
        errors += check_claim(t, f, ids, doc, f"selected_work[{i}]")
    quals = {q["id"]: q for q in doc["facts"].get("qualifications", [])}
    for key in ("education", "certifications"):
        for i, s in enumerate(pack.get(key, []) or []):
            t, f = _item(s)
            if not f:
                continue                      # plain line: checked by name below
            for fid in f:
                q = quals.get(fid)
                if not q:
                    errors.append(f"{key}[{i}]: '{fid}' is not a qualification")
                    continue
                names = {cvdata.pick(q.get("name"), l) for l in cvdata.LANGS}
                if not any(n and n in t for n in names):
                    errors.append(f"{key}[{i}]: qualification name changed (expected one of {sorted(names)})")
                if key == "education" and q.get("kind") in ("training", "certificate"):
                    errors.append(f"{key}[{i}]: {fid} is {q['kind']}, not a degree; list it under training")
    return errors


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pack", required=True)
    args = ap.parse_args()
    pack = json.load(open(args.pack, encoding="utf-8"))
    errors = check_pack(pack)
    for e in errors:
        print("FAIL", e)
    print("RESULT:", "FAIL - claims need review" if errors else "PASS - every claim is supported by its cited facts")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Role/CV alignment gate.

Keyword coverage alone is not enough: a CV can hit 60% of an ad's terms while being
the WRONG KIND of CV (e.g. an AI-Architect CV sent to a backend/systems req). This
classifies the role's family from the job description and checks that the chosen CV
archetype actually foregrounds that family's must-have stack.

Every rule (families, must-haves, accepted archetypes, out-of-profile domains and
languages) comes from config/matching.json (tools/matching.py); the original
repository's rules are in config/matching.example.json and apply only to an
unconfigured install.

Usage:
  python3 tools/check_alignment.py --cv documents/archetypes/X.docx \
      --jd state/job-descriptions/y.md
  python3 tools/check_alignment.py --cv X.docx --keywords "Rust,gRPC,distributed,Kafka,Linux"

Exit codes: 0 aligned, 1 misaligned, 2 configuration error.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import matching as MATCH
import stateio

from docx import Document

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

try:
    CFG = MATCH.load()
    CONFIG_ERROR = ""
except MATCH.ConfigError as exc:   # reported by main(); never fall back silently
    CFG, CONFIG_ERROR = {"alignment": {}}, str(exc)

_AL = CFG.get("alignment", {})
MODE = _AL.get("match", "substring")
TIE_POLICY = _AL.get("tie_policy", "first")
OVERLAP_RATIO = _AL.get("overlap_ratio")
FAMILIES = _AL.get("families", {})
MUST = _AL.get("must", {})
ACCEPT = {k: set(v) for k, v in _AL.get("accept", {}).items()}
MISFIT_TITLE = _AL.get("misfit_title", {})
MISFIT_LANG_TITLE = [tuple(x) for x in _AL.get("misfit_lang_title", [])]
UNSUPPORTED_TOKENS = {k: tuple(v) for k, v in _AL.get("unsupported_tokens", {}).items()}
UNSUPPORTED_UNAMBIG = tuple(_AL.get("unsupported_unambiguous", []))
STRONG_DOMAIN_PHRASES = _AL.get("strong_domain_phrases", {})
FRAMING_EXCLUDE = tuple(_AL.get("framing_exclude", []))
LEAD_TITLE = re.compile(_AL["lead_title"], re.I) if _AL.get("lead_title") else None
LEAD_SCOPE = _AL.get("lead_title_scope", "jd")


def _tok_re(t):
    return re.compile(r"(?<![a-z0-9+#.])" + re.escape(t) + r"(?![a-z0-9+#])")


def body_language_misfits(low):
    """Languages the job requires that are not in this profile's stack, found in the
    JD body (not just the title): explicit language/stack lines and requirement phrases."""
    out = []
    if not UNSUPPORTED_TOKENS and not UNSUPPORTED_UNAMBIG:
        return out
    for m in re.finditer(r"(?im)^\s*(?:languages?|tech(?:nology)?\s*stack|our\s+stack|stack)\s*[:：]\s*(.+)$", low):
        line = m.group(1)
        for lang, toks in UNSUPPORTED_TOKENS.items():
            if any(_tok_re(t).search(line) for t in toks):
                out.append(f"job's stack lists {lang}, which this profile does not use")
    for m in re.finditer(
        r"(?i)\b(?:strong|proven|expertise\s+in|experience\s+(?:with|in|of)|proficient(?:cy)?\s+in"
        r"|deep\s+(?:knowledge|understanding)\s+of|solid|skilled\s+in|advanced|extensive)\b[^.\n]{0,60}", low):
        seg = m.group(0)
        for t in UNSUPPORTED_UNAMBIG:
            if _tok_re(t).search(seg):
                out.append(f"job requires {t} experience, which is not in this profile's stack")
    seen, res = set(), []
    for r in out:
        if r not in seen:
            seen.add(r); res.append(r)
    return res


def _all_paragraphs(doc):
    """Top-level and table-cell paragraphs (archetypes are laid out in tables)."""
    paras = list(doc.paragraphs)
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    paras.append(p)
                for nt in cell.tables:
                    for nrow in nt.rows:
                        for ncell in nrow.cells:
                            paras.extend(ncell.paragraphs)
    return paras


def docx_paras(path):
    d = Document(path)
    return [p.text.lower() for p in _all_paragraphs(d) if p.text.strip()]


def framing(path):
    """CV text without configured shared lines (e.g. a 'Tools & technologies' line
    every archetype carries, which would otherwise mask a wrong archetype)."""
    paras = docx_paras(path)
    keep = [p for p in paras if not any(x in p for x in FRAMING_EXCLUDE)]
    return " ".join(keep)


def _term_count(text, term):
    return MATCH.term_count(text, term, MODE)


def classify(text):
    """(family, scores). A tie or no signal is 'unclassified' under tie_policy=unclassified."""
    scores = {f: sum(_term_count(text, t) for t in terms) for f, terms in FAMILIES.items()}
    if not scores:
        return "unclassified", scores
    ranked = sorted(scores.values(), reverse=True)
    fam = max(scores, key=scores.get)
    if TIE_POLICY == "unclassified" and (ranked[0] == 0 or (len(ranked) > 1 and ranked[0] == ranked[1])):
        return "unclassified", scores
    return fam, scores


def load_archetypes():
    """The configured CV archetypes (config/archetypes.json, falling back to the
    example). Keys drive which CVs exist; nothing about them is hard-coded."""
    for fn in ("archetypes.json", "archetypes.example.json"):
        p = os.path.join(os.environ.get("JOBSQUIRREL_CONFIG_DIR") or os.path.join(ROOT, "config"), fn)
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as fh:
                data = json.load(fh)
            return [a for a in data if isinstance(a, dict)]
    return []


ARCHETYPES = load_archetypes()


def archetype_family(entry):
    """An archetype's role family: its explicit 'family', else inferred from its text."""
    if entry.get("family"):
        return entry["family"]
    text = " ".join(str(entry.get(k, "")) for k in ("key", "title", "headline", "tagline"))
    text += " " + " ".join(str(t) for t in (entry.get("tags") or []))
    return classify(text.lower())[0]


def cv_family(path):
    """Map a CV filename fragment to a role family via the configured archetypes."""
    b = os.path.basename(path).lower()
    for entry in ARCHETYPES:
        key = str(entry.get("key", "")).lower()
        if key and key in b:
            return archetype_family(entry)
    return None


def meets(cv, groups):
    details, ok = [], True
    for label, opts in groups.items():
        # "≥2" style: need at least 2 distinct present, else 1
        want = 2 if "≥2" in label else 1
        present = [o.strip() for o in opts if _term_count(cv, o.strip())]
        if len(present) < want:
            ok = False
        details.append(f"{label}: {len(present)}/{want} {present}")
    return ok, details


def allowed_families(role_fam, scores, title, low):
    """Archetype families that may serve this role, including overlapping families."""
    allowed = set(ACCEPT.get(role_fam, set()))
    if OVERLAP_RATIO is not None and scores:
        top = max(scores.values())
        for fam, s in scores.items():
            if top and s >= OVERLAP_RATIO * top:
                allowed |= ACCEPT.get(fam, set())
    if LEAD_TITLE is not None and LEAD_TITLE.search(title if LEAD_SCOPE == "title" else low):
        allowed.add("leadership")
    return allowed


def main():
    ap = argparse.ArgumentParser(description="Role/CV alignment gate.")
    ap.add_argument("--cv", required=True)
    ap.add_argument("--jd", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--keywords", default="")
    args = ap.parse_args()
    if CONFIG_ERROR:
        print(f"RESULT: FAIL - configuration: {CONFIG_ERROR}")
        return 2
    stateio.ensure_paths(args.cv, args.jd)

    jd = ""
    if args.jd and os.path.isfile(args.jd):
        jd = open(args.jd, encoding="utf-8").read()
    if args.keywords:
        jd += " " + args.keywords.replace(",", " ")
    if not os.path.isfile(args.cv):
        print(f"RESULT: FAIL - CV not found: {args.cv}")
        return 1

    low = jd.lower()

    # --- Domain / language misfit gate (title-driven; rules from the config) --
    title = (args.title or "").strip().lower()
    if not title:
        for line in jd.splitlines():
            if line.strip():
                title = line.strip().lower()
                break
    misfits = []
    for domain, pats in MISFIT_TITLE.items():
        if any(re.search(p, title) for p in pats):
            misfits.append(f"role title names {domain} - outside this profile's experience")
    for pat, lang in MISFIT_LANG_TITLE:
        if re.search(pat, title):
            misfits.append(f"role title requires {lang}, which this profile does not use in production")
    for domain, pats in STRONG_DOMAIN_PHRASES.items():
        if any(re.search(p, low) for p in pats):
            misfits.append(f"job description is for {domain} - outside this profile's experience")
    for reason in body_language_misfits(low):
        misfits.append(reason)
    if misfits:
        print(f"  role title  : {title or '(unknown)'}")
        print("RESULT: FAIL - alignment")
        for m in misfits:
            print("  -", m)
        return 1

    if not jd.strip():
        print("  no JD/keywords supplied - alignment not checked")
        return 0

    role_fam, scores = classify(low)
    cv = framing(args.cv)
    cv_fam = cv_family(args.cv)

    print(f"  role family : {role_fam}  (scores: {', '.join(f'{k}={v}' for k,v in sorted(scores.items(), key=lambda x:-x[1])[:3])})")
    print(f"  CV archetype: {cv_fam}  ({os.path.basename(args.cv)})")

    # The CV must foreground the must-haves of the role's family; an unclassified
    # role (several families tie) is held to the must-haves of the CV's family.
    must_fam = role_fam if role_fam in MUST else (cv_fam or role_fam)
    ok, details = meets(cv, MUST.get(must_fam, {}))
    for d in details:
        print(f"    {d}")

    errors = []
    if not ok:
        errors.append(f"CV does not foreground the {must_fam} must-haves the role needs (profile/skills)")
    allowed = allowed_families(role_fam, scores, title, low)
    if cv_fam and cv_fam not in allowed:
        errors.append(f"CV archetype '{cv_fam}' is not valid for a '{role_fam}' role - "
                      f"use one of the configured {sorted(allowed)} archetypes")

    if errors:
        print("RESULT: FAIL - alignment")
        for e in errors:
            print("  -", e)
        return 1
    print("RESULT: PASS - alignment")
    return 0


if __name__ == "__main__":
    sys.exit(main())

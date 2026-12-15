#!/usr/bin/env python3
"""Prepare one role's document inputs in a single deterministic pass.

This replaces the agent's manual chain of ATS extraction, GraphRAG, alignment,
file discovery and pack seeding. The model then only tailors the prepared pack
and writes the letter, which cuts the number of slow model turns.

It is deliberately conservative about quality:
  - the JD and its hash are checked; ATS/GraphRAG are reused only when unchanged
  - the archetype must pass check_alignment (or the command fails)
  - the seed pack keeps every role, date and fact from an existing grounded pack
  - all the normal gates still run afterwards

Usage:
  python3 tools/prepare_role.py --key <key> [--jd path] [--cv archetype]
      [--company "Company"] [--role "Role"] [--base path] [--force]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import stateio  # noqa: E402
import scam_check  # noqa: E402
import letter_need  # noqa: E402
import i18n  # noqa: E402
import matching  # noqa: E402

JD_DIR = os.path.join(ROOT, "state", "job-descriptions")
ATS_DIR = os.path.join(ROOT, "state", "ats")
KB_DIR = os.path.join(ROOT, "state", "kb-context")
CV_DIR = os.path.join(ROOT, "state", "cv-content")
BRIEF_DIR = os.path.join(ROOT, "state", "briefs")
LETTER_DIR = os.path.join(ROOT, "state", "letters")
ARCH_DIR = os.path.join(ROOT, "documents", "archetypes")
GUIDES = {"cv": ("config/cv-guide.md", "docs/CV-CONTENT.md"),
          "letter": ("config/cover-letter.md", "docs/COVER-LETTER.md")}


def guide(kind, root=ROOT):
    """The writing guide to follow: the candidate's private one if it exists, else the public one.

    Parameters
    ----------
    kind : {"cv", "letter"}
    root : str
        Repository root (a temporary folder in tests).

    Returns
    -------
    str
        The guide's path relative to ``root``, with forward slashes.
    """
    private, public = GUIDES[kind]
    return private if os.path.isfile(os.path.join(root, private)) else public


def _prefix():
    """Archetype/application filename prefix ('First_Last' from config/profile.md)."""
    import cv_builder
    return cv_builder.CV_PREFIX


def _archetypes():
    import check_alignment
    return check_alignment.ARCHETYPES


def family_cv():
    """Role family -> archetype key, from config/archetypes.json ('family' or inferred)."""
    import check_alignment
    out = {}
    for a in _archetypes():
        fam = check_alignment.archetype_family(a)
        if fam and a.get("key") and fam not in out:
            out[fam] = a["key"]
    return out


def arch_path(key):
    return os.path.join(ARCH_DIR, f"{_prefix()}_CV_{key}.docx")


def run(cmd, timeout=900):
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sidecar(path: str) -> str:
    return path + ".sha256"


def fresh(path: str, digest: str) -> bool:
    try:
        found = stateio.resolve(path) or path
        return (open(sidecar(path), encoding="utf-8").read().strip() == digest
                and os.path.exists(found))
    except OSError:
        return False


def mark(path: str, digest: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(sidecar(path), "w", encoding="utf-8") as fh:
        fh.write(digest + "\n")


def parse_role(jd_text: str, company: str, role: str):
    if company and role:
        return company, role
    first = next((line.strip() for line in jd_text.splitlines() if line.strip().startswith("#")), "")
    first = re.sub(r"^#+\s*", "", first)
    if not company:
        m = re.search(r"\*\*Company:\*\*\s*(.+)", jd_text)
        company = m.group(1).strip() if m else ""
    if not role:
        m = re.search(r"\*\*Role:\*\*\s*(.+)", jd_text)
        role = m.group(1).strip() if m else ""
    if "—" in first or " - " in first:
        bits = re.split(r"\s+—\s+|\s+-\s+", first, maxsplit=1)
        if len(bits) == 2:
            company = company or bits[0].strip()
            role = role or bits[1].strip()
    return company, role


def title_archetype(role: str) -> str:
    """The archetype whose configured title_terms best match the role title ('' if none)."""
    r = (role or "").lower()
    best, score = "", 0
    for a in _archetypes():
        hits = sum(1 for t in a.get("title_terms", []) if matching.term_count(r, t, "word"))
        if hits > score:
            best, score = a.get("key", ""), hits
    return best


def _all_archetype_docs():
    pre = f"{_prefix()}_CV_"
    if not os.path.isdir(ARCH_DIR):
        return []
    return sorted(os.path.join(ARCH_DIR, f) for f in os.listdir(ARCH_DIR)
                  if f.startswith(pre) and f.endswith(".docx"))


def archetype_for(jd: str, cv_arg: str, role: str = ""):
    candidates = []
    if cv_arg:
        path = cv_arg if os.path.isabs(cv_arg) or cv_arg.endswith(".docx") else arch_path(cv_arg)
        if not os.path.exists(path):
            raise SystemExit(f"no archetype CV at {path}")
        candidates = [path]
    else:
        # Prefer the configured title hint, then the gate's family classification.
        hinted = title_archetype(role)
        if hinted:
            candidates = [arch_path(hinted)]
        docs = _all_archetype_docs()
        if docs:
            r = run([sys.executable, "tools/check_alignment.py", "--cv", docs[0], "--jd", jd])
            m = re.search(r"role family\s*:\s*([a-z_]+)", r.stdout + r.stderr)
            key = family_cv().get(m.group(1) if m else "")
            if key and arch_path(key) not in candidates:
                candidates.append(arch_path(key))
        if not candidates:
            candidates = docs
    good = []
    for path in candidates:
        r = run([sys.executable, "tools/check_alignment.py", "--cv", path, "--jd", jd])
        if "RESULT: PASS" in (r.stdout + r.stderr):
            good.append(path)
            break
    if not good and not cv_arg:
        # last resort: try every archetype once
        for path in _all_archetype_docs():
            r = run([sys.executable, "tools/check_alignment.py", "--cv", path, "--jd", jd])
            if "RESULT: PASS" in (r.stdout + r.stderr):
                good.append(path)
                break
    if not good:
        raise SystemExit("no CV archetype passes check_alignment for this role")
    return good[0]


def ats_terms(path: str):
    try:
        found = stateio.resolve(path) or path
        return [t.strip().lower() for t in stateio.read_text(found).splitlines() if t.strip()]
    except OSError:
        return []


def pack_score(pack: dict, terms):
    text = json.dumps(pack).lower()
    return sum(min(3, text.count(t)) for t in terms)


def choose_base(key: str, terms, lang: str = "en"):
    """An earlier grounded pack in the same language to seed from ('' when none).

    Packs are reused only when config/matching.json sets advisory bullet/profile
    targets (the original workflow). Otherwise the seed comes from cv.json.
    """
    adv = matching.load().get("cv", {}).get("advisory", {})
    if not adv.get("bullets") and not adv.get("profile_words"):
        return "", {}
    best = None
    for name in os.listdir(CV_DIR):
        if not name.endswith(".json") or name.startswith("_"):
            continue
        p = os.path.join(CV_DIR, name)
        if name == f"{key}.json":
            continue
        try:
            data = json.load(open(p, encoding="utf-8"))
        except Exception:
            continue
        if i18n.norm(data.get("lang")) != lang:
            continue
        roles = data.get("experience") or []
        bullets = sum(len(e.get("bullets") or []) for e in roles)
        bullets += sum(len(g.get("bullets") or []) for e in roles for g in (e.get("groups") or []))
        if bullets < adv.get("bullets", 0) or len(str(data.get("profile") or "").split()) < adv.get("profile_words", 0):
            continue
        s = pack_score(data, terms)
        if best is None or s > best[0]:
            best = (s, p, data)
    if best:
        return best[1], best[2]
    return "", {}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--key", required=True)
    ap.add_argument("--jd", default="")
    ap.add_argument("--cv", default="")
    ap.add_argument("--company", default="")
    ap.add_argument("--role", default="")
    ap.add_argument("--base", default="")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--allow-scam", action="store_true",
                    help="continue despite a HIGH scam signal (you take the risk)")
    ap.add_argument("--lang", choices=list(i18n.LANGS), default="",
                    help="application language (default: the advert's language)")
    ap.add_argument("--eligibility-override", default="",
                    help="continue when eligibility is Unknown, recording why (the human confirmed it)")
    args = ap.parse_args()
    import init_config
    problems = init_config.validate_config()
    if problems:
        print("PREP FAIL: configuration is not valid:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 2

    key = re.sub(r"[^A-Za-z0-9._-]", "-", args.key).strip("-.")
    jd_path = args.jd or os.path.join(JD_DIR, f"{key}.md")
    if not os.path.exists(jd_path):
        print(f"PREP FAIL: no job description at {jd_path}", file=sys.stderr)
        return 2
    jd_text = open(jd_path, encoding="utf-8").read()
    shelved_path = os.path.join(ROOT, "state", "shelved.json")
    try:
        with open(shelved_path, encoding="utf-8") as fh:
            shelved_now = json.load(fh)
    except (OSError, ValueError):
        shelved_now = {}
    if isinstance(shelved_now, dict) and key in shelved_now:
        print(f"PREP SKIP: {key} is shelved (unshelve it in the dashboard first)",
              file=sys.stderr)
        return 3

    # A scam advert must not become a tailored application. This runs before any
    # model/embedding work, so a HIGH signal fails fast and cheap.
    scan = scam_check.scan(jd_text, args.company, scam_check.sender_from_text(jd_text))
    scam_check.save(key, scan)
    if scan["level"] == "high" and not args.allow_scam:
        print("PREP FAIL: HIGH scam signal — " + scam_check.summary(scan), file=sys.stderr)
        for sig in scan["signals"]:
            if sig["level"] == "high":
                print(f"  {sig['key']}: {sig['why']} — {sig['advice']}", file=sys.stderr)
        print(f"  RULE: {scan['rule']}", file=sys.stderr)
        print("  If this is a false positive, re-run with --allow-scam after verifying "
              "the employer.", file=sys.stderr)
        return 3
    if scan["level"] == "medium":
        print(f"SCAM WARNING ({scan['level'].upper()}): {scam_check.summary(scan)}")
    digest = sha(jd_text)
    evidence_path = os.path.join(ROOT, "kb", "sources", "personal", "skills_evidence.md")
    try:
        evidence_text = open(evidence_path, encoding="utf-8").read()
    except OSError:
        evidence_text = ""
    # The KB context also carries the operator-provided skill evidence appended
    # by kb_graphrag.py, so new evidence must invalidate this cache too.
    company, role = parse_role(jd_text, args.company, args.role)
    lang = args.lang or i18n.detect_lang(jd_text)

    # Fit report: technical, professional and eligibility, reported separately.
    # Eligibility gates preparation: Ineligible -> CLOSED, Unknown -> BLOCKED.
    import fit_report
    fit = fit_report.evaluate(jd_text, role)
    os.makedirs(fit_report.FIT_DIR, exist_ok=True)
    with open(os.path.join(fit_report.FIT_DIR, f"{key}.json"), "w", encoding="utf-8") as fh:
        json.dump(fit, fh, indent=2, ensure_ascii=False)
    elig = fit["eligibility"]
    why = "; ".join(f"{k}: {v['evidence']}" for k, v in elig["checks"].items() if v["status"] != "ok")
    print(f"FIT technical={fit['technical']['label']} professional={fit['professional']['label']} "
          f"eligibility={elig['label']}")
    if elig["label"] == "Ineligible":
        print(f"PREP STOP: ineligible ({why}). Record CLOSED with this reason.", file=sys.stderr)
        return 4
    if elig["label"] == "Unknown" and not args.eligibility_override:
        print(f"PREP STOP: eligibility unclear ({why}). Record BLOCKED with this reason, "
              "or re-run with --eligibility-override \"<what the human confirmed>\".", file=sys.stderr)
        return 5
    leadership = bool(re.search(r"engineering manager|head of|director|vice president|\bvp\b|chief|\bcto\b|"
                                r"manager|responsabile|direttore|direttrice", role, re.I))
    kb_method = "hybrid" if leadership else "local"
    kb_level = "1" if leadership else "2"
    kb_digest = sha(jd_text + "\n\n" + evidence_text + f"\n{kb_method}:{kb_level}")

    os.makedirs(ATS_DIR, exist_ok=True)
    os.makedirs(KB_DIR, exist_ok=True)
    os.makedirs(CV_DIR, exist_ok=True)
    os.makedirs(BRIEF_DIR, exist_ok=True)
    os.makedirs(LETTER_DIR, exist_ok=True)

    ats_path = os.path.join(ATS_DIR, f"{key}.txt")
    if args.force or not fresh(ats_path, digest):
        r = run([sys.executable, "tools/ats_keywords.py", "--jd", jd_path, "--out", ats_path,
                 "--company", company])
        if r.returncode:
            print((r.stdout + r.stderr).strip(), file=sys.stderr)
            return r.returncode or 2
        mark(ats_path, digest)

    kb_path = os.path.join(KB_DIR, f"{key}.md")
    import cvdata
    index_built = os.path.isfile(os.path.join(ROOT, "kb", "graphrag", "output", "entities.parquet"))
    if not index_built or os.environ.get("KB_MODE") == "structured":
        # No knowledge graph (yet): ground the documents in the structured facts
        # alone. config/cv.json is authoritative either way.
        with open(kb_path, "w", encoding="utf-8") as fh:
            fh.write(cvdata.context_markdown())
        print("KB    structured facts only (GraphRAG index not built or KB_MODE=structured)")
    elif args.force or not fresh(kb_path, kb_digest):
        r = run([sys.executable, "tools/kb_graphrag.py", "--jd", jd_path, "--out", kb_path,
                 "--method", kb_method, "--community-level", kb_level])
        if r.returncode:
            print((r.stdout + r.stderr).strip(), file=sys.stderr)
            return r.returncode or 2
        mark(kb_path, kb_digest)

    cv_path = archetype_for(jd_path, args.cv, role)
    cv_key = os.path.basename(cv_path).replace(f"{_prefix()}_CV_", "").replace(".docx", "")

    content_path = os.path.join(CV_DIR, f"{key}.json")
    source = ""
    if args.base:
        source = args.base
        seed = json.load(open(args.base, encoding="utf-8"))
        with open(content_path, "w", encoding="utf-8") as fh:
            json.dump(seed, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
    elif os.path.exists(content_path) and not args.force:
        source = content_path
    else:
        source, seed = choose_base(key, ats_terms(ats_path), lang)
        if source:
            seed.setdefault("key", key)
            with open(content_path, "w", encoding="utf-8") as fh:
                json.dump(seed, fh, indent=2, ensure_ascii=False)
                fh.write("\n")
        else:
            # canonical fallback from the base CV
            try:
                os.environ["CV_LANG"] = lang
                import cv_target as CT
                data = CT._default_data(key)
                data["company"], data["role"], data["lang"] = company, role, lang
                with open(content_path, "w", encoding="utf-8") as fh:
                    json.dump(data, fh, indent=2, ensure_ascii=False)
                    fh.write("\n")
                source = "canonical"
            except Exception as exc:
                print(f"PREP FAIL: no seed pack ({exc})", file=sys.stderr)
                return 2

    data = json.load(open(content_path, encoding="utf-8"))
    data.pop("role_line", None)
    data["key"] = key
    data["company"] = company or data.get("company") or ""
    data["role"] = role or data.get("role") or ""
    data["lang"] = lang
    with open(content_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

    # Most adverts do not ask for a cover letter. Record the decision once, from
    # the advert, so the agent and the renderer agree and no letter is written
    # for a role that never wanted one.
    letter_req, letter_why = letter_need.required(jd_text)
    os.makedirs(LETTER_DIR, exist_ok=True)
    need_path = os.path.join(LETTER_DIR, f"{key}.need")
    with open(need_path, "w", encoding="utf-8") as fh:
        fh.write(("required: " if letter_req else "optional: ") + letter_why + "\n")

    brief_path = os.path.join(BRIEF_DIR, f"{key}.md")
    with open(brief_path, "w", encoding="utf-8") as fh:
        fh.write(f"# {company or 'Company'} — {role or 'Role'}\n\n")
        fh.write(f"Archetype: {cv_key}\nCV: {cv_path}\nJD: {jd_path}\n")
        fh.write(f"ATS: {ats_path}\nKB: {kb_path}\nContent: {content_path}\nBase: {source}\n")
        fh.write(("Cover letter: required (" if letter_req else "Cover letter: not required (")
                 + letter_why + ")\n")
        fh.write(f"Language: {lang}\n")
        fh.write(f"CV guide: {guide('cv')}\nLetter guide: {guide('letter')}\n")
        if elig["label"] == "Unknown":
            fh.write(f"Eligibility override: {args.eligibility_override}\n")
        fh.write("\n" + fit_report.render_md(fit) + "\n")
        fh.write("## Job description\n\n" + jd_text.strip() + "\n\n")
        found = stateio.resolve(kb_path) or kb_path
        fh.write("## Grounded context\n\n" + stateio.read_text(found).strip() + "\n")

    roles = data.get("experience") or []
    bullets = sum(len(e.get("bullets") or []) for e in roles)
    bullets += sum(len(g.get("bullets") or []) for e in roles for g in (e.get("groups") or []))
    profile = data.get("profile") or ""
    if isinstance(profile, dict):  # schema-2 packs store {text, facts}
        profile = profile.get("text") or ""
    print(f"PREP ok key={key} archetype={cv_key}")
    print(f"CONTENT roles={len(roles)} bullets={bullets} "
          f"profile={len(profile.split())}w "
          f"skills={len(data.get('skills') or [])} selected={len(data.get('selected_work') or [])}")
    print(f"BRIEF {brief_path}")
    print(f"PACK  {content_path}")
    print(("NEXT edit the pack (profile, tagline, skills, selected work and role bullets), "
           "then run cv_target --require-fill and write the cover letter (the advert asks for one).")
          if letter_req else
          ("NEXT edit the pack (profile, tagline, skills, selected work and role bullets), "
           "then run cv_target --require-fill; no cover letter (the advert does not ask for one)."))
    return 0


if __name__ == "__main__":
    sys.exit(main())

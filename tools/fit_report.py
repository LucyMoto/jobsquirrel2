#!/usr/bin/env python3
"""Transparent three-part fit report for one job advert.

Reports three dimensions separately, each with the evidence behind it, and no
weighted score:

* technical fit    - Strong / Partial / Weak
* professional fit - Strong / Partial / Weak
* eligibility      - Eligible / Ineligible / Unknown

Technical evidence per requirement, best first:
  professional  - used in employment or freelance work (config/cv.json facts)
  project       - a well-documented, completed project
  training      - degree, course or bootcamp
  transferable  - a related skill the candidate does have
  undocumented  - listed on an old CV, never evidenced
  no_evidence   - nothing in the record (missing evidence, not a known gap)
  confirmed_gap - a known gap (cv.json known_gaps / profile exclusions)

A keyword hit is a match, never proof of competence. An explicit requirement for
commercial or production experience is reported on its own line and is never
inferred from project evidence. Eligibility rules come from
config/matching.json; "Remote UK" or "Remote EU" alone is Unknown, not Eligible.

Usage:
  python3 tools/fit_report.py --jd state/job-descriptions/<key>.md [--title "..."] [--key K] [--json]
Writes state/fit/<key>.json when --key is given. Exit 0 always (it reports; the
caller decides), except 2 on a configuration error.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cvdata
import i18n
import matching

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIT_DIR = os.path.join(ROOT, "state", "fit")

# Words that qualify a known gap rather than name it.
GAP_QUALIFIERS = {"fluent", "professional", "native", "advanced", "or", "and",
                  "fluente", "professionale", "madrelingua", "avanzato", "avanzata", "o", "e"}
RANK = ["professional", "project", "training", "transferable", "undocumented", "no_evidence", "confirmed_gap"]

# Section headings that mark requirement / preference / responsibility blocks.
MANDATORY_HEAD = re.compile(
    r"(requirements?|required|must[- ]haves?|essential|what you(?:'|’)?ll need|you have|you bring|"
    r"qualifications|who you are|your profile|requisiti|richiest[oi]|indispensabil[ei]|"
    r"competenze richieste|il tuo profilo|cosa cerchiamo|profilo ricercato)", re.I)
PREFERRED_HEAD = re.compile(
    r"(nice[- ]to[- ]have|preferred|bonus|desirable|plus|would be great|gradit[oi]|"
    r"costituisce un plus|preferenziale|preferibil)", re.I)
RESPONSIBILITY_HEAD = re.compile(
    r"(responsibilit|what you(?:'|’)?ll do|the role|your role|you will|day[- ]to[- ]day|"
    r"key tasks|mansioni|responsabilit[àa]|attivit[àa]|cosa farai|il ruolo)", re.I)
INLINE_PREFERRED = re.compile(r"\b(nice to have|preferred|is a plus|a plus|bonus|desirable|ideally|"
                              r"gradit[oa]|preferibil|costituisce un plus|è un plus)\b", re.I)
INLINE_MANDATORY = re.compile(r"\b(required|must|essential|mandatory|richiest[oa]|indispensabile|"
                              r"obbligatori[oa]|necessari[oa])\b", re.I)
PRODUCTION = re.compile(
    r"\b(in production|production[- ](?:grade|ml|systems?|environment|code|models?|deployment)|"
    r"deploy(?:ed|ing)? (?:models? )?(?:to|into|in) production|commercial experience|"
    r"industry experience|in produzione|ambienti? di produzione|esperienza (?:professionale )?in azienda)\b", re.I)
YEARS = re.compile(r"(\d+)\s*\+?\s*(?:years?|anni)\b", re.I)

# Common data-role skills that may appear in adverts; used to spot requirements
# the candidate has no record of (in addition to her own skills and the
# configured family terms).
EXTRA_VOCAB = ["spark", "pyspark", "hadoop", "scala", "java", "c++", "julia", "matlab", "sas", "spss", "stata",
               "tableau", "power bi", "looker", "qlik", "dbt", "airflow", "snowflake", "bigquery", "databricks",
               "redshift", "azure", "gcp", "google cloud", "aws", "kubernetes", "docker", "pytorch",
               "tensorflow", "keras", "hugging face", "computer vision", "nlp", "deep learning", "mlops",
               "a/b testing", "experimentation", "causal inference", "bayesian", "optimization", "optimisation",
               "excel", "vba", "git", "linux", "javascript", "typescript", "react", "fastapi", "flask",
               "mongodb", "nosql", "elasticsearch", "kafka", "etl", "data warehouse", "data modelling",
               "data modeling", "statistics", "r"]


def _norm(text):
    return re.sub(r"\s+", " ", (text or "").lower())


def _has(text, term):
    rx = matching.term_regex(term, "word")
    return bool(rx.search(text))


def _synonym_groups(cfg):
    return [[t.lower() for t in g] for g in cfg.get("synonyms", [])]


def _expand(term, groups):
    """A term and its cross-language synonyms."""
    t = term.lower()
    for g in groups:
        if t in g:
            return set(g)
    return {t}


def _skill_terms(skill):
    """Search terms for one cv.json skill: its name, Italian name and bracketed parts."""
    names = [skill.get("name", ""), skill.get("it", "")]
    terms = set()
    for n in names:
        n = n.lower().strip()
        if not n:
            continue
        terms.add(re.sub(r"\s*\(.*?\)", "", n).strip())
        for inner in re.findall(r"\((.*?)\)", n):
            terms |= {x.strip() for x in re.split(r",|/", inner) if x.strip()}
        if "/" in n:
            terms |= {x.strip() for x in n.split("/") if x.strip()}
    return {t for t in terms if len(t) > 1}


def split_sections(jd):
    """[(kind, line)] with kind in mandatory|preferred|responsibility|other."""
    out, kind = [], "other"
    for raw in jd.splitlines():
        line = raw.strip()
        if not line:
            continue
        bare = re.sub(r"^[#*\-•▪\s]+|[*:：]+$", "", line).strip()
        is_heading = (raw.lstrip().startswith("#") or line.endswith(":") or line.endswith("：")
                      or (len(bare.split()) <= 6 and not re.search(r"[.;]$", bare)))
        if is_heading:
            if PREFERRED_HEAD.search(bare):
                kind = "preferred"; continue
            if MANDATORY_HEAD.search(bare):
                kind = "mandatory"; continue
            if RESPONSIBILITY_HEAD.search(bare):
                kind = "responsibility"; continue
        k = kind
        if INLINE_PREFERRED.search(line):
            k = "preferred"
        elif kind in ("other", "responsibility") and INLINE_MANDATORY.search(line):
            k = "mandatory"
        out.append((k, line))
    return out


# ---------------------------------------------------------------- eligibility
def eligibility(jd, cfg):
    """Each sub-check: {'status': ok|excluded|unknown, 'evidence': text}."""
    el = cfg.get("eligibility") or {}
    low = _norm(jd)
    res = {}

    def first(patterns, text=low):
        for p in patterns:
            m = re.search(p, text, re.I)
            if m:
                return m.group(0)
        return ""

    remote = any(_has(low, t) for t in el.get("remote_terms", []))
    onsite = any(_has(low, t) for t in el.get("onsite_terms", []))
    # The candidate's accepted places come from config (eligibility.onsite_ok).
    home = next((c for c in el.get("onsite_ok", []) if _has(low, c)), "")
    elsewhere = [c for c in el.get("other_places", []) if _has(low, c)]
    remote_ok = first(el.get("remote_ok", []))
    if home and (onsite or not remote):
        res["work_location"] = {"status": "ok", "evidence": f"role is in an accepted place: '{home}'"}
    elif remote and remote_ok:
        res["work_location"] = {"status": "ok", "evidence": f"remote, and the advert allows the candidate's location: '{remote_ok}'"}
    elif remote and not remote_ok:
        res["work_location"] = {"status": "unknown",
                                "evidence": "remote, but the advert does not say the candidate's location is allowed"}
    elif onsite and elsewhere and not home:
        res["work_location"] = {"status": "excluded", "evidence": f"on-site/hybrid in {', '.join(elsewhere[:3])}"}
    elif elsewhere and not home:
        res["work_location"] = {"status": "unknown", "evidence": f"mentions {', '.join(elsewhere[:3])}; work model unclear"}
    else:
        res["work_location"] = {"status": "unknown", "evidence": "location / work model not stated"}

    resid = first(el.get("residence_required", []))
    res["residence"] = ({"status": "excluded", "evidence": f"residence requirement: '{resid}'"} if resid else
                        {"status": "ok", "evidence": "no residence requirement found"})
    xb = first(el.get("cross_border_restricted", []))
    res["cross_border"] = ({"status": "unknown", "evidence": f"employment/contracting restriction: '{xb}'"} if xb else
                           {"status": "ok", "evidence": "no cross-border restriction found"})
    auth_bad = first(el.get("authorisation_excluded", []))
    auth_ok = first(el.get("authorisation_ok", []))
    if auth_bad:
        res["work_authorisation"] = {"status": "excluded", "evidence": f"'{auth_bad}'"}
    else:
        res["work_authorisation"] = {"status": "ok", "evidence": f"'{auth_ok}'" if auth_ok else
                                     "no authorisation requirement beyond EU/UK found"}
    lang_bad = first(el.get("language_required_excluded", []))
    res["languages"] = ({"status": "excluded", "evidence": f"requires '{lang_bad}'"} if lang_bad else
                        {"status": "ok", "evidence": "no language requirement outside English/Italian found"})
    res["engagement"] = {"status": "ok", "evidence": "all engagement types accepted"}
    statuses = [v["status"] for v in res.values()]
    overall = "Ineligible" if "excluded" in statuses else ("Unknown" if "unknown" in statuses else "Eligible")
    return overall, res


# ---------------------------------------------------------------- technical fit
def technical(sections, cv, cfg):
    f = cv.get("facts", {})
    groups = _synonym_groups(cfg)
    skills = f.get("skills", [])
    vocab = set(EXTRA_VOCAB)
    # A known gap's key word ("fluent or professional German" -> "german",
    # "tedesco fluente o professionale" -> "tedesco"), so an advert that asks for
    # it is reported as a confirmed gap, not missing evidence. Qualifiers are
    # skipped: Italian puts them last, and "professionale" is not a gap.
    gaps = set()
    for g in f.get("known_gaps", []):
        for name in (g.get("name", ""), g.get("it", "")):
            words = [w for w in re.findall(r"[a-zà-ÿ]+", name.lower()) if w not in GAP_QUALIFIERS]
            if words:
                gaps.add(words[-1])
    vocab |= gaps
    for terms in cfg.get("alignment", {}).get("families", {}).values():
        vocab |= {t.rstrip("*").lower() for t in terms if not t.endswith("*")}
    skill_index = []
    for s in skills:
        for t in _skill_terms(s):
            skill_index.append((t, s))
            vocab.add(t)
    reqs = {}
    for kind, line in sections:
        if kind not in ("mandatory", "preferred"):
            continue
        low = i18n.strip_idioms(_norm(line))
        taken = []                                # spans already claimed by a longer term
        for term in sorted(vocab, key=len, reverse=True):
            if len(term) < 2:
                continue
            spans = [m.span() for m in matching.term_regex(term, "word").finditer(low)]
            spans = [s for s in spans if not any(a <= s[0] and s[1] <= b for a, b in taken)]
            if not spans:
                continue
            taken += spans
            key = min(_expand(term, groups))     # one requirement per concept
            if key in reqs:
                if kind == "mandatory":
                    reqs[key]["mandatory"] = True
                continue
            reqs[key] = {"term": term, "mandatory": kind == "mandatory", "line": line[:160]}
    for key, r in reqs.items():
        alts = _expand(r["term"], groups)
        best, why = "no_evidence", ""
        if any(a in gaps for a in alts):
            best, why = "confirmed_gap", "listed as a known gap"
        else:
            for t, s in skill_index:
                if t in alts or any(_has(a, t) or _has(t, a) for a in alts):
                    ev = sorted(s.get("evidence", ["undocumented"]), key=RANK.index)[0]
                    if RANK.index(ev) < RANK.index(best):
                        best, why = ev, f"{s['name']} ({', '.join(s.get('sources', [])[:3])})"
        r["evidence"], r["support"] = best, why
    # "X or Y" in one requirement line: one demonstrated alternative satisfies it.
    for r in reqs.values():
        if r["evidence"] in ("professional", "project") or not re.search(r"\b(or|o|oppure)\b|/", r["line"], re.I):
            continue
        met = [o["term"] for o in reqs.values() if o is not r and o["line"] == r["line"]
               and o["evidence"] in ("professional", "project")]
        if met:
            r["alternative_met"] = met[0]
    mandatory = [r for r in reqs.values() if r["mandatory"] and not r.get("alternative_met")]
    basis = mandatory or [r for r in reqs.values() if not r.get("alternative_met")]
    label = _label([r["evidence"] for r in basis])
    return label, sorted(reqs.values(), key=lambda r: (not r["mandatory"], RANK.index(r["evidence"]))), \
        ("mandatory requirements" if mandatory else "all listed requirements (none marked mandatory)")


def _label(evidence):
    if not evidence:
        return "Partial"
    if any(e == "confirmed_gap" for e in evidence):
        return "Weak"
    if all(e in ("professional", "project") for e in evidence):
        return "Strong"
    missing = sum(1 for e in evidence if e == "no_evidence")
    return "Partial" if missing <= 1 else "Weak"


# ---------------------------------------------------------------- professional fit
STOP = i18n.STOPWORDS["en"] | i18n.STOPWORDS["it"] | set(
    "will work team role you we our using use including ensure support new across within data".split())


def _stem(w):
    """Crude, language-neutral plural folding (kpis -> kpi, dashboards -> dashboard)."""
    for suf in ("ies", "es", "s"):
        if len(w) > 4 and w.endswith(suf) and not w.endswith("ss"):
            return w[: -len(suf)] + ("y" if suf == "ies" else "")
    return w


def _content_words(text):
    return {_stem(w) for w in re.findall(r"[a-zàèéìòù]{3,}", _norm(text)) if w not in STOP}


def _skill_evidence_in(text, cv, groups):
    """Best evidence among the candidate's skills named in a line (or None)."""
    best = None
    low = _norm(text)
    for s in cv.get("facts", {}).get("skills", []):
        for t in _skill_terms(s):
            if any(_has(low, a) for a in _expand(t, groups)):
                ev = sorted(s.get("evidence", ["undocumented"]), key=RANK.index)[0]
                if best is None or RANK.index(ev) < RANK.index(best[0]):
                    best = (ev, s["name"])
                break
    return best


def professional(sections, cv, groups=()):
    f = cv.get("facts", {})
    wording = cv.get("wording", {})
    entries = {e["id"]: e for e in f.get("experience", [])}
    corpus = []
    for a in f.get("achievements", []):
        words = _content_words(" ".join(cvdata.pick(wording.get(a["id"]), l) for l in cvdata.LANGS))
        entry = entries.get(a.get("entry"))
        kind = ("professional" if entry else "project")
        label = (f"{entry['employer'] if isinstance(entry['employer'], str) else cvdata.pick(entry['employer'])}"
                 f" ({entry['relationship']})") if entry else a.get("entry", "")
        corpus.append((words, kind, label, a["id"]))
    duties = [line for kind, line in sections if kind == "responsibility"]
    out = []
    for d in duties:
        dw = _content_words(d)
        if len(dw) < 2:
            continue
        best = None
        for words, kind, label, aid in corpus:
            overlap = len(dw & words)
            score = overlap / max(1, min(len(dw), 8))
            if best is None or score > best[0]:
                best = (score, kind, label, aid, sorted(dw & words))
        if best and best[0] >= 0.34:
            ev = best[1]
        elif best and best[0] >= 0.2:
            ev = "transferable"
        else:
            ev = "no_evidence"
        support = f"{best[2]} [{best[3]}] shared: {', '.join(best[4][:6])}" if best and ev != "no_evidence" else ""
        # A duty that names a skill the candidate has evidence for is at least
        # as well supported as that skill's evidence.
        skill = _skill_evidence_in(d, cv, groups)
        if skill and RANK.index(skill[0]) < RANK.index(ev):
            ev, support = skill[0], f"skill: {skill[1]}"
        out.append({"duty": d[:160], "evidence": ev, "support": support})
    years = [int(m.group(1)) for kind, line in sections for m in YEARS.finditer(line)
             if kind in ("mandatory", "other") and int(m.group(1)) < 40]
    return _label([o["evidence"] for o in out]) if out else "Partial", out, max(years) if years else None


def production_requirement(jd, cv):
    m = PRODUCTION.search(jd)
    if not m:
        return None
    has = [s["name"] for s in cv.get("facts", {}).get("skills", []) if s.get("production")]
    return {"required_text": m.group(0),
            "status": "evidenced" if has else "not evidenced",
            "detail": (f"production evidence: {', '.join(has[:5])}" if has else
                       "no production deployment is recorded in config/cv.json; project work is not "
                       "presented as production experience")}


def evaluate(jd, title="", cfg=None, cv=None):
    cfg = cfg or matching.load()
    cv = cv if cv is not None else cvdata.raw()
    sections = split_sections(jd)
    tech_label, reqs, basis = technical(sections, cv, cfg)
    prof_label, duties, years = professional(sections, cv, _synonym_groups(cfg))
    elig, elig_detail = eligibility(jd, cfg)
    return {
        "title": title,
        "lang": i18n.detect_lang(jd),
        "technical": {"label": tech_label, "basis": basis, "requirements": reqs,
                      "production": production_requirement(jd, cv)},
        "professional": {"label": prof_label, "responsibilities": duties, "years_required": years},
        "eligibility": {"label": elig, "checks": elig_detail},
        "unsupported_mandatory": [r["term"] for r in reqs if r["mandatory"] and not r.get("alternative_met")
                                  and r["evidence"] in ("no_evidence", "confirmed_gap", "undocumented")],
    }


def render_md(rep):
    lines = [f"## Fit report ({rep['lang']})", "",
             f"- Technical fit: **{rep['technical']['label']}** (basis: {rep['technical']['basis']})",
             f"- Professional fit: **{rep['professional']['label']}**",
             f"- Eligibility: **{rep['eligibility']['label']}**", ""]
    lines.append("### Eligibility checks")
    for k, v in rep["eligibility"]["checks"].items():
        lines.append(f"- {k}: {v['status']} ({v['evidence']})")
    lines += ["", "### Technical requirements"]
    for r in rep["technical"]["requirements"]:
        lines.append(f"- [{'mandatory' if r['mandatory'] else 'preferred'}] {r['term']}: {r['evidence']}"
                     + (f" ({r['support']})" if r.get("support") else "")
                     + (f" - alternative met by {r['alternative_met']}" if r.get("alternative_met") else ""))
    prod = rep["technical"].get("production")
    if prod:
        lines.append(f"- Production experience required ('{prod['required_text']}'): {prod['status']}; {prod['detail']}")
    lines += ["", "### Responsibilities"]
    for d in rep["professional"]["responsibilities"]:
        lines.append(f"- {d['duty']}: {d['evidence']}" + (f" ({d['support']})" if d['support'] else ""))
    if rep["professional"]["years_required"]:
        lines.append(f"- Years of experience mentioned: {rep['professional']['years_required']} (judge manually)")
    if rep["unsupported_mandatory"]:
        lines += ["", "### Mandatory requirements without documented support",
                  "Do not claim these; the candidate decides whether to apply: " + ", ".join(rep["unsupported_mandatory"])]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jd", required=True)
    ap.add_argument("--title", default="")
    ap.add_argument("--key", default="")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    try:
        cfg = matching.load()
    except matching.ConfigError as exc:
        print(f"RESULT: FAIL - configuration: {exc}")
        return 2
    jd = open(args.jd, encoding="utf-8").read()
    rep = evaluate(jd, args.title, cfg)
    if args.key:
        os.makedirs(FIT_DIR, exist_ok=True)
        with open(os.path.join(FIT_DIR, f"{args.key}.json"), "w", encoding="utf-8") as fh:
            json.dump(rep, fh, indent=2, ensure_ascii=False)
    if args.json:
        print(json.dumps(rep, indent=2, ensure_ascii=False))
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(render_md(rep))
        print(f"FIT technical={rep['technical']['label']} professional={rep['professional']['label']} "
              f"eligibility={rep['eligibility']['label']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

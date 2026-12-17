#!/usr/bin/env python3
"""Authoritative, CV-backed facts — to constrain free-text answers.

Reads the structured CV in config/cv.json (falling back to
config/cv.example.json) and exposes the facts an answer may use, so an agent
writing free text (e.g. an "outlier" question) cannot invent scope, employers or
present-tense claims about past work.

Employers come from experience[].employer; the current employer is the one whose
dates contain "present"; every other employer is a past employer. Certifications
and languages are read from the CV too. Nothing about any particular person,
employer or certification is hard-coded.

Commands:
  python3 tools/facts.py --json            # machine-readable facts
  python3 tools/facts.py --show            # human-readable summary
  python3 tools/facts.py --check FILE      # validate a text file
  python3 tools/facts.py --text "..."      # validate a string
"""
import argparse
import canonical
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.environ.get("JOBSQUIRREL_CONFIG_DIR") or os.path.join(ROOT, "config")

import i18n
# Present-tense markers in English and Italian (tools/i18n.py).
PRESENT = re.compile(r"\b(" + "|".join(i18n.PRESENT[l] for l in i18n.LANGS) + r")\b", re.I)
CURRENT = re.compile(r"\b(" + i18n.CURRENT_DATE_WORDS + r")\b", re.I)
PROPER = re.compile(r"\b[A-ZÀ-Ý][a-zA-Zà-ÿ]{2,}(?:\.org|\.com|\.net)?\b")

# Generic words (months, role words, common tech and frameworks) that are not
# treated as past-work proper nouns. No person-, employer- or country-specific
# entries belong here.
STOP = set("""Present Now Current Currently
Mar Oct Jan Feb Apr May Jun Jul Aug Sep Nov Dec
The And For With From This That These Those
Senior Principal Staff Founding Founder Head Lead Leader
Engineer Engineering Manager Management Company Division Team Group Department
Platform Software Systems System Technology Development Research Shared Director
Administrator Architecture Data Science Product
Azure AWS GCP Docker Linux Kafka Git Python Typescript JavaScript Java Rust SQL
Kubernetes Terraform Prometheus Grafana Postgres PostgreSQL MySQL MongoDB Redis
Claude GitHub Copilot LangChain MCP RAG LLM NLP BERT GAN GANs OWL LSID ISO GDPR
NIS2 DORA IAM IDAM SSO SAML SIEM API APIs REST GraphQL ScyllaDB Cassandra
React Svelte Node Helm ArgoCD Jenkins Ansible Bash SaaS
C# BSc MSc
Analysis Analytics Forecasting Monitoring Investigation Agent Agents Server Copilot
Network Pipeline Dashboard Model Models Series Time System Multi Accident Accidents
Analisi Sistema Sistemi Progetto Progettazione Sviluppo Rete Supporto Decisionale""".split())


def config_path(name, ext):
    """config/<name>.<ext> if present, else config/<name>.example.<ext>."""
    for fn in (f"{name}.{ext}", f"{name}.example.{ext}"):
        p = os.path.join(CONFIG_DIR, fn)
        if os.path.isfile(p):
            return p
    return ""


def load_cv():
    path = config_path("cv", "json")
    if not path:
        return {}
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    import cvdata   # schema 2 (facts + wording) -> the flat view, both languages' text
    if not cvdata.is_structured(data):
        return data
    view = cvdata.legacy(data, "en")
    it = cvdata.legacy(data, "it")
    for e_en, e_it in zip(view["experience"], it["experience"]):
        e_en["extras"] = {f"it{i}": b for i, b in enumerate(e_it["bullets"])}
    for k in ("education", "certifications", "languages", "skills"):
        view[k] = list(view.get(k) or []) + [x for x in (it.get(k) or []) if x not in (view.get(k) or [])]
    # Full project wording and section headings belong to the corpus (claim support),
    # but only project NAMES feed the named-project terms below.
    import i18n
    view["project_text"] = [str(p) for p in cvdata.legacy(data, "en")["projects"] + it["projects"]] + \
        [cvdata.pick(data.get(k), lang) for k in ("profile", "headline", "tagline") for lang in cvdata.LANGS]
    view["headings"] = [h for lang in i18n.LANGS for h in i18n.HEADINGS[lang].values()]
    # project NAMES only: load() treats capitalised project words as named projects
    view["projects"] = [cvdata.pick(p.get("name"), lang)
                        for p in cvdata.facts(data).get("projects", []) for lang in cvdata.LANGS]
    return view


def _flatten(value):
    """Yield every string in a nested json structure."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _flatten(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _flatten(v)


def cv_corpus():
    """Lower-cased text of every string in the CV, for claim support checks."""
    return " ".join(_flatten(load_cv())).lower()


def _proper(text):
    return {w for w in PROPER.findall(text) if w not in STOP and len(w) >= 4}


def load():
    cv = load_cv()
    experiences = []
    past_bullets, current_bullets = [], []
    past_orgs, current_orgs = [], []

    for e in cv.get("experience", []) or []:
        if not isinstance(e, dict):
            continue
        org = str(e.get("employer") or e.get("org") or "")
        dates = str(e.get("dates", ""))
        current = bool(CURRENT.search(dates))
        experiences.append({"org": org, "dates": dates, "current": current,
                            "title": str(e.get("title", ""))})
        bullets = " ".join(str(b) for b in (e.get("bullets") or []))
        extras = e.get("extras") or {}
        if isinstance(extras, dict):
            bullets += " " + " ".join(str(v) for v in extras.values())
        (current_bullets if current else past_bullets).append(bullets)
        (current_orgs if current else past_orgs).append(org)

    past_bullets_text = " ".join(past_bullets)

    def base(ts):
        out = set()
        for t in ts:
            out.add(t)
            out.add(t.split(".")[0])
        return out

    past_org_terms = base(_proper(" ".join(o.split("|")[0] for o in past_orgs)))
    projects = cv.get("projects", []) or []
    # historical projects: named in the projects list AND referenced by a past employer
    hist_projects = {w for w in base(_proper(" ".join(str(p) for p in projects)))
                     if re.search(r"\b" + re.escape(w) + r"\b", past_bullets_text, re.I)}
    current_org_terms = base(_proper(" ".join(o.split("|")[0] for o in current_orgs)))
    past_terms = (past_org_terms | hist_projects) - current_org_terms
    current_terms = current_org_terms | base(_proper(" ".join(current_bullets)))

    corpus = (past_bullets_text + " " + " ".join(current_bullets) + " "
              + " ".join(str(p) for p in projects) + " "
              + " ".join(str(x) for k in ("education", "certifications", "languages", "skills",
                                          "project_text", "headings")
                         for x in (cv.get(k) or [])) + " "
              + " ".join(str(x) for x in ((cv.get("sidebar") or {}).get("leadership") or [])) + " "
              + " ".join(f"{e.get('title', '')} {e.get('location', '')}" for e in cv.get("experience", []) or []
                         if isinstance(e, dict)) + " "
              + " ".join(str(e.get("employer", "")) for e in cv.get("experience", []) or []
                         if isinstance(e, dict))).lower()
    facts = {
        "employers": experiences,
        "past_employers": [e["org"] for e in experiences if not e["current"]],
        "current_employers": [e["org"] for e in experiences if e["current"]],
        "certifications": cv.get("certifications", []) or [],
        "languages": cv.get("languages", []) or [],
        "past_terms": sorted(past_terms),
        "current_terms": sorted(current_terms),
    }
    return facts, corpus


def check_text(text, facts, corpus):
    errors, warnings = [], []
    for found, right in canonical.explain(text):
        errors.append(f"use '{right}' instead of '{found}'")
    # Check clause by clause, not sentence by sentence: a long profile sentence
    # often mentions a past employer and then a present-tense fact about today
    # ("... at Telia's R&D division, and I run two AI products of my own"). Only
    # a present-tense claim in the SAME clause as a past employer is a problem.
    # A short leading phrase ("At Anaplan, ...") is kept with the clause that
    # follows it, so "At Anaplan, I am leading ..." is still caught.
    for sent in re.split(r"(?<=[.!?;])\s+", text):
        clauses = [c.strip() for c in re.split(r"[,;]|\band\b|\bbut\b", sent) if c.strip()]
        merged, lead_buf = [], ""
        for c in clauses:
            starts_with_place = re.match(r"^(at|in|for|with|during|while|across)\b", c, re.I)
            has_past = any(re.search(r"(?<![A-Za-z])" + re.escape(t) + r"\b", c)
                           for t in facts.get("past_terms", []))
            if (starts_with_place and has_past and not PRESENT.search(c)
                    and len(c.split()) <= 8):
                lead_buf = (lead_buf + ", " if lead_buf else "") + c
                continue
            merged.append((lead_buf + ", " if lead_buf else "") + c)
            lead_buf = ""
        if lead_buf:
            merged.append(lead_buf)
        for clause in merged:
            if not PRESENT.search(clause):
                continue
            hits = [t for t in facts.get("past_terms", [])
                    if re.search(r"(?<![A-Za-z])" + re.escape(t) + r"\b", clause)]
            if hits:
                errors.append(f"present-tense claim about past work ({', '.join(hits)}): "
                              f"\"{clause.strip()[:120]}\"")
    # organisations / multi-word proper nouns not present in the CV
    for phrase in set(re.findall(r"\b[A-Z][a-zA-Z]+(?:[ ][A-Z][a-zA-Z]+)+\b", text)):
        if phrase.lower() not in corpus and phrase not in STOP:
            first = phrase.split()[0]
            if first in ("I", "The", "My"):
                continue
            warnings.append(f"phrase not found in the CV (verify): \"{phrase}\"")
    return errors, warnings


def main():
    ap = argparse.ArgumentParser(description="CV-backed facts for free-text answers.")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--check", metavar="FILE")
    ap.add_argument("--text", default="")
    args = ap.parse_args()
    facts, corpus = load()
    if args.json:
        print(json.dumps(facts, indent=2))
    elif args.show:
        print("current:", "; ".join(facts["current_employers"]))
        print("past:   ", "; ".join(facts["past_employers"]))
        print("certifications:", ", ".join(facts["certifications"]))
        print("languages:", ", ".join(facts["languages"]))
        print("past-only terms:", ", ".join(facts["past_terms"][:40]))
    elif args.check or args.text:
        text = open(args.check, encoding="utf-8").read() if args.check else args.text
        errors, warnings = check_text(text, facts, corpus)
        for w in warnings:
            print("WARN", w)
        for e in errors:
            print("FAIL", e)
        print("RESULT:", "FAIL" if errors else "PASS")
        sys.exit(1 if errors else 0)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()

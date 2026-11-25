"""Candidate-specific matching and document rules (config/matching.json).

The original repository's role families, exclusions, seniority ranks and CV
density rules live in ``config/matching.example.json``. They apply only to an
unconfigured install. Once ``config/profile.md`` names a real candidate, a valid
``config/matching.json`` is required: :func:`load` raises :class:`ConfigError`
rather than silently substituting someone else's rules.
"""
from __future__ import annotations

import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.environ.get("JOBSQUIRREL_CONFIG_DIR") or os.path.join(ROOT, "config")
PLACEHOLDER_NAMES = {"", "your name", "jane doe", "test name"}


class ConfigError(RuntimeError):
    """config/matching.json is missing or invalid for a configured candidate."""


def candidate_name(config_dir=None):
    """The full name in config/profile.md ('' when absent)."""
    p = os.path.join(config_dir or CONFIG_DIR, "profile.md")
    try:
        with open(p, encoding="utf-8") as fh:
            for line in fh:
                m = re.match(r"\s*-\s*full name\s*:\s*(.*)$", line, re.I)
                if m:
                    return m.group(1).strip()
    except OSError:
        pass
    return ""


def candidate_configured(config_dir=None):
    """True when config/profile.md names a real (non-placeholder) candidate."""
    return candidate_name(config_dir).lower() not in PLACEHOLDER_NAMES


def _read(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def validate(cfg):
    """Problems with a matching config (empty list = valid)."""
    problems = []
    if not isinstance(cfg, dict):
        return ["matching config is not a JSON object"]
    al = cfg.get("alignment")
    if not isinstance(al, dict):
        return ["alignment: missing"]
    if al.get("match") not in ("substring", "word"):
        problems.append("alignment.match must be 'substring' or 'word'")
    if al.get("tie_policy") not in ("first", "unclassified"):
        problems.append("alignment.tie_policy must be 'first' or 'unclassified'")
    fams = al.get("families")
    if not isinstance(fams, dict) or not fams:
        problems.append("alignment.families must be a non-empty object")
        fams = {}
    for name, terms in fams.items():
        if not isinstance(terms, list) or not all(isinstance(t, str) for t in terms):
            problems.append(f"alignment.families.{name} must be a list of strings")
    must = al.get("must", {})
    if not isinstance(must, dict):
        problems.append("alignment.must must be an object")
        must = {}
    for fam in fams:
        if fam not in must:
            problems.append(f"alignment.must has no entry for family {fam!r}")
    accept = al.get("accept", {})
    if not isinstance(accept, dict):
        problems.append("alignment.accept must be an object")
        accept = {}
    for fam, allowed in accept.items():
        if fam not in fams and fam != "unclassified":
            problems.append(f"alignment.accept.{fam}: not a family")
        if not isinstance(allowed, list):
            problems.append(f"alignment.accept.{fam} must be a list")
    for fam in fams:
        if fam not in accept:
            problems.append(f"alignment.accept has no entry for family {fam!r}")
    if al.get("lead_title"):
        try:
            re.compile(al["lead_title"])
        except re.error as exc:
            problems.append(f"alignment.lead_title is not a valid regex: {exc}")
    sen = cfg.get("seniority", {})
    if sen.get("order") not in ("most_senior_first", "file"):
        problems.append("seniority.order must be 'most_senior_first' or 'file'")
    cv = cfg.get("cv", {})
    for k in ("min_pages", "max_pages"):
        if not isinstance(cv.get(k), int) or cv.get(k) < 1:
            problems.append(f"cv.{k} must be a positive integer")
    if isinstance(cv.get("min_pages"), int) and isinstance(cv.get("max_pages"), int) \
            and cv["min_pages"] > cv["max_pages"]:
        problems.append("cv.min_pages is larger than cv.max_pages")
    if not isinstance(cv.get("min_fill"), (int, float)) or not 0 <= cv.get("min_fill", -1) <= 1:
        problems.append("cv.min_fill must be a number between 0 and 1")
    if cv.get("light_last_page") not in ("fail", "info"):
        problems.append("cv.light_last_page must be 'fail' or 'info'")
    for k in ("body_pt", "min_body_pt"):
        if not isinstance(cv.get(k), (int, float)):
            problems.append(f"cv.{k} must be a number")
    if not isinstance(cv.get("deliver_pdf", True), bool):
        problems.append("cv.deliver_pdf must be true or false")
    if not isinstance(cfg.get("engagements"), list) or not cfg["engagements"]:
        problems.append("engagements must be a non-empty list")
    el = cfg.get("eligibility")
    if el is not None:
        if not isinstance(el, dict):
            problems.append("eligibility must be an object or null")
        else:
            for key in ("remote_ok", "residence_required", "cross_border_restricted",
                        "authorisation_ok", "authorisation_excluded", "language_required_excluded"):
                for pat in el.get(key, []):
                    try:
                        re.compile(pat)
                    except re.error as exc:
                        problems.append(f"eligibility.{key}: invalid regex {pat!r}: {exc}")
    budget = cfg.get("api_budget_usd")
    if budget is not None and (not isinstance(budget, (int, float)) or budget < 0):
        problems.append("api_budget_usd must be a non-negative number or null")
    return problems


def config_path(config_dir=None):
    """The matching config that applies: matching.json, or the example when unconfigured."""
    d = config_dir or CONFIG_DIR
    own = os.path.join(d, "matching.json")
    if os.path.isfile(own):
        return own
    if candidate_configured(d):
        raise ConfigError(
            f"config/matching.json is required for {candidate_name(d)!r}: the example rules "
            "belong to the original repository owner and are never used for a real candidate. "
            "Create it (see config/matching.example.json) and run tools/init_config.py --check.")
    return os.path.join(d, "matching.example.json")


_CACHE = {}


def load(config_dir=None):
    """The validated matching config. Raises ConfigError when it is unusable."""
    p = config_path(config_dir)
    if p in _CACHE:
        return _CACHE[p]
    try:
        cfg = _read(p)
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"{os.path.basename(p)} is unreadable: {exc}") from exc
    problems = validate(cfg)
    if problems:
        raise ConfigError(f"{os.path.basename(p)} is invalid:\n  - " + "\n  - ".join(problems))
    _CACHE[p] = cfg
    return cfg


# ---------------------------------------------------------------- term matching
def term_regex(term, mode):
    """Regex for one configured term. 'word' mode: whole words, trailing * = prefix."""
    t = term.strip().lower()
    if mode == "substring":
        return None
    prefix = t.endswith("*")
    t = t.rstrip("*")
    body = re.escape(t).replace(r"\ ", r"\s+")
    tail = r"[\w'-]*" if prefix else r"(?![\w+#])"
    return re.compile(r"(?<![\w+#/])" + body + tail)


def term_count(text, term, mode="word"):
    """Occurrences of a configured term in lower-cased text."""
    if mode == "substring":
        if term == "rest":   # original behaviour: REST API, not 'interest'
            return len(re.findall(r"(?<![a-z])rest(?:ful)?(?![a-z])", text))
        return text.count(term)
    return len(term_regex(term, mode).findall(text))

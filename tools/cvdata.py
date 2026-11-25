"""The candidate's CV data: one authoritative store, one legacy view.

``config/cv.json`` may be written in two shapes:

* **legacy** (``cv.example.json``): flat ``experience`` / ``projects`` /
  ``education`` ... lists of display strings.
* **schema 2**: ``facts`` (employers, relationships, dates, qualifications,
  quantities, evidence, sources) plus ``wording`` (approved ``en``/``it`` text
  keyed by fact id). Wording refers to facts; it never redefines them.

Every reader goes through :func:`load`, which returns the legacy view in the
requested language, so the renderers, gates and graph tools keep working
unchanged. :func:`facts` exposes the structured facts to the tools that need
them (fit report, claim validation).
"""
from __future__ import annotations

import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.environ.get("JOBSQUIRREL_CONFIG_DIR") or os.path.join(ROOT, "config")
LANGS = ("en", "it")
QUALIFICATION_KINDS = ("degree", "university_qualification", "training", "certificate")
EVIDENCE_KINDS = ("professional", "project", "training", "transferable", "undocumented")


def path():
    """config/cv.json, else the public example."""
    for name in ("cv.json", "cv.example.json"):
        p = os.path.join(CONFIG_DIR, name)
        if os.path.isfile(p):
            return p
    return ""


def raw():
    """The cv.json document exactly as stored ({} when absent or unreadable)."""
    p = path()
    if not p:
        return {}
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}


def is_structured(doc=None):
    doc = raw() if doc is None else doc
    return isinstance(doc.get("facts"), dict) and isinstance(doc.get("wording"), dict)


def pick(value, lang="en"):
    """Text in ``lang`` from a {"en", "it"} dict, falling back to English."""
    if isinstance(value, dict):
        return str(value.get(lang) or value.get("en") or "")
    return "" if value is None else str(value)


def facts(doc=None):
    """The structured ``facts`` block ({} for a legacy cv.json)."""
    doc = raw() if doc is None else doc
    return doc.get("facts", {}) if is_structured(doc) else {}


def index(doc=None):
    """Every fact by id: experience, achievement, project, qualification, language, leadership."""
    f = facts(doc)
    out = {}
    for group in ("experience", "achievements", "projects", "qualifications", "languages", "leadership"):
        for item in f.get(group, []) or []:
            if isinstance(item, dict) and item.get("id"):
                out[item["id"]] = dict(item, _group=group)
    return out


def text(fact_id, lang="en", doc=None):
    """Approved wording for a fact id in ``lang``."""
    doc = raw() if doc is None else doc
    return pick(doc.get("wording", {}).get(fact_id), lang)


def validate(doc=None):
    """Problems with a schema-2 cv.json (empty list = valid)."""
    doc = raw() if doc is None else doc
    if not is_structured(doc):
        return []
    problems = []
    f, wording = doc["facts"], doc["wording"]
    ids = index(doc)
    seen = set()
    for group in ("experience", "achievements", "projects", "qualifications", "languages", "leadership"):
        for item in f.get(group, []) or []:
            fid = item.get("id", "")
            if not fid:
                problems.append(f"{group}: an entry has no id")
            elif fid in seen:
                problems.append(f"duplicate fact id {fid!r}")
            seen.add(fid)
    for e in f.get("experience", []):
        if e.get("relationship") not in ("employee", "freelance", "contractor", "volunteer"):
            problems.append(f"{e.get('id')}: relationship must be employee|freelance|contractor|volunteer")
        for a in e.get("achievements", []):
            if a not in ids:
                problems.append(f"{e.get('id')}: achievement {a!r} is not defined")
    for p in f.get("projects", []):
        for a in p.get("achievements", []):
            if a not in ids:
                problems.append(f"{p.get('id')}: achievement {a!r} is not defined")
    for q in f.get("qualifications", []):
        if q.get("kind") not in QUALIFICATION_KINDS:
            problems.append(f"{q.get('id')}: kind must be one of {', '.join(QUALIFICATION_KINDS)}")
    for a in f.get("achievements", []):
        if not a.get("entry"):
            problems.append(f"{a.get('id')}: achievement has no 'entry' (the role or project it belongs to)")
    for a in f.get("achievements", []) + f.get("leadership", []):
        fid = a.get("id")
        if a.get("evidence") not in ("verified", "estimated"):
            problems.append(f"{fid}: evidence must be verified|estimated")
        if a.get("entry") and a["entry"] not in ids:
            problems.append(f"{fid}: entry {a['entry']!r} is not defined")
        if fid not in wording:
            problems.append(f"{fid}: no wording")
            continue
        for lang in LANGS:
            body = pick(wording[fid], lang)
            if not body:
                problems.append(f"{fid}: no {lang} wording")
                continue
            if a.get("evidence") == "estimated" and not re.search(r"\bestimat|\bstimat", body, re.I):
                problems.append(f"{fid}: estimated figure but the {lang} wording does not say so")
            for q in a.get("quantities", []):
                if not _quantity_in(q, body):
                    problems.append(f"{fid}: quantity {q!r} missing from the {lang} wording")
    for wid in wording:
        if wid not in ids:
            problems.append(f"wording {wid!r} refers to no fact")
    for s in f.get("skills", []):
        bad = [e for e in s.get("evidence", []) if e not in EVIDENCE_KINDS]
        if bad:
            problems.append(f"skill {s.get('name')!r}: unknown evidence {bad}")
    return problems


def _numbers(q):
    """The digit groups of a quantity ('€50K' -> ['50'], '6.9 million' -> ['6', '9'])."""
    return re.findall(r"\d+", q)


NUMBER_WORDS = {
    "1": ("one", "a single", "uno", "una", "un"), "2": ("two", "due"), "3": ("three", "tre"),
    "4": ("four", "quattro"), "5": ("five", "cinque"), "6": ("six", "sei"), "7": ("seven", "sette"),
    "8": ("eight", "otto"), "9": ("nine", "nove"), "10": ("ten", "dieci"),
    "11": ("eleven", "undici"), "12": ("twelve", "dodici"),
}


def _quantity_in(q, body):
    """A quantity appears in a text, allowing 12.5/12,5, 44,000/44.000 and number words."""
    nums = _numbers(q)
    if not nums:
        return True
    if len(nums) == 1 and nums[0] in NUMBER_WORDS:
        words = "|".join(re.escape(w) for w in NUMBER_WORDS[nums[0]])
        if re.search(r"\b(?:" + words + r")\b", body, re.I):
            return True
    digits = re.sub(r"[^\d]", " ", body)
    pattern = r"\D*".join(nums)
    return re.search(r"(?<!\d)" + pattern + r"(?!\d)", body) is not None or \
        re.search(r"(?<!\d)" + pattern + r"(?!\d)", digits) is not None


# ---------------------------------------------------------------- legacy view
_MONTHS_IT = {"jan": "gen", "feb": "feb", "mar": "mar", "apr": "apr", "may": "mag", "jun": "giu",
              "jul": "lug", "aug": "ago", "sep": "set", "oct": "ott", "nov": "nov", "dec": "dic"}


def display_dates(dates, lang="en"):
    """A fact's dates for display: 'present' and month names in the CV's language.

    The stored fact is unchanged; only its rendering is localised.
    """
    dates = str(dates or "")
    if lang != "it":
        return dates
    dates = re.sub(r"\bpresent\b", "presente", dates, flags=re.I)
    return re.sub(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\b",
                  lambda m: _MONTHS_IT[m.group(1).lower()], dates, flags=re.I)


def _skill_category(cat, lang):
    try:
        import i18n
        return i18n.skill_category(cat, lang)
    except ImportError:
        return cat


def _qual_line(q, lang):
    parts = [pick(q.get("name"), lang), pick(q.get("institution"), lang), display_dates(q.get("dates", ""), lang)]
    line = ", ".join(p for p in parts if p)
    grade = pick(q.get("grade"), lang)
    return f"{line} ({grade})" if grade else line


def _project_line(p, doc, lang):
    head = f"{pick(p.get('name'), lang)} ({p.get('year', '')})".replace(" ()", "")
    body = " ".join(text(a, lang, doc) for a in p.get("achievements", []))
    return f"{head}: {body}".strip()


def legacy(doc=None, lang="en", with_ids=False):
    """cv.json in the flat shape every existing reader expects.

    With ``with_ids`` the claim-bearing items are {"text", "facts"} dicts citing
    their fact ids (a seed for a content pack, validated by tools/claims.py);
    otherwise they are plain strings.
    """
    doc = raw() if doc is None else doc
    if not is_structured(doc):
        return doc
    f = doc["facts"]

    def item(text_, ids_):
        return {"text": text_, "facts": list(ids_)} if with_ids else text_

    # "default": false keeps a qualification out of the default view (e.g. a personal
    # certificate); a pack may still cite it when the role makes it relevant.
    quals = [q for q in f.get("qualifications", []) if q.get("default", True)]
    education = [item(_qual_line(q, lang), [q["id"]]) for q in quals
                 if q.get("kind") in ("degree", "university_qualification")]
    training = [item(_qual_line(q, lang), [q["id"]]) for q in quals if q.get("kind") in ("training", "certificate")]
    # "default": false keeps a language out of the default view; a pack may still cite it when relevant.
    languages = [item(f"{pick(x.get('language'), lang)} - {pick(x.get('level'), lang)}", [x["id"]])
                 for x in f.get("languages", []) if x.get("default", True)]
    cats = {}
    for s in f.get("skills", []):
        if "undocumented" in s.get("evidence", []) and len(s.get("evidence", [])) == 1:
            continue        # listed on an old CV but never evidenced: not offered by default
        name = s.get("it") if lang == "it" and s.get("it") else s["name"]
        cats.setdefault(_skill_category(s.get("category", "Other"), lang), []).append(name)
    experience = []
    for e in f.get("experience", []):
        experience.append({
            "id": e["id"],
            "employer": pick(e.get("employer"), lang),
            "title": pick(e.get("title"), lang),
            "dates": display_dates(e.get("dates", ""), lang),
            "location": pick(e.get("location"), lang),
            "relationship": e.get("relationship", ""),
            "bullets": [item(text(a, lang, doc), [a]) for a in e.get("achievements", [])],
        })
    leadership = [text(x["id"], lang, doc) for x in f.get("leadership", [])]
    return {
        "name": doc.get("name", ""),
        "headline_default": pick(doc.get("headline"), lang),
        "tagline_default": pick(doc.get("tagline"), lang),
        "profile_default": item(pick(doc.get("profile"), lang), ["profile"]),
        "skills": [f"{c}: {', '.join(v)}" for c, v in cats.items()],
        "experience": experience,
        "projects": [item(_project_line(p, doc, lang), [p["id"]] + list(p.get("achievements", [])))
                     for p in f.get("projects", [])],
        "education": education,
        "certifications": training,
        "languages": languages,
        "sidebar": {"education": education, "certificates": training, "languages": languages,
                    "leadership": leadership, "strengths": [], "ai_ml": []},
    }


def context_markdown(doc=None):
    """Grounded context from the structured facts alone (no knowledge graph).

    Every fact is listed with its id, evidence label and both languages, so a
    content pack can cite the fact ids behind each claim.
    """
    doc = raw() if doc is None else doc
    if not is_structured(doc):
        return ""
    f, ids = doc["facts"], index(doc)
    out = ["# Structured facts (config/cv.json)", "",
           "Source: the authoritative fact store; no knowledge-graph retrieval. Cite the fact ids "
           "in the content pack (\"facts\": [...]). Keep 'estimated' figures estimated and "
           "freelance work freelance.", ""]
    for e in f.get("experience", []):
        out.append(f"## [{e['id']}] {pick(e.get('employer'))} | {pick(e.get('title'))} | {e.get('dates', '')} "
                   f"| {e.get('relationship', '')}")
        out.append(f"Responsibility: {e.get('responsibility', '')}")
        for a in e.get("achievements", []):
            fa = ids.get(a, {})
            out.append(f"- [{a}] ({fa.get('evidence', '')}; quantities: {', '.join(fa.get('quantities', [])) or '-'})")
            out.append(f"  - en: {text(a, 'en', doc)}")
            out.append(f"  - it: {text(a, 'it', doc)}")
        out.append("")
    out.append("## Projects")
    for p in f.get("projects", []):
        out.append(f"### [{p['id']}] {pick(p.get('name'))} ({p.get('year', '')})")
        for a in p.get("achievements", []):
            fa = ids.get(a, {})
            out.append(f"- [{a}] ({fa.get('evidence', '')}; quantities: {', '.join(fa.get('quantities', [])) or '-'})")
            out.append(f"  - en: {text(a, 'en', doc)}")
            out.append(f"  - it: {text(a, 'it', doc)}")
    out += ["", "## Qualifications"]
    for q in f.get("qualifications", []):
        out.append(f"- [{q['id']}] ({q.get('kind')}) {_qual_line(q, 'en')}"
                   + ("" if q.get("default", True) else f" (only if relevant: {pick(q.get('note')) or 'not in the default CV'})"))
    out += ["", "## Languages"]
    out += [f"- [{x['id']}] {pick(x.get('language'))}: {pick(x.get('level'))}"
            + ("" if x.get("default", True) else f" (only if relevant: {x.get('note', '')})")
            for x in f.get("languages", [])]
    out += ["", "## Skills (evidence)"]
    out += [f"- {s['name']}: {', '.join(s.get('evidence', []))}" for s in f.get("skills", [])]
    out += ["", "## Leadership and volunteering"]
    out += [f"- [{x['id']}] {text(x['id'], 'en', doc)}" for x in f.get("leadership", [])]
    gaps = [g.get("name", "") for g in f.get("known_gaps", [])]
    if gaps:
        out += ["", "## Known gaps (never claim)", ", ".join(gaps)]
    return "\n".join(out) + "\n"


def load(lang=None):
    """The legacy view of config/cv.json in ``lang`` (default $CV_LANG or en)."""
    return legacy(raw(), lang or os.environ.get("CV_LANG", "en"))

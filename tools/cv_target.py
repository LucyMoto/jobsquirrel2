#!/usr/bin/env python3
"""Targeted CV generator.

Renders a role-specific CV from a content pack the runner produced (grounded in
the GraphRAG context), in two outputs:

  <out>/<prefix>_CV_<key>.docx   ATS-safe: single column, standard headings,
                                 no tables/text-boxes -> parses cleanly.
  <prefix>_CV_<key>.pdf          The same .docx converted by LibreOffice (the styled
                                 two-column layout only with --styled). Beside the
                                 .docx, or in state/pdf-check/ (checks only) when
                                 config/matching.json sets cv.deliver_pdf: false.
  <prefix> is $CV_PREFIX, else profile.md "file name prefix", else "First_Last".

Content pack JSON (produced by the agent from state/kb-context/<key>.md):
{
  "key": "...", "company": "...", "role": "...",
  "headline": "...", "tagline": "...",
  "profile": "role-targeted summary paragraph (this is what positions the CV;
              no job-title line is printed at the top)",
  "skills": ["Category: items", ...],
  "experience": [{"employer","dates","title","location","bullets":[...]}, ...],
  "selected_work": ["...", ...],
  "education": ["...", ...], "certifications": ["...", ...], "languages": ["...", ...]
}
Missing fields fall back to the CV-backed defaults in cv_builder.

Usage:
  python3 tools/cv_target.py --key <key> --content state/cv-content/<key>.json
  python3 tools/cv_target.py --key <key> --content <json> --out documents/applications
"""
from __future__ import annotations

import argparse
import canonical
import json
import os
import re
import shutil
import subprocess
import sys
import sysbin
import zipfile
from xml.sax.saxutils import escape as _xml_escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cv_builder as B  # reuse the styling primitives (no duplicated layout code)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stateio
import cv_fill
import cvdata
import i18n as I18N
import matching as MATCH

BULLET = "•"

_REPO =os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<cp:coreProperties '
    'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
    'xmlns:dc="http://purl.org/dc/elements/1.1/" '
    'xmlns:dcterms="http://purl.org/dc/terms/" '
    'xmlns:dcmitype="http://purl.org/dc/dcmitype/" '
    'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
    '<dc:title>{title}</dc:title>'
    '<dc:creator>{author}</dc:creator>'
    '<cp:lastModifiedBy>{author}</cp:lastModifiedBy>'
    '<cp:revision>1</cp:revision>'
    '<dcterms:created xsi:type="dcterms:W3CDTF">{when}</dcterms:created>'
    '<dcterms:modified xsi:type="dcterms:W3CDTF">{when}</dcterms:modified>'
    '</cp:coreProperties>'
)
APP_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
    'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
    '<Application>Microsoft Office Word</Application><AppVersion>16.0000</AppVersion>'
    '<Company></Company></Properties>'
)


def scrub_metadata(path, author=None, title="", when="2026-09-28T09:00:00Z"):
    """Remove generation tell-tales (python-docx author/application) from the docx."""
    author = author or B.NAME
    tmp = path + ".scrub"
    with zipfile.ZipFile(path) as zin:
        items = {n: zin.read(n) for n in zin.namelist()}
    items["docProps/core.xml"] = CORE_XML.format(
        title=_xml_escape(title), author=_xml_escape(author), when=when).encode()
    items["docProps/app.xml"] = APP_XML.encode()
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for n, data in items.items():
            zout.writestr(n, data)
    os.replace(tmp, path)


_VIEWS = {}


def _cv_view(lang):
    """The candidate's own config/cv.json in ``lang`` (the only source of defaults)."""
    lang = I18N.norm(lang)
    if lang not in _VIEWS:
        _VIEWS[lang] = cvdata.legacy(cvdata.raw(), lang, with_ids=True) if cvdata.is_structured() else B._CV
    return _VIEWS[lang]


def _default_experience(view):
    return [{k: v for k, v in (("id", e.get("id")), ("employer", e.get("employer", "")),
                                ("title", e.get("title", "")), ("dates", e.get("dates", "")),
                                ("location", e.get("location", "")),
                                ("bullets", list(e.get("bullets", []) or []))) if v is not None}
            for e in view.get("experience", []) or []]


# Field defaults come only from the candidate's own config/cv.json, in the pack's language.
DEFAULTS = {
    "headline": lambda v: v.get("headline_default", ""),
    "tagline": lambda v: v.get("tagline_default", ""),
    "profile": lambda v: v.get("profile_default", ""),
    "skills": lambda v: list(v.get("skills", []) or []),
    "experience": _default_experience,
    "selected_work": lambda v: list(v.get("projects", []) or []),
    "education": lambda v: list((v.get("sidebar") or {}).get("education") or v.get("education", []) or []),
    "certifications": lambda v: list((v.get("sidebar") or {}).get("certificates") or v.get("certifications", []) or []),
    "languages": lambda v: list((v.get("sidebar") or {}).get("languages") or v.get("languages", []) or []),
}
REQUIRED = ("name", "email", "experience")


def field(data, key):
    """A content-pack field with explicit semantics.

    * key missing      -> the candidate's verified value from config/cv.json;
    * explicit [] / "" -> render nothing (the pack chose to leave it out);
    * required and still empty -> ValueError naming the field.
    """
    if key in data:
        value = data[key]
    else:
        value = DEFAULTS[key](_cv_view(data.get("lang"))) if key in DEFAULTS else None
    if key in REQUIRED and not value:
        raise ValueError(f"required CV field '{key}' has no data "
                         f"(set it in config/{'profile.md' if key != 'experience' else 'cv.json'})")
    return value


def identity_check():
    """Name and email must come from config/profile.md (never a fallback)."""
    field({"name": B.CVD_NAME if B.CVD_NAME != "YOUR NAME" else "", "email": B._EMAIL}, "name")
    field({"email": B._EMAIL}, "email")


def _default_data(key):
    """Fallback content: the candidate's own cv.json defaults (no hard-coded text)."""
    data = {"key": key, "company": "", "role": ""}
    view = _cv_view(os.environ.get("CV_LANG"))
    for k in DEFAULTS:
        data[k] = DEFAULTS[k](view)
    return data


# ---------------- ATS-safe single column ----------------
def _text(item):
    """Display text of a pack item: a string, or {"text": ..., "facts": [...]}.

    Fact ids are internal metadata for claim validation and are never rendered.
    """
    return str(item.get("text", "")) if isinstance(item, dict) else str(item or "")


def _location(lang):
    """The candidate's location in the CV's language ("Rome, Italy" / "Roma, Italia")."""
    return I18N.place_it(B._LOCATION) if lang == "it" else B._LOCATION


def _body_pt():
    """Body font size from config/matching.json (cv.body_pt), else the original 8.5."""
    try:
        return float(MATCH.load()["cv"].get("body_pt", 8.5))
    except Exception:
        return 8.5


def render_ats(data, path, body_pt=None):
    lang = I18N.norm(data.get("lang"))
    pt = float(body_pt or data.get("body_pt") or _body_pt())
    small = max(pt - 0.5, 7.5)
    doc = B.new_doc(font="Calibri")
    for s in doc.sections:
        s.top_margin = B.Cm(0.9); s.bottom_margin = B.Cm(0.8)
        s.left_margin = B.Cm(1.2); s.right_margin = B.Cm(1.2)

    p = doc.add_paragraph(); p.paragraph_format.space_after = B.Pt(0)
    r = p.add_run(B.CVD_NAME); r.bold = True; r.font.size = B.Pt(pt + 7.5); r.font.color.rgb = B.DARK
    p = doc.add_paragraph(); p.paragraph_format.space_after = B.Pt(1)
    r = p.add_run("  |  ".join(x for x in (B._EMAIL, B._PHONE, _location(lang), B._LINKEDIN, B._WEBSITE) if x))
    r.font.size = B.Pt(small); r.font.color.rgb = B.GREY

    def h(key):
        hp = doc.add_paragraph(); hp.paragraph_format.space_before = B.Pt(6); hp.paragraph_format.space_after = B.Pt(1.5)
        rr = hp.add_run(I18N.heading(key, lang).upper()); rr.bold = True; rr.font.size = B.Pt(pt + 1.5)
        rr.font.color.rgb = B.ACCENT

    def bullet(item):
        bp = doc.add_paragraph(); bp.paragraph_format.left_indent = B.Cm(0.5); bp.paragraph_format.first_line_indent = B.Cm(-0.35)
        bp.paragraph_format.space_after = B.Pt(1.0)
        r0 = bp.add_run(BULLET + "  "); r0.font.size = B.Pt(pt)
        rr = bp.add_run(_text(item)); rr.font.size = B.Pt(pt)

    profile = field(data, "profile")
    if profile:
        h("summary")
        pp = doc.add_paragraph(_text(profile)); pp.runs[0].font.size = B.Pt(pt)
    skills = field(data, "skills")
    if skills:
        h("skills")
        for s in skills:
            bullet(s)
    experience = field(data, "experience")
    h("experience")
    previous = None
    for e in experience:
        # Consecutive roles with one employer are listed under its name, printed once.
        employer = e.get("employer", "")
        repeated = bool(employer) and employer == previous
        previous = employer
        if not repeated:
            ep = doc.add_paragraph(); ep.paragraph_format.space_before = B.Pt(4); ep.paragraph_format.space_after = B.Pt(0)
            ep.paragraph_format.keep_with_next = True
            r = ep.add_run(employer); r.bold = True; r.font.size = B.Pt(pt + 1)
        meta = "  |  ".join(x for x in (e.get("title", ""), e.get("dates", ""), e.get("location", "")) if x)
        mp = doc.add_paragraph(); mp.paragraph_format.space_after = B.Pt(2)
        mp.paragraph_format.keep_with_next = True
        if repeated:
            mp.paragraph_format.space_before = B.Pt(4)
        rr = mp.add_run(meta); rr.italic = True; rr.font.size = B.Pt(small); rr.font.color.rgb = B.GREY
        for b in e.get("bullets", []):
            bullet(b)
        for g in e.get("groups", []):
            label = g.get("label", "")
            if label:
                gp = doc.add_paragraph(); gp.paragraph_format.space_before = B.Pt(2); gp.paragraph_format.space_after = B.Pt(0.5)
                gp.paragraph_format.left_indent = B.Cm(0.1)
                gr = gp.add_run(label); gr.bold = True; gr.italic = True; gr.font.size = B.Pt(pt); gr.font.color.rgb = B.ACCENT
            for b in g.get("bullets", []):
                bullet(b)
    selected = field(data, "selected_work")
    if selected:
        h("selected_work")
        for b in selected:
            bullet(b)
    # Education (degrees), training/certificates and languages are separate
    # sections; each is printed only when it has content, and never repeats a line.
    seen = set()
    for key, section in (("education", "education"), ("certifications", "training"),
                         ("languages", "languages")):
        items = [x for x in (field(data, key) or []) if _text(x) and _text(x) not in seen]
        if items:
            h(section)
            for b in items:
                seen.add(_text(b))
                bullet(b)
    doc.save(path)
    scrub_metadata(path, title=f"{B.CVD_NAME} — {data.get('role','CV')}")


# ---------------- styled two-column ----------------
def render_styled(data, path):
    """Optional styled two-column layout (only when explicitly requested)."""
    lang = I18N.norm(data.get("lang"))
    doc = B.new_doc(font="Georgia")
    for s in doc.sections:
        s.top_margin = B.Cm(0); s.bottom_margin = B.Cm(0); s.left_margin = B.Cm(0); s.right_margin = B.Cm(0)
    if os.path.exists(os.path.join(_REPO, "documents", "assets", "sidebar_bar.png")):
        try:
            B.add_page_bar(doc, os.path.join(_REPO, "documents", "assets", "sidebar_bar.png"), 6.2, 29.7)
        except Exception:
            pass
    tbl = doc.add_table(rows=1, cols=2); tbl.autofit = False; B._no_borders(tbl)
    layout = B.OxmlElement('w:tblLayout'); layout.set(B.qn('w:type'), 'fixed'); tbl._tbl.tblPr.append(layout)
    tw = B.OxmlElement('w:tblW'); tw.set(B.qn('w:w'), str(int(21.0 * 567))); tw.set(B.qn('w:type'), 'dxa'); tbl._tbl.tblPr.append(tw)
    left, right = tbl.cell(0, 0), tbl.cell(0, 1)
    left.width = B.Cm(6.2); right.width = B.Cm(14.8)
    tbl.columns[0].width = B.Cm(6.2); tbl.columns[1].width = B.Cm(14.8)
    if B.HEADSHOT and os.path.exists(B.HEADSHOT):
        try:
            ph = left.paragraphs[0]; ph.alignment = B.WD_ALIGN_PARAGRAPH.CENTER; ph.paragraph_format.space_after = B.Pt(6)
            ph.add_run().add_picture(B.HEADSHOT, width=B.Cm(3.3))
        except Exception:
            pass
    contact = [x for x in (B._PHONE, B._EMAIL, _location(lang), B._WEBSITE, B._LINKEDIN, *B._OTHER_SITES) if x]
    education = [_text(x) for x in field(data, "education") or []]
    certifications = [_text(x) for x in field(data, "certifications") or []]
    languages = [_text(x) for x in field(data, "languages") or []]
    skills = [_text(x) for x in field(data, "skills") or []]
    profile = _text(field(data, "profile"))
    experience = field(data, "experience")
    selected = [_text(x) for x in field(data, "selected_work") or []]
    # Never print a heading with nothing under it, and don't repeat a line twice.
    seen = set()

    def uniq(lines):
        out = []
        for line in lines or []:
            if line and line not in seen:
                seen.add(line); out.append(line)
        return out

    if contact:
        B.s_head(left, I18N.heading("contact", lang))
        for line in contact:
            B.s_text(left, line)
    if education:
        B.s_head(left, I18N.heading("education", lang))
        for line in uniq(education):
            B.s_text(left, line)
    if certifications:
        B.s_head(left, I18N.heading("training", lang))
        for line in uniq(certifications):
            B.s_text(left, line)
    if B.SIDEBAR["leadership"]:
        B.s_head(left, I18N.heading("leadership", lang))
        for line in uniq(B.SIDEBAR["leadership"]):
            B.s_text(left, line, bullet=True)
    if languages:
        B.s_head(left, I18N.heading("languages", lang))
        for line in uniq(languages):
            B.s_text(left, line)
    if skills:
        B.s_head(left, I18N.heading("skills", lang))
        for s in skills[:8]:
            B.s_text(left, s, bullet=True)
    if B.SIDEBAR["strengths"]:
        B.s_head(left, I18N.heading("strengths", lang))
        for line in B.SIDEBAR["strengths"]:
            B.s_text(left, line, bullet=True)

    p = right.paragraphs[0]; p.paragraph_format.space_after = B.Pt(0)
    r = p.add_run(B.CVD_NAME.upper()); r.bold = True; r.font.size = B.Pt(24); r.font.color.rgb = B.NAVY; B._tracking(r, 20)
    p = right.add_paragraph(); p.paragraph_format.space_after = B.Pt(2)
    r = p.add_run(_text(field(data, "tagline"))); r.italic = True; r.font.size = B.Pt(10.5); r.font.color.rgb = B.GREY
    if profile:
        B.m_head(right, I18N.heading("profile", lang)); B.m_body(right, profile, size=9.0)
    B.m_head(right, I18N.heading("work", lang))
    for e in experience:
        bullets = [_text(x) for x in e.get("bullets", [])]
        groups = [dict(g, bullets=[_text(x) for x in g.get("bullets", [])]) for g in e.get("groups") or []] or None
        B.m_entry(right, e.get("employer", ""), e.get("dates", ""), e.get("title", ""), bullets, [], 13.4, groups=groups)
    if selected:
        B.m_head(right, I18N.heading("selected_work", lang))
        for b in selected:
            B.m_bullet(right, b)
    doc.save(path)
    scrub_metadata(path, title=f"{B.CVD_NAME} — {data.get('role','CV')}")


def to_pdf(docx_path):
    """Convert a .docx to PDF with LibreOffice; raise RuntimeError on any failure."""
    soffice = sysbin.find_exe("soffice")
    if not soffice:
        raise RuntimeError("LibreOffice (soffice) not found: install it or set SOFFICE_BIN")
    out = os.path.dirname(docx_path) or "."
    pdf = os.path.splitext(docx_path)[0] + ".pdf"
    if os.path.exists(pdf):
        os.remove(pdf)
    r = subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", out, docx_path],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    if r.returncode != 0 or not os.path.isfile(pdf):
        raise RuntimeError(f"PDF conversion failed (exit {r.returncode}) for {docx_path}: "
                           f"{(r.stderr or r.stdout or '').strip()[:400]}")
    return pdf


def content_stats(data):
    """How much real material the pack carries (reported, never a gate)."""
    roles = data.get("experience") or []
    bullets = 0
    words = 0
    for e in roles:
        bs = list(e.get("bullets") or [])
        for g in e.get("groups") or []:
            bs += list(g.get("bullets") or [])
        bullets += len(bs)
        words += sum(len(_text(b).split()) for b in bs)
    return {
        "roles": len(roles),
        "bullets": bullets,
        "experience_words": words,
        "profile_words": len(_text(data.get("profile")).split()),
        "selected": len(data.get("selected_work") or []),
        "skills": len(data.get("skills") or []),
    }


def _cv_rules():
    try:
        return MATCH.load().get("cv", {})
    except MATCH.ConfigError:
        raise
    except Exception:
        return {}


def thin_reasons(st, advisory=None):
    """Advisory content targets from config/matching.json (cv.advisory); none by default.

    These are hints for the writer, never a gate: relevance and readability come
    before volume, and a CV is never padded to reach a count.
    """
    adv = _cv_rules().get("advisory", {}) if advisory is None else advisory
    thin = []
    if adv.get("bullets") and st["bullets"] < adv["bullets"]:
        thin.append(f"{st['bullets']} bullets (advisory target {adv['bullets']})")
    if adv.get("profile_words") and st["profile_words"] < adv["profile_words"]:
        thin.append(f"profile is {st['profile_words']} words (advisory target {adv['profile_words']})")
    if adv.get("selected_work") and st["selected"] < adv["selected_work"]:
        thin.append(f"{st['selected']} selected-work items (advisory target {adv['selected_work']})")
    if adv.get("skills") and st["skills"] < adv["skills"]:
        thin.append(f"{st['skills']} skill lines (advisory target {adv['skills']})")
    return thin


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", required=True)
    ap.add_argument("--content", help="path to content JSON")
    ap.add_argument("--out", default=os.path.join(_REPO, "documents", "applications"))
    ap.add_argument("--no-pdf", action="store_true")
    ap.add_argument("--styled", action="store_true", default=os.environ.get("CV_STYLE") == "styled",
                    help="render the PDF from the optional styled two-column layout instead of "
                         "converting the application .docx (or set CV_STYLE=styled)")
    ap.add_argument("--require-fill", action="store_true",
                    help="exit 2 when the rendered PDF breaks the page rules (config/matching.json cv.*)")
    ap.add_argument("--min-fill", type=float, default=None,
                    help="minimum fill of the last page (default: config/matching.json cv.min_fill)")
    args = ap.parse_args()
    stateio.ensure_paths(args.content)
    try:
        rules = _cv_rules()
        identity_check()
    except (MATCH.ConfigError, ValueError) as exc:
        print(f"RESULT: FAIL - {exc}")
        return 3

    data = json.load(open(args.content, encoding="utf-8")) if args.content else _default_data(args.key)
    data = canonical.normalize_data(data)          # canonical facts before rendering
    data.setdefault("key", args.key)
    st = content_stats(data)
    print(f"CONTENT  {st['roles']} roles · {st['bullets']} bullets · "
          f"{st['experience_words']:,} words of experience · "
          f"profile {st['profile_words']} words · {st['selected']} selected work")
    thin = thin_reasons(st)
    if thin:
        print("  ADVISORY  " + "; ".join(thin))
    # The profile is a high-level summary: flag configured implementation details.
    profile_low = _text(data.get("profile")).lower()
    hits = [t for t in rules.get("profile_detail_terms", [])
            if re.search(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])", profile_low)]
    if hits:
        print(f"WARN profile contains implementation detail (move to experience): {hits}")
    os.makedirs(args.out, exist_ok=True)
    ats = os.path.join(args.out, f"{B.CV_PREFIX}_CV_{args.key}.docx")
    try:
        render_ats(data, ats)
    except ValueError as exc:
        print(f"RESULT: FAIL - {exc}")
        return 3
    print("wrote", ats)
    if not args.no_pdf:
        final = cv_fill.pdf_for(ats)      # beside the .docx, or state/pdf-check/ (cv.deliver_pdf)
        os.makedirs(os.path.dirname(final), exist_ok=True)
        try:
            if args.styled:
                # Optional, explicitly selected: the PDF is the styled layout of the
                # same content (the .docx stays the ATS file that is uploaded).
                styled = os.path.join(args.out, f".styled_{args.key}.docx")
                render_styled(data, styled)
                pdf = to_pdf(styled)
                os.replace(pdf, final)
                os.remove(styled)
            else:
                # Default: the PDF is the application .docx itself, converted, so
                # both files carry exactly the same information.
                pdf = to_pdf(ats)
                if os.path.abspath(pdf) != os.path.abspath(final):
                    os.replace(pdf, final)
        except RuntimeError as exc:
            print(f"RESULT: FAIL - {exc}")
            return 3
        print("wrote", final)
        ok, problems, m = cv_fill.assess(final, min_fill=args.min_fill)
        if m:
            print(f"FILL  {cv_fill.summary(m)}")
        for p in problems:
            print(f"  PAGES  {p}")
        if m is None:
            print("RESULT: FILL SKIPPED - could not measure the PDF (poppler-utils missing?)")
        elif problems:
            print("RESULT: FILL FAIL - fix the layout or wording; never pad and never drop "
                  "a necessary qualifier from a retained claim")
            if args.require_fill:
                return 2
        else:
            print("RESULT: FILL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())

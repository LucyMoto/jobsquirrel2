"""Fact-level claim validation (tools/claims.py) against a synthetic candidate."""
import json
import os
import sys

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(TESTS), "tools"))
import claims  # noqa: E402
import cvdata  # noqa: E402

DOC = json.load(open(os.path.join(TESTS, "fixtures", "candidate", "cv.json"), encoding="utf-8"))
IDS = cvdata.index(DOC)


def check(text, facts):
    return claims.check_claim(text, facts, IDS, DOC, "t")


def test_supported_claim_passes():
    assert check("Reduced a product taxonomy from 120 categories to 15 groups (87.5% reduction).",
                 ["acme-taxonomy"]) == []


def test_unambiguous_equivalents_are_accepted():
    # 120 -> 15 is an 87.5% reduction; 88% is the same figure rounded
    assert check("Cut 120 product categories to 15 (an 88% reduction).", ["acme-taxonomy"]) == []
    # €40K -> €200K is a fivefold increase
    assert check("Grew reserves fivefold, from €40K to €200K (5× growth).", ["shop-growth"]) == []
    # Italian number formats
    assert check("Riduzione da 120 categorie a 15 gruppi (riduzione dell'87,5%).", ["acme-taxonomy"]) == []
    assert check("Modello di previsione su 30.000 ordini.", ["proj-demand-model"]) == []


def test_contradicting_or_unsupported_number_fails():
    errs = check("Reduced a product taxonomy from 120 categories to 12 groups.", ["acme-taxonomy"])
    assert errs and "'12'" in errs[0] and "needs review" in errs[0]
    assert check("Grew reserves by 450%.", ["shop-growth"])


def test_number_must_come_from_the_cited_fact_only():
    # 30,000 is a real quantity, but of a different fact than the one cited
    assert check("Reduced a taxonomy covering 30,000 products.", ["acme-taxonomy"])


def test_claim_without_fact_ids_fails():
    errs = check("Reduced a product taxonomy from 120 categories to 15 groups.", [])
    assert errs and "no supporting fact ids" in errs[0]


def test_unknown_fact_id_fails():
    assert "unknown fact id" in check("Anything.", ["no-such-fact"])[0]


def test_estimate_keeps_its_qualifier():
    assert check("Automated weekly reports, cutting preparation time by an estimated 40%.",
                 ["acme-reports"]) == []
    errs = check("Automated weekly reports, cutting preparation time by 40%.", ["acme-reports"])
    assert errs and "estimated" in errs[0]
    assert check("Report automatizzati, con una riduzione stimata del 40%.", ["acme-reports"]) == []


def test_freelance_is_not_employment():
    errs = check("Employed as an analyst to reduce the taxonomy from 120 to 15 groups.", ["acme-taxonomy"])
    assert any("freelance" in e for e in errs)


def test_no_invented_team_management():
    errs = check("Led a team to reduce the taxonomy from 120 to 15 groups.", ["acme-taxonomy"])
    assert any("team management" in e for e in errs)


def test_year_must_be_a_date_of_the_cited_facts():
    assert check("Built a demand forecasting model on 30,000 orders (2025).", ["proj-demand-model"]) == []
    errs = check("Built a demand forecasting model on 30,000 orders (2019).", ["proj-demand-model"])
    assert errs and "2019" in errs[0]


def test_pack_checks_titles_dates_and_degrees():
    pack = {
        "experience": [{"id": "acme", "employer": "Acme Analytics", "title": "Senior Data Scientist",
                        "dates": "2024 - present",
                        "bullets": [{"text": "Reduced a product taxonomy from 120 categories to 15 groups.",
                                     "facts": ["acme-taxonomy"]}]}],
        "education": [{"text": "SQL Bootcamp, Example Academy, 2024", "facts": ["q-course"]}],
    }
    errs = claims.check_pack(pack, DOC)
    assert any("title" in e for e in errs)
    assert any("dates" in e for e in errs)
    assert any("not a degree" in e for e in errs)


def test_seed_pack_from_the_fact_store_is_fully_supported():
    for lang in ("en", "it"):
        view = cvdata.legacy(DOC, lang, with_ids=True)
        pack = {"profile": view["profile_default"],
                "experience": [dict(e) for e in view["experience"]],
                "selected_work": view["projects"], "education": view["education"],
                "certifications": view["certifications"]}
        assert claims.check_pack(pack, DOC) == [], lang


def test_achievement_without_entry_is_invalid():
    import copy
    doc = copy.deepcopy(DOC)
    a = doc["facts"]["achievements"][0]
    a["entry_id"] = a.pop("entry")      # the wrong key name must not pass silently
    assert any("has no 'entry'" in p for p in cvdata.validate(doc))


def test_non_default_qualification_is_left_out_of_the_default_view():
    import copy
    doc = copy.deepcopy(DOC)
    q = doc["facts"]["qualifications"][0]
    q["default"] = False
    view = cvdata.legacy(doc, "en", with_ids=True)
    cited = {f for item in view["education"] + view["certifications"] for f in item["facts"]}
    assert q["id"] not in cited
    assert q["id"] in cvdata.index(doc)            # still citable when a role needs it
    assert "only if relevant" in cvdata.context_markdown(doc)

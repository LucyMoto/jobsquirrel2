"""Three independent fit dimensions (tools/fit_report.py), synthetic candidate."""
import json
import os
import sys

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(TESTS), "tools"))
import fit_report as FR  # noqa: E402

CAND = os.path.join(TESTS, "fixtures", "candidate")
CFG = json.load(open(os.path.join(CAND, "matching.json"), encoding="utf-8"))
CV = json.load(open(os.path.join(CAND, "cv.json"), encoding="utf-8"))
JD = os.path.join(TESTS, "fixtures", "jd")


def fit(text, title=""):
    return FR.evaluate(text, title, CFG, CV)


def fixture(name):
    return fit(open(os.path.join(JD, name), encoding="utf-8").read())


def test_report_has_three_separate_dimensions_and_no_score():
    rep = fixture("en_data_scientist.md")
    assert rep["technical"]["label"] in ("Strong", "Partial", "Weak")
    assert rep["professional"]["label"] in ("Strong", "Partial", "Weak")
    assert rep["eligibility"]["label"] in ("Eligible", "Ineligible", "Unknown")
    assert "score" not in json.dumps(rep).lower()


def test_six_fixture_adverts():
    labels = {n: fixture(n + ".md")["eligibility"]["label"]
              for n in ("en_data_scientist", "it_analytics_consultant", "remote_genai",
                        "freelance_parttime", "missing_mandatory", "unclear_location")}
    assert labels == {"en_data_scientist": "Eligible", "it_analytics_consultant": "Eligible",
                      "remote_genai": "Eligible", "freelance_parttime": "Eligible",
                      "missing_mandatory": "Eligible", "unclear_location": "Unknown"}
    it = fixture("it_analytics_consultant.md")
    assert it["lang"] == "it"
    assert fixture("en_data_scientist.md")["lang"] == "en"


def test_dimensions_are_independent():
    rep = fixture("unclear_location.md")
    # technically fine, but eligibility cannot be established
    assert rep["eligibility"]["label"] == "Unknown"
    assert rep["technical"]["label"] in ("Strong", "Partial")
    assert rep["eligibility"]["checks"]["work_location"]["status"] == "unknown"


def test_missing_mandatory_skill_is_weak_and_listed_not_claimed():
    rep = fixture("missing_mandatory.md")
    assert rep["technical"]["label"] == "Weak"
    for term in ("pytorch", "spark"):
        assert term in rep["unsupported_mandatory"]
    reqs = {r["term"]: r for r in rep["technical"]["requirements"]}
    assert reqs["pytorch"]["evidence"] == "no_evidence"


def test_confirmed_gap_is_distinct_from_missing_evidence():
    rep = fit("Data Analyst\n\n## Requirements\n- Fluent German.\n- SQL.\n- Tableau.\n\nLocation: Rome (hybrid).")
    ev = {r["term"]: r["evidence"] for r in rep["technical"]["requirements"]}
    assert ev.get("fluent german") == "confirmed_gap" or "confirmed_gap" in ev.values()
    assert ev["tableau"] == "no_evidence"
    assert rep["technical"]["label"] == "Weak"


def test_undocumented_skill_is_reported_as_such():
    rep = fit("Data Analyst\n\n## Requirements\n- Docker.\n- SQL.\n\nLocation: Rome, on-site.")
    ev = {r["term"]: r["evidence"] for r in rep["technical"]["requirements"]}
    assert ev["docker"] == "undocumented"


def test_project_evidence_can_be_strong_but_production_is_separate():
    rep = fit("Data Scientist\n\n## Requirements\n- Machine learning.\n- Python.\n"
              "- Experience deploying models to production.\n\nLocation: Rome (hybrid).")
    ev = {r["term"]: r["evidence"] for r in rep["technical"]["requirements"]}
    assert ev["machine learning"] == "project"
    assert rep["technical"]["label"] == "Strong"
    prod = rep["technical"]["production"]
    assert prod and prod["status"] == "not evidenced"


def test_alternatives_in_one_requirement():
    rep = fit("Analyst\n\n## Requirements\n- SQL or Docker.\n\nLocation: Rome, hybrid.")
    docker = [r for r in rep["technical"]["requirements"] if r["term"] == "docker"][0]
    assert docker.get("alternative_met") == "sql"
    assert "docker" not in rep["unsupported_mandatory"]


def test_remote_uk_or_eu_alone_is_not_eligible():
    for text in ("Data Analyst. Remote (UK).", "Data Analyst. Fully remote, EU timezone.",
                 "Data Analyst, remote."):
        assert fit(text)["eligibility"]["label"] in ("Unknown", "Ineligible"), text


def test_remote_with_residence_requirement_is_ineligible():
    rep = fit("Data Analyst. Remote UK, you must be based in the United Kingdom.")
    assert rep["eligibility"]["label"] == "Ineligible"
    assert rep["eligibility"]["checks"]["residence"]["status"] == "excluded"


def test_remote_open_to_any_eu_country_or_italy_is_eligible():
    for text in ("Data Analyst. Fully remote: we hire in any EU country.",
                 "Data Analyst. Remote, Italy.", "Data Analyst. Lavoro da remoto in tutta Italia."):
        assert fit(text)["eligibility"]["label"] == "Eligible", text


def test_cross_border_restriction_is_unknown_not_eligible():
    rep = fit("Data Analyst. Remote in any EU country; paid through UK payroll only.")
    assert rep["eligibility"]["checks"]["cross_border"]["status"] == "unknown"
    assert rep["eligibility"]["label"] == "Unknown"


def test_onsite_elsewhere_and_language_and_authorisation():
    assert fit("Data Analyst, on-site in Milan.")["eligibility"]["label"] == "Ineligible"
    assert fit("Data Analyst, Rome hybrid. Fluent German required.")["eligibility"]["label"] == "Ineligible"
    assert fit("Data Analyst, Rome hybrid. Must be authorized to work in the United States."
               )["eligibility"]["label"] == "Ineligible"


def test_gap_qualifier_word_is_not_itself_a_gap():
    # Italian puts the qualifier last ("tedesco fluente o professionale"); the gap
    # is German, so "crescita professionale" in an advert must not be a gap.
    cv = json.loads(json.dumps(CV))
    cv["facts"]["known_gaps"] = [{"name": "fluent or professional German",
                                  "it": "tedesco fluente o professionale"}]
    text = ("Consulente\n\n## Requisiti\n- Supportare la crescita professionale delle risorse junior.\n"
            "- Ottima conoscenza del tedesco.\n\nSede: Roma.")
    rep = FR.evaluate(text, "", CFG, cv)
    ev = {r["term"]: r["evidence"] for r in rep["technical"]["requirements"]}
    assert "professionale" not in ev
    assert ev.get("tedesco") == "confirmed_gap"


def test_an_italian_idiom_is_not_a_required_technology():
    cfg = {"alignment": {"families": {"x": ["scala"]}}}
    jd = "Requisiti obbligatori:\n- {}\n"
    terms = [r["term"] for r in FR.technical(
        FR.split_sections(jd.format("progetti su larga scala")), {"facts": {}}, cfg)[1]]
    assert "scala" not in terms
    terms = [r["term"] for r in FR.technical(
        FR.split_sections(jd.format("esperienza con Scala")), {"facts": {}}, cfg)[1]]
    assert "scala" in terms

"""Decision-science terms must be extracted, not silently omitted from Fit."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import ats_keywords as A


def test_decision_science_terms_are_extracted():
    jd = ("We need causal inference, personalization, experimentation, "
          "decision automation, decisioning, live game analytics and simulation.")
    terms = {t.lower() for t in A.extract(jd)}
    for want in ("causal inference", "personalization", "experimentation",
                 "decision automation", "decisioning", "live game", "simulation"):
        assert want in terms, want


def test_r_and_d_is_not_the_r_language():
    assert "R" not in A.extract("Esperienza in progetti di R&D e nelle operations.")
    assert "R" not in A.extract("Experience in r&d and in an R&D department.")
    assert "R" in A.extract("Python, SQL and R for statistical analysis; R&D experience welcome.")


def test_italian_idioms_are_not_technologies():
    terms = A.extract("Creiamo qualità su larga scala, con lavoro agile e progetti su scala globale.")
    assert "Scala" not in terms and "agile" not in terms


def test_the_real_technologies_still_count():
    terms = A.extract("Esperienza con Scala e Spark, metodologie agile. Lavoro agile due giorni a settimana.")
    assert "Scala" in terms and "agile" in terms


def test_the_employers_name_is_not_a_keyword():
    body = "In ACMECO mettiamo le persone al centro. ACMECO cerca esperienza EPM e AFC. Sistemi EPM, funzione AFC. " * 2
    jd = "# ACMECO — Consulente\nSource: x\n---\n" + body
    assert A.extract(jd) == A.extract(body, "ACMECO")
    assert "ACMECO" not in A.extract(jd) and {"EPM", "AFC"} <= set(A.extract(jd))
    assert "ACMECO" in A.extract(body)          # unknown employer: unchanged

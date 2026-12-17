"""Italian support in the gates, language detection, and the interpreter helper."""
import os
import shutil
import subprocess
import sys

import pytest

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import check_documents as CD  # noqa: E402
import cvdata  # noqa: E402
import facts  # noqa: E402
import i18n  # noqa: E402
import letter_need  # noqa: E402


def test_detect_lang():
    assert i18n.detect_lang(open(os.path.join(TESTS, "fixtures", "jd", "it_analytics_consultant.md"),
                                 encoding="utf-8").read()) == "it"
    assert i18n.detect_lang(open(os.path.join(TESTS, "fixtures", "jd", "en_data_scientist.md"),
                                 encoding="utf-8").read()) == "en"


@pytest.mark.parametrize("line", ["Gentile responsabile della selezione,", "Gentili Signori,",
                                  "Spettabile Società Esempio,", "Alla cortese attenzione di Mario Rossi",
                                  "Dear hiring team,"])
def test_salutations_accepted(line):
    errors = []
    CD.check_salutation(["Roma, 1 dicembre 2026", line, "Testo della lettera."], "", "", errors, [])
    assert errors == []


def test_missing_salutation_still_fails():
    errors = []
    CD.check_salutation(["Buongiorno a tutti", "Testo."], "", "", errors, [])
    assert errors


def test_italian_present_tense_about_past_work_fails():
    f = {"past_terms": ["Acme Chemicals"]}
    errs, _ = facts.check_text("Attualmente lavoro presso Acme Chemicals come analista.", f, "")
    assert errs
    errs, _ = facts.check_text("Presso Acme Chemicals ho analizzato i dati finanziari.", f, "")
    assert errs == []


def test_italian_current_dates_count_as_current():
    assert facts.CURRENT.search("2026 - presente") and facts.CURRENT.search("2024 - in corso")
    assert cvdata.display_dates("Apr - Jun 2026", "it") == "apr - giu 2026"
    assert cvdata.display_dates("2026 - present", "it") == "2026 - presente"


def test_italian_cover_letter_requests():
    assert letter_need.required("Si prega di allegare CV e lettera di presentazione.")[0]
    assert not letter_need.required("La lettera motivazionale è facoltativa.")[0]
    assert not letter_need.required("Invia il tuo CV.")[0]


def test_letter_date_has_no_platform_specific_format():
    import datetime
    assert i18n.letter_date(datetime.date(2026, 3, 5), "it") == "5 marzo 2026"
    assert i18n.letter_date(datetime.date(2026, 3, 5), "en") == "5 March 2026"


@pytest.mark.skipif(not shutil.which("bash"), reason="bash not available")
def test_pyenv_resolves_the_project_interpreter():
    r = subprocess.run(["bash", "-c", '. tools/pyenv.sh; echo "$PY"; python3 -c "import sys; print(sys.version_info[0])"'],
                       cwd=ROOT, capture_output=True, text=True, timeout=60)
    lines = r.stdout.split()
    assert r.returncode == 0 and lines and lines[-1] == "3", r.stdout + r.stderr

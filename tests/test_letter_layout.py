"""Cover-letter layout options (docs/COVER-LETTER.md): multi-paragraph fit, custom close,
practical toggle, the closing note for an employer in Italy, file prefix and PDF location."""
import gzip
import os
import sys

import docx

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(TESTS), "tools"))
import cv_builder as B  # noqa: E402
import i18n  # noqa: E402
import render_letter  # noqa: E402


def _role(**extra):
    role = {"key": "test-letter", "lang": "en", "engagement": "fulltime",
            "headline": "Finance  ·  Analytics", "title": "Analyst, Example Co",
            "opening": "I am applying for the Analyst role at Example Co.",
            "fit": "First body paragraph about forecasting.\n\nSecond body paragraph about\nreporting tools."}
    role.update(extra)
    return role


def _paras(tmp_path, monkeypatch, role):
    monkeypatch.setattr(B, "OUT", str(tmp_path))      # never leak the output dir to other tests
    B.render_motivation(role)
    path = os.path.join(str(tmp_path), f"{B.CV_PREFIX}_Motivation_{role['key']}.docx")
    return [p.text for p in docx.Document(path).paragraphs if p.text.strip()]


def _practical(paras):
    return next(p for p in paras if p.startswith(i18n.LETTER["en"]["practical"]))


def test_letter_paragraphs_split_on_blank_lines_only():
    assert B.letter_paragraphs("One\nline.\n\n  Two.  \n\n\n") == ["One line.", "Two."]
    assert B.letter_paragraphs("") == []
    assert B.letter_paragraphs(["One\nline.", "", "Two."]) == ["One line.", "Two."]   # a JSON list


def test_italian_date_line_is_not_letter_prose(monkeypatch):
    import check_documents as CD
    monkeypatch.setattr(CD, "CITIES", {"rome", "roma"})
    paras = ["H", "C", "L", "X", "Roma, 20 novembre 2026", "Rome, 20 November 2026",
             "Gentile responsabile della selezione,", "Il corpo della lettera."]
    assert CD._body_paragraphs(paras) == ["Il corpo della lettera."]


def test_gate_knows_the_italian_city_name():
    import check_documents as CD
    assert CD.date_cities("Rome") == {"rome", "roma"}
    assert CD.date_cities("Bergamo") == {"bergamo"}
    assert CD.date_cities("") == set()


def test_fit_renders_as_separate_paragraphs_with_default_practical_and_close(tmp_path, monkeypatch):
    paras = _paras(tmp_path, monkeypatch, _role())
    assert "First body paragraph about forecasting." in paras
    assert "Second body paragraph about reporting tools." in paras
    assert _practical(paras)
    assert i18n.LETTER["en"]["close"] in paras


def test_custom_close_and_no_practical(tmp_path, monkeypatch):
    paras = _paras(tmp_path, monkeypatch, _role(close="I would be glad to discuss the role.", practical=False))
    assert "I would be glad to discuss the role." in paras
    assert i18n.LETTER["en"]["close"] not in paras
    assert not any(p.startswith(i18n.LETTER["en"]["practical"]) for p in paras)


def test_length_warning_is_advisory():
    assert render_letter.length_warning(["word " * 300]) == ""
    assert "target 250-400" in render_letter.length_warning(["word " * 120])
    assert "target 250-400" in render_letter.length_warning(["word " * 450])


def test_closing_note_for_an_employer_in_italy(tmp_path, monkeypatch):
    note = "I am available immediately. Closing note."
    monkeypatch.setitem(B._ANSWERS, "letter closing note (en)", note)
    monkeypatch.setitem(B._ANSWERS, "earliest start", "immediately")
    paras = _paras(tmp_path, monkeypatch, _role(employer_in_italy=True, close="Thank you."))
    assert paras.index(note) == paras.index("Thank you.") + 1
    assert "available" not in _practical(paras)            # stated once, in the note
    paras = _paras(tmp_path, monkeypatch, _role(employer_in_italy=False))
    assert note not in paras
    assert "available" in _practical(paras)


def test_employer_in_italy_default_comes_from_the_advert(tmp_path, monkeypatch):
    jd = tmp_path / "state" / "job-descriptions"
    jd.mkdir(parents=True)
    (jd / "it-role.md").write_text("# Analyst\nLocation: Roma (ibrido)\n", encoding="utf-8")
    (jd / "uk-role.md").write_text("# Analyst\nLocation: London\n", encoding="utf-8")
    with gzip.open(jd / "packed-role.md.gz", "wt", encoding="utf-8") as fh:   # storage.py packs cold adverts
        fh.write("# Analyst\nSede: ROMA\n")
    monkeypatch.setattr(render_letter, "ROOT", str(tmp_path))
    assert render_letter.employer_in_italy("it-role")[0] is True
    assert render_letter.employer_in_italy("uk-role")[0] is False
    assert render_letter.employer_in_italy("packed-role")[0] is True
    assert render_letter.employer_in_italy("missing")[0] is False


def test_file_name_prefix_from_profile(monkeypatch):
    monkeypatch.delenv("CV_PREFIX", raising=False)
    monkeypatch.setitem(B._ANSWERS, "file name prefix", "SURNAME_First")
    assert B._filename_prefix() == "SURNAME_First"
    monkeypatch.setitem(B._ANSWERS, "file name prefix", "")
    monkeypatch.setitem(B._ANSWERS, "full name", "First Middle Surname")
    assert B._filename_prefix() == "First_Surname"


def test_pdf_goes_to_the_check_folder_when_not_delivered(monkeypatch):
    import cv_fill
    monkeypatch.setattr(cv_fill, "deliver_pdf", lambda: False)
    assert cv_fill.pdf_for(os.path.join("documents", "applications", "X_CV_k.docx")) == \
        os.path.join(cv_fill.PDF_CHECK_DIR, "X_CV_k.pdf")
    monkeypatch.setattr(cv_fill, "deliver_pdf", lambda: True)
    assert cv_fill.pdf_for(os.path.join("out", "X_CV_k.docx")) == os.path.join("out", "X_CV_k.pdf")


def test_italian_letter_uses_italian_place_and_lower_case_after_the_colon(tmp_path, monkeypatch):
    monkeypatch.delenv("CV_CONTACT", raising=False)
    monkeypatch.setattr(B, "_LOCATION", "Rome, Italy")
    monkeypatch.setattr(B, "CONTACT_LINE", "Rome, Italy  |  a@example.com")
    monkeypatch.setitem(B._ANSWERS, "location (city, country)", "Rome, Italy")
    monkeypatch.setitem(B._ANSWERS, "letter closing note (it)", "Nota finale.")
    paras = _paras(tmp_path, monkeypatch, _role(lang="it", employer_in_italy=True))
    assert paras[2].startswith("Roma, Italia")
    assert any(p.startswith(i18n.LETTER["it"]["practical"] + " risiedo a Roma, Italia.") for p in paras)
    paras = _paras(tmp_path, monkeypatch, _role(employer_in_italy=False))
    assert paras[2].startswith("Rome, Italy")
    assert "I am available" in _practical(paras) or "I am based" in _practical(paras)


def test_contact_details_may_share_the_line_with_the_name():
    import check_documents as CD

    def errors(*lines):
        found = []
        CD.check_identity(list(lines), "Jane Doe", found)
        return found

    tail = ("Finance", "", "Roma, 25 novembre 2026")
    contact = "Roma  \t+39 333 1234567 \t jane@mail.test"
    assert errors("JANE DOE \t" + contact, *tail) == []
    assert errors("JANE DOE | " + contact, *tail) == []
    assert errors("JANE DOE", "Finance", contact, "https://jane.test") == []
    assert errors("JANE DOE", *tail)                                        # no contact details at all
    assert errors("JANE DOE \tRoma \tjane@mail.test", *tail)              # no phone
    assert errors("JANE DOE \tRoma \t+39 333 1234567", *tail)               # no email
    assert errors("JANE DOEX \t" + contact, *tail)                          # not the exact name
    assert errors("JANE DOE SMITH \t" + contact, *tail)

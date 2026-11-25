"""Language-specific text for documents and gates (English and Italian).

Everything that depends on the application language lives here as plain data,
keyed by ``lang`` ("en" or "it"): CV section headings, letter phrases,
salutations and closings, present-tense markers, stopwords, and the words that
mean an advert asks for a cover letter. :func:`detect_lang` picks the language
of a job advert from its stopwords.
"""
from __future__ import annotations

import re

LANGS = ("en", "it")
DEFAULT = "en"

HEADINGS = {
    "en": {
        "summary": "Professional summary", "skills": "Core skills", "experience": "Experience",
        "selected_work": "Selected work", "education": "Education",
        "training": "Training and certifications", "languages": "Languages",
        "contact": "Contact", "certificates": "Certificates", "leadership": "Leadership",
        "strengths": "Additional strengths", "profile": "Profile", "work": "Work experience",
    },
    "it": {
        "summary": "Profilo professionale", "skills": "Competenze principali",
        "experience": "Esperienza professionale", "selected_work": "Progetti selezionati",
        "education": "Istruzione", "training": "Formazione e certificazioni", "languages": "Lingue",
        "contact": "Contatti", "certificates": "Certificazioni", "leadership": "Leadership",
        "strengths": "Punti di forza", "profile": "Profilo", "work": "Esperienza professionale",
    },
}

# Skill-category labels in cv.json are English; these are their Italian forms.
SKILL_CATEGORIES_IT = {
    "Programming": "Programmazione", "Databases": "Database", "Statistics & ML": "Statistica e ML",
    "Business analytics": "Analisi di business", "Data engineering": "Ingegneria dei dati",
    "Data science tools": "Strumenti di data science", "Generative AI": "Intelligenza artificiale generativa",
    "Automation & APIs": "Automazione e API", "Cloud & dev": "Cloud e sviluppo",
    "Communication": "Comunicazione", "Other": "Altro",
}

MONTHS_IT = ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
             "agosto", "settembre", "ottobre", "novembre", "dicembre")

LETTER = {
    "en": {"subject": "Subject: Application for", "salutation": "Dear hiring team,",
           "closing": "Best regards,", "practical": "On the practical details:",
           "available": "I am available {when}", "available_bare": "I am",
           "no_notice": " with no notice period", "notice": " with a notice period of {n}",
           "rate": "My rate is {r}.", "holidays": "Planned holidays: {h}.",
           "based": "I am based in {loc}.", "work_auth": "Work authorisation: {w}.",
           "attached": "My CV is attached separately with the full picture.",
           "to": "To:",
           "close": "I would welcome a conversation about the role and where I can add the most value. "
                    "Thank you for your time and consideration."},
    "it": {"subject": "Oggetto: candidatura per la posizione di",
           "salutation": "Gentile responsabile della selezione,",
           "closing": "Cordiali saluti,", "practical": "Per quanto riguarda gli aspetti pratici:",
           "available": "sono disponibile {when}", "available_bare": "sono disponibile",
           "no_notice": ", senza periodo di preavviso", "notice": ", con un preavviso di {n}",
           "rate": "La mia tariffa è {r}.", "holidays": "Ferie programmate: {h}.",
           "based": "Risiedo a {loc}.", "work_auth": "Autorizzazione al lavoro: {w}.",
           "attached": "Allego separatamente il mio CV con il quadro completo.",
           "to": "Alla cortese attenzione di:",
           "close": "Sarà un piacere approfondire in un colloquio come posso contribuire al ruolo. "
                    "Grazie per il tempo e l'attenzione."},
}
# Profile answers that have a fixed meaning, rendered in Italian.
ANSWERS_IT = {"immediately": "da subito", "none": "nessuno"}
# English place names that differ in Italian (profile location, letter date line).
PLACES_IT = {"Italy": "Italia", "Rome": "Roma", "Milan": "Milano", "Turin": "Torino", "Naples": "Napoli",
             "Florence": "Firenze", "Venice": "Venezia", "Genoa": "Genova", "Padua": "Padova",
             "United Kingdom": "Regno Unito", "London": "Londra", "Switzerland": "Svizzera",
             "Germany": "Germania", "France": "Francia", "Spain": "Spagna"}


def place_it(text):
    """``text`` with English place names replaced by their Italian forms (whole words)."""
    for en, it in PLACES_IT.items():
        text = re.sub(r"\b" + re.escape(en) + r"\b", it, text)
    return text

# A letter must open with one of these (case-insensitive).
SALUTATIONS = {
    "en": ("dear ",),
    "it": ("gentile ", "gentili ", "spettabile ", "spett.le ", "alla cortese attenzione di",
           "alla c.a.", "egregio ", "egregia "),
}
CLOSINGS = {
    "en": ("best regards", "kind regards", "regards", "yours sincerely", "yours faithfully", "sincerely"),
    "it": ("cordiali saluti", "distinti saluti", "un cordiale saluto", "cordialmente", "in fede"),
}

# Present-tense markers: a clause with one of these must not describe past work.
PRESENT = {
    "en": r"currently|still|now|nowadays|at present|today|am building|am running|am leading|"
          r"i run|i build|i lead|i work on",
    "it": r"attualmente|tuttora|ancora oggi|oggi|al momento|in questo momento|sto lavorando|"
          r"sto guidando|sto sviluppando|lavoro presso|lavoro attualmente",
}
# Date words that mean "to the present day" in a CV entry.
CURRENT_DATE_WORDS = r"present|current|now|today|presente|oggi|in corso|attuale|ad oggi"

# Phrases meaning the advert asks for a cover letter.
LETTER_REQUEST_IT = (
    r"lettera di presentazione", r"lettera motivazionale", r"lettera di motivazione",
    r"lettera di accompagnamento", r"cover letter",
)

STOPWORDS = {
    "en": set("""the and of to in for with on is are be as at by an or from this that will you
your we our have has it its their they about who what which more can all also into""".split()),
    "it": set("""il lo la le gli i di del della dei delle da dal dalla e ed per con su nel nella
un una uno che è sono come al alla ai alle anche più non si sua suo nostro nostra
nostri vostro tuo ti ci essere lavoro esperienza conoscenza ricerchiamo cerchiamo""".split()),
}


def detect_lang(text: str) -> str:
    """'it' when Italian stopwords clearly outnumber English ones, else 'en'."""
    words = re.findall(r"[a-zàèéìòù']+", (text or "").lower())
    if not words:
        return DEFAULT
    it = sum(1 for w in words if w in STOPWORDS["it"])
    en = sum(1 for w in words if w in STOPWORDS["en"])
    return "it" if it > en * 1.2 and it >= 5 else "en"


def norm(lang: str | None) -> str:
    """A supported language code ('en' for anything unknown)."""
    lang = (lang or DEFAULT).lower()[:2]
    return lang if lang in LANGS else DEFAULT


def heading(key: str, lang: str | None = None) -> str:
    return HEADINGS[norm(lang)].get(key, HEADINGS["en"][key])


def skill_category(cat: str, lang: str | None = None) -> str:
    return SKILL_CATEGORIES_IT.get(cat, cat) if norm(lang) == "it" else cat


def letter_date(d, lang: str | None = None) -> str:
    """'17 November 2026' / '17 novembre 2026' (no locale, no '%-d')."""
    if norm(lang) == "it":
        return f"{d.day} {MONTHS_IT[d.month - 1]} {d.year}"
    return f"{d.day} {d:%B %Y}"

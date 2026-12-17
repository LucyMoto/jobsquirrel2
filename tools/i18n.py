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


# Italian letter logistics: repeating one of these in a letter is a hard fail.
LOGISTICS_IT = ("disponibil", "preavviso", "residen", "risied", "domicil", "cittadinanza",
                "trasferimento", "trasferirmi", "da remoto", "in sede", "pendolar", "permesso di")

# Application e-mail in Italian, by meaning (tools/gmail_readonly.py classify).
# "subject" patterns match the subject, "body" patterns a whole body sentence.
MAIL_IT = {
    "verification": {
        "subject": r"codice (?:di (?:verifica|sicurezza|conferma)|otp|monouso)"
                   r"|(?:verifica|conferma|attiva) (?:il tuo|la tua|il suo|la sua|l')\s*"
                   r"(?:indirizzo|e-?mail|account|candidatura)",
        "body": r"codice (?:di (?:verifica|sicurezza|conferma)|otp|monouso)"
                r"|(?:verifica|conferma) (?:il tuo|il suo|l')\s*indirizzo"
                r"|clicc\w+ .{0,60}(?:conferm|verific|complet|attiv)\w+ (?:la tua|la sua|il tuo|il suo|l')\s*"
                r"(?:candidatura|indirizzo|e-?mail|account)",
    },
    "cancelled": r"annullat|cancellat|rinviat",
    "meeting": r"colloquio|incontro|chiamata|riunione|appuntamento",
    "interview": {
        "subject": r"(?:invito|convocazione)\b.{0,30}\b(?:colloquio|incontro|intervista)"
                   r"|(?:primo|secondo|tuo|suo) colloquio"
                   r"|colloquio (?:conoscitivo|telefonico|tecnico|di selezione|di lavoro con|con )"
                   r"|conferma (?:del )?colloquio|incontro conoscitivo|prossimi passi",
        "body": r"(?:invitar(?:ti|la|vi)|convocar(?:ti|la|vi)|fissare|organizzare|programmare|concordare"
                r"|pianificare|propor(?:ti|le|re))\b.{0,60}\b(?:colloquio|incontro|call|chiamata|videochiamata"
                r"|videocall|intervista|appuntamento)"
                r"|(?:invitat[oa]|convocat[oa]) (?:a|ad|per) (?:un |il )?(?:primo )?(?:colloquio|incontro)"
                r"|(?:vorremmo|vorrei|ci piacerebbe|mi piacerebbe|saremmo lieti di|sarei liet[oa] di) "
                r"(?:conoscer|incontrar|sentir)(?:ti|la)"
                r"|(?:quando|in quali (?:giorni|orari)|che giorno|quale giorno)\b.{0,40}\bdisponibil"
                r"|(?:saresti|sarebbe|sei|è) disponibile (?:per|a) (?:un|una|fissare|fare)\b",
    },
    # "We cannot invite you to an interview" is a refusal, not an invitation.
    "refused_invite": r"non (?:possiamo|potremo|riusciamo a|siamo in grado di|procederemo|intendiamo)\b.{0,50}"
                      r"(?:invitar|convocar|colloquio|proceder|proseguir)",
    "rejection": {
        "subject": r"purtroppo|spiacenti|esito negativo|non (?:è stat[ao] )?selezionat[ao]",
        "body": r"purtroppo\b.{0,140}(?:altr[io] (?:candidat|profil)|non (?:è|e'|sei|possiamo|procederemo|proseguir"
                r"|potremo|risult|corrispond|rispond|abbiamo)|(?:coperta|chiusa|assegnata)|negativ)"
                r"|(?:proseguire|procedere|continuare|andare avanti)\b.{0,50}\bcon (?:un |un')?altr[aioe] (?:candidat|profil)"
                r"|(?:deciso|scelto) di non (?:proseguire|procedere|dare seguito)"
                r"|non (?:sei|è) stat[oa] selezionat[oa]"
                r"|(?:tua|sua) candidatura non (?:è stata|sarà|risulta)"
                r"|esito\b.{0,40}\bnegativo"
                r"|posizione (?:è stata|risulta|è) (?:già )?(?:coperta|chiusa|assegnata)"
                r"|(?:individuato|scelto|selezionato) (?:un |un')?altr[aioe] (?:candidat|profil)",
    },
    "confirmation": {
        "subject": r"conferma (?:di |della |della tua |della sua |ricezione |avvenuta )*(?:candidatura|ricezione|iscrizione)"
                   r"|candidatura (?:è stata )?(?:ricevuta|inviata|registrata|acquisita)"
                   r"|abbiamo ricevuto la (?:tua|sua|vostra)"
                   r"|grazie per (?:esserti candidat|essersi candidat|la (?:tua|sua) candidatura)"
                   r"|(?:la tua|la sua) candidatura (?:per|presso) ",
        "body": r"abbiamo (?:correttamente )?ricevuto (?:correttamente )?la (?:tua|sua|vostra) candidatura"
                r"|(?:tua|sua|vostra) candidatura è stata (?:correttamente )?(?:inviata|ricevuta|registrata|acquisita|trasmessa)"
                r"|grazie per (?:esserti candidat|essersi candidat|aver inviato|averci inviato|la (?:tua|sua) candidatura)",
    },
}
# Boilerplate about what may happen later says nothing about this application:
# "if your profile matches we will contact you for an interview", "if you hear
# nothing within 30 days consider the outcome negative".
MAIL_CONDITIONAL_IT = (
    r"\b(?:se|qualora|nel caso|in caso)\b.{0,80}\b(?:profilo|candidatura|requisiti|in linea|idone\w+|esito"
    r"|corrispond\w+|riscontro|risposta|non ricev\w+|selezionat[oaie])"
    r"|\b(?:ti|la|vi) contatteremo\b|\b(?:verrai|verrà|sarai|sarà|saranno|verranno) (?:ri)?contattat"
    r"|\bsolo i candidati\b|\bi candidati (?:ritenuti|selezionati|in linea|idonei)\b|\beventual")

# Italian job-board alerts and newsletters (never application correspondence).
BULK_SUBJECT_IT = (r"offerte di lavoro (?:per te|consigliate)|nuov[ei] (?:offerte|annunci|posizioni)"
                   r"|avvis[io] di lavoro|annunci di lavoro|consigli per il colloquio")

_FEE = (r"(?:quota|costo|tassa|spes[ae]|contributo) (?:di|d'|per (?:la |l'|il )?)\s*"
        r"(?:iscrizione|attivazione|segreteria|istruttoria|selezione|formazione|registrazione|apertura pratica)"
        r"(?!\s+(?:all'?\s*|al |presso l')(?:albo|ordine))")
# Italian forms of the scam signals (tools/scam_check.py), by signal key.
SCAM_IT = {
    "remote-access-software":
        r"\b(?:scarica|scaricare|scarichi|installa|installare|installi|avviare)\b.{0,60}"
        r"\b(?:anydesk|teamviewer|ultraviewer|rustdesk)\b",
    "crypto-wallet":
        r"\bfrase (?:seed|di recupero)\b|\b(?:condivid|invi|fornis|comunic)\w*\b.{0,40}\bchiave privata\b",
    "pay-to-work":
        r"\b(?:devi|dovrai|deve|dovrà|è (?:necessario|richiesto|obbligatorio)|occorre|bisogna|si richiede di"
        r"|ti chiediamo di|le chiediamo di)\s+(?:\w+\s+){0,2}?(?:pagare|versare|bonificare|anticipare)\b"
        r"(?!.{0,40}\b(?:fornitori|fatture|stipendi|contributi|imposte|tributi)\b).{0,60}"
        r"(?:\bquota\b|\bcauzione\b|\bdeposito\b|\bkit\b|\bcorso\b|\biscrizione\b|\bformazione\b|\d\s?(?:€|euro\b)|€\s?\d)"
        rf"|\b{_FEE}\b.{{0,40}}(?:\d\s?(?:€|euro\b)|€\s?\d|da versare|rimborsabil|a (?:tuo|suo) carico"
        r"|a carico del candidato)"
        r"|\b(?:versa(?:re)?|invia(?:re)?|paga(?:re)?)\b.{0,30}\b(?:cauzione|caparra)\b.{0,60}"
        r"\b(?:kit|materiale|attrezzatur\w+|iniziare|assunzione|contratto di lavoro)\b"
        r"|\b(?:ricaric\w+|versa\w*)\b.{0,30}\bpostepay\b",
    "fake-check":
        r"\b(?:riceverai|riceverà|ti invieremo|le invieremo|ti spediremo)\b.{0,30}\bassegno\b.{0,80}"
        r"(?:acquist|compr|attrezzatur|incass|deposit|versa)"
        r"|\b(?:incass|deposit|vers)\w*\s+(?:l'|un |il )?assegno\b.{0,60}\b(?:restitu|trasfer|bonific)",
    "chat-only-interview":
        r"\bcolloqui\w*\b.{0,60}\b(?:su|via|tramite)\s+telegram\b"
        r"|\b(?:colloqui\w*|selezione)\b.{0,60}\b(?:solo|esclusivamente|unicamente|soltanto)\b.{0,30}"
        r"\b(?:telegram|whatsapp|chat)\b",
    "no-experience-high-pay":
        r"\b(?:senza esperienza|nessuna esperienza|guadagna(?:re|te)?|guadagni|guadagnerai)\b.{0,50}"
        r"(?:(?:€|\beuro)\s?\d{2,}|\d{2,}(?:[.,]\d+)?\s?(?:€|euro))\s*(?:al|a|per|/)\s*(?:giorno|settimana)\b",
    "task-scam":
        r"\b(?:mettere (?:like|mi piace)|recensioni|valutare prodotti|compiti online|micro-?task)\b.{0,80}"
        r"\b(?:deposito iniziale|versare un deposito|ricarica|sbloccare)\b",
    "money-mule":
        r"\b(?:trasferi|inoltr|rigir|gir(?:are|erai))\w*\b.{0,50}\b(?:denaro|somme|fondi|pagamenti|bonifici)\b"
        r".{0,60}\b(?:tuo|suo|proprio) conto\b"
        r"|\b(?:tuo|suo|proprio) conto\b.{0,80}\b(?:trattenendo|(?:trasferi|inoltr|rigir)\w+ (?:il resto|il denaro|le somme))",
    "reshipping":
        r"\briceve\w+ (?:pacchi|merce) (?:a casa|al (?:tuo|suo) (?:domicilio|indirizzo))\b|\brispedi\w+ (?:i )?pacchi\b",
    "crypto-salary":
        r"\b(?:stipendio|paga|compenso|retribuzione)\b.{0,45}\b(?:in|con|tramite)\b.{0,15}"
        r"\b(?:criptovalut\w+|bitcoin|usdt|tether)\b",
    "trafficking-risk":
        r"\b(?:tratteniamo|tratterremo|tratterrà|consegna(?:re)?)\b.{0,25}\b(?:il tuo|il suo|il) passaporto\b",
    "no-interview-hire": r"\bassunzione\b.{0,30}\bsenza (?:alcun )?colloquio\b",
    "bank-or-id-early":
        r"\b(?:invia|inviaci|inviare|fornisci|fornire|comunica|comunicaci|comunicare|trasmettere)\b.{0,40}"
        r"\b(?:iban|coordinate bancarie|dati della (?:tua |sua )?carta)\b",
    "urgency": r"\b(?:entro 24 ore|posti limitati|ultimi posti|solo per oggi)\b",
}
# An advert's own warning against fraud is not a signal.
SCAM_WARNING_IT = ("truff", "frod", "diffidate", "non chiediamo", "non chiederemo", "non richiediamo",
                   "non richiederemo", "non chiede", "mai denaro", "nessun pagamento", "falsi annunci")


# Italian idioms that look like technical terms: "su larga scala" is not Scala, and
# "lavoro agile" is the legal name of remote working, not the Agile method.
IDIOMS_IT = re.compile(
    r"\b(?:su\s+)?(?:larga|vasta|ampia|grande|piccola|media)\s+scala\b"
    r"|\b(?:su\s+)?scala\s+(?:globale|nazionale|internazionale|europea|mondiale|industriale)\b"
    r"|\blavoro\s+agile\b", re.I)


def strip_idioms(text: str) -> str:
    """``text`` without the Italian idioms that look like technical terms."""
    return IDIOMS_IT.sub(" ", text or "")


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

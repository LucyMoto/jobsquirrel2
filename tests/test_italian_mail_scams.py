"""Italian messages and adverts: signals fire, ordinary wording stays quiet."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import check_documents as C  # noqa: E402
import discover  # noqa: E402
import gmail_reconcile as R  # noqa: E402
import scam_check as S  # noqa: E402
from gmail_readonly import classify, extract  # noqa: E402

MAIL = [
    # confirmations
    ("CONFIRMATION", "Conferma candidatura",
     "Grazie per esserti candidata. Abbiamo ricevuto la tua candidatura e la valuteremo."),
    ("CONFIRMATION", "Acme - Analista dati",
     "Gentile candidato, la Sua candidatura è stata correttamente registrata."),
    ("CONFIRMATION", "Grazie per la tua candidatura",
     "Se il tuo profilo è in linea con la posizione, ti contatteremo per fissare un colloquio. "
     "Qualora non ricevessi riscontro entro 30 giorni, considera la candidatura non selezionata."),
    ("CONFIRMATION", "Candidatura ricevuta",
     "Solo i candidati ritenuti idonei saranno contattati per organizzare un colloquio."),
    # interviews
    ("INTERVIEW", "Invito a colloquio",
     "Vorremmo invitarla a un colloquio conoscitivo. Quando sarebbe disponibile?"),
    ("INTERVIEW", "Candidatura Data Analyst",
     "Buongiorno, abbiamo letto il suo CV con interesse e vorremmo fissare una videochiamata la prossima settimana."),
    ("INTERVIEW", "La tua candidatura", "Sei stata invitata a un colloquio presso la nostra sede di Milano."),
    ("INTERVIEW", "Grazie per la tua candidatura", "Ci piacerebbe conoscerti: in quali giorni saresti disponibile?"),
    ("INTERVIEW", "Colloquio", "Se sei disponibile, vorremmo organizzare una call giovedì."),
    # rejections
    ("REJECTION", "La tua candidatura", "Purtroppo abbiamo deciso di proseguire con altri candidati."),
    ("REJECTION", "Grazie per la tua candidatura",
     "Ti ringraziamo. Dopo un’attenta valutazione abbiamo scelto di non proseguire con la tua candidatura."),
    ("REJECTION", "Esito colloquio", "La ringraziamo per il tempo dedicato, ma la posizione è stata assegnata."),
    ("REJECTION", "Candidatura", "Siamo spiacenti, non possiamo invitarla a un colloquio in questo momento."),
    ("REJECTION", "Esito selezione", "L'esito della selezione è purtroppo negativo."),
    # verification
    ("VERIFICATION", "Conferma il tuo indirizzo email", "Il codice di verifica è 482913"),
    ("VERIFICATION", "Ultimo passaggio", "Clicca sul pulsante per confermare la tua candidatura."),
    # neither
    ("OTHER", "Colloquio annullato", "Il colloquio di lunedì è stato annullato."),
    ("OTHER", "Novità dal nostro blog", "Scopri come prepararti al meglio al mondo del lavoro."),
    ("OTHER", "La tua candidatura",
     "Se il tuo profilo risulterà in linea, ti contatteremo per un colloquio."),
    ("OTHER", "Invito a colloquio", "Purtroppo la posizione non è più disponibile."),
]


@pytest.mark.parametrize("want,subject,body", MAIL)
def test_italian_mail(want, subject, body):
    assert classify(subject, body) == want


def test_line_wraps_and_typographic_apostrophes_do_not_matter():
    assert classify("Esito", "Purtroppo, dopo un’attenta\nanalisi, abbiamo\nscelto un altro candidato.") == "REJECTION"


def test_italian_codes_and_links():
    links, codes = extract("Il tuo codice di verifica è: 482913. https://a.it/conferma?t=1")
    assert codes == ["482913"] and links == ["https://a.it/conferma?t=1"]
    assert extract("Indicare il codice fiscale e il codice aziendale")[1] == []


def test_italian_job_alerts_are_bulk_mail():
    assert R._bulk_mail("InfoJobs <a@b.it>", "12 nuove offerte per Analista dati", "")
    assert not R._bulk_mail("Acme <hr@acme.it>", "Offerta di lavoro per la posizione di Analista", "")


SCAMS = [
    ("pay-to-work", "Per procedere devi pagare una quota di iscrizione di 50 euro."),
    ("pay-to-work", "È necessario versare una cauzione per ricevere il kit di lavoro."),
    ("pay-to-work", "Costo di formazione a carico del candidato."),
    ("remote-access-software", "Prima del colloquio scarica e installa AnyDesk."),
    ("chat-only-interview", "Il colloquio si svolgerà solo tramite chat su WhatsApp."),
    ("chat-only-interview", "Il colloquio si tiene su Telegram con il nostro responsabile."),
    ("fake-check", "Riceverai un assegno per acquistare le attrezzature."),
    ("money-mule", "Riceverai bonifici sul tuo conto e, trattenendo il 5%, li girerai ai clienti."),
    ("no-experience-high-pay", "Nessuna esperienza, guadagna 200 euro al giorno da casa!"),
    ("reshipping", "Dovrai ricevere pacchi a casa e rispedire pacchi all'estero."),
    ("crypto-salary", "Lo stipendio viene pagato in criptovalute."),
    ("task-scam", "Guadagni scrivendo recensioni dopo un deposito iniziale."),
    ("bank-or-id-early", "Inviaci il tuo IBAN insieme al CV."),
]


@pytest.mark.parametrize("key,text", SCAMS)
def test_italian_scam_signals(key, text):
    assert key in {s["key"] for s in S.scan(text)["signals"]}


FINE = [
    "Offriamo un corso di formazione gratuito del valore di 500 euro e buoni pasto da 8 euro.",
    "La risorsa dovrà pagare le fatture dei fornitori e versare i contributi entro le scadenze.",
    "La risorsa si occuperà di pagamenti, bonifici ai fornitori e riconciliazioni bancarie.",
    "Bonifico dello stipendio il 27 di ogni mese sul tuo conto corrente.",
    "L'azienda rimborsa la quota di iscrizione all'albo di 200 euro.",
    "Per candidarti contattaci su WhatsApp; il colloquio si terrà in sede a Roma.",
    "Colloquio in videochiamata su Teams. Disponibilità immediata, inserimento urgente.",
    "Gestione di cauzioni e depositi cauzionali nei contratti di locazione.",
    "Costi di formazione a carico dell'azienda. Welfare e assegno unico.",
    "Assistenza tecnica da remoto con TeamViewer ai clienti.",
    "Attenzione alle truffe: non chiediamo mai di versare una quota di iscrizione di 50 euro.",
    "Analista per PostePay, sistemi di pagamento in criptovalute e chiave privata/pubblica.",
    "Allegare copia del documento d'identità e codice fiscale alla domanda di concorso.",
    "Contratto a tempo indeterminato, CCNL Commercio, RAL 35.000 euro, smart working 2 giorni a settimana.",
]


@pytest.mark.parametrize("text", FINE)
def test_ordinary_italian_adverts_are_not_flagged(text):
    r = S.scan(text)
    assert r["level"] in ("clear", "low"), r["signals"]


HEAD = [""] * 4            # letterhead lines, which the prose checks skip


def test_italian_letter_duplication_knows_accents_and_logistics():
    intro = ("La mia esperienza nella gestione dei dati per le aziende è utile anche al vostro gruppo, "
             "perché non si limita alla sola analisi. ")
    errors, warnings = [], []
    C.check_duplication(HEAD + [intro + "Confermo la piena disponibilità immediata. "
                         "Ribadisco la piena disponibilità immediata."], errors, warnings)
    assert any("duplicated logistics" in e and "disponibilità" in e for e in errors), errors
    errors = []
    C.check_duplication(HEAD + [intro + "Porto metodo e risultati concreti."], errors, [])
    assert errors == []


def test_jd_echo_matches_accented_words():
    jd = "Analizzerà la qualità delle attività commerciali supportando la crescita della società cliente."
    errors = []
    C.check_jd_echo(HEAD + ["In passato ho curato la qualità delle attività commerciali supportando la crescita "
                     "della società cliente con cura."], jd, errors)
    assert errors and "qualità" in errors[0]


def test_slug_folds_accents():
    assert discover.slug("Società Città – Responsabile Qualità") == "societa-citta-responsabile-qualita"

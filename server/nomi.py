"""Filtro delle parolacce per i nomi che vedono gli altri: soprannomi e nomi dei gruppi. Le chat non passano da qui.

Le parole vietate stanno in parole_vietate.json, con la fonte e la licenza della lista da cui vengono.
Nessun filtro è perfetto: per quello che sfugge ci sono le segnalazioni.
"""

import json
import re
import unicodedata
from pathlib import Path


def leggi_parole() -> tuple[list[str], set[str]]:
    """Le parole vietate anche dentro una parola più lunga, e quelle vietate solo da sole.

    La differenza serve per i nomi innocui: "ass" sta in "class", "rapist" in "therapist", "shit" in "Yoshito".
    """
    file_parole = Path(__file__).parent / "parole_vietate.json"
    elenco = json.loads(file_parole.read_text(encoding="utf-8"))
    da_sole = set()
    for lingua in elenco["solo_parola_intera"]:
        da_sole.update(elenco["solo_parola_intera"][lingua])
    return elenco["anche_dentro_altre_parole"], da_sole


VIETATE_OVUNQUE, VIETATE_DA_SOLE = leggi_parole()

# cifre e simboli usati al posto di una lettera, come in "sh1t". Le cifre che non somigliano a niente si tolgono
TRAVESTIMENTI = str.maketrans("013457@$!", "oieastasi", "2689")


def togli_accenti(testo: str) -> str:
    """Riporta alle lettere normali anche quelle accentate o scritte con caratteri decorati."""
    lettere = ""
    for carattere in unicodedata.normalize("NFKD", testo):
        if not unicodedata.combining(carattere):
            lettere = lettere + carattere
    return lettere.lower()


def traduci_cifre(nome: str) -> str:
    """ "sh1t" diventa "shit". Un numero intero resta com'è, altrimenti "Math 455" diventerebbe "Math ass"."""
    pezzi = []
    for pezzo in nome.split():
        numero = pezzo.isdigit() and len(pezzo) > 1
        if not numero:
            pezzo = pezzo.translate(TRAVESTIMENTI)
        pezzi.append(pezzo)
    return " ".join(pezzi)


def letture(nome: str) -> list[str]:
    """I modi in cui una persona può leggere lo stesso nome: basta che in uno ci sia una parolaccia."""
    semplice = togli_accenti(nome)
    letture_base = [
        semplice,  # "dick69": le cifre separano le parole
        re.sub("[0-9]", "", semplice),  # "fu9ck": le cifre sono infilate in mezzo
        traduci_cifre(semplice),  # "sh1t": le cifre sono lettere travestite
        re.sub("(?<=[a-z0-9])[0-9](?=[a-z0-9])", "*", semplice),  # "f4ck": la cifra copre una lettera qualsiasi
    ]
    tutte = []
    for lettura in letture_base:
        tutte.append(lettura)
        # "fuuuck", "assss": una lettera ripetuta tre volte o più vale una lettera, oppure due
        tutte.append(re.sub(r"(.)\1\1+", r"\1", lettura))
        tutte.append(re.sub(r"(.)\1\1+", r"\1\1", lettura))
    return tutte


def dividi_in_parole(testo: str) -> list[str]:
    """Le parole del testo. Le lettere staccate, come "f u c k", tornano una parola sola."""
    parole = []
    staccate = ""
    for pezzo in re.findall("[a-z]+", testo):
        if len(pezzo) == 1:
            staccate = staccate + pezzo
            continue
        parole.append(staccate)
        parole.append(pezzo)
        staccate = ""
    parole.append(staccate)
    return parole


def parola_vietata(parola: str) -> bool:
    """Vale anche per il plurale con la "s"."""
    if parola in VIETATE_OVUNQUE or parola in VIETATE_DA_SOLE:
        return True
    return parola.endswith("s") and parola[:-1] in VIETATE_DA_SOLE


def contiene_vietata(parola: str) -> bool:
    for vietata in VIETATE_OVUNQUE:
        if vietata in parola:
            return True
    return False


def censura_vietata(pezzo: str) -> bool:
    """ "f*ck": ogni asterisco sta per una lettera qualsiasi.

    Sotto le quattro lettere non si guarda: "K9s" sono i cani poliziotto.
    """
    pezzo = pezzo.strip("*")
    if "*" not in pezzo or len(pezzo) < 4:
        return False
    modello = re.escape(pezzo).replace(r"\*", "[a-z]")
    for vietata in VIETATE_OVUNQUE + list(VIETATE_DA_SOLE):
        if re.fullmatch(modello, vietata):
            return True
    return False


def nome_sospetto(nome: str) -> bool:
    """Controllo più severo: le parole vietate da quattro lettere in su contano anche dentro una parola più lunga.

    Prende "bigdickenergy", ma anche cognomi veri come "Hancock": per questo si usa solo sui nomi segnalati
    e su chi ha già provato a mettere parolacce.
    """
    if not nome_adatto(nome):
        return True
    for lettura in letture(nome):
        for parola in dividi_in_parole(lettura):
            for vietata in VIETATE_DA_SOLE:
                if len(vietata) >= 4 and vietata in parola:
                    return True
    return False


def nome_adatto(nome: str) -> bool:
    for lettura in letture(nome):
        for parola in dividi_in_parole(lettura):
            if parola_vietata(parola) or contiene_vietata(parola):
                return False
        # "fu-ck" e "fu ck": si riuniscono le lettere divise. Qui la parolaccia dev'essere tutto il pezzo,
        # altrimenti "Rabbit-Chess" sarebbe vietato
        for pezzo in lettura.split() + [lettura]:
            unito = re.sub("[^a-z]", "", pezzo)
            if parola_vietata(unito) or censura_vietata(pezzo):
                return False
    return True

"""Filtro delle parolacce per i nomi che vedono gli altri: soprannomi e nomi dei gruppi. Le chat non passano da qui.

Attenzione: qui sotto ci sono le parole vietate, scritte per intero.
Nessun filtro è perfetto: per quello che sfugge ci sono le segnalazioni.
"""

import re
import unicodedata

# vietate anche dentro una parola più lunga, perché nessuna parola normale le contiene
VIETATE_OVUNQUE = [
    "asshole",
    "bitch",
    "blowjob",
    "dickhead",
    "faggot",
    "fuck",
    "hitler",
    "nigga",
    "nigger",
    "pedophile",
    "pornhub",
    "whore",
]

# vietate solo come parola intera, perché dentro altre parole sono innocue:
# "ass" sta in "class", "rapist" in "therapist", "shit" in "Yoshito", "nazi" in "Nazir", "culo" in "calculo".
# "cum" e "sex" non ci sono apposta: "Summa Cum Laude" e "Sex Ed" sono nomi normali per un gruppo di studio
VIETATE_DA_SOLE = [
    "anal",
    "ass",
    "bastard",
    "boob",
    "bullshit",
    "cabron",
    "chink",
    "cock",
    "culo",
    "cunt",
    "dick",
    "dildo",
    "fag",
    "jizz",
    "kkk",
    "kys",
    "maricon",
    "mierda",
    "milf",
    "nazi",
    "pedo",
    "pendejo",
    "penis",
    "piss",
    "porn",
    "pussy",
    "puta",
    "rape",
    "rapist",
    "retard",
    "shit",
    "shithead",
    "shitty",
    "slut",
    "spic",
    "tit",
    "tranny",
    "wanker",
]

# cifre e simboli usati al posto delle lettere, come in "sh1t"
TRAVESTIMENTI = str.maketrans("013457@$!", "oieastasi")


def togli_accenti(testo: str) -> str:
    """Riporta alle lettere normali anche quelle accentate o scritte con caratteri decorati."""
    lettere = ""
    for carattere in unicodedata.normalize("NFKD", testo):
        if not unicodedata.combining(carattere):
            lettere = lettere + carattere
    return lettere.lower()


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
    for vietata in VIETATE_OVUNQUE:
        if vietata in parola:
            return True
    return parola in VIETATE_DA_SOLE or parola.removesuffix("s") in VIETATE_DA_SOLE


def nome_adatto(nome: str) -> bool:
    semplice = togli_accenti(nome)
    # due letture: in "dick69" le cifre separano, in "sh1t" sono lettere travestite
    for lettura in [semplice, semplice.translate(TRAVESTIMENTI)]:
        for parola in dividi_in_parole(lettura):
            if parola_vietata(parola):
                return False
    return True

"""Timer e modalità di studio: Sprint, Pomodoro, Flow, Quiz Round, Teach It, Flashcard Review, Team Battle, Exam Sim.

Qui ci sono solo le regole: funzioni che leggono e cambiano il dizionario della stanza, senza rete e senza database.
Chi le chiama è stanze.py, che poi avvisa tutti. Per questo qui non si importa mai stanze.py.
"""

import time

from pydantic import BaseModel

MODALITA = "sprint|pomodoro|flow|quiz_round|teach_it|flashcard_review|team_battle|exam_sim"


# --- cose che servono anche a stanze.py ---


class Rifiuto(Exception):
    """Il server dice di no: il codice è per il sito, la frase in inglese per la persona."""

    def __init__(self, codice: str, messaggio: str):
        super().__init__(messaggio)
        self.codice = codice
        self.messaggio = messaggio


def ora_adesso() -> float:
    """Secondi dal 1970. È una funzione a parte così le prove possono spostare l'orologio in avanti."""
    return time.time()


def collegati(stanza: dict) -> list[str]:
    """Gli id di chi è collegato in questo momento, in ordine di arrivo nella stanza."""
    presenti = []
    for id_utente in stanza["persone"]:
        if id_utente in stanza["posta"]:
            presenti.append(id_utente)
    return presenti


# --- timer e modalità ---


class Impostazioni(BaseModel):
    """Le scelte fatte creando la stanza. Quelle che non servono alla modalità scelta vengono ignorate."""


def nuovo_timer() -> dict:
    return {"fase": "attesa"}


def chi_spiega(stanza: dict) -> str | None:
    """In Teach It chi sta spiegando può scrivere e condividere come un teacher."""
    return None


def timer_pubblico(stanza: dict) -> dict:
    return stanza["timer"]


def gioco_pubblico(stanza: dict) -> dict:
    return {}


def controlla_tempo(stanza: dict) -> bool:
    """Chiamata una volta al secondo: passa alla fase dopo se il tempo è scaduto. True se è cambiato qualcosa."""
    return False

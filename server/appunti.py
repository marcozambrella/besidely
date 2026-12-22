"""Assistente appunti: domande con pagina citata, mappe, schemi, flashcard e quiz.

Il file si legge dall'alto in basso: tabelle, documenti, ricerca, modello, domande, materiali, mazzi.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/api")

TABELLE = [
    """CREATE TABLE IF NOT EXISTS documenti (
        id TEXT PRIMARY KEY,
        id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        id_corso TEXT,
        titolo TEXT NOT NULL,
        pronto INTEGER NOT NULL DEFAULT 0,
        creato TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS pagine (
        id_documento TEXT NOT NULL REFERENCES documenti(id) ON DELETE CASCADE,
        numero INTEGER NOT NULL,
        testo TEXT NOT NULL,
        PRIMARY KEY (id_documento, numero)
    )""",
    # un mazzo nasce a mano oppure dalle flashcard di un documento
    """CREATE TABLE IF NOT EXISTS mazzi (
        id TEXT PRIMARY KEY,
        id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        id_corso TEXT,
        id_documento TEXT REFERENCES documenti(id) ON DELETE SET NULL,
        nome TEXT NOT NULL,
        creato TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS carte (
        id TEXT PRIMARY KEY,
        id_mazzo TEXT NOT NULL REFERENCES mazzi(id) ON DELETE CASCADE,
        fronte TEXT NOT NULL,
        retro TEXT NOT NULL,
        pagina INTEGER,
        scatola INTEGER NOT NULL DEFAULT 0,
        scade TEXT NOT NULL,
        creata TEXT NOT NULL
    )""",
]


# ---------- Mazzi e ripasso ----------

# Metodo Leitner e non SM-2: si spiega in dieci secondi e basta un numero per carta, che lo studente può vedere.
# Per esami a poche settimane la regolazione fine di SM-2 non serve.
# Il numero in posizione 3 sono i giorni di attesa della scatola 3: ogni scatola raddoppia l'attesa.
GIORNI_SCATOLA = [0, 1, 2, 4, 8, 16, 32]
ULTIMA_SCATOLA = len(GIORNI_SCATOLA) - 1


def nuova_scatola(scatola: int, voto: str) -> int:
    """La scatola in cui finisce una carta dopo il voto dello studente."""
    if voto == "again":
        # non la sapeva: si ricomincia, e la rivede oggi stesso
        return 0
    if voto == "hard":
        # resta dov'è, ma una carta nuova passa almeno a domani
        return max(scatola, 1)
    if voto == "good":
        return min(scatola + 1, ULTIMA_SCATOLA)
    # easy
    return min(scatola + 2, ULTIMA_SCATOLA)

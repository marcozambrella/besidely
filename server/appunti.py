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

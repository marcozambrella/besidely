"""Collegamento al database.

Sul computer di sviluppo usa SQLite (un file), online usa PostgreSQL su Neon.
L'SQL si scrive una volta sola, con i segnaposto "?".
"""

import os
import secrets
import sqlite3
from datetime import datetime, timezone

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

load_dotenv()

# online c'è DATABASE_URL, in locale basta il file
INDIRIZZO = os.environ.get("DATABASE_URL", "")
FILE_LOCALE = os.environ.get("FILE_DATABASE", "besidely.db")


class Database:
    """Si usa così: with Database() as db: db.esegui(...)

    Se tutto va bene salva alla fine, se c'è un errore annulla tutto.
    """

    def __enter__(self):
        if INDIRIZZO:
            self.connessione = psycopg.connect(INDIRIZZO, row_factory=dict_row)
        else:
            self.connessione = sqlite3.connect(FILE_LOCALE)
            self.connessione.row_factory = sqlite3.Row
            # SQLite controlla i collegamenti tra tabelle solo se glielo chiedi
            self.connessione.execute("PRAGMA foreign_keys = ON")
        return self

    def __exit__(self, tipo_errore, errore, traccia):
        if tipo_errore is None:
            self.connessione.commit()
        else:
            self.connessione.rollback()
        self.connessione.close()

    def esegui(self, sql: str, valori: tuple = ()):
        """Esegue un comando e restituisce il cursore."""
        if INDIRIZZO:
            sql = sql.replace("?", "%s")
        return self.connessione.execute(sql, valori)

    def leggi_uno(self, sql: str, valori: tuple = ()) -> dict | None:
        """La prima riga come dizionario, oppure None."""
        riga = self.esegui(sql, valori).fetchone()
        if riga is None:
            return None
        return dict(riga)

    def leggi_tutti(self, sql: str, valori: tuple = ()) -> list[dict]:
        """Tutte le righe, ognuna come dizionario."""
        righe = []
        for riga in self.esegui(sql, valori).fetchall():
            righe.append(dict(riga))
        return righe


def nuovo_id() -> str:
    """Un identificativo casuale, impossibile da indovinare."""
    return secrets.token_hex(8)


def adesso() -> str:
    """L'ora di adesso in UTC, come testo. In questo formato i testi si confrontano come le date."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def crea_tabelle(moduli: list) -> None:
    """Ogni modulo elenca le sue tabelle in TABELLE: qui si creano se mancano."""
    with Database() as db:
        for modulo in moduli:
            for sql in modulo.TABELLE:
                db.esegui(sql)

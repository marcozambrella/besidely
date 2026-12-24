"""Collegamento al database, e lettura dei dati che il server ha in comune con il sito.

Sul computer di sviluppo usa SQLite (un file), online usa PostgreSQL su Neon.
L'SQL si scrive una volta sola, con i segnaposto "?".
"""

import json
import os
import queue
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

load_dotenv()

# online c'è DATABASE_URL, in locale basta il file
INDIRIZZO = os.environ.get("DATABASE_URL", "")
FILE_LOCALE = os.environ.get("FILE_DATABASE", "besidely.db")

if INDIRIZZO == "" and os.environ.get("RENDER", "") == "true":
    # su Render il file locale sparisce a ogni riavvio, e con lui tutti gli account: meglio non partire
    raise RuntimeError("Manca DATABASE_URL: aggiungila alle variabili d'ambiente su Render e riavvia.")

# Le connessioni a PostgreSQL già aperte, pronte per la prossima richiesta. Aprirne una cifrata costa circa
# 9 millisecondi di processore, riusarla meno di uno, e su Render abbiamo solo un decimo di processore.
# Si riprende sempre l'ultima restituita: è quella che più facilmente è ancora viva.
CONNESSIONI_DA_TENERE = 10
connessioni_libere: queue.LifoQueue = queue.LifoQueue(CONNESSIONI_DA_TENERE)


def prendi_connessione() -> psycopg.Connection:
    """Una connessione libera, oppure una nuova."""
    while True:
        try:
            connessione = connessioni_libere.get_nowait()
        except queue.Empty:
            # con l'indirizzo "pooler" di Neon ogni operazione può finire su una sessione diversa di PostgreSQL:
            # prepare_threshold=None evita di contare su richieste preparate in quella di prima
            return psycopg.connect(INDIRIZZO, row_factory=dict_row, prepare_threshold=None, connect_timeout=15)
        # dopo 5 minuti senza richieste Neon si addormenta e chiude le connessioni: qui si scopre quali
        if e_viva(connessione):
            return connessione
        connessione.close()


def e_viva(connessione: psycopg.Connection) -> bool:
    try:
        connessione.execute("SELECT 1")
    except psycopg.OperationalError:
        return False
    return True


def restituisci_connessione(connessione: psycopg.Connection) -> None:
    if connessione.closed:
        return
    try:
        connessioni_libere.put_nowait(connessione)
    except queue.Full:
        connessione.close()


class Database:
    """Si usa così: with Database() as db: db.esegui(...)

    Se tutto va bene salva alla fine, se c'è un errore annulla tutto.
    """

    def __enter__(self):
        if INDIRIZZO:
            self.connessione = prendi_connessione()
        else:
            self.connessione = sqlite3.connect(FILE_LOCALE)
            self.connessione.row_factory = sqlite3.Row
            # SQLite controlla i collegamenti tra tabelle solo se glielo chiedi
            self.connessione.execute("PRAGMA foreign_keys = ON")
        return self

    def __exit__(self, tipo_errore, errore, traccia):
        try:
            if tipo_errore is None:
                self.connessione.commit()
            else:
                self.connessione.rollback()
        except Exception:
            # chissà in che stato è rimasta: non va riusata
            self.connessione.close()
            raise
        if INDIRIZZO:
            restituisci_connessione(self.connessione)
        else:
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


def leggi_file_del_sito(nome_file: str) -> list | dict:
    """Cosmetici, mascotte, luoghi e oggetti delle aule stanno in file letti sia dal sito sia dal server."""
    file_dati = Path(__file__).parent.parent / "web" / "src" / nome_file
    return json.loads(file_dati.read_text(encoding="utf-8"))

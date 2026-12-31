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

# online c'è DATABASE_URL, in locale basta il file. strip: Neon lo fa copiare tra virgolette, e così non funziona
INDIRIZZO = os.environ.get("DATABASE_URL", "").strip(" '\"\n")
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
            try:
                return psycopg.connect(INDIRIZZO, row_factory=dict_row, prepare_threshold=None, connect_timeout=15)
            except psycopg.ProgrammingError:
                # scritto male: il messaggio di psycopg ne contiene un pezzo, e la password finirebbe nei registri
                raise RuntimeError("DATABASE_URL è scritto male: deve cominciare con postgresql://") from None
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


# Le tabelle si creano solo se mancano: una colonna aggiunta dopo la prima messa online va scritta anche qui, così
# all'avvio arriva pure nei database già pieni. "NOT NULL" vuole un DEFAULT, che è il valore per le righe di prima.
# Mai togliere o rinominare una colonna: sparirebbero i dati di chi è già iscritto.
COLONNE_NUOVE = [
    # tabella, colonna, tipo
    ("sessioni", "secondi_certi", "INTEGER NOT NULL DEFAULT 0"),
    ("sessioni", "monete_certe", "INTEGER NOT NULL DEFAULT 0"),
    ("sessioni", "extra_certe", "INTEGER NOT NULL DEFAULT 0"),
    ("utenti", "sid", "TEXT NOT NULL DEFAULT '{}'"),
    ("posseduti", "da_vedere", "INTEGER NOT NULL DEFAULT 0"),
    ("aule", "aperta_a_mano", "INTEGER NOT NULL DEFAULT 0"),
]


def colonne_di(db: Database, tabella: str) -> list[str]:
    """I nomi delle colonne nel database di adesso. Nessuno se la tabella non c'è."""
    if INDIRIZZO:
        sql = """SELECT column_name AS nome FROM information_schema.columns
                 WHERE table_schema = current_schema() AND table_name = ?"""
    else:
        sql = "SELECT name AS nome FROM pragma_table_info(?)"
    nomi = []
    for riga in db.leggi_tutti(sql, (tabella,)):
        nomi.append(riga["nome"])
    return nomi


def crea_tabelle(moduli: list) -> None:
    """Ogni modulo elenca le sue tabelle in TABELLE: qui si creano se mancano, con le loro colonne nuove."""
    with Database() as db:
        for modulo in moduli:
            for sql in modulo.TABELLE:
                db.esegui(sql)
        for tabella, colonna, tipo in COLONNE_NUOVE:
            gia_presenti = colonne_di(db, tabella)
            if len(gia_presenti) > 0 and colonna not in gia_presenti:
                db.esegui(f"ALTER TABLE {tabella} ADD COLUMN {colonna} {tipo}")


def leggi_file_del_sito(nome_file: str) -> list | dict:
    """Cosmetici, mascotte, luoghi e oggetti delle aule stanno in file letti sia dal sito sia dal server."""
    file_dati = Path(__file__).parent.parent / "web" / "src" / nome_file
    return json.loads(file_dati.read_text(encoding="utf-8"))

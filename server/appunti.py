"""Assistente appunti: domande con pagina citata, mappe, schemi, flashcard e quiz.

Il file si legge dall'alto in basso: tabelle, testo, ricerca, documenti, mazzi.
"""

import re
import unicodedata
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from rank_bm25 import BM25Plus

from database import Database, adesso, nuovo_id
from utenti import errore, utente_corrente

router = APIRouter(prefix="/api")

MASSIMO_DOCUMENTI = 20
MASSIMO_PAGINE = 60
# un libro di testo fitto arriva a circa 5.000 caratteri per pagina
MASSIMO_CARATTERI = 300_000
PAROLE_PER_PEZZO = 180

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
    # le pagine divise in pezzi: il vettore si calcola solo quando serve
    """CREATE TABLE IF NOT EXISTS pezzi (
        id_documento TEXT NOT NULL REFERENCES documenti(id) ON DELETE CASCADE,
        posizione INTEGER NOT NULL,
        pagina INTEGER NOT NULL,
        testo TEXT NOT NULL,
        vettore BYTEA,
        PRIMARY KEY (id_documento, posizione)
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


# ---------- Testo: pulizia e divisione in pezzi ----------


def pulisci_testo(testo: str) -> str:
    """Toglie i caratteri invisibili: disturbano la ricerca e possono nascondere ordini per il modello."""
    puliti = []
    for carattere in testo:
        # le categorie che iniziano per C sono i caratteri di controllo, invisibili o senza significato
        invisibile = unicodedata.category(carattere).startswith("C")
        if carattere in "\n\t" or not invisibile:
            puliti.append(carattere)
    return "".join(puliti).strip()


def dividi_in_frasi(testo: str) -> list[str]:
    """Taglia dopo un punto, un punto esclamativo o una domanda seguiti da uno spazio."""
    return re.split(r"(?<=[.!?])\s+", testo)


def dividi_in_blocchi(testo: str) -> list[str]:
    """Un blocco è un paragrafo. Se è troppo lungo diventa più frasi, e una frase infinita si taglia a parole."""
    blocchi = []
    for paragrafo in re.split(r"\n\s*\n", testo):
        if len(paragrafo.split()) <= PAROLE_PER_PEZZO:
            blocchi.append(paragrafo.strip())
            continue
        for frase in dividi_in_frasi(paragrafo):
            parole = frase.split()
            for inizio in range(0, len(parole), PAROLE_PER_PEZZO):
                blocchi.append(" ".join(parole[inizio : inizio + PAROLE_PER_PEZZO]))
    return blocchi


def dividi_in_pezzi(pagine: list[dict]) -> list[dict]:
    """Unisce i blocchi vicini in pezzi di circa 180 parole.

    Un pezzo non passa mai da una pagina all'altra: così sappiamo sempre quale pagina citare.
    """
    pezzi = []
    for pagina in pagine:
        testo = ""
        for blocco in dividi_in_blocchi(pagina["testo"]):
            parole = len(testo.split()) + len(blocco.split())
            if testo and parole > PAROLE_PER_PEZZO:
                pezzi.append({"pagina": pagina["numero"], "testo": testo, "vettore": None})
                testo = ""
            testo = (testo + "\n" + blocco).strip()
        if testo:
            pezzi.append({"pagina": pagina["numero"], "testo": testo, "vettore": None})
    return pezzi


# ---------- Ricerca: per parole e per significato ----------


def parole_di(testo: str) -> list[str]:
    """Le parole in minuscolo, senza la "s" finale: così "cells" trova anche "cell"."""
    # riunisce le parole spezzate a fine riga
    testo = re.sub(r"-\s*\n\s*", "", testo)
    # NFKC trasforma i caratteri speciali dei PDF in lettere normali: "ﬁ", che è un carattere solo, diventa "fi"
    testo = unicodedata.normalize("NFKC", testo).lower()
    parole = []
    for parola in re.findall(r"\w+", testo):
        if len(parola) > 3:
            parola = parola.removesuffix("s")
        parole.append(parola)
    return parole


def classifica(punteggi: np.ndarray) -> list[int]:
    """Le posizioni dei pezzi, da quello con il punteggio più alto al più basso."""
    return np.argsort(-punteggi, kind="stable").tolist()


def cerca_per_parole(pezzi: list[dict], domanda: str) -> list[int]:
    """BM25: vale di più chi contiene le parole della domanda, soprattutto quelle rare nel documento."""
    parole_dei_pezzi = []
    for pezzo in pezzi:
        parole_dei_pezzi.append(parole_di(pezzo["testo"]))
    return classifica(BM25Plus(parole_dei_pezzi).get_scores(parole_di(domanda)))


def cerca_per_significato(pezzi: list[dict], vettore_domanda: np.ndarray) -> list[int]:
    """Vettori vicini vogliono dire frasi con un significato simile, anche con parole diverse."""
    vettori = []
    for pezzo in pezzi:
        vettori.append(pezzo["vettore"])
    return classifica(np.array(vettori) @ vettore_domanda)


def unisci_classifiche(classifiche: list[list[int]]) -> list[int]:
    """Reciprocal rank fusion: in ogni classifica un pezzo prende 1 / (60 + posto), e i punti si sommano.

    Conta solo il posto, perché i punteggi delle due ricerche hanno scale diverse e non si possono sommare.
    """
    punti = np.zeros(len(classifiche[0]))
    for posizioni in classifiche:
        for posto, posizione in enumerate(posizioni):
            punti[posizione] += 1 / (60 + posto)
    return classifica(punti)


def cerca(pezzi: list[dict], domanda: str, quanti: int, vettore_domanda: np.ndarray | None = None) -> list[dict]:
    """I pezzi più utili per la domanda. Senza vettore cerca solo per parole."""
    if not pezzi:
        return []
    posizioni = cerca_per_parole(pezzi, domanda)
    if vettore_domanda is not None:
        posizioni = unisci_classifiche([posizioni, cerca_per_significato(pezzi, vettore_domanda)])
    trovati = []
    for posizione in posizioni[:quanti]:
        trovati.append(pezzi[posizione])
    return trovati


# ---------- Documenti ----------


class NuovoDocumento(BaseModel):
    titolo: str = Field(min_length=1, max_length=120)
    id_corso: str | None = Field(default=None, max_length=40)


class Pagina(BaseModel):
    testo: str = Field(max_length=20_000)


def documento_di(db: Database, id_documento: str, utente: dict) -> dict:
    """Il documento, se è di questo utente. Quello di un altro risponde come se non esistesse."""
    documento = db.leggi_uno("SELECT * FROM documenti WHERE id = ? AND id_utente = ?", (id_documento, utente["id"]))
    if documento is None:
        raise errore(404, "documento_non_trovato", "We couldn't find this document.")
    return documento


def leggi_pagine(db: Database, id_documento: str) -> list[dict]:
    return db.leggi_tutti("SELECT numero, testo FROM pagine WHERE id_documento = ? ORDER BY numero", (id_documento,))


@router.get("/documenti")
def lista_documenti(utente: dict = Depends(utente_corrente)) -> list[dict]:
    with Database() as db:
        documenti = db.leggi_tutti(
            """SELECT documenti.id, documenti.titolo, documenti.id_corso, documenti.pronto, documenti.creato,
                      COUNT(pagine.numero) AS pagine
               FROM documenti LEFT JOIN pagine ON pagine.id_documento = documenti.id
               WHERE documenti.id_utente = ?
               GROUP BY documenti.id
               ORDER BY documenti.creato DESC, documenti.titolo""",
            (utente["id"],),
        )
    for documento in documenti:
        documento["pronto"] = bool(documento["pronto"])
    return documenti


@router.post("/documenti")
def crea_documento(dati: NuovoDocumento, utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        conto = db.leggi_uno("SELECT COUNT(*) AS quanti FROM documenti WHERE id_utente = ?", (utente["id"],))
        if conto["quanti"] >= MASSIMO_DOCUMENTI:
            raise errore(409, "troppi_documenti", "You can keep up to 20 documents. Delete one to add another.")
        id_documento = nuovo_id()
        db.esegui(
            "INSERT INTO documenti (id, id_utente, id_corso, titolo, creato) VALUES (?, ?, ?, ?, ?)",
            (id_documento, utente["id"], dati.id_corso, dati.titolo, adesso()),
        )
    return {"id": id_documento}


@router.put("/documenti/{id_documento}/pagine/{numero}")
def salva_pagina(id_documento: str, numero: int, dati: Pagina, utente: dict = Depends(utente_corrente)) -> dict:
    """Il PDF resta nel browser: il sito manda il testo, una pagina alla volta."""
    if numero < 1 or numero > MASSIMO_PAGINE:
        raise errore(400, "troppe_pagine", "Documents can have up to 60 pages. Pick the chapter you need.")
    with Database() as db:
        documento = documento_di(db, id_documento, utente)
        if documento["pronto"]:
            raise errore(409, "documento_chiuso", "This document is already saved. Upload it again to change it.")
        # se la rete cade a metà il sito rimanda la pagina: quella nuova prende il posto della vecchia
        db.esegui(
            """INSERT INTO pagine (id_documento, numero, testo) VALUES (?, ?, ?)
               ON CONFLICT (id_documento, numero) DO UPDATE SET testo = excluded.testo""",
            (id_documento, numero, pulisci_testo(dati.testo)),
        )
    return {"ok": True}


@router.post("/documenti/{id_documento}/pronto")
def documento_pronto(id_documento: str, utente: dict = Depends(utente_corrente)) -> dict:
    """Arrivate tutte le pagine, il testo si divide in pezzi. Qui l'AI non serve ancora."""
    with Database() as db:
        documento = documento_di(db, id_documento, utente)
        pagine = leggi_pagine(db, id_documento)
        caratteri = 0
        for pagina in pagine:
            caratteri += len(pagina["testo"])
        if caratteri == 0:
            raise errore(400, "documento_vuoto", "We couldn't find any text in this document.")
        if caratteri > MASSIMO_CARATTERI:
            raise errore(400, "documento_lungo", "This document has too much text. Try a shorter chapter.")

        if not documento["pronto"]:
            for posizione, pezzo in enumerate(dividi_in_pezzi(pagine)):
                db.esegui(
                    "INSERT INTO pezzi (id_documento, posizione, pagina, testo) VALUES (?, ?, ?, ?)",
                    (id_documento, posizione, pezzo["pagina"], pezzo["testo"]),
                )
            db.esegui("UPDATE documenti SET pronto = 1 WHERE id = ?", (id_documento,))
    return {"id": id_documento, "pagine": len(pagine)}


@router.delete("/documenti/{id_documento}")
def cancella_documento(id_documento: str, utente: dict = Depends(utente_corrente)) -> dict:
    """Con il documento spariscono pagine e pezzi. I mazzi restano: lo studente li sta ripassando."""
    with Database() as db:
        documento_di(db, id_documento, utente)
        db.esegui("DELETE FROM documenti WHERE id = ?", (id_documento,))
    return {"ok": True}


# ---------- Mazzi e ripasso ----------

# Metodo Leitner e non SM-2: si spiega in dieci secondi e basta un numero per carta, che lo studente può vedere.
# Per esami a poche settimane la regolazione fine di SM-2 non serve.
# Il numero in posizione 3 sono i giorni di attesa della scatola 3: ogni scatola raddoppia l'attesa.
GIORNI_SCATOLA = [0, 1, 2, 4, 8, 16, 32]
ULTIMA_SCATOLA = len(GIORNI_SCATOLA) - 1

# si usa quando il fuso salvato non esiste
FUSO_DI_RISERVA = "America/New_York"


class NuovoMazzo(BaseModel):
    nome: str = Field(min_length=1, max_length=80)
    id_corso: str | None = Field(default=None, max_length=40)


class NuovaCarta(BaseModel):
    fronte: str = Field(min_length=1, max_length=500)
    retro: str = Field(min_length=1, max_length=2000)


class Voto(BaseModel):
    voto: str = Field(pattern="^(again|hard|good|easy)$")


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


def oggi_dello_studente(utente: dict) -> date:
    """Il giorno nel fuso dello studente: alle 9 di sera a Los Angeles in UTC è già domani."""
    try:
        fuso = ZoneInfo(utente["fuso"])
    except (KeyError, ValueError):
        # fuso sconosciuto (KeyError) o scritto male (ValueError)
        fuso = ZoneInfo(FUSO_DI_RISERVA)
    return datetime.now(fuso).date()


def mazzo_di(db: Database, id_mazzo: str, utente: dict) -> dict:
    """Il mazzo, se è di questo utente. Quello di un altro risponde come se non esistesse."""
    mazzo = db.leggi_uno("SELECT * FROM mazzi WHERE id = ? AND id_utente = ?", (id_mazzo, utente["id"]))
    if mazzo is None:
        raise errore(404, "mazzo_non_trovato", "We couldn't find this deck.")
    return mazzo


def carta_di(db: Database, id_carta: str, utente: dict) -> dict:
    """La carta, se sta in un mazzo di questo utente."""
    carta = db.leggi_uno(
        """SELECT carte.* FROM carte JOIN mazzi ON mazzi.id = carte.id_mazzo
           WHERE carte.id = ? AND mazzi.id_utente = ?""",
        (id_carta, utente["id"]),
    )
    if carta is None:
        raise errore(404, "carta_non_trovata", "We couldn't find this card.")
    return carta


def aggiungi_carta(db: Database, id_mazzo: str, fronte: str, retro: str, pagina: int | None, oggi: date) -> str:
    """Una carta nuova sta nella scatola 0 e scade oggi. La pagina c'è solo se viene da un documento."""
    id_carta = nuovo_id()
    db.esegui(
        """INSERT INTO carte (id, id_mazzo, fronte, retro, pagina, scatola, scade, creata)
           VALUES (?, ?, ?, ?, ?, 0, ?, ?)""",
        (id_carta, id_mazzo, fronte, retro, pagina, oggi.isoformat(), adesso()),
    )
    return id_carta


@router.get("/mazzi")
def lista_mazzi(utente: dict = Depends(utente_corrente)) -> list[dict]:
    oggi = oggi_dello_studente(utente).isoformat()
    with Database() as db:
        # LEFT JOIN: così compaiono anche i mazzi ancora vuoti
        return db.leggi_tutti(
            """SELECT mazzi.id, mazzi.nome, mazzi.id_corso, mazzi.id_documento,
                      COUNT(carte.id) AS carte,
                      COUNT(CASE WHEN carte.scade <= ? THEN 1 END) AS da_ripassare
               FROM mazzi LEFT JOIN carte ON carte.id_mazzo = mazzi.id
               WHERE mazzi.id_utente = ?
               GROUP BY mazzi.id
               ORDER BY mazzi.creato DESC, mazzi.nome""",
            (oggi, utente["id"]),
        )


@router.post("/mazzi")
def crea_mazzo(dati: NuovoMazzo, utente: dict = Depends(utente_corrente)) -> dict:
    id_mazzo = nuovo_id()
    with Database() as db:
        db.esegui(
            "INSERT INTO mazzi (id, id_utente, id_corso, nome, creato) VALUES (?, ?, ?, ?, ?)",
            (id_mazzo, utente["id"], dati.id_corso, dati.nome, adesso()),
        )
    return {"id": id_mazzo}


@router.get("/mazzi/{id_mazzo}")
def leggi_mazzo(id_mazzo: str, utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        mazzo = mazzo_di(db, id_mazzo, utente)
        carte = db.leggi_tutti(
            """SELECT id, fronte, retro, pagina, scatola, scade FROM carte
               WHERE id_mazzo = ? ORDER BY creata, pagina""",
            (id_mazzo,),
        )
    return {
        "id": mazzo["id"],
        "nome": mazzo["nome"],
        "id_corso": mazzo["id_corso"],
        "id_documento": mazzo["id_documento"],
        "carte": carte,
    }


@router.delete("/mazzi/{id_mazzo}")
def cancella_mazzo(id_mazzo: str, utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        mazzo_di(db, id_mazzo, utente)
        # le sue carte le cancella il database (ON DELETE CASCADE)
        db.esegui("DELETE FROM mazzi WHERE id = ?", (id_mazzo,))
    return {"ok": True}


@router.post("/mazzi/{id_mazzo}/carte")
def crea_carta(id_mazzo: str, dati: NuovaCarta, utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        mazzo_di(db, id_mazzo, utente)
        id_carta = aggiungi_carta(db, id_mazzo, dati.fronte, dati.retro, None, oggi_dello_studente(utente))
    return {"id": id_carta}


@router.delete("/carte/{id_carta}")
def cancella_carta(id_carta: str, utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        carta_di(db, id_carta, utente)
        db.esegui("DELETE FROM carte WHERE id = ?", (id_carta,))
    return {"ok": True}


@router.get("/ripasso")
def ripasso(id_mazzo: str = "", utente: dict = Depends(utente_corrente)) -> dict:
    """Le carte da rivedere oggi, le più in ritardo per prime. Senza id_mazzo le prende da tutti i mazzi."""
    oggi = oggi_dello_studente(utente).isoformat()
    sql = """SELECT carte.id, carte.fronte, carte.retro, carte.pagina, carte.scatola,
                    mazzi.id AS id_mazzo, mazzi.nome AS nome_mazzo
             FROM carte JOIN mazzi ON mazzi.id = carte.id_mazzo
             WHERE mazzi.id_utente = ? AND carte.scade <= ?"""
    valori = (utente["id"], oggi)
    with Database() as db:
        if id_mazzo != "":
            mazzo_di(db, id_mazzo, utente)
            sql = sql + " AND mazzi.id = ?"
            valori = (utente["id"], oggi, id_mazzo)
        carte = db.leggi_tutti(sql + " ORDER BY carte.scade, carte.creata, carte.pagina", valori)
    return {"carte": carte}


@router.post("/carte/{id_carta}/voto")
def vota_carta(id_carta: str, dati: Voto, utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        carta = carta_di(db, id_carta, utente)
        oggi = oggi_dello_studente(utente)
        if carta["scade"] > oggi.isoformat():
            # un doppio clic manda due voti: il secondo trova la carta già spostata e non deve contare
            raise errore(409, "carta_non_in_scadenza", "You already reviewed this card. It will come back later.")
        scatola = nuova_scatola(carta["scatola"], dati.voto)
        giorni = GIORNI_SCATOLA[scatola]
        # si conta da oggi, non dalla vecchia scadenza: chi è in ritardo riparte da adesso
        scade = (oggi + timedelta(days=giorni)).isoformat()
        db.esegui("UPDATE carte SET scatola = ?, scade = ? WHERE id = ?", (scatola, scade, id_carta))
    return {"scatola": scatola, "scade": scade, "giorni": giorni}

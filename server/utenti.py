"""Account: iscrizione, accesso e riconoscimento di chi fa la richiesta."""

import hashlib
import hmac
import secrets
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from database import Database, adesso, nuovo_id

router = APIRouter(prefix="/api")

ETA_MINIMA = 16
GIORNI_ACCESSO = 30

TABELLE = [
    """CREATE TABLE IF NOT EXISTS utenti (
        id TEXT PRIMARY KEY,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        soprannome TEXT NOT NULL,
        nascita TEXT NOT NULL,
        livello TEXT NOT NULL,
        anno TEXT NOT NULL,
        fuso TEXT NOT NULL,
        codice_amico TEXT UNIQUE NOT NULL,
        visibile INTEGER NOT NULL DEFAULT 1,
        monete INTEGER NOT NULL DEFAULT 0,
        creato TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS accessi (
        impronta TEXT PRIMARY KEY,
        id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        scade TEXT NOT NULL
    )""",
]


class Iscrizione(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    password: str = Field(min_length=8, max_length=200)
    soprannome: str = Field(min_length=2, max_length=24)
    nascita: date
    livello: str = Field(pattern="^(high_school|college)$")
    anno: str = Field(pattern="^(freshman|sophomore|junior|senior|graduate)$")
    fuso: str = Field(default="America/New_York", max_length=60)


class Credenziali(BaseModel):
    email: str
    password: str


def errore(stato: int, codice: str, messaggio: str) -> HTTPException:
    """Tutti gli errori dell'app hanno questa forma: un codice per il sito e una frase per la persona."""
    return HTTPException(stato, {"codice": codice, "messaggio": messaggio})


def anni_compiuti(nascita: date) -> int:
    oggi = date.today()
    anni = oggi.year - nascita.year
    if (oggi.month, oggi.day) < (nascita.month, nascita.day):
        # il compleanno di quest'anno deve ancora arrivare
        anni = anni - 1
    return anni


def cifra_password(password: str, sale: str) -> str:
    """scrypt è lento apposta: rende difficile provare tante password."""
    chiave = hashlib.scrypt(password.encode(), salt=bytes.fromhex(sale), n=2**14, r=8, p=1)
    return sale + "$" + chiave.hex()


def password_giusta(password: str, salvata: str) -> bool:
    sale = salvata.split("$")[0]
    return hmac.compare_digest(cifra_password(password, sale), salvata)


def impronta_token(token: str) -> str:
    """Nel database va solo l'impronta: chi lo legge non può entrare al posto di un altro."""
    return hashlib.sha256(token.encode()).hexdigest()


def crea_accesso(db: Database, id_utente: str) -> str:
    token = secrets.token_urlsafe(32)
    scade = datetime.now(timezone.utc) + timedelta(days=GIORNI_ACCESSO)
    db.esegui(
        "INSERT INTO accessi (impronta, id_utente, scade) VALUES (?, ?, ?)",
        (impronta_token(token), id_utente, scade.isoformat(timespec="seconds")),
    )
    return token


def utente_da_token(token: str) -> dict | None:
    """Serve anche alle stanze, che ricevono il token nel primo messaggio."""
    with Database() as db:
        return db.leggi_uno(
            """SELECT utenti.* FROM utenti JOIN accessi ON accessi.id_utente = utenti.id
               WHERE accessi.impronta = ? AND accessi.scade > ?""",
            (impronta_token(token), adesso()),
        )


def utente_corrente(authorization: str = Header(default="")) -> dict:
    """Da usare nelle rotte che vogliono un utente: utente: dict = Depends(utente_corrente)"""
    token = authorization.removeprefix("Bearer ")
    utente = utente_da_token(token)
    if utente is None:
        raise errore(401, "accesso_scaduto", "Please log in again.")
    return utente


def scheda_utente(utente: dict) -> dict:
    """I dati che il sito può vedere: mai la password."""
    return {
        "id": utente["id"],
        "email": utente["email"],
        "soprannome": utente["soprannome"],
        "livello": utente["livello"],
        "anno": utente["anno"],
        "fuso": utente["fuso"],
        "codice_amico": utente["codice_amico"],
        "visibile": bool(utente["visibile"]),
        "monete": utente["monete"],
    }


@router.post("/registrati")
def registrati(dati: Iscrizione) -> dict:
    if anni_compiuti(dati.nascita) < ETA_MINIMA:
        raise errore(403, "eta_minima", "You must be 16 or older to use Besidely.")

    email = dati.email.strip().lower()
    with Database() as db:
        esistente = db.leggi_uno("SELECT id FROM utenti WHERE email = ?", (email,))
        if esistente is not None:
            raise errore(409, "email_usata", "This email already has an account. Try logging in.")

        id_utente = nuovo_id()
        password = cifra_password(dati.password, secrets.token_hex(16))
        codice_amico = secrets.token_hex(4).upper()
        db.esegui(
            """INSERT INTO utenti
               (id, email, password, soprannome, nascita, livello, anno, fuso, codice_amico, creato)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                id_utente,
                email,
                password,
                dati.soprannome,
                dati.nascita.isoformat(),
                dati.livello,
                dati.anno,
                dati.fuso,
                codice_amico,
                adesso(),
            ),
        )
        token = crea_accesso(db, id_utente)
        utente = db.leggi_uno("SELECT * FROM utenti WHERE id = ?", (id_utente,))
    return {"token": token, "utente": scheda_utente(utente)}


@router.post("/accedi")
def accedi(dati: Credenziali) -> dict:
    with Database() as db:
        utente = db.leggi_uno("SELECT * FROM utenti WHERE email = ?", (dati.email.strip().lower(),))
        # stessa frase nei due casi: non si deve capire quali email sono iscritte
        if utente is None or not password_giusta(dati.password, utente["password"]):
            raise errore(401, "credenziali", "Wrong email or password.")
        token = crea_accesso(db, utente["id"])
    return {"token": token, "utente": scheda_utente(utente)}


@router.post("/esci")
def esci(authorization: str = Header(default="")) -> dict:
    token = authorization.removeprefix("Bearer ")
    with Database() as db:
        db.esegui("DELETE FROM accessi WHERE impronta = ?", (impronta_token(token),))
    return {"ok": True}


@router.get("/io")
def io(utente: dict = Depends(utente_corrente)) -> dict:
    return scheda_utente(utente)

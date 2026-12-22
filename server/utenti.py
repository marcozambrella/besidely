"""Account: iscrizione, accesso e riconoscimento di chi fa la richiesta."""

import hashlib
import hmac
import json
import secrets
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field

from database import Database, adesso, nuovo_id
from limiti import errore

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
        obiettivo_minuti INTEGER NOT NULL DEFAULT 30,
        avatar TEXT NOT NULL DEFAULT '{}',
        banner TEXT NOT NULL DEFAULT '',
        preferenze TEXT NOT NULL DEFAULT '{}',
        monete INTEGER NOT NULL DEFAULT 0,
        protezioni INTEGER NOT NULL DEFAULT 0,
        pescate_senza_raro INTEGER NOT NULL DEFAULT 0,
        giorno_pesca_gratis TEXT NOT NULL DEFAULT '',
        ultimo_segno TEXT NOT NULL DEFAULT '',
        creato TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS accessi (
        impronta TEXT PRIMARY KEY,
        id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        scade TEXT NOT NULL
    )""",
    # solo gli oggetti comprati o pescati: quelli gratis del catalogo sono di tutti
    """CREATE TABLE IF NOT EXISTS posseduti (
        id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        id_oggetto TEXT NOT NULL,
        avuto TEXT NOT NULL,
        PRIMARY KEY (id_utente, id_oggetto)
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


# --- Monete e oggetti ---
# Tutte le funzioni di questa parte si usano dentro un "with Database() as db".


def blocca_utente(db: Database, id_utente: str) -> dict:
    """Mette in fila le richieste della stessa persona e restituisce i suoi dati freschi.

    Va chiamata per prima quando si leggono dati per poi cambiarli. La scrittura finta fa aspettare qui
    un'altra richiesta uguale finché la prima non ha finito: così le monete non si spendono due volte.
    """
    db.esegui("UPDATE utenti SET monete = monete WHERE id = ?", (id_utente,))
    return db.leggi_uno("SELECT * FROM utenti WHERE id = ?", (id_utente,))


def aggiungi_monete(db: Database, id_utente: str, quante: int) -> None:
    db.esegui("UPDATE utenti SET monete = monete + ? WHERE id = ?", (quante, id_utente))


def togli_monete(db: Database, id_utente: str, quante: int) -> None:
    """Il controllo sta dentro lo stesso comando che toglie: il conto non può andare sotto zero."""
    comando = db.esegui(
        "UPDATE utenti SET monete = monete - ? WHERE id = ? AND monete >= ?",
        (quante, id_utente, quante),
    )
    if comando.rowcount == 0:
        raise errore(409, "monete_insufficienti", "You don't have enough coins yet. Study a little more!")


def leggi_catalogo() -> list[dict]:
    """I cosmetici stanno in un solo file, letto sia dal sito sia dal server."""
    file_catalogo = Path(__file__).parent.parent / "web" / "src" / "catalogo.json"
    return json.loads(file_catalogo.read_text(encoding="utf-8"))


CATALOGO = leggi_catalogo()


def trova_oggetto(id_oggetto: str) -> dict | None:
    for oggetto in CATALOGO:
        if oggetto["id"] == id_oggetto:
            return oggetto
    return None


def oggetti_posseduti(db: Database, id_utente: str) -> list[str]:
    """Gli id di tutto quello che la persona può indossare: gli oggetti gratis e i suoi."""
    posseduti = []
    for oggetto in CATALOGO:
        if oggetto["gratis"]:
            posseduti.append(oggetto["id"])
    for riga in db.leggi_tutti("SELECT id_oggetto FROM posseduti WHERE id_utente = ?", (id_utente,)):
        posseduti.append(riga["id_oggetto"])
    return posseduti


# --- Iscrizione e accesso ---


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

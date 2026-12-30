"""Account e amici: iscrizione, accesso, profilo, cosmetici posseduti, corsi, richieste di amicizia e blocchi."""

import hashlib
import hmac
import json
import secrets
from calendar import isleap
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from typing import Annotated
from zoneinfo import available_timezones

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request
from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from aule import cambia_fuso, cancella_aula_di, cancella_aule_con, cancella_aule_insieme
from database import Database, adesso, leggi_file_del_sito, nuovo_id
from foto import controlla_foto
from limiti import cancella_vecchi, codice_giudici_giusto, conta_richiesta, controlla_iscrizione, errore, impronta_rete
from nomi import nome_adatto, nome_sospetto
from posta import INDIRIZZO_SITO, posta_accesa, spedisci

router = APIRouter(prefix="/api")

ETA_MINIMA = 16
GIORNI_ACCESSO = 30

# password sbagliate negli ultimi 15 minuti, prima di dover aspettare
MINUTI_DI_ATTESA = 15
TENTATIVI_PER_PERSONA = 5  # stessa email dalla stessa rete
TENTATIVI_PER_RETE = 50  # tante email dalla stessa rete: alto, perché una scuola intera ha una rete sola
TENTATIVI_PER_EMAIL = 50  # stessa email da tante reti

# password dimenticata: quanto vale il collegamento, e quanti se ne possono chiedere al giorno
MINUTI_COLLEGAMENTO = 30
COLLEGAMENTI_PER_EMAIL = 3
COLLEGAMENTI_PER_RETE = 20

CORSI_MASSIMI = 20
LUNGHEZZA_PREFERENZE = 4000
LUNGHEZZA_BANNER = 400_000  # caratteri: circa 300 KB di immagine
BANNER_CARICATO = "caricato"
SECONDI_TRA_SEGNI = 60

SOPRANNOME = r"^\S.*\S$"  # almeno due caratteri, senza spazi all'inizio e alla fine
LIVELLI = "^(high_school|college)$"
ANNI = "^(freshman|sophomore|junior|senior|graduate)$"
VOCE_AVATAR = "^[#a-zA-Z0-9_]{1,40}$"
Cursore = Annotated[int, Field(ge=-100, le=100, strict=True)]
POSTI_AVATAR = ["corpo", "testa", "viso", "mano", "schiena"]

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
        obiettivo_minuti INTEGER NOT NULL DEFAULT 30,
        avatar TEXT NOT NULL DEFAULT '{}',
        sid TEXT NOT NULL DEFAULT '{}',
        banner TEXT NOT NULL DEFAULT '',
        preferenze TEXT NOT NULL DEFAULT '{}',
        monete INTEGER NOT NULL DEFAULT 0,
        obiettivi_giorni TEXT NOT NULL DEFAULT '{}',
        pescate_senza_raro INTEGER NOT NULL DEFAULT 0,
        giorno_pesca_gratis TEXT NOT NULL DEFAULT '',
        ultimo_segno TEXT NOT NULL DEFAULT '',
        nomi_vietati INTEGER NOT NULL DEFAULT 0,
        giudice INTEGER NOT NULL DEFAULT 0,
        creato TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS accessi (
        impronta TEXT PRIMARY KEY,
        id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        scade TEXT NOT NULL
    )""",
    # le password sbagliate di recente, per fermare chi prova a indovinare
    """CREATE TABLE IF NOT EXISTS tentativi_accesso (
        email TEXT NOT NULL,
        rete TEXT NOT NULL,
        quando TEXT NOT NULL
    )""",
    # i collegamenti spediti a chi ha dimenticato la password. Anche qui si salva solo l'impronta
    """CREATE TABLE IF NOT EXISTS password_dimenticate (
        impronta TEXT PRIMARY KEY,
        id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        scade TEXT NOT NULL
    )""",
    # solo gli oggetti comprati, pescati o vinti con la streak: quelli gratis del catalogo sono di tutti.
    # "da_vedere": un premio della streak che il sito non ha ancora annunciato
    """CREATE TABLE IF NOT EXISTS posseduti (
        id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        id_oggetto TEXT NOT NULL,
        avuto TEXT NOT NULL,
        da_vedere INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (id_utente, id_oggetto)
    )""",
    # l'immagine caricata dalla persona sta a parte: è pesante e serve solo quando si guarda un profilo
    """CREATE TABLE IF NOT EXISTS banner_caricati (
        id_utente TEXT PRIMARY KEY REFERENCES utenti(id) ON DELETE CASCADE,
        immagine TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS corsi (
        id TEXT PRIMARY KEY,
        id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        nome TEXT NOT NULL,
        materia TEXT NOT NULL,
        tipo TEXT NOT NULL,
        data_esame TEXT,
        creato TEXT NOT NULL
    )""",
    # una riga sola per ogni coppia: "primo" è sempre l'id che viene prima in ordine alfabetico.
    # stato: richiesta | amici. "obiettivi_giorni" serve alla streak, che calcola progressi.py. Le due colonne dopo
    # sono la proposta di cambiarlo, che aspetta il sì dell'altra persona
    """CREATE TABLE IF NOT EXISTS amicizie (
        primo TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        secondo TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        stato TEXT NOT NULL,
        chiesta_da TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        creata TEXT NOT NULL,
        obiettivi_giorni TEXT NOT NULL DEFAULT '{}',
        giorni_proposti INTEGER NOT NULL DEFAULT 0,
        proposti_da TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (primo, secondo)
    )""",
    # un gruppo studia sempre con le stesse persone e ha una streak sua, che calcola progressi.py.
    # "codice" serve a chiedere di entrare. "foto" cambia a ogni foto nuova: così il sito sa quando riscaricarla.
    # "luogo" è vuoto finché nessuno lo sceglie, "mese_luogo" è il mese dell'ultimo cambio pagato
    """CREATE TABLE IF NOT EXISTS gruppi (
        id TEXT PRIMARY KEY,
        nome TEXT NOT NULL,
        codice TEXT UNIQUE NOT NULL,
        mascotte TEXT NOT NULL,
        luogo TEXT NOT NULL DEFAULT '',
        mese_luogo TEXT NOT NULL DEFAULT '',
        foto TEXT NOT NULL DEFAULT '',
        creatore TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        creato TEXT NOT NULL,
        obiettivi_giorni TEXT NOT NULL DEFAULT '{}'
    )""",
    """CREATE TABLE IF NOT EXISTS foto_gruppi (
        id_gruppo TEXT PRIMARY KEY REFERENCES gruppi(id) ON DELETE CASCADE,
        immagine TEXT NOT NULL
    )""",
    # stato: invitato | richiesta | membro. "amministratore_dal" è vuoto per chi non è amministratore:
    # il creatore lo è dall'inizio. Le due date decidono a chi passa il gruppo quando il creatore esce
    """CREATE TABLE IF NOT EXISTS membri_gruppo (
        id_gruppo TEXT NOT NULL REFERENCES gruppi(id) ON DELETE CASCADE,
        id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        stato TEXT NOT NULL,
        entrato TEXT NOT NULL DEFAULT '',
        amministratore_dal TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (id_gruppo, id_utente)
    )""",
    """CREATE TABLE IF NOT EXISTS blocchi (
        da TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        a TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        PRIMARY KEY (da, a)
    )""",
    # uno all'anno, e si apre solo quel giorno
    """CREATE TABLE IF NOT EXISTS regali_compleanno (
        id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        anno INTEGER NOT NULL,
        PRIMARY KEY (id_utente, anno)
    )""",
]


# l'elenco si legge dal disco: una volta sola, all'avvio
FUSI = available_timezones()


def controlla_fuso(fuso: str) -> str:
    """Un fuso inventato romperebbe il calcolo dei giorni."""
    if fuso not in FUSI:
        raise ValueError("unknown time zone")
    return fuso


Fuso = Annotated[str, AfterValidator(controlla_fuso)]


class Iscrizione(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    password: str = Field(min_length=8, max_length=200)
    soprannome: str = Field(pattern=SOPRANNOME, max_length=24)
    nascita: date
    livello: str = Field(pattern=LIVELLI)
    anno: str = Field(pattern=ANNI)
    fuso: Fuso = "America/New_York"
    codice_giudici: str = Field(default="", max_length=100)


class Credenziali(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


class EmailDimenticata(BaseModel):
    email: str = Field(max_length=200)


class PasswordNuova(BaseModel):
    gettone: str = Field(max_length=100)
    password: str = Field(min_length=8, max_length=200)


class Avatar(BaseModel):
    """Ogni voce è un id del catalogo, un nome deciso dal sito o un colore come #ffcc00."""

    model_config = ConfigDict(extra="forbid")

    pelle: str | None = Field(default=None, pattern=VOCE_AVATAR)
    capelli: str | None = Field(default=None, pattern=VOCE_AVATAR)
    colore_capelli: str | None = Field(default=None, pattern=VOCE_AVATAR)
    # il colore della felpa, che resta anche con una sciarpa in corpo. Gli avatar di prima ce l'hanno in corpo
    maglia: str | None = Field(default=None, pattern=VOCE_AVATAR)
    maniche: str | None = Field(default=None, pattern=VOCE_AVATAR)
    pantaloni: str | None = Field(default=None, pattern=VOCE_AVATAR)
    corpo: str | None = Field(default=None, pattern=VOCE_AVATAR)
    testa: str | None = Field(default=None, pattern=VOCE_AVATAR)
    viso: str | None = Field(default=None, pattern=VOCE_AVATAR)
    mano: str | None = Field(default=None, pattern=VOCE_AVATAR)
    schiena: str | None = Field(default=None, pattern=VOCE_AVATAR)
    # com'è fatta la persona e com'è vestita di base: le scelte le decide il sito, non sono oggetti da possedere
    occhi: str | None = Field(default=None, pattern=VOCE_AVATAR)
    colore_occhi: str | None = Field(default=None, pattern=VOCE_AVATAR)
    naso: str | None = Field(default=None, pattern=VOCE_AVATAR)
    forma_viso: str | None = Field(default=None, pattern=VOCE_AVATAR)
    lentiggini: str | None = Field(default=None, pattern=VOCE_AVATAR)
    vestito: str | None = Field(default=None, pattern=VOCE_AVATAR)
    scarpe: str | None = Field(default=None, pattern=VOCE_AVATAR)
    colore_scarpe: str | None = Field(default=None, pattern=VOCE_AVATAR)
    sopracciglia: str | None = Field(default=None, pattern=VOCE_AVATAR)
    bocca: str | None = Field(default=None, pattern=VOCE_AVATAR)
    barba: str | None = Field(default=None, pattern=VOCE_AVATAR)
    guance: str | None = Field(default=None, pattern=VOCE_AVATAR)
    nei: str | None = Field(default=None, pattern=VOCE_AVATAR)
    # i cursori della faccia: 0 è il tratto com'è nato
    occhi_grandezza: Cursore | None = None
    occhi_altezza: Cursore | None = None
    occhi_distanza: Cursore | None = None
    occhi_giro: Cursore | None = None
    sopracciglia_grandezza: Cursore | None = None
    sopracciglia_altezza: Cursore | None = None
    sopracciglia_distanza: Cursore | None = None
    sopracciglia_giro: Cursore | None = None
    naso_grandezza: Cursore | None = None
    naso_altezza: Cursore | None = None
    bocca_grandezza: Cursore | None = None
    bocca_altezza: Cursore | None = None
    # il corpo. Chi si è salvato prima ha statura e corporatura: il sito le legge come un punto sul cursore
    altezza: Cursore | None = None
    larghezza: Cursore | None = None
    statura: str | None = Field(default=None, pattern=VOCE_AVATAR)
    corporatura: str | None = Field(default=None, pattern=VOCE_AVATAR)


class VestitiSid(BaseModel):
    """Quello che ha addosso Sid: ogni voce è un id del catalogo."""

    model_config = ConfigDict(extra="forbid")

    stile: str | None = Field(default=None, pattern=VOCE_AVATAR)
    fiamma: str | None = Field(default=None, pattern=VOCE_AVATAR)
    effetto: str | None = Field(default=None, pattern=VOCE_AVATAR)
    corpo: str | None = Field(default=None, pattern=VOCE_AVATAR)
    testa: str | None = Field(default=None, pattern=VOCE_AVATAR)
    viso: str | None = Field(default=None, pattern=VOCE_AVATAR)


class ModificaProfilo(BaseModel):
    soprannome: str | None = Field(default=None, pattern=SOPRANNOME, max_length=24)
    livello: str | None = Field(default=None, pattern=LIVELLI)
    anno: str | None = Field(default=None, pattern=ANNI)
    fuso: Fuso | None = None
    obiettivo_minuti: int | None = Field(default=None, ge=15, le=600)
    avatar: Avatar | None = None
    sid: VestitiSid | None = None
    banner: str | None = Field(default=None, max_length=LUNGHEZZA_BANNER)
    ricorso: bool = False  # chiede il secondo controllo per un banner fermato: vedi foto.py
    preferenze: dict | None = None
    # per il giudice che si era iscritto senza il codice. Uno sbagliato si ignora
    codice_giudici: str = Field(default="", max_length=100)


class NuovoCorso(BaseModel):
    nome: str = Field(min_length=1, max_length=60)
    materia: str = Field(min_length=1, max_length=40)
    tipo: str = Field(pattern="^(regular|honors|ap|college)$")
    data_esame: date | None = None


class CodiceAmico(BaseModel):
    codice_amico: str = Field(max_length=20)


def momento_fa(secondi: int) -> str:
    """L'ora di qualche secondo fa, nello stesso formato di adesso()."""
    momento = datetime.now(timezone.utc) - timedelta(seconds=secondi)
    return momento.isoformat(timespec="seconds")


def anni_compiuti(nascita: date) -> int:
    oggi = date.today()
    anni = oggi.year - nascita.year
    if (oggi.month, oggi.day) < (nascita.month, nascita.day):
        # il compleanno di quest'anno deve ancora arrivare
        anni = anni - 1
    return anni


def e_compleanno(utente: dict, oggi: date) -> bool:
    """"oggi" è il giorno dove si trova questa persona. Chi è nato il 29 febbraio negli altri anni festeggia il 28."""
    nascita = date.fromisoformat(utente["nascita"])
    giorno = nascita.day
    if nascita.month == 2 and nascita.day == 29 and not isleap(oggi.year):
        giorno = 28
    return oggi.month == nascita.month and oggi.day == giorno


def nome_rifiutato() -> HTTPException:
    return errore(400, "nome_non_adatto", "This name isn't allowed here. Please pick a different one.")


def controlla_nome(nome: str) -> None:
    """Per i nomi che vedono gli altri, quando chi scrive non ha ancora un account."""
    if not nome_adatto(nome):
        raise nome_rifiutato()


def controlla_nome_di(utente: dict, nome: str) -> None:
    """Come controlla_nome, ma ricorda chi prova a mettere parolacce: con lui il controllo diventa più severo.

    Va chiamata prima di aprire il database, perché salva il tentativo per conto suo.
    """
    if nome_adatto(nome):
        if utente["nomi_vietati"] == 0 or not nome_sospetto(nome):
            return
    with Database() as db:
        db.esegui("UPDATE utenti SET nomi_vietati = nomi_vietati + 1 WHERE id = ?", (utente["id"],))
    raise nome_rifiutato()


# Ogni password occupa 16 MB mentre si calcola, e Python li tiene da parte per ogni thread che ne ha fatta una. Un
# thread solo per tutte: con quaranta persone che entrano insieme finirebbe la memoria del server
CIFRATORE = ThreadPoolExecutor(max_workers=1)


def cifra_password(password: str, sale: str) -> str:
    """scrypt è lento apposta: rende difficile provare tante password."""
    calcolo = CIFRATORE.submit(hashlib.scrypt, password.encode(), salt=bytes.fromhex(sale), n=2**14, r=8, p=1)
    return sale + "$" + calcolo.result().hex()


def password_giusta(password: str, salvata: str) -> bool:
    sale = salvata.split("$")[0]
    return hmac.compare_digest(cifra_password(password, sale), salvata)


def impronta_token(token: str) -> str:
    """Nel database va solo l'impronta: chi lo legge non può entrare al posto di un altro."""
    return hashlib.sha256(token.encode()).hexdigest()


def crea_accesso(db: Database, id_utente: str) -> str:
    # quelli scaduti non fanno più entrare nessuno: si buttano qui, così non serve un programma che giri di notte
    db.esegui("DELETE FROM accessi WHERE scade <= ?", (adesso(),))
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
        utente = db.leggi_uno(
            """SELECT utenti.* FROM utenti JOIN accessi ON accessi.id_utente = utenti.id
               WHERE accessi.impronta = ? AND accessi.scade > ?""",
            (impronta_token(token), adesso()),
        )
        if utente is not None and utente["ultimo_segno"] < momento_fa(SECONDI_TRA_SEGNI):
            # dice agli amici che è online, scrivendo al massimo una volta al minuto
            db.esegui("UPDATE utenti SET ultimo_segno = ? WHERE id = ?", (adesso(), utente["id"]))
    return utente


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
        "obiettivo_minuti": utente["obiettivo_minuti"],
        "avatar": json.loads(utente["avatar"]),
        "sid": json.loads(utente["sid"]),
        "banner": utente["banner"],
        "preferenze": json.loads(utente["preferenze"]),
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


CATALOGO = leggi_file_del_sito("catalogo.json")
MASCOTTE_GRUPPI = leggi_file_del_sito("mascotte_gruppi.json")
LUOGHI = leggi_file_del_sito("luoghi.json")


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


def regali_possibili(db: Database, utente: dict, oggi: date) -> list[dict]:
    """Gli oggetti di compleanno che le mancano. Nessuno se non è il giorno, o se quello di quest'anno l'ha già."""
    if not e_compleanno(utente, oggi):
        return []
    gia_avuto = db.leggi_uno(
        "SELECT anno FROM regali_compleanno WHERE id_utente = ? AND anno = ?", (utente["id"], oggi.year)
    )
    if gia_avuto is not None:
        return []
    posseduti = oggetti_posseduti(db, utente["id"])
    possibili = []
    for oggetto in CATALOGO:
        if oggetto["rarita"] == "compleanno" and oggetto["id"] not in posseduti:
            possibili.append(oggetto)
    return possibili


# --- Iscrizione e accesso ---


@router.post("/registrati")
def registrati(dati: Iscrizione, richiesta: Request) -> dict:
    if anni_compiuti(dati.nascita) < ETA_MINIMA:
        raise errore(403, "eta_minima", f"You must be {ETA_MINIMA} or older to use Besidely.")
    controlla_nome(dati.soprannome)

    # può farsi aspettare, perché chiede a un altro servizio: va fatto prima di aprire il database
    controlla_iscrizione(richiesta, dati.codice_giudici)
    email = dati.email.strip().lower()
    with Database() as db:
        esistente = db.leggi_uno("SELECT id FROM utenti WHERE email = ?", (email,))
        if esistente is not None:
            raise errore(409, "email_usata", "This email already has an account. Try logging in.")

        id_utente = nuovo_id()
        password = cifra_password(dati.password, secrets.token_hex(16))
        codice_amico = secrets.token_hex(4).upper()
        comando = db.esegui(
            """INSERT INTO utenti
               (id, email, password, soprannome, nascita, livello, anno, fuso, codice_amico, giudice, creato)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT (email) DO NOTHING""",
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
                int(codice_giudici_giusto(dati.codice_giudici)),
                adesso(),
            ),
        )
        if comando.rowcount == 0:
            # la stessa email si è iscritta mentre preparavamo la password
            raise errore(409, "email_usata", "This email already has an account. Try logging in.")
        token = crea_accesso(db, id_utente)
        utente = db.leggi_uno("SELECT * FROM utenti WHERE id = ?", (id_utente,))
    return {"token": token, "utente": scheda_utente(utente)}


def frena_tentativi(email: str, rete: str) -> None:
    """Ferma chi prova tante password.

    Il tentativo si salva prima di contare: così anche venti richieste nello stesso istante si vedono tra loro.
    """
    with Database() as db:
        db.esegui("DELETE FROM tentativi_accesso WHERE quando < ?", (momento_fa(MINUTI_DI_ATTESA * 60),))
        db.esegui(
            "INSERT INTO tentativi_accesso (email, rete, quando) VALUES (?, ?, ?)",
            (email, rete, adesso()),
        )

    di_persona = 0
    di_rete = 0
    di_email = 0
    with Database() as db:
        tentativi = db.leggi_tutti(
            "SELECT email, rete FROM tentativi_accesso WHERE email = ? OR rete = ?",
            (email, rete),
        )
    for tentativo in tentativi:
        if tentativo["email"] == email:
            di_email = di_email + 1
        if tentativo["rete"] == rete:
            di_rete = di_rete + 1
        if tentativo["email"] == email and tentativo["rete"] == rete:
            di_persona = di_persona + 1
    if di_persona > TENTATIVI_PER_PERSONA or di_rete > TENTATIVI_PER_RETE or di_email > TENTATIVI_PER_EMAIL:
        raise errore(429, "troppi_tentativi", f"Too many attempts. Wait {MINUTI_DI_ATTESA} minutes, then try again.")


@router.post("/accedi")
def accedi(dati: Credenziali, richiesta: Request) -> dict:
    email = dati.email.strip().lower()
    rete = impronta_rete(richiesta)
    frena_tentativi(email, rete)
    # le impronte delle reti vanno tolte dopo 30 giorni anche se nessuno usa l'AI: qui si passa ogni giorno
    cancella_vecchi()
    with Database() as db:
        utente = db.leggi_uno("SELECT * FROM utenti WHERE email = ?", (email,))
        # stessa frase nei due casi: non si deve capire quali email sono iscritte
        if utente is None or not password_giusta(dati.password, utente["password"]):
            raise errore(401, "credenziali", "Wrong email or password.")
        db.esegui("DELETE FROM tentativi_accesso WHERE email = ? AND rete = ?", (email, rete))
        token = crea_accesso(db, utente["id"])
    return {"token": token, "utente": scheda_utente(utente)}


@router.post("/esci")
def esci(authorization: str = Header(default="")) -> dict:
    token = authorization.removeprefix("Bearer ")
    with Database() as db:
        db.esegui("DELETE FROM accessi WHERE impronta = ?", (impronta_token(token),))
    return {"ok": True}


# --- Password dimenticata ---


def manda_collegamento(email: str) -> None:
    """Se l'email ha un account, le spedisce il collegamento per scegliere una password nuova."""
    gettone = secrets.token_urlsafe(32)
    scade = datetime.now(timezone.utc) + timedelta(minutes=MINUTI_COLLEGAMENTO)
    with Database() as db:
        db.esegui("DELETE FROM password_dimenticate WHERE scade <= ?", (adesso(),))
        utente = db.leggi_uno("SELECT id FROM utenti WHERE email = ?", (email,))
        if utente is None:
            return
        db.esegui(
            "INSERT INTO password_dimenticate (impronta, id_utente, scade) VALUES (?, ?, ?)",
            (impronta_token(gettone), utente["id"], scade.isoformat(timespec="seconds")),
        )
    # il gettone sta dopo "#" perché il browser quella parte non la manda a nessun server
    testo = (
        "Hi,\n\n"
        "Someone asked to reset the password of your Besidely account. To choose a new one, open this link:\n\n"
        f"{INDIRIZZO_SITO}/new-password#{gettone}\n\n"
        f"It works once and expires in {MINUTI_COLLEGAMENTO} minutes. "
        "If it wasn't you, ignore this email: your password stays the same."
    )
    spedisci(email, "Reset your Besidely password", testo)


@router.post("/password/dimenticata")
def password_dimenticata(dati: EmailDimenticata, richiesta: Request, dopo: BackgroundTasks) -> dict:
    if not posta_accesa():
        raise errore(503, "email_spenta", "Password reset by email isn't available yet.")
    email = dati.email.strip().lower()
    with Database() as db:
        # si conta anche se l'email non ha un account: altrimenti dal limite si capirebbe chi è iscritto
        contata = conta_richiesta(db, impronta_rete(richiesta), "password", COLLEGAMENTI_PER_RETE)
        if contata:
            contata = conta_richiesta(db, impronta_token(email), "password", COLLEGAMENTI_PER_EMAIL)
        if not contata:
            raise errore(429, "troppi_tentativi", "Too many password resets for today. Try again tomorrow.")
    # parte dopo la risposta: così nemmeno il tempo di attesa dice se l'email ha un account
    dopo.add_task(manda_collegamento, email)
    return {"ok": True}


@router.post("/password/nuova")
def password_nuova(dati: PasswordNuova) -> dict:
    """Cambia la password e fa entrare. Tutti gli altri dispositivi vengono scollegati."""
    scaduto = errore(410, "collegamento_scaduto", "This link has expired or was already used. Ask for a new one.")
    impronta = impronta_token(dati.gettone)
    with Database() as db:
        collegamento = db.leggi_uno(
            "SELECT id_utente FROM password_dimenticate WHERE impronta = ? AND scade > ?", (impronta, adesso())
        )
        if collegamento is None:
            raise scaduto
        utente = blocca_utente(db, collegamento["id_utente"])
        usato = db.esegui("DELETE FROM password_dimenticate WHERE impronta = ?", (impronta,))
        if usato.rowcount == 0:
            # lo stesso collegamento è stato usato mentre aspettavamo il nostro turno
            raise scaduto
        password = cifra_password(dati.password, secrets.token_hex(16))
        db.esegui("UPDATE utenti SET password = ? WHERE id = ?", (password, utente["id"]))
        db.esegui("DELETE FROM password_dimenticate WHERE id_utente = ?", (utente["id"],))
        db.esegui("DELETE FROM accessi WHERE id_utente = ?", (utente["id"],))
        # chi si era bloccato provando password sbagliate può rientrare subito
        db.esegui("DELETE FROM tentativi_accesso WHERE email = ?", (utente["email"],))
        token = crea_accesso(db, utente["id"])
    return {"token": token, "utente": scheda_utente(utente)}


@router.get("/io")
def io(utente: dict = Depends(utente_corrente)) -> dict:
    return scheda_utente(utente)


# --- Profilo ---


def controlla_avatar(db: Database, id_utente: str, avatar: dict) -> None:
    """Si possono indossare solo gli oggetti gratis e quelli comprati o pescati."""
    posseduti = oggetti_posseduti(db, id_utente)
    for posto in POSTI_AVATAR:
        scelta = avatar.get(posto)
        if scelta is None or scelta.startswith("#"):
            # niente in quel posto, oppure solo un colore
            continue
        oggetto = trova_oggetto(scelta)
        if oggetto is None or oggetto["posto"] != posto or scelta not in posseduti:
            raise errore(403, "oggetto_non_tuo", "You don't own this item yet.")


def controlla_sid(db: Database, id_utente: str, vestiti: dict) -> None:
    """Sid ha le cose sue, e delle cose delle persone può mettere solo quelle segnate "anche_sid" nel catalogo."""
    posseduti = oggetti_posseduti(db, id_utente)
    for posto in vestiti:
        oggetto = trova_oggetto(vestiti[posto])
        if oggetto is None or oggetto["posto"] != posto or oggetto["id"] not in posseduti:
            raise errore(403, "oggetto_non_tuo", "You don't own this item yet.")
        if posto in POSTI_AVATAR and "anche_sid" not in oggetto:
            raise errore(403, "non_per_sid", "This one doesn't fit Sid.")


def salva_banner(db: Database, id_utente: str, banner: str) -> str:
    """Restituisce cosa scrivere nella colonna banner: vuoto, un id del catalogo oppure "caricato"."""
    if banner.startswith("data:"):
        db.esegui(
            """INSERT INTO banner_caricati (id_utente, immagine) VALUES (?, ?)
               ON CONFLICT (id_utente) DO UPDATE SET immagine = excluded.immagine""",
            (id_utente, banner),
        )
        return BANNER_CARICATO

    # torna a un banner pronto: l'immagine di prima non serve più
    db.esegui("DELETE FROM banner_caricati WHERE id_utente = ?", (id_utente,))
    if banner == "":
        return banner
    oggetto = trova_oggetto(banner)
    if oggetto is None or oggetto["posto"] != "banner" or banner not in oggetti_posseduti(db, id_utente):
        raise errore(403, "oggetto_non_tuo", "You don't own this banner yet.")
    return banner


def immagine_banner(db: Database, utente: dict) -> str | None:
    """L'immagine caricata dalla persona, oppure None se usa un banner del catalogo."""
    if utente["banner"] != BANNER_CARICATO:
        return None
    riga = db.leggi_uno("SELECT immagine FROM banner_caricati WHERE id_utente = ?", (utente["id"],))
    return riga["immagine"]


@router.patch("/io")
def modifica_profilo(dati: ModificaProfilo, utente: dict = Depends(utente_corrente)) -> dict:
    """Cambia solo i campi mandati dal sito."""
    # i nomi dei campi di ModificaProfilo sono gli stessi delle colonne
    modifiche = dati.model_dump(exclude_none=True, exclude={"codice_giudici", "ricorso"})
    if codice_giudici_giusto(dati.codice_giudici):
        modifiche["giudice"] = 1
    if "soprannome" in modifiche:
        controlla_nome_di(utente, modifiche["soprannome"])
    if "banner" in modifiche and modifiche["banner"].startswith("data:"):
        controlla_foto(utente["id"], modifiche["banner"], dati.ricorso)
    with Database() as db:
        if "fuso" in modifiche:
            cambia_fuso(db, utente["id"], modifiche["fuso"])
        if "avatar" in modifiche:
            controlla_avatar(db, utente["id"], modifiche["avatar"])
            modifiche["avatar"] = json.dumps(modifiche["avatar"])
        if "sid" in modifiche:
            controlla_sid(db, utente["id"], modifiche["sid"])
            modifiche["sid"] = json.dumps(modifiche["sid"])
        if "banner" in modifiche:
            modifiche["banner"] = salva_banner(db, utente["id"], modifiche["banner"])
        if "preferenze" in modifiche:
            modifiche["preferenze"] = json.dumps(modifiche["preferenze"])
            if len(modifiche["preferenze"]) > LUNGHEZZA_PREFERENZE:
                raise errore(413, "preferenze_troppo_lunghe", "These settings are too large to save.")
        for colonna in modifiche:
            db.esegui(f"UPDATE utenti SET {colonna} = ? WHERE id = ?", (modifiche[colonna], utente["id"]))
        aggiornato = db.leggi_uno("SELECT * FROM utenti WHERE id = ?", (utente["id"],))
    return scheda_utente(aggiornato)


@router.delete("/io")
def cancella_account(utente: dict = Depends(utente_corrente)) -> dict:
    """Le altre tabelle si svuotano da sole, perché sono collegate con ON DELETE CASCADE."""
    with Database() as db:
        blocca_utente(db, utente["id"])
        # i gruppi che ha creato non devono sparire con lui: passano a qualcun altro
        creati = db.leggi_tutti("SELECT id FROM gruppi WHERE creatore = ? ORDER BY id", (utente["id"],))
        for gruppo in creati:
            lascia_gruppo(db, gruppo["id"], utente["id"])
        cancella_aule_con(db, utente["id"])
        db.esegui("DELETE FROM utenti WHERE id = ?", (utente["id"],))
    return {"ok": True}


# --- Corsi ---


@router.get("/corsi")
def corsi(utente: dict = Depends(utente_corrente)) -> list[dict]:
    with Database() as db:
        return db.leggi_tutti(
            "SELECT id, nome, materia, tipo, data_esame FROM corsi WHERE id_utente = ? ORDER BY creato",
            (utente["id"],),
        )


@router.post("/corsi")
def aggiungi_corso(dati: NuovoCorso, utente: dict = Depends(utente_corrente)) -> dict:
    corso = {
        "id": nuovo_id(),
        "nome": dati.nome.strip(),
        "materia": dati.materia.strip(),
        "tipo": dati.tipo,
        "data_esame": None,
    }
    if dati.data_esame is not None:
        corso["data_esame"] = dati.data_esame.isoformat()
    with Database() as db:
        if len(db.leggi_tutti("SELECT id FROM corsi WHERE id_utente = ?", (utente["id"],))) >= CORSI_MASSIMI:
            raise errore(409, "troppi_corsi", f"You can have up to {CORSI_MASSIMI} classes. Delete one to add another.")
        db.esegui(
            """INSERT INTO corsi (id, id_utente, nome, materia, tipo, data_esame, creato)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                corso["id"],
                utente["id"],
                corso["nome"],
                corso["materia"],
                corso["tipo"],
                corso["data_esame"],
                adesso(),
            ),
        )
    return corso


@router.delete("/corsi/{id_corso}")
def cancella_corso(id_corso: str, utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        db.esegui("DELETE FROM corsi WHERE id = ? AND id_utente = ?", (id_corso, utente["id"]))
    return {"ok": True}


# --- Amici ---


def coppia(uno: str, altro: str) -> tuple[str, str]:
    """I due id sempre nello stesso ordine, così ogni coppia ha una riga sola."""
    if uno < altro:
        return uno, altro
    return altro, uno


def sono_amici(db: Database, uno: str, altro: str) -> bool:
    primo, secondo = coppia(uno, altro)
    amicizia = db.leggi_uno(
        "SELECT primo FROM amicizie WHERE primo = ? AND secondo = ? AND stato = 'amici'",
        (primo, secondo),
    )
    return amicizia is not None


def controlla_persona(db: Database, id_utente: str) -> None:
    if db.leggi_uno("SELECT id FROM utenti WHERE id = ?", (id_utente,)) is None:
        raise errore(404, "persona_sconosciuta", "We can't find this student.")


def togli_amicizia(db: Database, uno: str, altro: str) -> None:
    primo, secondo = coppia(uno, altro)
    db.esegui("DELETE FROM amicizie WHERE primo = ? AND secondo = ?", (primo, secondo))
    cancella_aula_di(db, [primo, secondo])


@router.post("/amici")
def chiedi_amicizia(dati: CodiceAmico, utente: dict = Depends(utente_corrente)) -> dict:
    """Manda una richiesta. Se l'altra persona l'aveva già mandata, diventano subito amici."""
    with Database() as db:
        amico = db.leggi_uno(
            """SELECT id FROM utenti WHERE codice_amico = ?
               AND id NOT IN (SELECT da FROM blocchi WHERE a = ?)""",
            (dati.codice_amico.strip().upper(), utente["id"]),
        )
        if amico is None:
            # stessa risposta se il codice è sbagliato o se quella persona mi ha bloccato
            raise errore(404, "codice_sconosciuto", "No student has this friend code.")
        if amico["id"] == utente["id"]:
            raise errore(409, "sei_tu", "That's your own code. Share it with a friend!")

        # se ero stato io a bloccare questa persona, chiederle l'amicizia toglie il blocco
        db.esegui("DELETE FROM blocchi WHERE da = ? AND a = ?", (utente["id"], amico["id"]))

        primo, secondo = coppia(utente["id"], amico["id"])
        comando = db.esegui(
            """INSERT INTO amicizie (primo, secondo, stato, chiesta_da, creata)
               VALUES (?, ?, 'richiesta', ?, ?) ON CONFLICT (primo, secondo) DO NOTHING""",
            (primo, secondo, utente["id"], adesso()),
        )
        if comando.rowcount == 0:
            # c'era già una riga: se l'aveva chiesta l'altra persona, questa vale come un sì
            db.esegui(
                """UPDATE amicizie SET stato = 'amici'
                   WHERE primo = ? AND secondo = ? AND chiesta_da = ?""",
                (primo, secondo, amico["id"]),
            )
        amicizia = db.leggi_uno(
            "SELECT stato FROM amicizie WHERE primo = ? AND secondo = ?",
            (primo, secondo),
        )
    return {"stato": amicizia["stato"]}


@router.get("/amici/richieste")
def richieste(utente: dict = Depends(utente_corrente)) -> dict:
    ricevute = []
    inviate = []
    with Database() as db:
        # l'altra persona della coppia è quella che non sono io
        righe = db.leggi_tutti(
            """SELECT utenti.id, utenti.soprannome, utenti.avatar, amicizie.chiesta_da FROM amicizie
               JOIN utenti ON utenti.id IN (amicizie.primo, amicizie.secondo) AND utenti.id <> ?
               WHERE amicizie.stato = 'richiesta' AND (amicizie.primo = ? OR amicizie.secondo = ?)
               ORDER BY amicizie.creata""",
            (utente["id"], utente["id"], utente["id"]),
        )
    for riga in righe:
        persona = {
            "id": riga["id"],
            "soprannome": riga["soprannome"],
            "avatar": json.loads(riga["avatar"]),
        }
        if riga["chiesta_da"] == utente["id"]:
            inviate.append(persona)
        else:
            ricevute.append(persona)
    return {"ricevute": ricevute, "inviate": inviate}


@router.post("/amici/{id_utente}/accetta")
def accetta_amicizia(id_utente: str, utente: dict = Depends(utente_corrente)) -> dict:
    primo, secondo = coppia(utente["id"], id_utente)
    with Database() as db:
        # "chiesta_da" impedisce di accettare da soli la propria richiesta
        comando = db.esegui(
            """UPDATE amicizie SET stato = 'amici'
               WHERE primo = ? AND secondo = ? AND stato = 'richiesta' AND chiesta_da = ?""",
            (primo, secondo, id_utente),
        )
        if comando.rowcount == 0:
            raise errore(404, "richiesta_sconosciuta", "This friend request is no longer there.")
    return {"stato": "amici"}


@router.delete("/amici/{id_utente}")
def cancella_amicizia(id_utente: str, utente: dict = Depends(utente_corrente)) -> dict:
    """Vale per togliere un amico, rifiutare una richiesta o ritirare la propria."""
    with Database() as db:
        togli_amicizia(db, utente["id"], id_utente)
    return {"ok": True}


@router.post("/amici/{id_utente}/blocca")
def blocca_persona(id_utente: str, utente: dict = Depends(utente_corrente)) -> dict:
    """Toglie l'amicizia e impedisce nuove richieste. L'altra persona non viene avvisata."""
    with Database() as db:
        controlla_persona(db, id_utente)
        togli_amicizia(db, utente["id"], id_utente)
        cancella_aule_insieme(db, utente["id"], id_utente)
        db.esegui("INSERT INTO blocchi (da, a) VALUES (?, ?) ON CONFLICT DO NOTHING", (utente["id"], id_utente))
    return {"ok": True}


# --- Gruppi ---
# Le rotte stanno in progressi.py, perché leggono la streak. Qui c'è quello che serve anche a chi cancella l'account.


def blocca_gruppo(db: Database, id_gruppo: str) -> dict | None:
    """Come blocca_utente: mette in fila le modifiche allo stesso gruppo. None se il gruppo non esiste."""
    db.esegui("UPDATE gruppi SET nome = nome WHERE id = ?", (id_gruppo,))
    return db.leggi_uno("SELECT * FROM gruppi WHERE id = ?", (id_gruppo,))


# (id del gruppo, id della persona) di chi ne è uscito o è stato tolto. Lo guarda stanze.py ogni secondo, per far
# uscire queste persone anche dalla stanza in cui il gruppo sta studiando adesso
usciti_dai_gruppi: set[tuple[str, str]] = set()


def lascia_gruppo(db: Database, id_gruppo: str, id_utente: str) -> None:
    """Toglie una persona dal gruppo. Va chiamata dopo blocca_gruppo o blocca_utente.

    Se era il creatore, il gruppo passa all'amministratore che lo è da più tempo, altrimenti a chi è entrato
    per primo. Se non resta nessuno il gruppo si cancella.
    """
    gruppo = blocca_gruppo(db, id_gruppo)
    db.esegui("DELETE FROM membri_gruppo WHERE id_gruppo = ? AND id_utente = ?", (id_gruppo, id_utente))
    usciti_dai_gruppi.add((id_gruppo, id_utente))
    if gruppo is None or gruppo["creatore"] != id_utente:
        return

    erede = db.leggi_uno(
        """SELECT id_utente, amministratore_dal FROM membri_gruppo WHERE id_gruppo = ? AND stato = 'membro'
           ORDER BY CASE WHEN amministratore_dal = '' THEN 1 ELSE 0 END, amministratore_dal, entrato, id_utente
           LIMIT 1""",
        (id_gruppo,),
    )
    if erede is None:
        db.esegui("DELETE FROM gruppi WHERE id = ?", (id_gruppo,))
        return
    db.esegui("UPDATE gruppi SET creatore = ? WHERE id = ?", (erede["id_utente"], id_gruppo))
    if erede["amministratore_dal"] == "":
        db.esegui(
            "UPDATE membri_gruppo SET amministratore_dal = ? WHERE id_gruppo = ? AND id_utente = ?",
            (adesso(), id_gruppo, erede["id_utente"]),
        )

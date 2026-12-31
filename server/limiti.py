"""Limiti: chi può usare cosa e quante volte. Qui sta anche il riconoscimento della rete di chi chiama.

Per l'AI gli altri moduli usano controlla_limite, controlla_ospite e restituisci_prova.
Per l'iscrizione utenti.py usa controlla_iscrizione e codice_giudici_giusto.
Aspettano il database e altri servizi: vanno chiamate da rotte "def", perché in una "async def" fermerebbero tutti.
"""

import hashlib
import hmac
import ipaddress
import logging
import os
from datetime import date, datetime, timedelta, timezone

import httpx2
from fastapi import APIRouter, HTTPException, Request, WebSocket

from database import Database, adesso

router = APIRouter(prefix="/api")

# httpx2 annota gli indirizzi che chiama, e in quello di proxycheck.io ci sono la chiave e la rete della persona
logging.getLogger("httpx2").setLevel(logging.WARNING)

# Render imposta da solo questa variabile: serve a capire se siamo online o sul computer di sviluppo
SU_RENDER = os.environ.get("RENDER", "") == "true"

# --- Numeri dei limiti ---
# Questi conti ripartono a mezzanotte UTC. La quota gratuita dell'AI no: Cloudflare sembra contare le ultime 24 ore,
# e la misura appunti.py. Questi tetti sono una seconda barriera, più semplice.

# quante volte ogni persona con un account può usare ogni funzione: al giorno, tranne quelle qui sotto
# "materiale" vale per mappe, schemi, flashcard e quiz insieme, "pagina" per le pagine scansionate da leggere
TETTI_PERSONA = {
    "domanda": 4,
    "materiale": 4,
    "pagina": 20,
    "consigliere": 5,
}

# le funzioni che si contano a settimana, da lunedì a domenica, e come si chiamano nel messaggio
FUNZIONI_A_SETTIMANA = {
    "domanda": "questions about your notes",
    "materiale": "new maps, outlines, flashcard decks or quizzes",
    "pagina": "scanned pages",
}

# quanti materiali nuovi a settimana può creare un gruppo intero, oltre al limite di ogni persona
MATERIALI_AULA = 8

# il consigliere ha anche un tetto al giorno per ogni rete di casa, diviso tra tutti gli account che la usano:
# quanto userebbero 4 persone. Così aprire tanti account non serve a niente
TETTO_RETE_CONSIGLIERE = 4 * TETTI_PERSONA["consigliere"]

# richieste al giorno di tutta l'app: la quota gratuita basta per circa 400 domande, che costano 24 unità su 9.500
TETTO_APP = 400

# le funzioni che si possono provare senza account
FUNZIONI_OSPITI = ["domanda", "mappa", "schema", "flashcard", "quiz", "consigliere"]

# richieste al giorno di tutti gli ospiti insieme: 10 prove complete da 6 funzioni.
# È sotto il tetto dell'app, così resta qualcosa per chi ha un account
TETTO_OSPITI = 60

# dopo quanti giorni la stessa rete può riprovare: fino ad allora si conserva la sua impronta, poi si cancella
GIORNI_PROVA = 30

# per quante ore si ricorda se una rete usa un proxy: proxycheck.io consiglia al massimo una
ORE_CONTROLLO_PROXY = 1

# quanti account può creare una rete in un giorno: basta per una scuola intera, non per un programma
ISCRIZIONI_PER_RETE = 100

# quanto può essere grande una richiesta, in byte: la più pesante è una pagina scansionata, 2 milioni di caratteri
MASSIMO_CORPO = 2_500_000

# quanto dev'essere sicuro proxycheck.io, da 0 a 100: consiglia più di 85 a chi non vuole bloccare innocenti
SICUREZZA_PROXY = 85

# secondi di attesa per i servizi esterni, prima di considerarli guasti
ATTESA_SERVIZI = 4

QUOTA_FINITA = (
    "This demo runs on free API keys, and recent visitors used up the AI for now. "
    "It opens again within 24 hours. Coming soon: the full app without limits."
)
LIMITI_STRETTI = "This is a demo running on free AI, so limits are tight. "

TABELLE = [
    # quante richieste sono state fatte da un certo giorno: oggi, oppure lunedì per le funzioni contate a settimana.
    # "chi" è l'id di una persona, l'impronta di una rete o di un'email, oppure "app" o "ospiti" per i totali
    """CREATE TABLE IF NOT EXISTS uso_giornaliero (
        giorno TEXT NOT NULL,
        chi TEXT NOT NULL,
        funzione TEXT NOT NULL,
        usati INTEGER NOT NULL,
        PRIMARY KEY (giorno, chi, funzione)
    )""",
    # ogni rete ha al massimo una riga per funzione: è la chiave a impedire due prove
    """CREATE TABLE IF NOT EXISTS prove_ospiti (
        rete TEXT NOT NULL,
        funzione TEXT NOT NULL,
        quando TEXT NOT NULL,
        PRIMARY KEY (rete, funzione)
    )""",
    # la risposta di proxycheck.io per ogni rete, con 1 per dire sì: evita di richiederla a ogni prova
    """CREATE TABLE IF NOT EXISTS reti_controllate (
        rete TEXT PRIMARY KEY,
        proxy INTEGER NOT NULL,
        quando TEXT NOT NULL
    )""",
]


def errore(stato: int, codice: str, messaggio: str) -> HTTPException:
    """Tutti gli errori dell'app hanno questa forma: un codice per il sito e una frase per la persona."""
    return HTTPException(stato, {"codice": codice, "messaggio": messaggio})


# --- Richieste troppo grandi ---
# FastAPI legge tutta la richiesta prima di guardare chi la manda: senza un tetto, poche richieste enormi, anche
# di chi non ha un account, riempirebbero i 512 MB del server gratuito


class LimiteCorpo:
    """Sta davanti a tutte le rotte: app.py lo aggiunge all'avvio."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":  # i messaggi delle stanze hanno i loro limiti in stanze.py
            receive = LetturaContata(receive).leggi
        await self.app(scope, receive, send)


class LetturaContata:
    """Una richiesta arriva a pezzi: qui si contano, perché la lunghezza dichiarata può essere falsa o mancare."""

    def __init__(self, receive):
        self.receive = receive
        self.letti = 0

    async def leggi(self) -> dict:
        pezzo = await self.receive()
        self.letti = self.letti + len(pezzo.get("body", b""))
        if self.letti > MASSIMO_CORPO:
            raise errore(413, "troppo_grande", "This is too big to send. Try a smaller file.")
        return pezzo


# --- Da quale rete arriva la richiesta ---


def leggi_segreto() -> str:
    """La chiave con cui si nascondono gli indirizzi: senza, nessuno può risalire a chi li usava."""
    segreto = os.environ.get("SEGRETO_INDIRIZZI", "")
    if segreto != "":
        return segreto
    if SU_RENDER:
        # meglio un server fermo che indirizzi nascosti con una chiave che tutti possono leggere nel repo
        raise RuntimeError("Manca SEGRETO_INDIRIZZI: aggiungila alle variabili d'ambiente su Render e riavvia.")
    return "solo-per-sviluppo"


# letta qui, all'avvio: se manca su Render il server non parte
SEGRETO_INDIRIZZI = leggi_segreto()


def indirizzo_vero(richiesta: Request | WebSocket) -> str:
    """L'indirizzo di chi chiama, oppure un testo vuoto se non lo sappiamo con certezza.

    Online davanti a Render c'è Cloudflare, che scrive l'indirizzo vero in CF-Connecting-IP e respinge
    chi prova a mandarla già scritta. X-Forwarded-For invece non va usata: il primo valore lo sceglie chi chiama.
    """
    if SU_RENDER:
        indirizzo = richiesta.headers.get("cf-connecting-ip", "")
        if indirizzo == "":
            # non deve succedere. Non si ripiega su client.host: può venire da X-Forwarded-For
            logging.warning("Richiesta senza CF-Connecting-IP: conta come rete sconosciuta")
        return indirizzo
    # sul computer di sviluppo non c'è Cloudflare: l'intestazione la può scrivere chiunque, quindi si ignora
    return richiesta.client.host


def rete_di_casa(indirizzo: str) -> str:
    """Con IPv6 ogni casa ha miliardi di indirizzi: si tiene solo la prima metà (/64), uguale per tutta la casa."""
    try:
        numero = ipaddress.ip_address(indirizzo)
    except ValueError:
        # chi non ha un indirizzo leggibile finisce in un'unica rete: tutti insieme hanno i limiti di una casa sola
        return "sconosciuta"
    if numero.version == 4:
        return str(numero)
    if numero.ipv4_mapped is not None:
        # un IPv4 scritto in forma IPv6
        return str(numero.ipv4_mapped)
    rete = ipaddress.ip_network((numero, 64), strict=False)
    return str(rete.network_address)


def impronta_rete(richiesta: Request | WebSocket) -> str:
    """Quello che si salva al posto dell'indirizzo: sempre uguale per la stessa rete, ma illeggibile."""
    rete = rete_di_casa(indirizzo_vero(richiesta))
    return hmac.new(SEGRETO_INDIRIZZI.encode(), rete.encode(), hashlib.sha256).hexdigest()


# --- Conti ---


def controlla_interruttore() -> None:
    """L'AI si accende e si spegne da Render. Si legge ogni volta, non solo all'avvio."""
    if os.environ.get("AI_ACCESA", "") != "1":
        raise errore(503, "ai_spenta", "The AI features are switched off right now. Please come back later.")


def lunedi_utc() -> str:
    oggi = date.fromisoformat(adesso()[:10])
    lunedi = oggi - timedelta(days=oggi.weekday())
    return lunedi.isoformat()


def inizio_conto(funzione: str) -> str:
    """Il giorno da cui si contano le richieste di questa funzione."""
    if funzione in FUNZIONI_A_SETTIMANA:
        return lunedi_utc()
    return adesso()[:10]


def conta_richiesta(db: Database, chi: str, funzione: str, tetto: int) -> bool:
    """Aggiunge una richiesta al conto. Se il tetto è già raggiunto non aggiunge niente e risponde False.

    Il controllo sta dentro lo stesso comando che aggiunge: due richieste insieme non possono superare il tetto.
    """
    dal = inizio_conto(funzione)
    # la prima richiesta crea la riga, le altre la trovano già
    db.esegui(
        "INSERT INTO uso_giornaliero (giorno, chi, funzione, usati) VALUES (?, ?, ?, 0) ON CONFLICT DO NOTHING",
        (dal, chi, funzione),
    )
    comando = db.esegui(
        """UPDATE uso_giornaliero SET usati = usati + 1
           WHERE giorno = ? AND chi = ? AND funzione = ? AND usati < ?""",
        (dal, chi, funzione, tetto),
    )
    return comando.rowcount == 1


def togli_richiesta(db: Database, chi: str, funzione: str) -> None:
    db.esegui(
        """UPDATE uso_giornaliero SET usati = usati - 1
           WHERE giorno = ? AND chi = ? AND funzione = ? AND usati > 0""",
        (inizio_conto(funzione), chi, funzione),
    )


def cancella_vecchi() -> None:
    """Toglie le righe che non servono più. Si fa a ogni chiamata, così non serve un processo a parte."""
    ora = datetime.now(timezone.utc)
    inizio_prove = ora - timedelta(days=GIORNI_PROVA)
    inizio_controlli = ora - timedelta(hours=ORE_CONTROLLO_PROXY)
    with Database() as db:
        db.esegui("DELETE FROM uso_giornaliero WHERE giorno < ?", (lunedi_utc(),))
        db.esegui("DELETE FROM prove_ospiti WHERE quando < ?", (inizio_prove.isoformat(timespec="seconds"),))
        db.esegui("DELETE FROM reti_controllate WHERE quando < ?", (inizio_controlli.isoformat(timespec="seconds"),))


# --- Robot, proxy e codice dei giudici ---


def chiedi_turnstile(gettone: str, indirizzo: str, chiave: str) -> dict:
    """Chiede a Cloudflare se il gettone del controllo anti-robot è buono. Ogni gettone vale una volta sola."""
    dati = {"secret": chiave, "response": gettone, "remoteip": indirizzo}
    risposta = httpx2.post(
        "https://challenges.cloudflare.com/turnstile/v0/siteverify", data=dati, timeout=ATTESA_SERVIZI
    )
    return risposta.json()


def e_una_persona(richiesta: Request, gettone: str | None) -> bool:
    chiave = os.environ.get("TURNSTILE_SECRET", "")
    if chiave == "":
        if SU_RENDER:
            logging.warning("Manca TURNSTILE_SECRET: gli ospiti vengono rifiutati")
            return False
        # sul computer di sviluppo si può lavorare senza chiave
        return True
    if not gettone:
        return False
    try:
        risposta = chiedi_turnstile(gettone, indirizzo_vero(richiesta), chiave)
    except (httpx2.HTTPError, ValueError) as guasto:
        # se Cloudflare non risponde si rifiuta: è l'unica difesa dai robot, e la persona non perde la sua prova.
        # Nel registro va solo il tipo di guasto
        logging.warning("Turnstile non risponde: %s", type(guasto).__name__)
        return False
    if risposta.get("success") is True:
        return True
    # i codici dicono se il problema è il gettone o la nostra chiave
    logging.warning("Turnstile ha detto no: %s", risposta.get("error-codes"))
    return False


def chiedi_proxycheck(indirizzo: str, chiave: str) -> dict:
    """Chiede a proxycheck.io che cosa sa di un indirizzo. Documentazione: https://proxycheck.io/api/"""
    # tag 0: proxycheck.io non deve salvare l'indirizzo nel registro del nostro account
    parametri = {"key": chiave, "tag": 0}
    risposta = httpx2.get("https://proxycheck.io/v3/" + indirizzo, params=parametri, timeout=ATTESA_SERVIZI)
    return risposta.json()


def scheda_dice_mobile(scheda: dict) -> bool:
    """Vero per la rete di un operatore mobile: migliaia di persone escono con lo stesso indirizzo."""
    return scheda["network"]["type"] == "Wireless"


def scheda_dice_proxy(scheda: dict) -> bool:
    """Decide se bloccare, leggendo la scheda che proxycheck.io dà di un indirizzo.

    Dei campi di "detections" contano solo proxy, vpn e tor: servono a cambiare indirizzo e riprovare. Gli altri no:
    - hosting: anche la rete filtrata di una scuola può uscire da un centro dati
    - scraper e compromised: basta un computer infetto per bloccare tutta la scuola, e ai robot pensa Turnstile
    - anonymous: è il riassunto degli altri
    """
    if scheda_dice_mobile(scheda):
        return False
    trovato = scheda["detections"]
    if trovato["proxy"] or trovato["vpn"] or trovato["tor"]:
        # "confidence" scende col tempo: un vecchio sospetto non basta
        return trovato["confidence"] > SICUREZZA_PROXY
    return False


def rete_con_proxy(richiesta: Request) -> bool:
    """Dice se la rete usa un proxy o una VPN.

    Se il controllo non riesce risponde di no: meglio un proxy in più che una persona vera bloccata.
    """
    chiave = os.environ.get("PROXYCHECK_KEY", "")
    if chiave == "":
        return False

    rete = impronta_rete(richiesta)
    with Database() as db:
        # le righe scadute le ha già tolte cancella_vecchi
        riga = db.leggi_uno("SELECT proxy FROM reti_controllate WHERE rete = ?", (rete,))
    if riga is not None:
        return riga["proxy"] == 1

    # qui il database è chiuso: la risposta può farsi aspettare
    indirizzo = indirizzo_vero(richiesta)
    try:
        risposta = chiedi_proxycheck(indirizzo, chiave)
        if risposta["status"] not in ("ok", "warning"):
            # "denied" vuol dire quota finita o chiave spenta, "error" indirizzo non valido
            logging.warning("proxycheck.io non ha controllato: %s", risposta["status"])
            return False
        proxy = scheda_dice_proxy(risposta[indirizzo])
    except Exception as guasto:
        # qualunque guasto: servizio spento o risposta diversa dal solito. Nel registro va solo il tipo,
        # perché il messaggio può contenere l'indirizzo e la chiave
        logging.warning("proxycheck.io non funziona: %s", type(guasto).__name__)
        return False

    with Database() as db:
        db.esegui(
            "INSERT INTO reti_controllate (rete, proxy, quando) VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
            (rete, int(proxy), adesso()),
        )
    return proxy


def codice_giudici_giusto(codice: str | None) -> bool:
    # strip: uno spazio incollato per sbaglio su Render lascerebbe fuori tutti i giudici, senza un messaggio
    segreto = os.environ.get("CODICE_GIUDICI", "").strip()
    # senza un codice impostato non deve passare nessuno, nemmeno chi manda un testo vuoto
    if segreto == "" or not codice:
        return False
    return hmac.compare_digest(codice.strip().encode(), segreto.encode())


# --- Iscrizione ---


def controlla_iscrizione(richiesta: Request, codice_giudici: str) -> None:
    """Rifiuta VPN e proxy, e chi crea account a raffica.

    In una casa ne può nascere quanti se ne vuole: a dividere la quota è il consigliere. Il tetto è per i programmi.
    """
    if not SU_RENDER or codice_giudici_giusto(codice_giudici):
        return
    cancella_vecchi()
    if rete_con_proxy(richiesta):
        raise errore(403, "proxy", "Turn off your VPN or proxy to create an account.")
    with Database() as db:
        contata = conta_richiesta(db, impronta_rete(richiesta), "iscrizione", ISCRIZIONI_PER_RETE)
    if not contata:
        raise errore(429, "troppe_iscrizioni", "Too many new accounts from your network today. Try again tomorrow.")


# --- Usare l'AI ---


def limite_raggiunto(funzione: str) -> HTTPException:
    """Il messaggio per chi ha finito i suoi tentativi."""
    messaggio = "You've used this feature as much as you can today. It starts over at 00:00 UTC."
    if funzione in FUNZIONI_A_SETTIMANA:
        quanti = f"{TETTI_PERSONA[funzione]} {FUNZIONI_A_SETTIMANA[funzione]}"
        messaggio = f"You get {quanti} a week, and you've used yours. They start over on Monday at 00:00 UTC."
    return errore(429, "limite_raggiunto", LIMITI_STRETTI + messaggio)


def controlla_limite(richiesta: Request, utente: dict, funzione: str, id_aula: str | None = None) -> None:
    """Per chi ha un account. Va chiamata solo quando serve davvero il modello, subito prima di usarlo.

    Se non lancia errori, la richiesta è già stata contata. Per i giudici vale solo il tetto di tutta l'app.
    "id_aula" si passa insieme a "materiale", quando il documento è di un'aula con altri: conta anche per l'aula.
    """
    controlla_interruttore()
    cancella_vecchi()
    giudice = utente["giudice"] == 1
    diviso_per_rete = funzione == "consigliere" and not giudice
    if diviso_per_rete and rete_con_proxy(richiesta):
        # cambiando indirizzo si avrebbe ogni volta la quota di una rete nuova
        raise errore(403, "proxy", "Turn off your VPN or proxy to ask the study coach.")

    # un errore dentro "with" annulla tutto: chi viene fermato dal secondo tetto non consuma il primo
    with Database() as db:
        if not giudice and not conta_richiesta(db, utente["id"], funzione, TETTI_PERSONA[funzione]):
            raise limite_raggiunto(funzione)
        if diviso_per_rete:
            if not conta_richiesta(db, impronta_rete(richiesta), funzione, TETTO_RETE_CONSIGLIERE):
                messaggio = "Your network has used all of today's study coach questions. They start over at 00:00 UTC."
                raise errore(429, "limite_raggiunto", LIMITI_STRETTI + messaggio)
        if id_aula is not None and not giudice:
            if not conta_richiesta(db, "aula:" + id_aula, funzione, MATERIALI_AULA):
                quanti = f"{MATERIALI_AULA} {FUNZIONI_A_SETTIMANA[funzione]}"
                messaggio = f"This study room gets {quanti} a week, and it has used them all. "
                messaggio = messaggio + "They start over on Monday at 00:00 UTC."
                raise errore(429, "limite_raggiunto", LIMITI_STRETTI + messaggio)
        if not conta_richiesta(db, "app", "tutte", TETTO_APP):
            raise errore(429, "quota_finita", QUOTA_FINITA)


def controlla_ospite(
    richiesta: Request, funzione: str, controllo_robot: str | None, codice_giudici: str | None
) -> None:
    """Per chi prova senza account: una volta per funzione, per ogni rete di casa.

    Se non lancia errori, la prova è già stata contata. L'ordine conta: la prova si segna per ultima,
    così chi viene fermato prima non la perde.
    """
    controlla_interruttore()
    if funzione not in FUNZIONI_OSPITI:
        # il nome arriva dall'indirizzo della pagina: con nomi inventati si avrebbero prove infinite
        raise errore(404, "funzione_sconosciuta", "This feature doesn't exist.")
    if not e_una_persona(richiesta, controllo_robot):
        raise errore(403, "robot", "We couldn't check that you're human. Please try again.")
    cancella_vecchi()

    giudice = codice_giudici_giusto(codice_giudici)
    if not giudice and rete_con_proxy(richiesta):
        raise errore(403, "proxy", "Turn off your VPN or proxy to try this. The ready-made examples still work.")

    # un errore dentro "with" annulla tutto: chi viene fermato da un tetto non perde la sua prova
    with Database() as db:
        if not giudice:
            comando = db.esegui(
                "INSERT INTO prove_ospiti (rete, funzione, quando) VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
                (impronta_rete(richiesta), funzione, adesso()),
            )
            if comando.rowcount == 0:
                # la riga c'era già
                raise errore(
                    429,
                    "limite_raggiunto",
                    "This feature was already tried from your network. Create a free account to keep going.",
                )
        if not conta_richiesta(db, "ospiti", "tutte", TETTO_OSPITI):
            raise errore(429, "quota_finita", QUOTA_FINITA)
        if not conta_richiesta(db, "app", "tutte", TETTO_APP):
            raise errore(429, "quota_finita", QUOTA_FINITA)


def restituisci_prova(
    richiesta: Request, utente: dict | None, funzione: str, id_aula: str | None = None
) -> None:
    """Da chiamare quando l'AI non ha risposto per colpa nostra: la richiesta non conta più.

    Per gli ospiti "utente" è None e la loro rete può riprovare. "id_aula" è lo stesso dato a controlla_limite.
    """
    with Database() as db:
        if utente is None:
            db.esegui(
                "DELETE FROM prove_ospiti WHERE rete = ? AND funzione = ?", (impronta_rete(richiesta), funzione)
            )
            togli_richiesta(db, "ospiti", "tutte")
        elif utente["giudice"] == 0:
            # i giudici non erano stati contati: restituire qualcosa toglierebbe richieste fatte dagli altri
            togli_richiesta(db, utente["id"], funzione)
            if funzione == "consigliere":
                togli_richiesta(db, impronta_rete(richiesta), funzione)
            if id_aula is not None:
                togli_richiesta(db, "aula:" + id_aula, funzione)
        togli_richiesta(db, "app", "tutte")

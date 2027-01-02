"""Stanze di studio in diretta: persone, ruoli, turni, lavagna e chiamata. Le modalità stanno in modalita.py.

Come funziona, in breve:
- ogni stanza aperta è un dizionario dentro `stanze_aperte`, nella memoria del server. Va bene perché gira un
  solo processo: con due, ognuno avrebbe le sue stanze e gli amici non si vedrebbero;
- ogni persona è collegata con un WebSocket, un canale sempre aperto. Il primo messaggio è `entra`, con il token;
- decide tutto il server: il sito chiede, il server controlla i permessi e poi avvisa tutti;
- le funzioni che cambiano una stanza non hanno `await`: finché una lavora nessun'altra la interrompe;
- una volta al secondo `orologio` guarda i timer e chi è caduto; ogni dieci secondi `archivista` salva nel
  database le stanze cambiate, così si riprendono anche se il server si riavvia;
- voce, video e schermo non passano da qui ma da LiveKit: noi gli diciamo solo chi può trasmettere cosa.
"""

import asyncio
import base64
import json
import logging
import os
import re
import secrets
import time
from collections.abc import Callable, Coroutine
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Request, WebSocket, WebSocketDisconnect
from livekit import api
from pydantic import BaseModel, Field, ValidationError

import aule
import modalita
import progressi
from database import Database, adesso
from limiti import impronta_rete
from modalita import MODALITA, Impostazioni, Rifiuto, collegati, ora_adesso
from utenti import chiedi_a_chi_e_qui, controlla_nome_di, errore, sono_amici, usciti_dai_gruppi
from utenti import utente_corrente, utente_da_token

registro = logging.getLogger("stanze")

MASSIMO_PERSONE = 6
LUOGO_DI_PARTENZA = "gaming"  # finché nessuno sceglie: vedi web/src/luoghi.json
MASSIMO_STANZE_A_TESTA = 5
MASSIMO_CODICI_SBAGLIATI = 20  # in dieci minuti: impedisce di trovare stanze altrui tirando a caso
MASSIMO_CODICI_RETE = 100  # tutti gli account della stessa rete insieme: aprirne tanti non aiuta

PASSO_OROLOGIO = 1
SECONDI_PER_PRESENTARSI = 10  # tempo per mandare `entra` dopo aver aperto il canale
SECONDI_SENZA_HOST = 15  # dopo quanto comanda un sostituto
SECONDI_PER_RIENTRARE = 180  # per quanto si tiene il posto a chi è caduto
SECONDI_STANZA_VUOTA = 300  # dopo quanto si chiude una stanza vuota
SECONDI_INVITO = 120  # per quanto suona una chiamata
SECONDI_TRA_CHIAMATE = 5  # tra due chiamate alla stessa persona: contro le raffiche fatte da un programma
SECONDI_TRA_DOMANDE = 45 * 60  # ogni quanto si chiede "Still here?" a chi è nella stanza, anche da solo
# poi il tempo smette di contare e si esce dalla chiamata: i minuti gratis di LiveKit sono contati
SECONDI_PER_RISPONDERE = 5 * 60
SECONDI_TRA_CONTE = 30  # ogni quanto si guarda chi ha studiato abbastanza
SECONDI_TRA_SALVATAGGI = 10
SECONDI_TRA_BATTITI = 300  # ogni quanto si dice al database che una stanza ferma è ancora viva

MASSIMO_CARATTERI = 40_000  # per un messaggio normale
MASSIMO_CARATTERI_PESANTI = 500_000  # per i messaggi che possono contenere un'immagine o un mazzo
MESSAGGI_PESANTI = ["foglio", "mostra", "gioco"]
MESSAGGI_AL_SECONDO = 40  # oltre, il server legge più piano
MASSIMO_FOTO = 200_000  # caratteri: circa 150 KB, la foto la rimpicciolisce il sito
# la lavagna: i limiti tengono la memoria sotto controllo, perché il server gratuito ha solo 512 MB
MASSIMO_FOGLI = 20
FOGLIO_SCHERMO = 0  # foglio trasparente sopra lo schermo condiviso: si svuota quando la condivisione finisce
MASSIMO_SFONDO = 400_000  # caratteri: circa 300 KB, una pagina di PDF rimpicciolita dal sito
MASSIMO_PUNTI_MESSAGGIO = 500
MASSIMO_PUNTI_TRATTO = 3_000
MASSIMO_TRATTI_FOGLIO = 1_500
MASSIMO_PUNTI_STANZA = 100_000
MASSIMO_POSTA = 500  # messaggi in attesa per una persona con la rete lenta
MASSIMO_PESO_POSTA = 8_000_000  # caratteri in attesa: chi entra in una stanza piena ne riceve subito circa 5 milioni
# pausa minima in secondi tra due messaggi dello stesso tipo della stessa persona
PAUSE = {"chat": 0.5, "reazione": 0.25, "mostra": 1, "foglio": 0.3, "voce_collegata": 1}
# Questi cambiano qualcosa che resta: chi va veloce aspetta, perché un rifiuto lascerebbe gli altri a prima
PAUSE_CON_ATTESA = ["mostra", "foglio"]

# numeri con cui il server chiude un canale: con il primo il sito non deve riprovare a entrare da solo
CHIUSURA_DEFINITIVA = 4000
CHIUSURA_RETE_LENTA = 4001

STANZA_NON_TROVATA = "We can't find this room. Check the code, or it may have closed."
SOLO_DEL_GRUPPO = "This room is only for the group. A group admin can invite new people to the group."

# parole corte che al telefono non si confondono tra loro
PAROLE_CODICE = [
    "APPLE", "BANJO", "CACTUS", "CASTLE", "COMET", "COOKIE", "DESERT", "DRAGON", "EAGLE", "FOREST",
    "GALAXY", "GARDEN", "GUITAR", "HAMMER", "HONEY", "ISLAND", "JUNGLE", "KOALA", "LEMON", "MAGNET",
    "MARBLE", "MONKEY", "NOODLE", "OCEAN", "ORANGE", "OTTER", "PANDA", "PEPPER", "PIANO", "PILOT",
    "PIRATE", "PLANET", "PUZZLE", "RABBIT", "ROBOT", "ROCKET", "SALMON", "SPIDER", "TIGER", "TOMATO",
    "TURTLE", "UMBRELLA", "VIOLIN", "VOLCANO", "WAFFLE", "WALNUT", "WINDOW", "WIZARD", "YOGURT", "ZEBRA",
]  # fmt: skip

TABELLE = [
    # `stato` è la stanza intera in JSON. Serve solo a riprenderla se il server si riavvia, poi si cancella
    """CREATE TABLE IF NOT EXISTS stanze (
        codice TEXT PRIMARY KEY,
        id_creatore TEXT NOT NULL,
        stato TEXT NOT NULL,
        aggiornata TEXT NOT NULL
    )""",
    # la lavagna sta a parte perché pesa: così si riscrivono solo i fogli cambiati. `tratti` è in JSON
    """CREATE TABLE IF NOT EXISTS stanze_fogli (
        codice TEXT NOT NULL REFERENCES stanze(codice) ON DELETE CASCADE,
        foglio INTEGER NOT NULL,
        sfondo TEXT,
        tratti TEXT NOT NULL,
        PRIMARY KEY (codice, foglio)
    )""",
    # ogni aula ha al massimo una stanza aperta. La riga sparisce da sola quando la stanza si chiude
    """CREATE TABLE IF NOT EXISTS stanze_aule (
        id_aula TEXT PRIMARY KEY REFERENCES aule(id) ON DELETE CASCADE,
        codice TEXT NOT NULL REFERENCES stanze(codice) ON DELETE CASCADE
    )""",
]

# codice -> stanza. Vedi in cima al file perché può stare in memoria
stanze_aperte: dict[str, dict] = {}
# Aprire, riprendere dal database e chiudere una stanza: una cosa alla volta. Senza, chi arriva mentre una stanza
# vuota si sta cancellando riceverebbe il codice di una stanza che non c'è più.
apertura = asyncio.Lock()

# compiti partiti in sottofondo e non ancora finiti
compiti_in_corso: set[asyncio.Task] = set()

# id utente, oppure impronta della rete -> orari dei codici sbagliati
codici_sbagliati: dict[str, list[float]] = {}

# (chi chiama, chi è chiamato) -> quando l'ultima volta. Vale anche tra stanze diverse
ultime_chiamate: dict[tuple[str, str], float] = {}


# --- la stanza e le persone ---


def nuova_stanza(codice: str, id_creatore: str, scelte: dict, aula: dict, persone_aula: list[str]) -> dict:
    """`scelte` è il contenuto di DatiStanza, `aula` è la riga di aule.py in cui la stanza si apre."""
    return {
        "codice": codice,
        "id_creatore": id_creatore,
        "nome": scelte["nome"],
        "modalita": scelte["modalita"],
        "luogo": scelte["luogo"],  # la scena 3D: vedi web/src/luoghi.json
        "id_corso": scelte["id_corso"],
        "id_aula": aula["id"],  # cambia quando si aggiunge qualcuno, vedi `porta_nell_aula`
        "tipo_aula": aula["tipo"],
        "persone_aula": persone_aula,  # di un gruppo resta vuota: lì si entra e si esce
        "id_gruppo": aula["id_gruppo"],
        "impostazioni": scelte["impostazioni"],
        "host": id_creatore,
        "supplente": None,  # chi comanda mentre l'host è caduto
        "persone": {},  # id utente -> persona, in ordine di arrivo
        "coda_mani": [],
        "turno": None,
        "richieste": [],  # permessi chiesti e non ancora decisi
        "allontanati": [],
        "inviti": {},  # id utente -> chiamata che sta ricevendo per entrare qui, vedi `invita`
        "timer": modalita.nuovo_timer(),
        "gioco": modalita.nuovo_gioco(scelte["modalita"]),
        "fine_annunciata": False,
        "foglio": 1,  # il foglio della lavagna che tutti stanno guardando
        "lavagna_a_tutti": False,  # vedi `apri_lavagna_a_tutti`
        "vuota_da": ora_adesso(),
        "senza_host_da": ora_adesso(),
        # da qui in giù resta solo in memoria: vedi SOLO_IN_MEMORIA
        "posta": {},  # id utente -> messaggi da consegnare. C'è solo chi è collegato adesso
        "foto": {},  # id utente -> foto che sta mostrando. Mai nel database
        "sorgenti": {},  # id utente -> cosa può trasmettere, come l'ultima volta che abbiamo avvisato LiveKit
        "in_chiamata": [],  # gli id di chi è in chiamata, come dice LiveKit
        "fogli": [nuovo_foglio()],  # il numero 1 è il primo della lista
        "foglio_schermo": nuovo_foglio(),  # vedi FOGLIO_SCHERMO. Mai nel database
        "punti_lavagna": 0,  # quanti punti ci sono in tutti i fogli insieme
        "conta_alle": ora_adesso(),  # vedi `conta_studio`
        "stanza_mese": None,  # gli oggetti nella scena, vedi `aggiorna_oggetti`
        "oggetti_per": None,  # di quale aula li abbiamo chiesti
        "da_salvare": False,
        "salvata_alle": ora_adesso(),
    }


SOLO_IN_MEMORIA = [
    "posta",
    "foto",
    "sorgenti",
    "in_chiamata",
    "fogli",
    "foglio_schermo",
    "punti_lavagna",
    "conta_alle",
    "stanza_mese",
    "oggetti_per",
    "da_salvare",
    "salvata_alle",
]


def aula_per_il_sito(stanza: dict) -> str | None:
    return aule.id_per_il_sito({"id": stanza["id_aula"], "tipo": stanza["tipo_aula"]})


def nuovo_foglio() -> dict:
    return {
        "sfondo": None,
        "tratti": {},  # id del tratto -> tratto, in ordine di disegno
        "testi": {},  # id del tratto -> il tratto già in JSON, vedi `testo_dei_tratti`
        "cambiato": True,  # va scritto nel database: un foglio nuovo ancora non c'è
        "sfondo_cambiato": False,  # segnato a parte perché lo sfondo pesa e cambia poco
    }


def nuova_persona(utente: dict) -> dict:
    return {
        "id": utente["id"],
        "soprannome": utente["soprannome"],
        "avatar": avatar_di(utente),
        "ruolo": "student",
        "permessi_dati": [],
        "penna_tolta": False,  # gliel'hanno tolta: non la riprende con la lavagna aperta a tutti
        "mostra": None,
        "caduta_alle": None,
        "presenza": nuova_presenza(),
    }


def nuova_presenza() -> dict:
    """Quando chiedere "Still here?" a chi è appena entrato nella stanza o ha appena risposto."""
    return {
        "chiedi_alle": ora_adesso() + SECONDI_TRA_DOMANDE,
        "rispondi_entro": None,  # c'è solo mentre si aspetta la risposta
        "assente": False,  # non ha risposto in tempo: vedi `segna_assente`
    }


def avatar_di(utente: dict) -> dict:
    """L'avatar è salvato come testo JSON; un account appena creato può non averlo."""
    testo = utente.get("avatar")
    if not testo:
        return {}
    return json.loads(testo)


def chi_comanda(stanza: dict) -> str | None:
    if stanza["supplente"] is not None:
        return stanza["supplente"]
    return stanza["host"]


def ruolo_di(stanza: dict, persona: dict) -> str:
    if persona["id"] == chi_comanda(stanza):
        return "host"
    return persona["ruolo"]


def permessi_di(stanza: dict, persona: dict) -> list[str]:
    """Host, teacher e chi spiega in Teach It possono scrivere e condividere; uno student solo se glielo danno."""
    permessi = list(persona["permessi_dati"])
    guida = ruolo_di(stanza, persona) != "student" or modalita.chi_spiega(stanza) == persona["id"]
    if guida:
        for cosa in ["lavagna", "schermo"]:
            if cosa not in permessi:
                permessi.append(cosa)
    if schermo_di(stanza) == persona["id"]:
        permessi.append("scrivi_su_schermo")  # sul proprio schermo si scrive sempre
    return permessi


def permessi_iniziali(stanza: dict) -> list[str]:
    """Quelli di chi entra adesso: niente, oppure la penna se la lavagna è già aperta a tutti."""
    if stanza["lavagna_a_tutti"]:
        return ["lavagna"]
    return []


def schermo_di(stanza: dict) -> str | None:
    """Chi sta condividendo lo schermo: al massimo uno per volta."""
    for persona in stanza["persone"].values():
        if persona["mostra"] is not None and persona["mostra"]["cosa"] == "schermo":
            return persona["id"]
    return None


def stato_pubblico(stanza: dict) -> dict:
    """Quello che vede il sito. È uguale per tutti, quindi non deve mai contenere le risposte del quiz."""
    persone = []
    for persona in stanza["persone"].values():
        persone.append(
            {
                "id": persona["id"],
                "soprannome": persona["soprannome"],
                "avatar": persona["avatar"],
                "ruolo": ruolo_di(stanza, persona),
                "mano_alzata": persona["id"] in stanza["coda_mani"],
                "permessi": permessi_di(stanza, persona),
                "mostra": persona["mostra"],
                "collegato": persona["id"] in stanza["posta"],
                "in_chiamata": persona["id"] in stanza["in_chiamata"],
                "rispondi_entro": modalita.orario_iso(persona["presenza"]["rispondi_entro"]),
                "assente": persona["presenza"]["assente"],
            }
        )
    inviti = []
    for id_utente, invito in stanza["inviti"].items():
        inviti.append({"id": id_utente, "soprannome": invito["soprannome"], "avatar": invito["avatar"]})
    return {
        "codice": stanza["codice"],
        "nome": stanza["nome"],
        "modalita": stanza["modalita"],
        "luogo": stanza["luogo"],
        "id_corso": stanza["id_corso"],
        "id_aula": aula_per_il_sito(stanza),
        "id_gruppo": stanza["id_gruppo"],
        "impostazioni": stanza["impostazioni"],
        "ora": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "persone": persone,
        "inviti": inviti,
        "coda_mani": stanza["coda_mani"],
        "turno": stanza["turno"],
        "foglio": stanza["foglio"],
        "fogli": len(stanza["fogli"]),
        "richieste": stanza["richieste"],
        "timer": modalita.timer_pubblico(stanza),
        "gioco": modalita.gioco_pubblico(stanza),
        "stanza_mese": stanza["stanza_mese"],
    }


# --- mandare messaggi ---


class Posta(asyncio.Queue):
    """I messaggi che aspettano di partire verso una persona, e quanti caratteri sono in tutto."""

    def __init__(self):
        super().__init__(maxsize=MASSIMO_POSTA)
        self.peso = 0


def spedisci(stanza: dict, id_utente: str, testo: str) -> None:
    """Mette il messaggio nella posta della persona: lo consegna `consegna_posta`, senza far aspettare gli altri."""
    posta = stanza["posta"].get(id_utente)
    if posta is None:
        return
    if posta.full() or posta.peso + len(testo) > MASSIMO_PESO_POSTA:
        # rete troppo lenta: la stacchiamo, rientrando riceverà tutto da capo
        chiudi_canale(stanza, id_utente, CHIUSURA_RETE_LENTA)
        segna_caduta(stanza, id_utente)
        # gli altri lo sapranno subito dopo questo messaggio, non in mezzo
        asyncio.get_running_loop().call_soon(cambia, stanza)
        return
    posta.put_nowait(testo)
    posta.peso = posta.peso + len(testo)


def manda(stanza: dict, id_utente: str, messaggio: dict) -> None:
    spedisci(stanza, id_utente, json.dumps(messaggio))


def manda_a_tutti(stanza: dict, messaggio: dict, tranne: str | None = None) -> None:
    spedisci_a_tutti(stanza, json.dumps(messaggio), tranne)


def spedisci_a_tutti(stanza: dict, testo: str, tranne: str | None = None) -> None:
    for id_utente in list(stanza["posta"]):
        if id_utente != tranne:
            spedisci(stanza, id_utente, testo)


def cambia(stanza: dict) -> None:
    """Da chiamare dopo ogni modifica alla stanza: sistema le conseguenze, segna da salvare e avvisa tutti."""
    ferma_schermo_senza_permesso(stanza)
    controlla_fine(stanza)
    controlla_oggetti(stanza)
    aggiorna_chiamata(stanza)
    stanza["da_salvare"] = True
    manda_a_tutti(stanza, {"tipo": "stato", "stato": stato_pubblico(stanza)})


def fai_intanto(lavoro: Coroutine) -> None:
    """Fa partire un lavoro lento senza aspettarlo."""
    compito = asyncio.create_task(lavoro)
    # asyncio dimentica i compiti che nessuno tiene da parte
    compiti_in_corso.add(compito)
    compito.add_done_callback(compiti_in_corso.discard)


def controlla_fine(stanza: dict) -> None:
    """Quando il timer arriva alla fine, fa partire una volta sola `annuncia_fine`."""
    finita = stanza["timer"]["fase"] == "fine"
    if finita and not stanza["fine_annunciata"]:
        fai_intanto(annuncia_fine(stanza, collegati(stanza)))
    stanza["fine_annunciata"] = finita


async def annuncia_fine(stanza: dict, presenti: list[str]) -> None:
    """Il gruppo ha finito insieme: prima si segnano streak e bonus, poi il sito può chiudere le sessioni."""
    await segna_studio(stanza, presenti)
    manda_a_tutti(stanza, {"tipo": "sessione_finita", "presenti": presenti})


async def segna_studio(stanza: dict, presenti: list[str]) -> None:
    """Streak, bonus e oggetto di oggi. Chiamarla più volte non conta doppio."""
    try:
        await asyncio.to_thread(progressi.segna_studio, stanza["codice"], presenti, stanza["id_aula"])
    except Exception:
        # senza database si perde il bonus, ma il gruppo deve poter andare avanti lo stesso
        registro.exception("studio, stanza %s", stanza["codice"])
    await aggiorna_oggetti(stanza)  # può esserne appena arrivato uno


def controlla_oggetti(stanza: dict) -> None:
    """Gli oggetti nella scena sono dell'aula: se è cambiata si richiedono."""
    if stanza["oggetti_per"] != stanza["id_aula"]:
        stanza["oggetti_per"] = stanza["id_aula"]
        fai_intanto(aggiorna_oggetti(stanza))


def leggi_oggetti(id_aula: str) -> dict | None:
    with Database() as db:
        aula = aule.leggi_aula(db, id_aula)
        if aula is None:
            return None
        return progressi.oggetti_di(db, aula)


async def aggiorna_oggetti(stanza: dict) -> None:
    id_aula = stanza["id_aula"]
    try:
        nuova = await asyncio.to_thread(leggi_oggetti, id_aula)
    except Exception:
        # la scena resta com'è: senza oggetti si studia lo stesso
        registro.exception("oggetti, stanza %s", stanza["codice"])
        return
    if stanza["id_aula"] != id_aula or nuova is None:
        return  # intanto è entrato qualcuno e l'aula è un'altra, oppure è stata cancellata con l'amicizia
    if nuova != stanza["stanza_mese"]:
        stanza["stanza_mese"] = nuova
        cambia(stanza)


def conta_studio(stanza: dict) -> None:
    """Si conta mentre si studia, senza aspettare la fine: così chi cade o esce prima non perde niente."""
    if ora_adesso() < stanza["conta_alle"]:
        return
    stanza["conta_alle"] = ora_adesso() + SECONDI_TRA_CONTE
    presenti = collegati(stanza)
    if len(presenti) >= 2 or (len(presenti) == 1 and stanza["tipo_aula"] == "solo"):
        fai_intanto(segna_studio(stanza, presenti))


def ferma_schermo_senza_permesso(stanza: dict) -> None:
    """Chi perde il permesso smette di condividere, e con lo schermo finisce il permesso di scriverci sopra."""
    id_schermo = schermo_di(stanza)
    if id_schermo is not None:
        persona = stanza["persone"][id_schermo]
        if "schermo" not in permessi_di(stanza, persona):
            persona["mostra"] = None
            id_schermo = None

    if id_schermo is None:
        svuota_foglio(stanza, stanza["foglio_schermo"])
        for persona in stanza["persone"].values():
            if "scrivi_su_schermo" in persona["permessi_dati"]:
                persona["permessi_dati"].remove("scrivi_su_schermo")
        restano = []
        for richiesta in stanza["richieste"]:
            if richiesta["cosa"] != "scrivi_su_schermo":
                restano.append(richiesta)
        stanza["richieste"] = restano


# --- entrare, cadere, uscire ---


def controlla_posto(stanza: dict, id_utente: str) -> None:
    if id_utente in stanza["allontanati"]:
        raise Rifiuto("allontanato", "The host removed you from this room.")
    if id_utente not in stanza["persone"] and len(stanza["persone"]) >= MASSIMO_PERSONE:
        raise Rifiuto("stanza_piena", "This room is full.")


async def porta_nell_aula(stanza: dict, id_utente: str) -> None:
    """Se entra una persona nuova l'aula diventa quella di chi c'è adesso più lei: la stanza resta la stessa.

    In un gruppo non succede mai: chi non ne fa parte lo ha già fermato `stanza_per`.
    """
    if stanza["tipo_aula"] == "gruppo" or id_utente in stanza["persone_aula"]:
        return
    async with apertura:  # chi entra nello stesso istante si mette in fila, e la stanza intanto non si chiude
        if stanze_aperte.get(stanza["codice"]) is not stanza:
            raise Rifiuto("stanza_non_trovata", STANZA_NON_TROVATA)
        if id_utente in stanza["persone_aula"]:
            return  # è entrata adesso da un'altra scheda
        controlla_posto(stanza, id_utente)
        persone = list(stanza["persone"]) + [id_utente]
        aula = await asyncio.to_thread(sposta_nell_aula, stanza["codice"], persone, stanza["luogo"])
        stanza["id_aula"] = aula["id"]
        stanza["tipo_aula"] = aula["tipo"]
        stanza["persone_aula"] = persone


def sposta_nell_aula(codice: str, persone: list[str], luogo: str) -> dict:
    with Database() as db:
        iscritte = []
        for id_utente in persone:
            # chi ha appena cancellato l'account ha ancora il posto per tre minuti, ma non può più avere un'aula
            if db.leggi_uno("SELECT id FROM utenti WHERE id = ?", (id_utente,)) is not None:
                iscritte.append(id_utente)
        aula = aule.aula_di(db, iscritte)
        aule.segna_apertura(db, aula["id"], luogo)
        db.esegui("DELETE FROM stanze_aule WHERE codice = ?", (codice,))
        apri_nell_aula(db, aula["id"], codice)
    return aula


def apri_nell_aula(db: Database, id_aula: str, codice: str) -> None:
    """Se c'è ancora la riga di un'altra stanza, questa prende il suo posto."""
    db.esegui(
        """INSERT INTO stanze_aule (id_aula, codice) VALUES (?, ?)
           ON CONFLICT (id_aula) DO UPDATE SET codice = excluded.codice""",
        (id_aula, codice),
    )


def fai_entrare(stanza: dict, utente: dict) -> Posta:
    """Fa entrare una persona nuova o fa rientrare chi era caduto. Restituisce la sua posta."""
    id_utente = utente["id"]
    controlla_posto(stanza, id_utente)
    persona = stanza["persone"].get(id_utente)
    if persona is None:
        persona = nuova_persona(utente)
        persona["permessi_dati"] = permessi_iniziali(stanza)
        if id_utente == stanza["host"]:
            persona["ruolo"] = "teacher"  # quello che resterà se passa ad altri il ruolo di host
        stanza["persone"][id_utente] = persona
    stanza["inviti"].pop(id_utente, None)  # ha risposto alla chiamata

    if id_utente in stanza["posta"]:
        # stesso account in un'altra scheda, oppure è rientrato prima che ci accorgessimo della caduta
        congeda(stanza, id_utente, "altro_dispositivo", "You joined this room from another tab or device.")

    # soprannome e avatar possono essere cambiati dall'ultima volta
    persona["soprannome"] = utente["soprannome"]
    persona["avatar"] = avatar_di(utente)
    persona["caduta_alle"] = None
    stanza["vuota_da"] = None

    posta = Posta()
    stanza["posta"][id_utente] = posta
    controlla_host(stanza)
    livekit = accesso_chiamata(stanza, persona)
    manda(stanza, id_utente, {"tipo": "benvenuto", "stato": stato_pubblico(stanza), "livekit": livekit})
    for id_altro in stanza["foto"]:
        manda(stanza, id_utente, messaggio_foto(stanza, id_altro))
    spedisci(stanza, id_utente, testo_del_foglio(stanza, stanza["foglio"]))
    if schermo_di(stanza) is not None:
        spedisci(stanza, id_utente, testo_del_foglio(stanza, FOGLIO_SCHERMO))
    cambia(stanza)
    return posta


def chiudi_canale(stanza: dict, id_utente: str, numero: int) -> None:
    """Un numero nella posta dice a `consegna_posta` di chiudere il canale."""
    posta = stanza["posta"].pop(id_utente, None)
    if posta is None:
        return
    if posta.full():
        while not posta.empty():
            posta.get_nowait()
    posta.put_nowait(numero)


def congeda(stanza: dict, id_utente: str, codice: str, messaggio: str) -> None:
    """Chiude il canale di una persona spiegandole il motivo."""
    manda(stanza, id_utente, {"tipo": "errore", "codice": codice, "messaggio": messaggio})
    chiudi_canale(stanza, id_utente, CHIUSURA_DEFINITIVA)


def segna_caduta(stanza: dict, id_utente: str) -> None:
    """La persona non è più collegata, ma le teniamo posto, ruolo e permessi per qualche minuto."""
    stanza["posta"].pop(id_utente, None)
    persona = stanza["persone"].get(id_utente)
    if persona is not None:
        persona["caduta_alle"] = ora_adesso()
        if schermo_di(stanza) == id_utente:
            persona["mostra"] = None  # altrimenti per 3 minuti nessun altro potrebbe condividere
    segna_se_vuota(stanza)


def segna_se_vuota(stanza: dict) -> None:
    if not stanza["posta"] and stanza["vuota_da"] is None:
        stanza["vuota_da"] = ora_adesso()


def se_ne_va(stanza: dict, id_utente: str) -> None:
    """Uscita da soli, o caduta senza ritorno. Gli altri lo ricordano a fine sessione, e per questo si avvisano.

    Di chi viene mandato via non si dice niente: sparisce e basta.
    """
    togli_persona(stanza, id_utente)
    manda_a_tutti(stanza, {"tipo": "uscito", "id_utente": id_utente})


def togli_persona(stanza: dict, id_utente: str) -> None:
    """Uscita vera: il posto si libera e di quella persona non resta niente."""
    stanza["persone"].pop(id_utente, None)
    fai_intanto(sistema_tempo(progressi.lascia_la_stanza, stanza["codice"], id_utente))
    stanza["posta"].pop(id_utente, None)
    stanza["foto"].pop(id_utente, None)
    if id_utente in stanza["coda_mani"]:
        stanza["coda_mani"].remove(id_utente)
    if stanza["turno"] == id_utente:
        stanza["turno"] = None
    restano = []
    for richiesta in stanza["richieste"]:
        if richiesta["id_utente"] != id_utente:
            restano.append(richiesta)
    stanza["richieste"] = restano
    segna_se_vuota(stanza)
    if stanza["host"] == id_utente:
        cambia_host(stanza)


def scegli_sostituto(stanza: dict) -> str | None:
    """Il primo teacher collegato, altrimenti chi è in stanza da più tempo."""
    presenti = collegati(stanza)
    for id_utente in presenti:
        if stanza["persone"][id_utente]["ruolo"] == "teacher":
            return id_utente
    if presenti:
        return presenti[0]
    return None


def cambia_host(stanza: dict) -> None:
    """L'host se n'è andato davvero: il sostituto prende il suo posto."""
    nuovo = stanza["supplente"]
    if nuovo not in stanza["posta"]:
        nuovo = scegli_sostituto(stanza)
    if nuovo is None:
        # non c'è più nessuno: se entra qualcuno prima della chiusura, lo sceglie `controlla_host`
        stanza["host"] = None
        stanza["supplente"] = None
    else:
        diventa_host(stanza, nuovo)


def diventa_host(stanza: dict, id_utente: str) -> None:
    stanza["host"] = id_utente
    stanza["supplente"] = None
    stanza["persone"][id_utente]["ruolo"] = "teacher"  # quello che resterà quando passerà il ruolo ad altri


def controlla_host(stanza: dict) -> bool:
    """La regola quando l'host cade. Restituisce True se è cambiato chi comanda.

    Se l'host manca per 15 secondi comanda un sostituto. Se torna entro 3 minuti riprende il suo ruolo,
    altrimenti il suo posto si libera e il sostituto diventa host (lo fa `togli_persona`).
    """
    prima = chi_comanda(stanza)
    if stanza["host"] is None:
        nuovo = scegli_sostituto(stanza)
        if nuovo is not None:
            diventa_host(stanza, nuovo)
    elif stanza["host"] in stanza["posta"]:
        stanza["supplente"] = None
        stanza["senza_host_da"] = None
    elif stanza["senza_host_da"] is None:
        stanza["senza_host_da"] = ora_adesso()
    elif ora_adesso() - stanza["senza_host_da"] >= SECONDI_SENZA_HOST:
        if stanza["supplente"] not in stanza["posta"]:
            stanza["supplente"] = scegli_sostituto(stanza)
    return chi_comanda(stanza) != prima


# --- messaggi dal sito: ogni tipo ha un modello, che controlla i campi, e una funzione che lo esegue ---


class MessaggioEntra(BaseModel):
    token: str = Field(max_length=200)


class MessaggioVuoto(BaseModel):
    """Per i messaggi che hanno solo il tipo."""


class MessaggioMano(BaseModel):
    alzata: bool


class MessaggioPassaTurno(BaseModel):
    id_utente: str | None  # None: il turno finisce e non parla nessuno in particolare


class MessaggioRuolo(BaseModel):
    id_utente: str
    ruolo: str = Field(pattern="^(host|teacher|student)$")


class MessaggioAllontana(BaseModel):
    id_utente: str


class MessaggioChiediPermesso(BaseModel):
    cosa: str = Field(pattern="^(lavagna|schermo|scrivi_su_schermo)$")


class MessaggioTogliPermesso(MessaggioChiediPermesso):
    id_utente: str


class MessaggioRispondiPermesso(MessaggioTogliPermesso):
    concesso: bool


class MessaggioChat(BaseModel):
    testo: str = Field(min_length=1, max_length=500)


class MessaggioReazione(BaseModel):
    nome: str = Field(pattern="^[a-z_]{1,20}$")


class MessaggioMostra(BaseModel):
    cosa: str = Field(pattern="^(foto|video|cartello|schermo|niente)$")
    immagine: str = Field(default="", max_length=MASSIMO_FOTO)
    testo: str = Field(default="", max_length=140)
    dal_vivo: bool = False


def pretendi_guida(stanza: dict, persona: dict) -> None:
    if ruolo_di(stanza, persona) == "student":
        raise Rifiuto("permesso_negato", "Only the host or a teacher can do this.")


def pretendi_host(stanza: dict, persona: dict) -> None:
    if ruolo_di(stanza, persona) != "host":
        raise Rifiuto("permesso_negato", "Only the host can do this.")


def persona_indicata(stanza: dict, id_utente: str) -> dict:
    persona = stanza["persone"].get(id_utente)
    if persona is None:
        raise Rifiuto("persona_assente", "This person is no longer in the room.")
    return persona


def su_esci(stanza: dict, persona: dict, messaggio: MessaggioVuoto) -> None:
    chiudi_canale(stanza, persona["id"], CHIUSURA_DEFINITIVA)
    se_ne_va(stanza, persona["id"])
    cambia(stanza)


def su_mano(stanza: dict, persona: dict, messaggio: MessaggioMano) -> None:
    coda = stanza["coda_mani"]
    if messaggio.alzata and persona["id"] not in coda:
        coda.append(persona["id"])
    if not messaggio.alzata and persona["id"] in coda:
        coda.remove(persona["id"])
    cambia(stanza)


def su_passa_turno(stanza: dict, persona: dict, messaggio: MessaggioPassaTurno) -> None:
    ha_il_turno = stanza["turno"] == persona["id"]
    spiega = modalita.chi_spiega(stanza) == persona["id"]
    if messaggio.id_utente is None and ha_il_turno:
        stanza["turno"] = None  # chi ha finito di parlare può chiudere il proprio turno
        cambia(stanza)
        return
    if not spiega:
        pretendi_guida(stanza, persona)
    if messaggio.id_utente is not None:
        persona_indicata(stanza, messaggio.id_utente)
        if messaggio.id_utente in stanza["coda_mani"]:
            stanza["coda_mani"].remove(messaggio.id_utente)
    stanza["turno"] = messaggio.id_utente
    cambia(stanza)


def su_ruolo(stanza: dict, persona: dict, messaggio: MessaggioRuolo) -> None:
    pretendi_host(stanza, persona)
    altra = persona_indicata(stanza, messaggio.id_utente)
    if altra["id"] == persona["id"]:
        raise Rifiuto("mossa_non_valida", "To change your role, make someone else the host first.")
    if altra["id"] == stanza["host"]:
        raise Rifiuto("mossa_non_valida", "The host is only away for a moment.")
    if messaggio.ruolo == "host":
        if stanza["supplente"] is not None:
            raise Rifiuto("mossa_non_valida", "You are only filling in for the host.")
        diventa_host(stanza, altra["id"])
    else:
        altra["ruolo"] = messaggio.ruolo
        # il ruolo decide da capo cosa può fare: i permessi dati prima non valgono più
        altra["permessi_dati"] = permessi_iniziali(stanza)
        altra["penna_tolta"] = False
    cambia(stanza)


def su_allontana(stanza: dict, persona: dict, messaggio: MessaggioAllontana) -> None:
    pretendi_host(stanza, persona)
    altra = persona_indicata(stanza, messaggio.id_utente)
    if altra["id"] in [persona["id"], stanza["host"]]:
        raise Rifiuto("mossa_non_valida", "The host can't be removed.")
    stanza["allontanati"].append(altra["id"])
    congeda(stanza, altra["id"], "allontanato", "The host removed you from this room.")
    togli_persona(stanza, altra["id"])
    cambia(stanza)


def pretendi_di_decidere(stanza: dict, persona: dict, cosa: str) -> None:
    """Sullo schermo di qualcuno decide solo lui; per il resto host e teacher."""
    if cosa == "scrivi_su_schermo":
        if schermo_di(stanza) != persona["id"]:
            raise Rifiuto("permesso_negato", "Only the person sharing the screen can decide this.")
    else:
        pretendi_guida(stanza, persona)


def togli_richiesta(stanza: dict, id_utente: str, cosa: str) -> None:
    richiesta = {"id_utente": id_utente, "cosa": cosa}
    if richiesta in stanza["richieste"]:
        stanza["richieste"].remove(richiesta)


def su_chiedi_permesso(stanza: dict, persona: dict, messaggio: MessaggioChiediPermesso) -> None:
    if messaggio.cosa in permessi_di(stanza, persona):
        return
    if messaggio.cosa == "scrivi_su_schermo" and schermo_di(stanza) is None:
        raise Rifiuto("mossa_non_valida", "Nobody is sharing a screen.")
    richiesta = {"id_utente": persona["id"], "cosa": messaggio.cosa}
    if richiesta not in stanza["richieste"]:
        stanza["richieste"].append(richiesta)
    cambia(stanza)


def su_rispondi_permesso(stanza: dict, persona: dict, messaggio: MessaggioRispondiPermesso) -> None:
    """Vale anche senza richiesta: un teacher può dare la penna di sua iniziativa."""
    pretendi_di_decidere(stanza, persona, messaggio.cosa)
    altra = persona_indicata(stanza, messaggio.id_utente)
    togli_richiesta(stanza, altra["id"], messaggio.cosa)
    if messaggio.concesso and messaggio.cosa not in altra["permessi_dati"]:
        altra["permessi_dati"].append(messaggio.cosa)
    if messaggio.concesso and messaggio.cosa == "lavagna":
        altra["penna_tolta"] = False
    cambia(stanza)


def su_togli_permesso(stanza: dict, persona: dict, messaggio: MessaggioTogliPermesso) -> None:
    pretendi_di_decidere(stanza, persona, messaggio.cosa)
    altra = persona_indicata(stanza, messaggio.id_utente)
    togli_richiesta(stanza, altra["id"], messaggio.cosa)
    if messaggio.cosa in altra["permessi_dati"]:
        altra["permessi_dati"].remove(messaggio.cosa)
        if messaggio.cosa == "lavagna":
            altra["penna_tolta"] = True
    cambia(stanza)


def su_chat(stanza: dict, persona: dict, messaggio: MessaggioChat) -> None:
    if modalita.silenzio(stanza):
        raise Rifiuto("silenzio", "Chat opens again at the next break.")
    manda_a_tutti(stanza, {"tipo": "chat", "da": persona["id"], "testo": messaggio.testo}, tranne=persona["id"])


def su_reazione(stanza: dict, persona: dict, messaggio: MessaggioReazione) -> None:
    manda_a_tutti(stanza, {"tipo": "reazione", "da": persona["id"], "nome": messaggio.nome}, tranne=persona["id"])


def su_mostra(stanza: dict, persona: dict, messaggio: MessaggioMostra) -> None:
    """L'avatar tira fuori qualcosa. Le immagini di video e schermo viaggiano su LiveKit: qui si annunciano."""
    if messaggio.cosa == "foto":
        controlla_immagine(messaggio.immagine)
    if messaggio.cosa == "schermo":
        if "schermo" not in permessi_di(stanza, persona):
            raise Rifiuto("permesso_negato", "Ask the host or a teacher to share your screen.")
        if schermo_di(stanza) not in [None, persona["id"]]:
            raise Rifiuto("schermo_occupato", "Someone else is sharing their screen.")

    stanza["foto"].pop(persona["id"], None)
    if messaggio.cosa == "niente":
        persona["mostra"] = None
    else:
        persona["mostra"] = {"cosa": messaggio.cosa, "testo": messaggio.testo, "dal_vivo": messaggio.dal_vivo}
    if messaggio.cosa == "foto":
        stanza["foto"][persona["id"]] = messaggio.immagine
        manda_a_tutti(stanza, messaggio_foto(stanza, persona["id"]), tranne=persona["id"])
    cambia(stanza)


def su_voce(stanza: dict, persona: dict, messaggio: MessaggioVuoto) -> None:
    """Un token fresco, che il sito chiede un attimo prima di collegarsi alla chiamata."""
    segna_risposta(stanza, persona)  # chi rientra con un tocco è tornato
    manda(stanza, persona["id"], {"tipo": "voce", "livekit": accesso_chiamata(stanza, persona)})


def su_voce_collegata(stanza: dict, persona: dict, messaggio: MessaggioVuoto) -> None:
    """I permessi possono essere cambiati tra la creazione del token e il collegamento."""
    if chiamata_accesa():
        chiamate_aperte.add(stanza["codice"])
        avvisa_livekit(stanza["codice"])


def su_ci_sono(stanza: dict, persona: dict, messaggio: MessaggioVuoto) -> None:
    """La risposta a "Still here?", anche in ritardo."""
    segna_risposta(stanza, persona)


def messaggio_foto(stanza: dict, id_utente: str) -> dict:
    """La foto viaggia da sola: non sta nello stato, che parte spesso e deve restare leggero."""
    return {"tipo": "mostra", "da": id_utente, "cosa": "foto", "immagine": stanza["foto"][id_utente]}


def controlla_immagine(immagine: str) -> None:
    """Solo foto vere: un SVG può contenere codice."""
    trovato = re.match("data:image/(jpeg|png|webp);base64,", immagine)
    if trovato is None:
        raise Rifiuto("immagine_non_valida", "This image can't be shown. Try a JPG or PNG.")
    try:
        base64.b64decode(immagine[trovato.end() :], validate=True)
    except ValueError:
        raise Rifiuto("immagine_non_valida", "This image can't be shown. Try a JPG or PNG.")


# --- timer e giochi: le regole stanno in modalita.py ---


class MessaggioTimer(BaseModel):
    azione: str = Field(pattern="^(avvia|pausa|salta)$")


def su_timer(stanza: dict, persona: dict, messaggio: MessaggioTimer) -> None:
    pretendi_guida(stanza, persona)
    if modalita.controlla_tempo(stanza):
        cambia(stanza)  # il tempo era appena scaduto: il comando vale per la fase nuova
    modalita.comanda_timer(stanza, messaggio.azione)
    cambia(stanza)


class MessaggioModalita(BaseModel):
    modalita: str = Field(pattern="^(" + MODALITA + ")$")
    impostazioni: Impostazioni = Impostazioni()


def su_modalita(stanza: dict, persona: dict, messaggio: MessaggioModalita) -> None:
    """Il gruppo resta insieme, con la stessa lavagna e la stessa chiamata: riparte solo il gioco."""
    pretendi_host(stanza, persona)
    if stanza["timer"]["fase"] not in ["attesa", "fine"]:
        raise Rifiuto("mossa_non_valida", "Finish this session before switching study mode.")
    cambia_modalita(stanza, messaggio.modalita, messaggio.impostazioni)
    cambia(stanza)


def cambia_modalita(stanza: dict, scelta: str, impostazioni: Impostazioni) -> None:
    stanza["modalita"] = scelta
    stanza["impostazioni"] = impostazioni.model_dump()
    stanza["timer"] = modalita.nuovo_timer()
    stanza["gioco"] = modalita.nuovo_gioco(scelta)


class MessaggioGioco(BaseModel, extra="allow"):
    """Gli altri campi dipendono dall'azione: li controlla il modello scritto in modalita.AZIONI_GIOCO."""

    azione: str


def su_gioco(stanza: dict, persona: dict, messaggio: MessaggioGioco) -> None:
    if messaggio.azione not in modalita.AZIONI_GIOCO:
        raise Rifiuto("messaggio_sbagliato", "This message is not valid.")
    modello, funzione, dove_vale = modalita.AZIONI_GIOCO[messaggio.azione]
    if stanza["modalita"] not in dove_vale:
        raise Rifiuto("mossa_non_valida", "This doesn't work in this study mode.")
    if messaggio.azione in modalita.AZIONI_DELLA_GUIDA:
        pretendi_guida(stanza, persona)
    mossa = controlla_campi(modello, messaggio.model_dump())
    if modalita.controlla_tempo(stanza):
        cambia(stanza)  # il tempo era appena scaduto: la mossa vale per la fase nuova
    funzione(stanza, persona["id"], mossa)
    modalita.controlla_tempo(stanza)  # se era l'ultima risposta che mancava si va subito avanti
    cambia(stanza)


# --- la lavagna ---
# Ognuno ha sul suo schermo solo il foglio di adesso. Lo riceve intero quando entra e quando si cambia pagina,
# poi riceve solo i pezzi nuovi. Per questo i tratti non passano da `cambia`: lo stato non li contiene.

# x, y e pressione della penna vanno da 0 a 1: così il disegno è uguale su schermi di ogni misura
Frazione = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
Punto = Annotated[list[Frazione], Field(min_length=2, max_length=3)]


class MessaggioFoglio(BaseModel):
    foglio: int = Field(ge=1)
    sfondo: str | None = Field(default=None, max_length=MASSIMO_SFONDO)
    tutti: bool = False  # da adesso ci scrivono tutti


class MessaggioTratto(BaseModel):
    foglio: int
    id: str = Field(pattern="^[A-Za-z0-9-]{1,40}$")
    strumento: str = Field(pattern="^(penna|evidenziatore|linea|rettangolo|cerchio)$")
    colore: str = Field(pattern="^#[0-9a-fA-F]{6}$")
    spessore: float = Field(gt=0, le=0.1, allow_inf_nan=False)  # rispetto alla larghezza della pagina
    punti: list[Punto] = Field(min_length=1, max_length=MASSIMO_PUNTI_MESSAGGIO)


class MessaggioCancellaTratto(BaseModel):
    foglio: int
    id: str = Field(max_length=40)


class MessaggioPulisci(BaseModel):
    foglio: int


def su_foglio(stanza: dict, persona: dict, messaggio: MessaggioFoglio) -> None:
    """Cambia pagina o sfondo per tutti. Il numero dopo l'ultimo crea un foglio nuovo.

    La pagina di un PDF (`sfondo` e `tutti`) la mette chiunque, il resto lo fa solo chi guida.
    """
    numero = messaggio.foglio
    if messaggio.tutti and messaggio.sfondo is not None:
        # sempre su un foglio nuovo: se due la mandano insieme, il numero che ha scelto il sito è già preso
        numero = len(stanza["fogli"]) + 1
        if persona["penna_tolta"] and "lavagna" not in permessi_di(stanza, persona):
            raise Rifiuto("permesso_negato", "The host turned off your pen, so you can't add pages.")
    elif modalita.chi_spiega(stanza) != persona["id"]:
        pretendi_guida(stanza, persona)
    if numero > MASSIMO_FOGLI:
        raise Rifiuto("lavagna_piena", "This board has no room for more pages.")
    if numero > len(stanza["fogli"]) + 1:
        raise Rifiuto("mossa_non_valida", "This page does not exist yet.")
    # `sfondo` assente vuol dire "lascialo com'è", null vuol dire "toglilo"
    sfondo_indicato = "sfondo" in messaggio.model_fields_set
    if messaggio.sfondo is not None:
        controlla_immagine(messaggio.sfondo)

    if numero > len(stanza["fogli"]):
        stanza["fogli"].append(nuovo_foglio())
    if sfondo_indicato:
        foglio = stanza["fogli"][numero - 1]
        foglio["sfondo"] = messaggio.sfondo
        foglio["sfondo_cambiato"] = True
        segna_foglio(stanza, foglio)
    if messaggio.tutti:
        apri_lavagna_a_tutti(stanza)
    stanza["foglio"] = numero
    spedisci_a_tutti(stanza, testo_del_foglio(stanza, numero))
    cambia(stanza)


def apri_lavagna_a_tutti(stanza: dict) -> None:
    """Dà la penna a chi c'è e, da adesso, a chi entra.

    Chi se l'è vista togliere resta senza, finché non gliela ridanno.
    """
    if stanza["lavagna_a_tutti"]:
        return
    stanza["lavagna_a_tutti"] = True
    for persona in stanza["persone"].values():
        if persona["penna_tolta"]:
            continue
        togli_richiesta(stanza, persona["id"], "lavagna")
        if "lavagna" not in persona["permessi_dati"]:
            persona["permessi_dati"].append("lavagna")


def testo_del_foglio(stanza: dict, numero: int) -> str:
    """Il messaggio `foglio`, con tutto quello che c'è sopra, già scritto in JSON."""
    foglio = foglio_indicato(stanza, numero)
    inizio = json.dumps({"tipo": "foglio", "foglio": numero, "sfondo": foglio["sfondo"]})
    # i tratti si aggiungono prima della graffa finale: vedi perché in `testo_dei_tratti`
    return inizio[:-1] + ', "tratti": ' + testo_dei_tratti(foglio) + "}"


def testo_dei_tratti(foglio: dict) -> str:
    """Tutti i tratti in JSON, per il sito e per il database.

    Il testo di ogni tratto si tiene da parte e si rifà solo se il tratto è cambiato: rifarli tutti ogni volta,
    con la lavagna piena, fermava il server per secondi.
    """
    testi = []
    for id_tratto, tratto in foglio["tratti"].items():
        if id_tratto not in foglio["testi"]:
            foglio["testi"][id_tratto] = json.dumps(tratto)
        testi.append(foglio["testi"][id_tratto])
    return "[" + ", ".join(testi) + "]"


def segna_foglio(stanza: dict, foglio: dict) -> None:
    """Il foglio andrà nel database al prossimo salvataggio."""
    foglio["cambiato"] = True
    stanza["da_salvare"] = True


def foglio_indicato(stanza: dict, numero: int) -> dict:
    if numero == FOGLIO_SCHERMO:
        return stanza["foglio_schermo"]
    if numero < 1 or numero > len(stanza["fogli"]):
        raise Rifiuto("mossa_non_valida", "This page does not exist yet.")
    return stanza["fogli"][numero - 1]


def permesso_del_foglio(numero: int) -> str:
    if numero == FOGLIO_SCHERMO:
        return "scrivi_su_schermo"
    return "lavagna"


def pretendi_penna(stanza: dict, persona: dict, numero: int) -> None:
    if permesso_del_foglio(numero) not in permessi_di(stanza, persona):
        raise Rifiuto("permesso_negato", "Ask for the pen first.")


def su_tratto(stanza: dict, persona: dict, messaggio: MessaggioTratto) -> None:
    """Un tratto nuovo, oppure altri punti per un tratto che la stessa persona sta ancora disegnando."""
    pretendi_penna(stanza, persona, messaggio.foglio)
    foglio = foglio_indicato(stanza, messaggio.foglio)
    punti = []
    for punto in messaggio.punti:
        arrotondato = []
        for numero in punto:
            arrotondato.append(round(numero, 4))
        punti.append(arrotondato)

    tratto = foglio["tratti"].get(messaggio.id)
    if tratto is None:
        tratto = {
            "id": messaggio.id,
            "da": persona["id"],
            "strumento": messaggio.strumento,
            "colore": messaggio.colore,
            "spessore": messaggio.spessore,
            "punti": [],
        }
    if tratto["da"] != persona["id"]:
        raise Rifiuto("mossa_non_valida", "This line belongs to someone else.")
    controlla_spazio(stanza, foglio, tratto, len(punti))

    foglio["tratti"][messaggio.id] = tratto
    tratto["punti"].extend(punti)
    foglio["testi"].pop(messaggio.id, None)  # è cambiato: il suo testo va rifatto
    stanza["punti_lavagna"] = stanza["punti_lavagna"] + len(punti)
    segna_foglio(stanza, foglio)
    # agli altri bastano i punti nuovi
    pezzo = dict(tratto)
    pezzo["punti"] = punti
    pezzo["tipo"] = "tratto"
    pezzo["foglio"] = messaggio.foglio
    avvisa_del_foglio(stanza, persona, messaggio.foglio, pezzo)


def controlla_spazio(stanza: dict, foglio: dict, tratto: dict, quanti: int) -> None:
    """Rifiuta altri `quanti` punti se la lavagna diventerebbe troppo pesante."""
    if len(tratto["punti"]) + quanti > MASSIMO_PUNTI_TRATTO:
        raise Rifiuto("lavagna_piena", "This line is too long. Lift the pen and start a new one.")
    if tratto["id"] not in foglio["tratti"] and len(foglio["tratti"]) >= MASSIMO_TRATTI_FOGLIO:
        raise Rifiuto("lavagna_piena", "This page is full. Try a new one.")
    if stanza["punti_lavagna"] + quanti > MASSIMO_PUNTI_STANZA:
        raise Rifiuto("lavagna_piena", "The board is full. Erase something first.")


def avvisa_del_foglio(stanza: dict, persona: dict, numero: int, messaggio: dict) -> None:
    """Manda la modifica agli altri, ma solo se è su un foglio che hanno davanti."""
    if numero in [stanza["foglio"], FOGLIO_SCHERMO]:
        manda_a_tutti(stanza, messaggio, tranne=persona["id"])


def su_cancella_tratto(stanza: dict, persona: dict, messaggio: MessaggioCancellaTratto) -> None:
    pretendi_penna(stanza, persona, messaggio.foglio)
    foglio = foglio_indicato(stanza, messaggio.foglio)
    tratto = foglio["tratti"].get(messaggio.id)
    if tratto is None:
        return  # l'ha appena cancellato un altro
    if tratto["da"] != persona["id"]:
        # i tratti degli altri li toglie solo chi decide su quel foglio
        pretendi_di_decidere(stanza, persona, permesso_del_foglio(messaggio.foglio))
    del foglio["tratti"][messaggio.id]
    foglio["testi"].pop(messaggio.id, None)
    stanza["punti_lavagna"] = stanza["punti_lavagna"] - len(tratto["punti"])
    segna_foglio(stanza, foglio)
    avviso = {"tipo": "cancella_tratto", "da": persona["id"], "foglio": messaggio.foglio, "id": messaggio.id}
    avvisa_del_foglio(stanza, persona, messaggio.foglio, avviso)


def su_pulisci(stanza: dict, persona: dict, messaggio: MessaggioPulisci) -> None:
    """Toglie tutti i tratti e lascia lo sfondo."""
    pretendi_di_decidere(stanza, persona, permesso_del_foglio(messaggio.foglio))
    foglio = foglio_indicato(stanza, messaggio.foglio)
    svuota_foglio(stanza, foglio)
    segna_foglio(stanza, foglio)
    avviso = {"tipo": "pulisci", "da": persona["id"], "foglio": messaggio.foglio}
    avvisa_del_foglio(stanza, persona, messaggio.foglio, avviso)


def svuota_foglio(stanza: dict, foglio: dict) -> None:
    stanza["punti_lavagna"] = stanza["punti_lavagna"] - conta_punti(foglio)
    foglio["tratti"] = {}
    foglio["testi"] = {}


def conta_punti(foglio: dict) -> int:
    quanti = 0
    for tratto in foglio["tratti"].values():
        quanti = quanti + len(tratto["punti"])
    return quanti


# tipo del messaggio -> (modello che lo controlla, funzione che lo esegue)
AZIONI = {
    "esci": (MessaggioVuoto, su_esci),
    "mano": (MessaggioMano, su_mano),
    "passa_turno": (MessaggioPassaTurno, su_passa_turno),
    "ruolo": (MessaggioRuolo, su_ruolo),
    "allontana": (MessaggioAllontana, su_allontana),
    "chiedi_permesso": (MessaggioChiediPermesso, su_chiedi_permesso),
    "rispondi_permesso": (MessaggioRispondiPermesso, su_rispondi_permesso),
    "togli_permesso": (MessaggioTogliPermesso, su_togli_permesso),
    "chat": (MessaggioChat, su_chat),
    "reazione": (MessaggioReazione, su_reazione),
    "mostra": (MessaggioMostra, su_mostra),
    "timer": (MessaggioTimer, su_timer),
    "modalita": (MessaggioModalita, su_modalita),
    "gioco": (MessaggioGioco, su_gioco),
    "voce": (MessaggioVuoto, su_voce),
    "voce_collegata": (MessaggioVuoto, su_voce_collegata),
    "ci_sono": (MessaggioVuoto, su_ci_sono),
    "foglio": (MessaggioFoglio, su_foglio),
    "tratto": (MessaggioTratto, su_tratto),
    "cancella_tratto": (MessaggioCancellaTratto, su_cancella_tratto),
    "pulisci": (MessaggioPulisci, su_pulisci),
}


# --- la chiamata (LiveKit) ---

# voce, video e schermo passano da LiveKit, non da qui. Senza queste tre chiavi la stanza funziona, ma è muta
LIVEKIT_URL = os.environ.get("LIVEKIT_URL", "")
LIVEKIT_API_KEY = os.environ.get("LIVEKIT_API_KEY", "")
LIVEKIT_API_SECRET = os.environ.get("LIVEKIT_API_SECRET", "")

# il token serve solo a collegarsi: se dura poco, uno vecchio non ridà un permesso tolto
DURATA_TOKEN = timedelta(minutes=2)
SECONDI_PER_LIVEKIT = 5  # poi si lascia perdere: si riprova con `ricontrolla_chiamate`

# codici delle stanze da allineare su LiveKit. Le svuota un compito solo, in ordine
coda_chiamata: asyncio.Queue = asyncio.Queue()
RICONTROLLA = ""  # nella coda al posto di un codice: vedi `cerca_chiamate`

# stanze con una chiamata in corso, per quanto ne sappiamo. Delle altre a LiveKit non si chiede niente: ci mette più di
# un secondo a rispondere che non le conosce, e intanto chi aspetta un permesso resta in coda
chiamate_aperte: set[str] = set()


def chiamata_accesa() -> bool:
    return LIVEKIT_URL != "" and LIVEKIT_API_KEY != "" and LIVEKIT_API_SECRET != ""


def sorgenti_di(stanza: dict, persona: dict) -> list[str]:
    """Cosa può trasmettere. La "camera" serve a tutti: è anche il video della galleria mostrato dall'avatar.

    LiveKit si fida del nome che il sito dà alla traccia: uno schermo spacciato per "camera" passerebbe.
    """
    sorgenti = ["microphone", "camera"]
    if "schermo" in permessi_di(stanza, persona):
        sorgenti.append("screen_share")
        sorgenti.append("screen_share_audio")
    return sorgenti


def accesso_chiamata(stanza: dict, persona: dict) -> dict | None:
    """Indirizzo e token per collegarsi, oppure None se la chiamata non c'è."""
    if not chiamata_accesa():
        return None
    diritti = api.VideoGrants(
        room_join=True,
        room=stanza["codice"],
        can_publish_sources=sorgenti_di(stanza, persona),
        can_publish_data=False,  # i messaggi passano dal nostro canale, che li controlla
    )
    token = api.AccessToken(LIVEKIT_API_KEY, LIVEKIT_API_SECRET)
    token.with_identity(persona["id"])
    token.with_name(persona["soprannome"])
    token.with_grants(diritti)
    token.with_ttl(DURATA_TOKEN)
    return {"indirizzo": LIVEKIT_URL, "token": token.to_jwt()}


def avvisa_livekit(codice: str) -> None:
    """Prenota `allinea_chiamata` per questa stanza. Non aspetta la rete, quindi si può usare ovunque."""
    if codice in chiamate_aperte:
        coda_chiamata.put_nowait(codice)


def aggiorna_chiamata(stanza: dict) -> None:
    """Se è cambiato chi c'è o cosa può trasmettere, per qualunque motivo, LiveKit va avvisato."""
    sorgenti = {}
    for persona in stanza["persone"].values():
        sorgenti[persona["id"]] = sorgenti_di(stanza, persona)
    if sorgenti != stanza["sorgenti"]:
        stanza["sorgenti"] = sorgenti
        avvisa_livekit(stanza["codice"])


def ricontrolla_chiamate() -> None:
    """Ogni dieci secondi: rimedia ai guasti di rete e a chi, allontanato, si ricollega con un token rimasto valido."""
    if chiamata_accesa() and coda_chiamata.empty():
        coda_chiamata.put_nowait(RICONTROLLA)


async def segui_coda_chiamata() -> None:
    """Gira finché il server è acceso. È uno solo: così due cambi vicini non arrivano a LiveKit al contrario."""
    async with api.LiveKitAPI(LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET) as livekit:
        while True:
            codice = await coda_chiamata.get()
            try:
                await asyncio.wait_for(fai_lavoro_chiamata(livekit, codice), SECONDI_PER_LIVEKIT)
            except Exception as guasto:
                # senza LiveKit manca la voce, ma la stanza deve continuare
                registro.warning("chiamata, stanza %s: %r", codice, guasto)


async def fai_lavoro_chiamata(livekit: api.LiveKitAPI, codice: str) -> None:
    if codice == RICONTROLLA:
        await cerca_chiamate(livekit)
    else:
        await allinea_chiamata(livekit, codice)


async def cerca_chiamate(livekit: api.LiveKitAPI) -> None:
    """Le chiamate in corso le dice LiveKit: un sito manomesso può collegarsi senza mandarci `voce_collegata`."""
    elenco = await livekit.room.list_rooms(api.ListRoomsRequest())
    for aperta in elenco.rooms:
        if aperta.name in stanze_aperte:
            chiamate_aperte.add(aperta.name)
    for codice in chiamate_aperte:
        avvisa_livekit(codice)


async def allinea_chiamata(livekit: api.LiveKitAPI, codice: str) -> None:
    """Confronta chi è in chiamata con chi è nella stanza in questo momento, e corregge le differenze."""
    stanza = stanze_aperte.get(codice)
    if stanza is None:
        await se_esiste(livekit.room.delete_room(api.DeleteRoomRequest(room=codice)))
        chiamate_aperte.discard(codice)
        return
    elenco = await se_esiste(livekit.room.list_participants(api.ListParticipantsRequest(room=codice)))
    if elenco is None:
        chiamate_aperte.discard(codice)  # sono usciti tutti
        segna_presenti(stanza, [])
        return
    chiamate_aperte.add(codice)  # se qualcuno è entrato mentre LiveKit rispondeva di no alla domanda prima
    presenti = []
    for partecipante in elenco.participants:
        id_utente = partecipante.identity
        persona = stanza["persone"].get(id_utente)
        if persona is None or persona["presenza"]["assente"]:
            # LiveKit rinnova da solo i token, per 10 minuti alla volta: qui si annullano quelli dati prima di adesso
            annulla_prima_di = int(time.time())
            if id_utente in stanza["allontanati"]:
                # anche quelli di questo secondo. Per gli altri no: se tornano subito, il token nuovo deve valere
                annulla_prima_di += 1
            uscita = api.RoomParticipantIdentity(room=codice, identity=id_utente, revoke_token_ts=annulla_prima_di)
            await se_esiste(livekit.room.remove_participant(uscita))
            continue
        presenti.append(id_utente)
        giuste = []
        for sorgente in sorgenti_di(stanza, persona):
            giuste.append(api.TrackSource.Value(sorgente.upper()))
        if sorted(partecipante.permission.can_publish_sources) != sorted(giuste):
            permesso = api.ParticipantPermission(can_subscribe=True, can_publish=True, can_publish_sources=giuste)
            cambio = api.UpdateParticipantRequest(room=codice, identity=id_utente, permission=permesso)
            await se_esiste(livekit.room.update_participant(cambio))
    segna_presenti(stanza, presenti)


def segna_presenti(stanza: dict, presenti: list[str]) -> None:
    """Aggiorna chi è in chiamata con quello che dice LiveKit, e avvisa la stanza se è cambiato qualcosa."""
    if sorted(presenti) != sorted(stanza["in_chiamata"]):
        stanza["in_chiamata"] = presenti
        cambia(stanza)


async def se_esiste(richiesta: Coroutine):
    """Il risultato della richiesta, oppure None se la persona è appena uscita o nessuno si era mai collegato."""
    try:
        return await richiesta
    except api.ServerError as guasto:
        if guasto.code != "not_found":
            raise
    return None


# --- trovare le stanze e salvarle ---


def pulisci_codice(codice: str) -> str:
    """Accetta il codice scritto in tutti i modi: "otter 4821", "Otter4821", "OTTER-4821"."""
    codice = codice.upper()
    lettere = re.sub("[^A-Z]", "", codice)
    cifre = re.sub("[^0-9]", "", codice)
    return lettere + "-" + cifre


def scrivi_stanza(codice: str, id_creatore: str, stato: str, fogli: list[dict]) -> None:
    """Stanza e fogli cambiati insieme: o si salva tutto o niente."""
    with Database() as db:
        scrivi_righe(db, codice, id_creatore, stato, fogli)


def scrivi_righe(db: Database, codice: str, id_creatore: str, stato: str, fogli: list[dict]) -> None:
    db.esegui(
        """INSERT INTO stanze (codice, id_creatore, stato, aggiornata) VALUES (?, ?, ?, ?)
           ON CONFLICT (codice) DO UPDATE SET stato = excluded.stato, aggiornata = excluded.aggiornata""",
        (codice, id_creatore, stato, adesso()),
    )
    for foglio in fogli:
        db.esegui(
            """INSERT INTO stanze_fogli (codice, foglio, tratti) VALUES (?, ?, ?)
               ON CONFLICT (codice, foglio) DO UPDATE SET tratti = excluded.tratti""",
            (codice, foglio["numero"], foglio["tratti"]),
        )
        if foglio["sfondo_cambiato"]:
            db.esegui(
                "UPDATE stanze_fogli SET sfondo = ? WHERE codice = ? AND foglio = ?",
                (foglio["sfondo"], codice, foglio["numero"]),
            )


def cancella_stanza(codice: str) -> None:
    with Database() as db:
        db.esegui("DELETE FROM stanze WHERE codice = ?", (codice,))


def leggi_stanza(codice: str) -> dict | None:
    """Ricostruisce una stanza dal database: appena creata, oppure rimasta lì dopo un riavvio del server."""
    with Database() as db:
        riga = db.leggi_uno(
            "SELECT stato FROM stanze WHERE codice = ? AND aggiornata > ?", (codice, progressi.limite_abbandono())
        )
        righe_fogli = db.leggi_tutti(
            "SELECT sfondo, tratti FROM stanze_fogli WHERE codice = ? ORDER BY foglio", (codice,)
        )
    if riga is None:
        return None
    try:
        return ricostruisci_stanza(codice, riga["stato"], righe_fogli)
    except KeyError:
        # l'ha salvata una versione di prima del programma e le manca qualcosa: meglio aprirne una nuova
        registro.exception("stanza %s: salvata in una forma vecchia", codice)
        cancella_stanza(codice)
        return None


def ricostruisci_stanza(codice: str, stato: str, righe_fogli: list[dict]) -> dict:
    stanza = json.loads(stato)
    # nessuno è collegato: da adesso tutti hanno il solito tempo per rientrare
    for persona in stanza["persone"].values():
        persona["caduta_alle"] = ora_adesso()
        if persona["presenza"]["assente"]:
            progressi.assenti.add((codice, persona["id"]))
        if persona["mostra"] is not None and persona["mostra"]["cosa"] in ["foto", "schermo"]:
            persona["mostra"] = None  # le foto non si salvano mai, lo schermo va annunciato di nuovo
        if "penna_tolta" not in persona:
            persona["penna_tolta"] = False  # salvata prima che ci fosse
    if "lavagna_a_tutti" not in stanza:
        stanza["lavagna_a_tutti"] = False  # salvata prima che ci fosse
    stanza["supplente"] = None
    stanza["senza_host_da"] = ora_adesso()
    stanza["vuota_da"] = ora_adesso()
    stanza["posta"] = {}
    stanza["foto"] = {}
    stanza["sorgenti"] = {}
    stanza["in_chiamata"] = []
    stanza["fogli"] = []
    stanza["foglio_schermo"] = nuovo_foglio()
    stanza["punti_lavagna"] = 0
    for riga_foglio in righe_fogli:
        foglio = nuovo_foglio()
        foglio["sfondo"] = riga_foglio["sfondo"]
        for tratto in json.loads(riga_foglio["tratti"]):
            foglio["tratti"][tratto["id"]] = tratto
        foglio["cambiato"] = False
        stanza["fogli"].append(foglio)
        stanza["punti_lavagna"] = stanza["punti_lavagna"] + conta_punti(foglio)
    while len(stanza["fogli"]) < stanza["foglio"]:
        # raro: qualcuno è entrato nell'istante in cui la stanza vuota si cancellava. Meglio un foglio
        # bianco che una stanza in cui non si entra più
        stanza["fogli"].append(nuovo_foglio())
    stanza["conta_alle"] = ora_adesso()
    stanza["stanza_mese"] = None
    stanza["oggetti_per"] = None
    stanza["da_salvare"] = False
    stanza["salvata_alle"] = ora_adesso()
    stato_pubblico(stanza)  # legge tutto: se manca qualcosa si scopre adesso, non con le persone già dentro
    return stanza


def chi_lo_ha_bloccato(id_utente: str) -> list[str]:
    with Database() as db:
        righe = db.leggi_tutti("SELECT da FROM blocchi WHERE a = ?", (id_utente,))
    chi = []
    for riga in righe:
        chi.append(riga["da"])
    return chi


def id_delle_aule(id_utente: str) -> list[str]:
    with Database() as db:
        mie = aule.aule_di(db, id_utente)
    return [aula["id"] for aula in mie]


async def stanza_per(codice: str, id_utente: str, rete: str) -> dict:
    """La stanza con questo codice, se questa persona può entrarci. "rete" è l'impronta di quella da cui chiama."""
    # si legge tutto prima: dopo `prendi_stanza` non si aspetta più niente, o la stanza potrebbe chiudersi
    bloccato_da = await asyncio.to_thread(chi_lo_ha_bloccato, id_utente)
    mie_aule = await asyncio.to_thread(id_delle_aule, id_utente)
    stanza = await prendi_stanza(codice, id_utente, rete)
    if stanza["tipo_aula"] == "gruppo":
        # chi è nel gruppo entra sempre, anche se l'host lo ha bloccato; gli altri mai
        if stanza["id_aula"] not in mie_aule:
            raise Rifiuto("solo_del_gruppo", SOLO_DEL_GRUPPO)
    elif stanza["host"] in bloccato_da:
        # la stessa risposta di un codice sbagliato: chi è bloccato non deve accorgersene
        raise Rifiuto("stanza_non_trovata", STANZA_NON_TROVATA)
    return stanza


async def prendi_stanza(codice: str, id_utente: str, rete: str) -> dict:
    """La stanza dalla memoria, oppure dal database."""
    if codice in stanze_aperte and id_utente in stanze_aperte[codice]["persone"]:
        return stanze_aperte[codice]  # chi ha già un posto non sta tirando a caso
    # Il tentativo si conta prima di guardare, e si toglie se il codice è giusto: così cento richieste nello stesso
    # istante si vedono tra loro, e dopo il limite nemmeno il codice giusto dice qualcosa
    conta_codice(id_utente, MASSIMO_CODICI_SBAGLIATI)
    conta_codice(rete, MASSIMO_CODICI_RETE)
    if codice not in stanze_aperte:
        async with apertura:
            if codice not in stanze_aperte:  # mentre aspettavamo può averla aperta un altro: deve essercene una sola
                stanza = await asyncio.to_thread(leggi_stanza, codice)
                if stanza is None:
                    raise Rifiuto("stanza_non_trovata", STANZA_NON_TROVATA)
                stanze_aperte[codice] = stanza
    codici_sbagliati[id_utente].pop()
    codici_sbagliati[rete].pop()
    return stanze_aperte[codice]


def conta_codice(chi: str, massimo: int) -> None:
    """Segna un tentativo di questa persona o di questa rete. Rifiuta se ne ha già sbagliati troppi."""
    recenti = []
    for orario in codici_sbagliati.get(chi, []):
        if ora_adesso() - orario < 600:
            recenti.append(orario)
    codici_sbagliati[chi] = recenti
    if len(recenti) >= massimo:
        raise Rifiuto("troppi_tentativi", "Too many wrong codes. Try again in a few minutes.")
    recenti.append(ora_adesso())


def testo_da_salvare(stanza: dict) -> str:
    da_salvare = {}
    for campo, valore in stanza.items():
        if campo not in SOLO_IN_MEMORIA:
            da_salvare[campo] = valore
    return json.dumps(da_salvare)


def prendi_fogli_cambiati(stanza: dict) -> list[dict]:
    """Copia i fogli da salvare così come sono adesso, e azzera i loro segni."""
    fogli = []
    for numero, foglio in enumerate(stanza["fogli"], start=1):
        if foglio["cambiato"]:
            fogli.append(
                {
                    "numero": numero,
                    "tratti": testo_dei_tratti(foglio),
                    "sfondo": foglio["sfondo"],
                    "sfondo_cambiato": foglio["sfondo_cambiato"],
                }
            )
            foglio["cambiato"] = False
            foglio["sfondo_cambiato"] = False
    return fogli


async def salva(stanza: dict) -> None:
    # si azzera prima di aspettare il database: quello che cambia intanto si salva al giro dopo
    stanza["da_salvare"] = False
    fogli = prendi_fogli_cambiati(stanza)
    stato = testo_da_salvare(stanza)
    try:
        await asyncio.to_thread(scrivi_stanza, stanza["codice"], stanza["id_creatore"], stato, fogli)
    except Exception:
        # non è stato salvato niente: si rimettono i segni e si riprova al giro dopo
        stanza["da_salvare"] = True
        for salvato in fogli:
            foglio = stanza["fogli"][salvato["numero"] - 1]
            foglio["cambiato"] = True
            if salvato["sfondo_cambiato"]:
                foglio["sfondo_cambiato"] = True
        raise
    stanza["salvata_alle"] = ora_adesso()


# --- "Still here?": chi lascia la stanza aperta e se ne va non guadagna niente ---


def chiedi_se_ci_sono(stanza: dict) -> bool:
    """A chi tocca, la domanda compare nello stato; chi non risponde in tempo è assente. True se è cambiato qualcosa."""
    cambiata = False
    for persona in stanza["persone"].values():
        presenza = persona["presenza"]
        if presenza["assente"]:
            continue
        if presenza["rispondi_entro"] is None:
            if presenza["chiedi_alle"] <= ora_adesso():
                presenza["rispondi_entro"] = ora_adesso() + SECONDI_PER_RISPONDERE
                cambiata = True
        elif presenza["rispondi_entro"] <= ora_adesso():
            segna_assente(stanza, persona)
            cambiata = True
    return cambiata


def segna_assente(stanza: dict, persona: dict) -> None:
    """Resta nella stanza, ma esce dalla chiamata e perde il tempo dall'ultima risposta. Da adesso non conta più."""
    persona["presenza"]["rispondi_entro"] = None
    persona["presenza"]["assente"] = True
    progressi.assenti.add((stanza["codice"], persona["id"]))
    fai_intanto(sistema_tempo(progressi.togli_tempo, stanza["codice"], persona["id"]))
    avvisa_livekit(stanza["codice"])


def segna_risposta(stanza: dict, persona: dict) -> None:
    """C'è: tra 45 minuti glielo si chiede di nuovo. Se nessuno gliel'aveva chiesto non succede niente."""
    if persona["presenza"]["rispondi_entro"] is None and not persona["presenza"]["assente"]:
        return
    persona["presenza"] = nuova_presenza()
    progressi.assenti.discard((stanza["codice"], persona["id"]))
    fai_intanto(sistema_tempo(progressi.conferma_tempo, stanza["codice"], persona["id"]))
    cambia(stanza)


async def sistema_tempo(funzione: Callable, codice: str, id_utente: str) -> None:
    try:
        await asyncio.to_thread(funzione, codice, id_utente)
    except Exception:
        # senza database restano le monete di prima: la stanza deve poter andare avanti lo stesso
        registro.exception("presenza, stanza %s", codice)


# --- quello che succede da solo, con il passare del tempo ---


def controlla_stanza(stanza: dict) -> None:
    """Un giro di orologio: chi è caduto da troppo, chi comanda, chi non ha risposto, a che punto è il timer."""
    cambiata = controlla_host(stanza)
    for persona in list(stanza["persone"].values()):
        if persona["caduta_alle"] is not None:
            if ora_adesso() - persona["caduta_alle"] >= SECONDI_PER_RIENTRARE:
                se_ne_va(stanza, persona["id"])
                cambiata = True
    for id_utente in list(stanza["persone"]):
        if (stanza["id_gruppo"], id_utente) in usciti_dai_gruppi:
            congeda(stanza, id_utente, "solo_del_gruppo", SOLO_DEL_GRUPPO)
            togli_persona(stanza, id_utente)
            cambiata = True
    for id_utente in list(stanza["inviti"]):
        if stanza["inviti"][id_utente]["scade"] <= ora_adesso():
            del stanza["inviti"][id_utente]
            cambiata = True
    if chiedi_se_ci_sono(stanza):
        cambiata = True
    if modalita.controlla_tempo(stanza):
        cambiata = True
    if cambiata:
        cambia(stanza)
    conta_studio(stanza)


async def orologio() -> None:
    """Gira finché il server è acceso."""
    while True:
        await asyncio.sleep(PASSO_OROLOGIO)
        for stanza in list(stanze_aperte.values()):
            try:
                controlla_stanza(stanza)
            except Exception:
                # un guasto in una stanza non deve fermare il tempo in tutte le altre
                registro.exception("orologio, stanza %s", stanza["codice"])


async def sistema_archivio() -> None:
    """Chiude le stanze rimaste vuote e salva quelle cambiate."""
    for stanza in list(stanze_aperte.values()):
        try:
            if da_chiudere(stanza):
                await chiudi_stanza(stanza)
            elif stanza["da_salvare"] or ora_adesso() - stanza["salvata_alle"] >= SECONDI_TRA_BATTITI:
                await salva(stanza)
        except Exception:
            registro.exception("archivio, stanza %s", stanza["codice"])


def da_chiudere(stanza: dict) -> bool:
    return stanza["vuota_da"] is not None and ora_adesso() - stanza["vuota_da"] >= SECONDI_STANZA_VUOTA


async def chiudi_stanza(stanza: dict) -> None:
    async with apertura:
        if not da_chiudere(stanza):
            return  # mentre aspettavamo qualcuno è rientrato, o sta per farlo: vedi `crea_stanza`
        del stanze_aperte[stanza["codice"]]
        avvisa_livekit(stanza["codice"])  # non trovandola più aperta, chiude anche la chiamata
        await asyncio.to_thread(cancella_stanza, stanza["codice"])


async def archivista() -> None:
    """Separato dall'orologio, perché il database può farsi aspettare e il timer no."""
    while True:
        await asyncio.sleep(SECONDI_TRA_SALVATAGGI)
        ricontrolla_chiamate()
        await sistema_archivio()


@asynccontextmanager
async def vita_del_server(app):
    """FastAPI esegue la parte prima di `yield` quando si accende e quella dopo quando si spegne."""
    compiti = [asyncio.create_task(orologio()), asyncio.create_task(archivista())]
    if chiamata_accesa():
        compiti.append(asyncio.create_task(segui_coda_chiamata()))
    yield
    for compito in compiti:
        compito.cancel()
    await sistema_archivio()  # un riavvio non deve far perdere gli ultimi secondi
    stanze_aperte.clear()


# --- rotte normali ---

router = APIRouter(prefix="/api", lifespan=vita_del_server)


class PersoneAula(BaseModel):
    persone: list[Annotated[str, Field(max_length=40)]] = Field(min_length=1, max_length=MASSIMO_PERSONE - 1)


@router.get("/aule")
async def lista_aule(utente: dict = Depends(utente_corrente)) -> list[dict]:
    """Prima quelle dove c'è qualcuno adesso, poi la propria da solo, poi dall'ultima usata."""
    schede = await asyncio.to_thread(progressi.schede_aule, utente)
    for scheda in schede:
        scheda["dentro"] = chi_c_e(scheda["codice_stanza"])
    # sono già dall'ultima usata: chi ha la stessa precedenza resta in quell'ordine
    schede.sort(key=precedenza)
    return schede


@router.post("/aule")
async def apri_aula(dati: PersoneAula, utente: dict = Depends(utente_corrente)) -> dict:
    scheda = await asyncio.to_thread(progressi.apri_aula_con, utente, dati.persone)
    scheda["dentro"] = chi_c_e(scheda["codice_stanza"])
    return scheda


def chi_c_e(codice: str | None) -> list[str]:
    if codice not in stanze_aperte:
        return []
    return collegati(stanze_aperte[codice])


def precedenza(scheda: dict) -> int:
    if len(scheda["dentro"]) > 0:
        return 0
    if scheda["tipo"] == "solo":
        return 1
    return 2


class DatiStanza(BaseModel):
    nome: str = Field(min_length=1, max_length=60)
    modalita: str = Field(pattern="^(" + MODALITA + ")$")
    luogo: str = ""  # vuoto = l'ultimo usato in quest'aula
    id_corso: str | None = Field(default=None, max_length=40)
    id_aula: str | None = Field(default=None, max_length=40)  # None = da solo
    impostazioni: Impostazioni = Impostazioni()


@router.post("/stanze")
async def crea_stanza(dati: DatiStanza, utente: dict = Depends(utente_corrente)) -> dict:
    """Una stanza nuova. Se in quest'aula ce n'è già una aperta, quella: devono trovarsi tutti nella stessa."""
    async with apertura:
        codice = await asyncio.to_thread(trova_o_apri, dati, utente)
        if codice not in stanze_aperte:
            stanza = await asyncio.to_thread(leggi_stanza, codice)
            if stanza is None:
                # quella che c'era è di una versione di prima, e leggendola si è cancellata: stavolta è nuova
                codice = await asyncio.to_thread(trova_o_apri, dati, utente)
                stanza = await asyncio.to_thread(leggi_stanza, codice)
            stanze_aperte[codice] = stanza
        stanza = stanze_aperte[codice]
        if stanza["vuota_da"] is not None:
            stanza["vuota_da"] = ora_adesso()  # chi l'ha chiesta deve avere il tempo di entrarci
            if stanza["host"] is None or stanza["host"] == utente["id"]:
                # se n'erano andati tutti: la lavagna resta, ma la sessione di prima non interessa più
                stanza["luogo"] = dati.luogo
                cambia_modalita(stanza, dati.modalita, dati.impostazioni)
                cambia(stanza)
        await asyncio.to_thread(ricorda_luogo, stanza["id_aula"], stanza["luogo"])
    return {"codice": codice}


def ricorda_luogo(id_aula: str, luogo: str) -> None:
    with Database() as db:
        aule.segna_apertura(db, id_aula, luogo)


def trova_o_apri(dati: DatiStanza, utente: dict) -> str:
    """Il codice della stanza. In `dati.luogo` lascia il luogo giusto per quest'aula."""
    controlla_nome_di(utente, dati.nome)  # lo vede chi riceve una chiamata, prima ancora di entrare
    if dati.luogo != "":
        progressi.controlla_luogo(dati.luogo)
    with Database() as db:
        db.esegui("DELETE FROM stanze WHERE aggiornata < ?", (progressi.limite_abbandono(),))
        aula = aula_scelta(db, dati.id_aula, utente["id"])
        dati.luogo = luogo_per(db, aula, dati.luogo)
        gia_aperta = progressi.stanza_aperta(db, aula["id"])
        if gia_aperta is not None:
            # così non scade proprio adesso, prima che `crea_stanza` la legga
            db.esegui("UPDATE stanze SET aggiornata = ? WHERE codice = ?", (adesso(), gia_aperta))
            return gia_aperta
        aperte = db.leggi_uno("SELECT COUNT(*) AS quante FROM stanze WHERE id_creatore = ?", (utente["id"],))
        if aperte["quante"] >= MASSIMO_STANZE_A_TESTA:
            raise errore(429, "troppe_stanze", "You have too many rooms open. Try again in a few minutes.")
        codice = nuovo_codice()
        while db.leggi_uno("SELECT codice FROM stanze WHERE codice = ?", (codice,)) is not None:
            codice = nuovo_codice()

        persone = []
        if aula["id_gruppo"] is None:
            for persona in aule.persone_di(db, aula):
                persone.append(persona["id"])
        stanza = nuova_stanza(codice, utente["id"], dati.model_dump(), aula, persone)
        scrivi_righe(db, codice, utente["id"], testo_da_salvare(stanza), prendi_fogli_cambiati(stanza))
        apri_nell_aula(db, aula["id"], codice)
    return codice


def aula_scelta(db: Database, id_aula: str | None, id_utente: str) -> dict:
    if id_aula is None:
        return aule.aula_di(db, [id_utente])
    aula = aule.blocca_aula(db, id_aula)
    if aula is None or not aule.ne_fa_parte(db, id_aula, id_utente):
        raise errore(404, "aula_sconosciuta", "We can't find this study room.")
    return aula


def luogo_per(db: Database, aula: dict, scelto: str) -> str:
    """Quello del gruppo se ne ha uno, poi quello appena scelto, poi l'ultimo usato in quest'aula."""
    if aula["id_gruppo"] is not None:
        del_gruppo = progressi.leggi_gruppo(db, aula["id_gruppo"])["luogo"]
        if del_gruppo != "":
            return del_gruppo
    if scelto != "":
        return scelto
    if aula["luogo"] != "":
        return aula["luogo"]
    return LUOGO_DI_PARTENZA


def nuovo_codice() -> str:
    """Per esempio OTTER-4821: si detta a voce senza sbagliare."""
    return secrets.choice(PAROLE_CODICE) + "-" + str(1000 + secrets.randbelow(9000))


@router.get("/stanze/{codice}")
async def riassunto_stanza(codice: str, richiesta: Request, utente: dict = Depends(utente_corrente)) -> dict:
    """Quello che si vede prima di entrare."""
    try:
        stanza = await stanza_per(pulisci_codice(codice), utente["id"], impronta_rete(richiesta))
    except Rifiuto as rifiuto:
        stato = 404
        if rifiuto.codice == "solo_del_gruppo":
            stato = 403
        raise errore(stato, rifiuto.codice, rifiuto.messaggio)
    posti_occupati = len(stanza["persone"])
    if utente["id"] in stanza["persone"]:
        posti_occupati = posti_occupati - 1  # il suo posto è ancora tenuto per lui
    return {
        "codice": stanza["codice"],
        "nome": stanza["nome"],
        "modalita": stanza["modalita"],
        "luogo": stanza["luogo"],
        "id_corso": stanza["id_corso"],
        "id_aula": aula_per_il_sito(stanza),
        "id_gruppo": stanza["id_gruppo"],
        "impostazioni": stanza["impostazioni"],
        "persone": schede_presenti(stanza),
        "posti_liberi": MASSIMO_PERSONE - posti_occupati,
    }


def schede_presenti(stanza: dict) -> list[dict]:
    """Quello che di una persona può vedere chi non è ancora entrato."""
    schede = []
    for id_utente in collegati(stanza):
        persona = stanza["persone"][id_utente]
        ruolo = ruolo_di(stanza, persona)
        schede.append({"soprannome": persona["soprannome"], "avatar": persona["avatar"], "ruolo": ruolo})
    return schede


@router.get("/esami")
def esami(utente: dict = Depends(utente_corrente)) -> list[dict]:
    """Quelli che si possono simulare in Exam Sim, con i tempi veri."""
    return modalita.elenco_esami()


# --- chiamare gli amici ---
# Una chiamata è una stanza come le altre: chi è dentro invita, e all'amico squilla finché non entra o rifiuta.
# Queste rotte sono `async def` perché cambiano le stanze: così girano una alla volta insieme a tutto il resto.


class DatiInviti(BaseModel):
    id_amici: list[Annotated[str, Field(max_length=40)]] = Field(min_length=1, max_length=MASSIMO_PERSONE - 1)


def leggi_chiamabili(id_utente: str, stanza: dict, id_indicati: list[str]) -> dict[str, dict]:
    """Tra le persone indicate, quelle che si possono chiamare: gli amici o, nell'aula di un gruppo, i compagni."""
    chiamabili = {}
    with Database() as db:
        for id_indicato in id_indicati:
            if stanza["tipo_aula"] == "gruppo":
                si_puo = aule.ne_fa_parte(db, stanza["id_aula"], id_indicato)
            else:
                si_puo = sono_amici(db, id_utente, id_indicato)
            if si_puo:
                chiamabili[id_indicato] = db.leggi_uno(
                    "SELECT id, soprannome, avatar FROM utenti WHERE id = ?", (id_indicato,)
                )
    return chiamabili


def leggi_blocchi(id_utente: str) -> list[str]:
    """Gli id di chi ha bloccato questa persona e di chi è stato bloccato da lei."""
    with Database() as db:
        righe = db.leggi_tutti("SELECT da, a FROM blocchi WHERE da = ? OR a = ?", (id_utente, id_utente))
    altri = []
    for riga in righe:
        if riga["da"] == id_utente:
            altri.append(riga["a"])
        else:
            altri.append(riga["da"])
    return altri


@router.post("/stanze/{codice}/amici/{id_persona}")
async def chiedi_amicizia_qui(codice: str, id_persona: str, utente: dict = Depends(utente_corrente)) -> dict:
    """La solita richiesta di amicizia, senza il codice amico. Vale solo tra chi adesso è in questa stanza."""
    stanza = stanze_aperte.get(pulisci_codice(codice))
    if stanza is None or utente["id"] not in stanza["persone"] or id_persona not in stanza["persone"]:
        raise errore(403, "non_e_qui", "You can only add someone who is in this room with you.")
    if id_persona == utente["id"]:
        raise errore(409, "sei_tu", "That's you!")
    return await asyncio.to_thread(chiedi_a_chi_e_qui, utente["id"], id_persona)


@router.post("/stanze/{codice}/invita")
async def invita(codice: str, dati: DatiInviti, utente: dict = Depends(utente_corrente)) -> dict:
    """Chiama una o più persone. Chi è già dentro o sta già squillando si salta, senza errore."""
    stanza = stanze_aperte.get(pulisci_codice(codice))
    if stanza is None or utente["id"] not in stanza["persone"]:
        raise errore(403, "permesso_negato", "Join the room before inviting friends.")
    chiamabili = await asyncio.to_thread(leggi_chiamabili, utente["id"], stanza, dati.id_amici)
    da_chiamare = []
    for id_amico in dati.id_amici:
        if id_amico not in chiamabili:
            if stanza["tipo_aula"] == "gruppo":
                raise errore(403, "solo_del_gruppo", SOLO_DEL_GRUPPO)
            raise errore(403, "non_amici", "You can only call your friends.")
        if id_amico in stanza["allontanati"]:
            raise errore(409, "allontanato", "The host removed this person from the room.")
        if id_amico in stanza["persone"] or id_amico in stanza["inviti"] or id_amico in da_chiamare:
            continue
        if ora_adesso() - ultime_chiamate.get((utente["id"], id_amico), 0) < SECONDI_TRA_CHIAMATE:
            raise errore(429, "troppo_veloce", "You just called them. Try again in a few seconds.")
        da_chiamare.append(id_amico)
    if len(stanza["persone"]) + len(stanza["inviti"]) + len(da_chiamare) > MASSIMO_PERSONE:
        raise errore(409, "stanza_piena", "This room doesn't have enough free seats.")

    for id_amico in da_chiamare:
        stanza["inviti"][id_amico] = {
            "da": {"id": utente["id"], "soprannome": utente["soprannome"], "avatar": avatar_di(utente)},
            "soprannome": chiamabili[id_amico]["soprannome"],
            "avatar": avatar_di(chiamabili[id_amico]),
            "scade": ora_adesso() + SECONDI_INVITO,
        }
        ultime_chiamate[(utente["id"], id_amico)] = ora_adesso()
    cambia(stanza)
    return {"ok": True}


@router.get("/inviti")
async def inviti_ricevuti(utente: dict = Depends(utente_corrente)) -> list[dict]:
    """Le chiamate che stanno squillando per questa persona. Il sito la chiede ogni pochi secondi."""
    chiamate = []
    for stanza in stanze_aperte.values():
        # se nella stanza non c'è più nessuno, chi chiamava ha riattaccato
        if utente["id"] in stanza["inviti"] and collegati(stanza):
            chiamate.append((stanza, stanza["inviti"][utente["id"]]))
    if not chiamate:
        return []  # quasi sempre: inutile chiedere altro al database

    blocchi = await asyncio.to_thread(leggi_blocchi, utente["id"])
    inviti = []
    for stanza, invito in chiamate:
        # Un blocco ferma tutto, ma in silenzio: chi chiama vede solo che non risponde nessuno.
        # Conta anche l'host, perché chi è stato bloccato da lui può entrare solo nell'aula di un gruppo
        fermata_da_host = stanza["host"] in blocchi and stanza["tipo_aula"] != "gruppo"
        if invito["da"]["id"] not in blocchi and not fermata_da_host:
            inviti.append(
                {
                    "codice": stanza["codice"],
                    "nome": stanza["nome"],
                    "modalita": stanza["modalita"],
                    "luogo": stanza["luogo"],
                    "da": invito["da"],
                    "persone": schede_presenti(stanza),
                    "scade_tra": round(invito["scade"] - ora_adesso()),
                }
            )
    return inviti


@router.delete("/inviti/{codice}")
async def rifiuta_invito(codice: str, utente: dict = Depends(utente_corrente)) -> dict:
    """Smette di squillare. Lo si può richiamare: chi non vuole più chiamate da una persona la blocca."""
    stanza = stanze_aperte.get(pulisci_codice(codice))
    if stanza is not None and utente["id"] in stanza["inviti"]:
        del stanza["inviti"][utente["id"]]
        cambia(stanza)
    return {"ok": True}


# --- il canale ---


async def ricevi(websocket: WebSocket) -> dict:
    """Aspetta un messaggio e controlla che sia un oggetto JSON con un `tipo` e di peso ragionevole."""
    evento = await websocket.receive()
    if evento["type"] == "websocket.disconnect":
        raise WebSocketDisconnect(evento.get("code", 1000))
    testo = evento.get("text")
    if testo is None:
        raise Rifiuto("messaggio_sbagliato", "This message is not valid.")
    if len(testo) > MASSIMO_CARATTERI_PESANTI:
        raise Rifiuto("troppo_grande", "This message is too big.")
    try:
        dati = json.loads(testo)
    except (ValueError, RecursionError):
        raise Rifiuto("messaggio_sbagliato", "This message is not valid.")
    if not isinstance(dati, dict) or not isinstance(dati.get("tipo"), str):
        raise Rifiuto("messaggio_sbagliato", "This message is not valid.")
    if len(testo) > MASSIMO_CARATTERI and dati["tipo"] not in MESSAGGI_PESANTI:
        raise Rifiuto("troppo_grande", "This message is too big.")
    return dati


def controlla_campi(modello: type[BaseModel], dati: dict) -> BaseModel:
    try:
        return modello.model_validate(dati)
    except ValidationError:
        raise Rifiuto("messaggio_sbagliato", "This message is not valid.")


async def riconosci(websocket: WebSocket) -> dict:
    """Il primo messaggio deve essere `entra` con un token valido."""
    try:
        dati = await asyncio.wait_for(ricevi(websocket), SECONDI_PER_PRESENTARSI)
    except TimeoutError:
        raise Rifiuto("accesso_scaduto", "Please log in again.")
    if dati["tipo"] != "entra":
        raise Rifiuto("messaggio_sbagliato", "The first message must be `entra`.")
    messaggio = controlla_campi(MessaggioEntra, dati)
    utente = await asyncio.to_thread(utente_da_token, messaggio.token)
    if utente is None:
        raise Rifiuto("accesso_scaduto", "Please log in again.")
    return utente


async def consegna_posta(websocket: WebSocket, posta: Posta) -> None:
    """Un compito per ogni persona collegata: manda uno alla volta i messaggi della sua posta."""
    try:
        while True:
            cosa = await posta.get()
            if isinstance(cosa, int):
                await websocket.close(cosa)
                return
            await websocket.send_text(cosa)
            posta.peso = posta.peso - len(cosa)
    except (WebSocketDisconnect, RuntimeError):
        return  # il canale si è chiuso mentre scrivevamo: se ne accorge anche `ascolta`


async def rallenta(ritmo: dict) -> None:
    """Chi manda troppi messaggi non perde niente: il server li legge solo più piano."""
    adesso_preciso = time.monotonic()
    if adesso_preciso - ritmo["inizio"] >= 1:
        ritmo["inizio"] = adesso_preciso
        ritmo["quanti"] = 0
    ritmo["quanti"] = ritmo["quanti"] + 1
    if ritmo["quanti"] > MESSAGGI_AL_SECONDO:
        await asyncio.sleep(ritmo["inizio"] + 1 - adesso_preciso)


async def controlla_pausa(ritmo: dict, tipo: str) -> None:
    if tipo not in PAUSE:
        return
    manca = ritmo["ultimi"].get(tipo, 0) + PAUSE[tipo] - time.monotonic()
    if manca > 0:
        if tipo not in PAUSE_CON_ATTESA:
            raise Rifiuto("troppo_veloce", "Slow down a little.")
        await asyncio.sleep(manca)
    ritmo["ultimi"][tipo] = time.monotonic()


async def ascolta(websocket: WebSocket, stanza: dict, id_utente: str, posta: Posta) -> None:
    """Legge ed esegue i messaggi di una persona finché resta collegata."""
    ritmo = {"inizio": time.monotonic(), "quanti": 0, "ultimi": {}}
    while True:
        await rallenta(ritmo)  # prima di leggere: così vale anche per i messaggi rotti
        try:
            dati = await ricevi(websocket)
            await controlla_pausa(ritmo, dati["tipo"])
            if stanza["posta"].get(id_utente) is not posta:
                return  # nel frattempo è uscita, è stata allontanata o è entrata da un altro dispositivo
            if dati["tipo"] not in AZIONI:
                raise Rifiuto("messaggio_sbagliato", "This message is not valid.")
            modello, funzione = AZIONI[dati["tipo"]]
            funzione(stanza, stanza["persone"][id_utente], controlla_campi(modello, dati))
        except Rifiuto as rifiuto:
            avviso = {"tipo": "errore", "codice": rifiuto.codice, "messaggio": rifiuto.messaggio}
            manda(stanza, id_utente, avviso)


@router.websocket("/stanze/{codice}/canale")
async def canale(websocket: WebSocket, codice: str) -> None:
    await websocket.accept()
    try:
        utente = await riconosci(websocket)
        stanza = await stanza_per(pulisci_codice(codice), utente["id"], impronta_rete(websocket))
        await porta_nell_aula(stanza, utente["id"])
        posta = fai_entrare(stanza, utente)
    except Rifiuto as rifiuto:
        avviso = {"tipo": "errore", "codice": rifiuto.codice, "messaggio": rifiuto.messaggio}
        await websocket.send_text(json.dumps(avviso))
        await websocket.close(CHIUSURA_DEFINITIVA)
        return
    except WebSocketDisconnect:
        return

    postino = asyncio.create_task(consegna_posta(websocket, posta))
    try:
        await ascolta(websocket, stanza, utente["id"], posta)
        # congedata dal server: diamo al postino il tempo di dirle perché
        await asyncio.wait([postino], timeout=5)
    except WebSocketDisconnect:
        pass
    finally:
        postino.cancel()
        if stanza["posta"].get(utente["id"]) is posta:
            segna_caduta(stanza, utente["id"])
            cambia(stanza)

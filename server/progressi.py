"""Sessioni di studio, streak, monete, mascotte, stanza del mese, gruppi, kudos e quello che fanno gli amici.

Il tempo lo conta sempre il server: il sito manda un battito ogni 30 secondi, e a ogni battito
si aggiunge il tempo passato dal battito prima.
"""

import json
import secrets
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from database import Database, nuovo_id
from utenti import (
    MASCOTTE_GRUPPI,
    SOPRANNOME,
    aggiungi_monete,
    blocca_gruppo,
    blocca_utente,
    controlla_immagine,
    controlla_nome_di,
    errore,
    immagine_banner,
    lascia_gruppo,
    sono_amici,
    togli_monete,
    utente_corrente,
)

router = APIRouter(prefix="/api")

# --- Numeri del gioco: si cambiano solo qui ---

MODALITA = "^(sprint|pomodoro|flow|quiz_round|teach_it|flashcard_review|team_battle|exam_sim)$"

# tempo
SECONDI_BLOCCO = 15 * 60
# il primo battito parte qualche secondo dopo il timer: senza tolleranza uno Sprint da 15 minuti varrebbe 14
TOLLERANZA_BLOCCO = 30
# una scheda in secondo piano manda un battito al minuto: i buchi più lunghi di così non si contano
SECONDI_BUCO = 120
MINUTI_ABBANDONO = 10
SECONDI_ONLINE = 180

# monete
MINUTI_PIENI = 180  # al giorno: fino a qui 1 moneta al minuto
MINUTI_A_META = 300  # al giorno: fino a qui mezza moneta al minuto, poi basta
BONUS_QUIZ = 15
RISPOSTE_PER_BONUS = 5
BONUS_QUIZ_AL_GIORNO = 3
BONUS_SPIEGAZIONE = 20
BONUS_SPIEGAZIONE_AL_GIORNO = 1
PERCENTO_GRUPPO = 10

# streak
PREZZO_PROTEZIONE = 200
PROTEZIONI_MASSIME = 2
GIORNI_PER_RECUPERARE = 2
MINUTI_PER_RECUPERARE = 30
AMICI_CON_STREAK = 5
GIORNI_TRA_SESSIONI_INSIEME = 2  # con 2 si può saltare un giorno in mezzo. Vale per gli amici e per i gruppi

# gruppi
PERSONE_MINIME_GRUPPO = 3
PERSONE_MASSIME_GRUPPO = 6
GRUPPI_MASSIMI = 10  # creati dalla stessa persona
LUNGHEZZA_FOTO_GRUPPO = 100_000  # caratteri: circa 75 KB, una foto quadrata piccola
# quante persone del gruppo devono studiare insieme perché la sua streak cresca: almeno la metà, mai meno di 2
PERCENTO_PRESENTI_GRUPPO = 50
PRESENTI_MINIMI_GRUPPO = 2

# elenchi mostrati nel sito
GIORNI_ATTIVITA = 7
ATTIVITA_MASSIME = 30
GIORNI_CALENDARIO = 35

# mascotte: il livello è l'ultima soglia di streak raggiunta
SOGLIE_MASCOTTE = [0, 1, 3, 7, 14, 30]
UMORI_MASCOTTE = ["assonnato", "sereno", "contento", "allegro", "entusiasta", "raggiante"]

# stanza del mese: un tema per ogni mese da gennaio, e gli oggetti nell'ordine in cui arrivano
TEMI_STANZA = [
    "neve",
    "caffetteria",
    "serra",
    "pioggia",
    "biblioteca",
    "spiaggia",
    "notte_stellata",
    "campeggio",
    "aula",
    "autunno",
    "studio_arte",
    "luci_inverno",
]
OGGETTI_STANZA = [
    "tappeto",
    "lampada",
    "pianta",
    "poster",
    "libreria",
    "pouf",
    "orologio",
    "lucine",
    "mappamondo",
    "coperta",
    "giradischi",
    "acquario",
]

# --- Tabelle ---

TABELLE = [
    # stato: aperta | finita. "monete" sono quelle del solo tempo, pagate quando la sessione finisce
    """CREATE TABLE IF NOT EXISTS sessioni (
        id TEXT PRIMARY KEY,
        id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        modalita TEXT NOT NULL,
        id_corso TEXT REFERENCES corsi(id) ON DELETE SET NULL,
        minuti_previsti INTEGER NOT NULL,
        codice_stanza TEXT NOT NULL,
        inizio TEXT NOT NULL,
        ultimo_battito TEXT NOT NULL,
        secondi INTEGER NOT NULL DEFAULT 0,
        monete INTEGER NOT NULL DEFAULT 0,
        in_gruppo INTEGER NOT NULL DEFAULT 0,
        stato TEXT NOT NULL DEFAULT 'aperta',
        giorno TEXT NOT NULL DEFAULT '',
        bonus_quiz INTEGER NOT NULL DEFAULT 0,
        bonus_spiegazione INTEGER NOT NULL DEFAULT 0,
        nota TEXT NOT NULL DEFAULT '',
        riepilogo TEXT NOT NULL DEFAULT ''
    )""",
    # una riga per ogni giorno di una persona, nel suo fuso orario. Gli stati sono:
    # iniziato (meno di un blocco), studiato, riposo, protetto, recuperato, perso (qui la streak si è rotta)
    """CREATE TABLE IF NOT EXISTS giorni (
        id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        giorno TEXT NOT NULL,
        secondi INTEGER NOT NULL DEFAULT 0,
        stato TEXT NOT NULL DEFAULT 'iniziato',
        PRIMARY KEY (id_utente, giorno)
    )""",
    """CREATE TABLE IF NOT EXISTS oggetti_stanza (
        id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        mese TEXT NOT NULL,
        oggetto TEXT NOT NULL,
        PRIMARY KEY (id_utente, mese, oggetto)
    )""",
    """CREATE TABLE IF NOT EXISTS kudos (
        id_sessione TEXT NOT NULL REFERENCES sessioni(id) ON DELETE CASCADE,
        da TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        creato TEXT NOT NULL,
        PRIMARY KEY (id_sessione, da)
    )""",
]


class NuovaSessione(BaseModel):
    modalita: str = Field(pattern=MODALITA)
    id_corso: str | None = None
    minuti_previsti: int = Field(ge=1, le=600)
    codice_stanza: str = Field(default="", max_length=20)


class FineSessione(BaseModel):
    nota: str = Field(default="", max_length=300)
    risposte_giuste: int = Field(default=0, ge=0)
    ha_spiegato: bool = False


class NuovoGruppo(BaseModel):
    nome: str = Field(pattern=SOPRANNOME, max_length=30)
    # il creatore non è nell'elenco, ma conta come persona
    invitati: list[str] = Field(default=[], max_length=PERSONE_MASSIME_GRUPPO - 1)
    # chi non sceglie ha la prima dell'elenco
    mascotte: str = MASCOTTE_GRUPPI[0]["id"]


class ModificaGruppo(BaseModel):
    nome: str | None = Field(default=None, pattern=SOPRANNOME, max_length=30)
    mascotte: str | None = None
    foto: str | None = Field(default=None, max_length=LUNGHEZZA_FOTO_GRUPPO)


class CodiceGruppo(BaseModel):
    codice: str = Field(max_length=20)


class Nomina(BaseModel):
    amministratore: bool


class Invito(BaseModel):
    id_utente: str


# --- Orologio e calendario ---


def ora() -> datetime:
    """L'ora in UTC. Nelle prove si sostituisce per far finta che siano passati minuti o giorni."""
    return datetime.now(timezone.utc)


def testo_ora() -> str:
    return ora().isoformat(timespec="seconds")


def oggi_in(fuso: str) -> date:
    return ora().astimezone(ZoneInfo(fuso)).date()


def oggi_di(utente: dict) -> date:
    """Che giorno è adesso per questa persona, nel suo fuso orario."""
    return oggi_in(utente["fuso"])


def secondi_da(momento: str) -> int:
    """Quanti secondi sono passati da un momento salvato nel database."""
    passato = ora() - datetime.fromisoformat(momento)
    return int(passato.total_seconds())


# --- Streak personale ---
# "giorni" è un dizionario {giorno: stato} con tutti i giorni di una persona, tranne quelli solo iniziati.

COPERTI = ["studiato", "riposo", "protetto", "recuperato"]


def leggi_giorni(db: Database, id_utente: str) -> dict:
    giorni = {}
    righe = db.leggi_tutti(
        "SELECT giorno, stato FROM giorni WHERE id_utente = ? AND stato <> 'iniziato'",
        (id_utente,),
    )
    for riga in righe:
        giorni[date.fromisoformat(riga["giorno"])] = riga["stato"]
    return giorni


def lunedi_di(giorno: date) -> date:
    return giorno - timedelta(days=giorno.weekday())


def copri_giorni_saltati(giorni: dict, protezioni: int, oggi: date) -> dict:
    """Decide cosa succede ai giorni saltati fino a ieri, uno alla volta e in ordine.

    Per ogni giorno si usa prima il riposo gratis della settimana, poi una protezione.
    Se non c'è più niente quel giorno è "perso" e la streak si rompe lì.
    """
    nuovi = {}
    if len(giorni) == 0:
        return nuovi
    ultimo = max(giorni)
    if giorni[ultimo] == "perso":
        # la streak è già rotta: una protezione comprata dopo non la aggiusta
        return nuovi

    settimane_col_riposo = []
    for giorno in giorni:
        if giorni[giorno] == "riposo":
            settimane_col_riposo.append(lunedi_di(giorno))

    giorno = ultimo + timedelta(days=1)
    while giorno < oggi:
        if lunedi_di(giorno) not in settimane_col_riposo:
            nuovi[giorno] = "riposo"
            settimane_col_riposo.append(lunedi_di(giorno))
        elif protezioni > 0:
            nuovi[giorno] = "protetto"
            protezioni = protezioni - 1
        else:
            nuovi[giorno] = "perso"
            break
        giorno = giorno + timedelta(days=1)
    return nuovi


def calcola_streak(giorni: dict, oggi: date) -> int:
    """Conta all'indietro i giorni studiati. Riposi e protezioni tengono viva la streak ma non la allungano."""
    giorno = oggi
    if len(giorni) > 0:
        # chi vola verso ovest può aver già studiato in un giorno che lì deve ancora arrivare
        giorno = max(oggi, max(giorni))
    if giorni.get(giorno) not in COPERTI:
        # oggi non ha ancora studiato, ma ha tempo fino a mezzanotte
        giorno = giorno - timedelta(days=1)
    streak = 0
    while giorni.get(giorno) in COPERTI:
        if giorni[giorno] == "studiato":
            streak = streak + 1
        giorno = giorno - timedelta(days=1)
    return streak


def giorni_da_recuperare(giorni: dict, oggi: date) -> list[date]:
    """I giorni da riempire per riparare la streak. Lista vuota se non è rotta o se è troppo tardi."""
    persi = []
    for giorno in giorni:
        if giorni[giorno] == "perso":
            persi.append(giorno)
    if len(persi) == 0:
        return []

    giorno = max(persi)
    if (oggi - giorno).days > GIORNI_PER_RECUPERARE:
        return []
    da_riempire = []
    while giorno < oggi:
        if giorni.get(giorno) not in COPERTI:
            da_riempire.append(giorno)
        giorno = giorno + timedelta(days=1)
    return da_riempire


def segna_giorno(db: Database, id_utente: str, giorno: date, stato: str) -> None:
    db.esegui(
        """INSERT INTO giorni (id_utente, giorno, stato) VALUES (?, ?, ?)
           ON CONFLICT (id_utente, giorno) DO UPDATE SET stato = excluded.stato""",
        (id_utente, giorno.isoformat(), stato),
    )


def aggiorna_streak(db: Database, utente: dict) -> dict:
    """Salva cosa è successo ai giorni saltati e restituisce tutti i giorni."""
    giorni = leggi_giorni(db, utente["id"])
    nuovi = copri_giorni_saltati(giorni, utente["protezioni"], oggi_di(utente))
    for giorno in nuovi:
        segna_giorno(db, utente["id"], giorno, nuovi[giorno])
        giorni[giorno] = nuovi[giorno]
        if nuovi[giorno] == "protetto":
            db.esegui("UPDATE utenti SET protezioni = protezioni - 1 WHERE id = ?", (utente["id"],))
            utente["protezioni"] = utente["protezioni"] - 1
    return giorni


def streak_di(db: Database, utente: dict) -> int:
    """La streak di una persona, senza salvare niente: serve per guardare quella degli amici."""
    oggi = oggi_di(utente)
    giorni = leggi_giorni(db, utente["id"])
    giorni.update(copri_giorni_saltati(giorni, utente["protezioni"], oggi))
    return calcola_streak(giorni, oggi)


def mascotte(streak: int) -> dict:
    """Più la streak è lunga, più la mascotte è allegra. A zero ha sonno: non è mai triste."""
    livello = 0
    for numero in range(len(SOGLIE_MASCOTTE)):
        if streak >= SOGLIE_MASCOTTE[numero]:
            livello = numero
    return {"livello": livello, "umore": UMORI_MASCOTTE[livello]}


# --- Stanza del mese ---


def oggetti_del_mese(db: Database, id_utente: str, mese: str) -> list[str]:
    """Gli oggetti già avuti, nell'ordine in cui arrivano."""
    avuti = []
    righe = db.leggi_tutti(
        "SELECT oggetto FROM oggetti_stanza WHERE id_utente = ? AND mese = ?",
        (id_utente, mese),
    )
    for riga in righe:
        avuti.append(riga["oggetto"])
    avuti.sort(key=OGGETTI_STANZA.index)
    return avuti


def dai_oggetto_stanza(db: Database, utente: dict) -> list[str]:
    """Dà il primo oggetto che manca nella stanza di questo mese. Lista vuota se la stanza è già completa."""
    mese = oggi_di(utente).strftime("%Y-%m")
    gia_avuti = oggetti_del_mese(db, utente["id"], mese)
    for oggetto in OGGETTI_STANZA:
        if oggetto not in gia_avuti:
            db.esegui(
                "INSERT INTO oggetti_stanza (id_utente, mese, oggetto) VALUES (?, ?, ?)",
                (utente["id"], mese, oggetto),
            )
            return [oggetto]
    return []


def stanza_del_mese(db: Database, utente: dict) -> dict:
    """Il mese fa parte della chiave della tabella: il primo del mese la stanza riparte vuota da sola."""
    oggi = oggi_di(utente)
    mese = oggi.strftime("%Y-%m")
    return {
        "mese": mese,
        "tema": TEMI_STANZA[oggi.month - 1],
        "oggetti": oggetti_del_mese(db, utente["id"], mese),
        "oggetti_totali": len(OGGETTI_STANZA),
    }


# --- Tempo e monete di una sessione ---


def monete_dei_minuti(minuti: int) -> int:
    """Quante monete valgono in tutto i primi minuti di una giornata."""
    pieni = min(minuti, MINUTI_PIENI)
    a_meta = min(minuti, MINUTI_A_META) - pieni
    return pieni + a_meta // 2


def blocchi_fatti(secondi: int) -> int:
    return (secondi + TOLLERANZA_BLOCCO) // SECONDI_BLOCCO


def secondi_del_giorno(db: Database, id_utente: str, giorno: date) -> int:
    riga = db.leggi_uno(
        "SELECT secondi FROM giorni WHERE id_utente = ? AND giorno = ?",
        (id_utente, giorno.isoformat()),
    )
    if riga is None:
        return 0
    return riga["secondi"]


def conta_tempo(db: Database, utente: dict, sessione: dict) -> None:
    """Aggiunge alla sessione e alla giornata il tempo passato dall'ultimo battito.

    Va chiamata dopo blocca_utente, altrimenti due battiti insieme conterebbero lo stesso tempo due volte.
    """
    passati = secondi_da(sessione["ultimo_battito"])
    if passati < 0 or passati > SECONDI_BUCO:
        # computer sospeso o connessione caduta: quel tempo non si conta
        passati = 0

    oggi = oggi_di(utente)
    prima = secondi_del_giorno(db, utente["id"], oggi)
    dopo = prima + passati
    monete = monete_dei_minuti(dopo // 60) - monete_dei_minuti(prima // 60)
    blocchi_prima = blocchi_fatti(sessione["secondi"])

    sessione["secondi"] = sessione["secondi"] + passati
    sessione["monete"] = sessione["monete"] + monete
    sessione["ultimo_battito"] = testo_ora()
    db.esegui(
        "UPDATE sessioni SET secondi = ?, monete = ?, ultimo_battito = ? WHERE id = ?",
        (sessione["secondi"], sessione["monete"], sessione["ultimo_battito"], sessione["id"]),
    )
    db.esegui(
        """INSERT INTO giorni (id_utente, giorno, secondi) VALUES (?, ?, ?)
           ON CONFLICT (id_utente, giorno) DO UPDATE SET secondi = excluded.secondi""",
        (utente["id"], oggi.isoformat(), dopo),
    )

    if blocchi_fatti(sessione["secondi"]) > blocchi_prima:
        # blocco finito: prima si sistemano i giorni saltati, poi oggi diventa un giorno di streak
        aggiorna_streak(db, utente)
        segna_giorno(db, utente["id"], oggi, "studiato")


def pescata_gratis(db: Database, utente: dict) -> bool:
    """Una pescata gratis al giorno, dopo aver studiato almeno un blocco."""
    oggi = oggi_di(utente)
    # ">=" e non "==": chi torna indietro di un giorno cambiando fuso non deve ripescare
    if utente["giorno_pesca_gratis"] >= oggi.isoformat():
        return False
    return leggi_giorni(db, utente["id"]).get(oggi) == "studiato"


def bonus_gia_presi(db: Database, id_utente: str, oggi: date) -> dict:
    """Quante volte oggi sono già stati dati i due bonus che hanno un massimo al giorno."""
    return db.leggi_uno(
        """SELECT COALESCE(SUM(bonus_quiz), 0) AS quiz, COALESCE(SUM(bonus_spiegazione), 0) AS spiegazione
           FROM sessioni WHERE id_utente = ? AND giorno = ?""",
        (id_utente, oggi.isoformat()),
    )


def chiudi_sessione(db: Database, utente: dict, sessione: dict, fine: FineSessione) -> dict:
    """Paga le monete, dà gli oggetti della stanza e salva il riepilogo da mostrare."""
    oggi = oggi_di(utente)
    presi = bonus_gia_presi(db, utente["id"], oggi)
    dettaglio = {"tempo": sessione["monete"], "quiz": 0, "spiegazione": 0, "gruppo": 0}
    oggetti = []

    if blocchi_fatti(sessione["secondi"]) > 0:
        # i bonus valgono solo se si è studiato davvero almeno un blocco
        if fine.risposte_giuste >= RISPOSTE_PER_BONUS and presi["quiz"] < BONUS_QUIZ_AL_GIORNO:
            dettaglio["quiz"] = BONUS_QUIZ
        if fine.ha_spiegato and presi["spiegazione"] < BONUS_SPIEGAZIONE_AL_GIORNO:
            dettaglio["spiegazione"] = BONUS_SPIEGAZIONE
        if sessione["in_gruppo"]:
            dettaglio["gruppo"] = sessione["monete"] * PERCENTO_GRUPPO // 100
        oggetti = dai_oggetto_stanza(db, utente)

    monete = sum(dettaglio.values())
    aggiungi_monete(db, utente["id"], monete)

    riepilogo = {
        "minuti": sessione["secondi"] // 60,
        "monete": monete,
        "dettaglio_monete": dettaglio,
        "streak": calcola_streak(aggiorna_streak(db, utente), oggi),
        "oggetti_stanza": oggetti,
        "pescata_gratis": pescata_gratis(db, utente),
    }
    db.esegui(
        """UPDATE sessioni SET stato = 'finita', giorno = ?, bonus_quiz = ?, bonus_spiegazione = ?,
           nota = ?, riepilogo = ? WHERE id = ?""",
        (
            oggi.isoformat(),
            int(dettaglio["quiz"] > 0),
            int(dettaglio["spiegazione"] > 0),
            fine.nota,
            json.dumps(riepilogo),
            sessione["id"],
        ),
    )
    return riepilogo


def sessioni_aperte(db: Database, id_utente: str) -> list[dict]:
    return db.leggi_tutti("SELECT * FROM sessioni WHERE id_utente = ? AND stato = 'aperta'", (id_utente,))


def trova_sessione(db: Database, id_sessione: str, id_utente: str) -> dict:
    sessione = db.leggi_uno(
        "SELECT * FROM sessioni WHERE id = ? AND id_utente = ?",
        (id_sessione, id_utente),
    )
    if sessione is None:
        raise errore(404, "sessione_sconosciuta", "We can't find this study session.")
    return sessione


@router.post("/sessioni")
def inizia_sessione(dati: NuovaSessione, utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        utente = blocca_utente(db, utente["id"])
        if dati.id_corso is not None:
            corso = db.leggi_uno(
                "SELECT id FROM corsi WHERE id = ? AND id_utente = ?",
                (dati.id_corso, utente["id"]),
            )
            if corso is None:
                raise errore(404, "corso_sconosciuto", "We can't find this class.")

        # una sola sessione attiva per persona: quella di prima si chiude e viene pagata
        for vecchia in sessioni_aperte(db, utente["id"]):
            chiudi_sessione(db, utente, vecchia, FineSessione())

        id_sessione = nuovo_id()
        adesso = testo_ora()
        db.esegui(
            """INSERT INTO sessioni
               (id, id_utente, modalita, id_corso, minuti_previsti, codice_stanza, inizio, ultimo_battito)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                id_sessione,
                utente["id"],
                dati.modalita,
                dati.id_corso,
                dati.minuti_previsti,
                dati.codice_stanza,
                adesso,
                adesso,
            ),
        )
    return {"id_sessione": id_sessione}


@router.post("/sessioni/{id_sessione}/battito")
def battito(id_sessione: str, utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        utente = blocca_utente(db, utente["id"])
        sessione = trova_sessione(db, id_sessione, utente["id"])
        if sessione["stato"] == "finita":
            raise errore(409, "sessione_finita", "This session is already over. Start a new one!")
        conta_tempo(db, utente, sessione)
        oggi = secondi_del_giorno(db, utente["id"], oggi_di(utente))
    return {"minuti": sessione["secondi"] // 60, "minuti_oggi": oggi // 60}


@router.post("/sessioni/{id_sessione}/fine")
def fine_sessione(id_sessione: str, dati: FineSessione, utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        utente = blocca_utente(db, utente["id"])
        sessione = trova_sessione(db, id_sessione, utente["id"])
        if sessione["stato"] == "finita":
            # doppio clic o rete che ripete la richiesta: stesso riepilogo, nessuna moneta in più
            return json.loads(sessione["riepilogo"])
        conta_tempo(db, utente, sessione)
        return chiudi_sessione(db, utente, sessione, dati)


# --- Studiare insieme ---


def leggi_amicizie(db: Database, id_utente: str) -> list[dict]:
    """Le amicizie accettate di una persona, con il fuso che decide i giorni della streak insieme.

    Due amici possono vivere in fusi diversi: vale quello di chi ha chiesto l'amicizia.
    """
    return db.leggi_tutti(
        """SELECT amicizie.*, utenti.fuso AS fuso FROM amicizie
           JOIN utenti ON utenti.id = amicizie.chiesta_da
           WHERE amicizie.stato = 'amici' AND (amicizie.primo = ? OR amicizie.secondo = ?)""",
        (id_utente, id_utente),
    )


def altro_amico(amicizia: dict, id_utente: str) -> str:
    if amicizia["primo"] == id_utente:
        return amicizia["secondo"]
    return amicizia["primo"]


# le prossime due funzioni valgono per un'amicizia e per un gruppo: hanno gli stessi campi


def giorni_da_ultima_insieme(legame: dict) -> int:
    ultimo = date.fromisoformat(legame["ultimo_giorno"])
    return (oggi_in(legame["fuso"]) - ultimo).days


def streak_insieme(legame: dict) -> int:
    """Zero se è passato troppo tempo dall'ultima sessione condivisa."""
    if legame["ultimo_giorno"] == "":
        return 0
    if giorni_da_ultima_insieme(legame) > GIORNI_TRA_SESSIONI_INSIEME:
        return 0
    return legame["streak"]


def puo_iniziare_streak(db: Database, id_utente: str) -> bool:
    """Ogni persona può avere al massimo 5 streak con gli amici accese insieme."""
    accese = 0
    for amicizia in leggi_amicizie(db, id_utente):
        if streak_insieme(amicizia) > 0:
            accese = accese + 1
    return accese < AMICI_CON_STREAK


def allunga_streak_insieme(db: Database, amicizia: dict) -> None:
    streak = streak_insieme(amicizia)
    if streak > 0 and giorni_da_ultima_insieme(amicizia) <= 0:
        # hanno già studiato insieme oggi
        return
    if streak == 0:
        if not puo_iniziare_streak(db, amicizia["primo"]) or not puo_iniziare_streak(db, amicizia["secondo"]):
            return
    db.esegui(
        "UPDATE amicizie SET streak = ?, ultimo_giorno = ? WHERE primo = ? AND secondo = ?",
        (streak + 1, oggi_in(amicizia["fuso"]).isoformat(), amicizia["primo"], amicizia["secondo"]),
    )


def leggi_gruppo(db: Database, id_gruppo: str) -> dict | None:
    """Il gruppo con il fuso del creatore, che decide i giorni della streak di tutti."""
    return db.leggi_uno(
        """SELECT gruppi.*, utenti.fuso AS fuso FROM gruppi
           JOIN utenti ON utenti.id = gruppi.creatore WHERE gruppi.id = ?""",
        (id_gruppo,),
    )


def membri_del_gruppo(db: Database, id_gruppo: str) -> list[str]:
    """Solo chi è dentro: non chi è invitato e non chi ha chiesto di entrare."""
    membri = []
    righe = db.leggi_tutti(
        "SELECT id_utente FROM membri_gruppo WHERE id_gruppo = ? AND stato = 'membro'",
        (id_gruppo,),
    )
    for riga in righe:
        membri.append(riga["id_utente"])
    return membri


def allunga_streak_gruppo(db: Database, id_gruppo: str, hanno_studiato: list[str]) -> None:
    gruppo = leggi_gruppo(db, id_gruppo)
    if gruppo is None:
        # cancellato mentre studiavano
        return
    membri = membri_del_gruppo(db, id_gruppo)
    presenti = 0
    for membro in membri:
        # chi è nella stanza ma non nel gruppo non conta
        if membro in hanno_studiato:
            presenti = presenti + 1

    if len(membri) < PERSONE_MINIME_GRUPPO or presenti < PRESENTI_MINIMI_GRUPPO:
        return
    if presenti * 100 < len(membri) * PERCENTO_PRESENTI_GRUPPO:
        return
    streak = streak_insieme(gruppo)
    if streak > 0 and giorni_da_ultima_insieme(gruppo) <= 0:
        # il gruppo ha già studiato oggi
        return
    db.esegui(
        "UPDATE gruppi SET streak = ?, ultimo_giorno = ? WHERE id = ?",
        (streak + 1, oggi_in(gruppo["fuso"]).isoformat(), id_gruppo),
    )


def sessione_condivisa_finita(codice_stanza: str, id_presenti: list[str], id_gruppo: str | None = None) -> None:
    """La chiama stanze.py quando una stanza finisce una sessione, prima di avvisare i browser.

    Contano solo le persone che in questa stanza hanno studiato almeno un blocco. Se sono almeno due,
    ricevono il bonus di gruppo e tra gli amici cresce la streak insieme. "id_gruppo" è None nelle chiamate
    libere: lì la streak dei gruppi non si tocca mai.
    """
    with Database() as db:
        valide = {}
        # sempre nello stesso ordine: due stanze che finiscono insieme non si bloccano a vicenda
        for id_utente in sorted(set(id_presenti)):
            utente = blocca_utente(db, id_utente)
            sessione = db.leggi_uno(
                """SELECT * FROM sessioni WHERE id_utente = ? AND codice_stanza = ?
                   ORDER BY inizio DESC LIMIT 1""",
                (id_utente, codice_stanza),
            )
            if sessione is None or secondi_da(sessione["ultimo_battito"]) > MINUTI_ABBANDONO * 60:
                continue
            if sessione["stato"] == "aperta":
                # aggiunge i secondi dopo l'ultimo battito, altrimenti uno Sprint sembrerebbe più corto
                conta_tempo(db, utente, sessione)
            if blocchi_fatti(sessione["secondi"]) > 0:
                valide[id_utente] = sessione["id"]

        if len(valide) < 2:
            # da soli non è una sessione condivisa
            return

        for id_utente in valide:
            db.esegui("UPDATE sessioni SET in_gruppo = 1 WHERE id = ?", (valide[id_utente],))
            for amicizia in leggi_amicizie(db, id_utente):
                amico = altro_amico(amicizia, id_utente)
                # ogni coppia si guarda una volta sola
                if amico in valide and id_utente < amico:
                    allunga_streak_insieme(db, amicizia)

        if id_gruppo is not None:
            allunga_streak_gruppo(db, id_gruppo, list(valide))


# --- Gruppi ---
# Un gruppo è privato: si entra su invito, oppure chiedendolo con il codice del gruppo. Ogni modifica comincia da
# blocca_gruppo, così due amministratori che toccano lo stesso gruppo nello stesso istante si mettono in fila.


def posto_nel_gruppo(db: Database, id_gruppo: str, id_utente: str) -> dict | None:
    """La riga di una persona nel gruppo. None se non è membro, né invitata, né in attesa."""
    return db.leggi_uno(
        "SELECT * FROM membri_gruppo WHERE id_gruppo = ? AND id_utente = ?",
        (id_gruppo, id_utente),
    )


def ruolo_nel_gruppo(gruppo: dict, posto: dict) -> str:
    if posto["id_utente"] == gruppo["creatore"]:
        return "creatore"
    if posto["amministratore_dal"] != "":
        return "amministratore"
    return "membro"


def persone_visibili(db: Database, gruppo: dict, mio_stato: str, mio_ruolo: str) -> list[dict]:
    """Chi aspetta di entrare non vede nessuno, e le richieste le vedono solo gli amministratori."""
    if mio_stato == "richiesta":
        return []
    persone = []
    righe = db.leggi_tutti(
        """SELECT membri_gruppo.*, utenti.soprannome, utenti.avatar FROM membri_gruppo
           JOIN utenti ON utenti.id = membri_gruppo.id_utente
           WHERE membri_gruppo.id_gruppo = ? ORDER BY utenti.soprannome, utenti.id""",
        (gruppo["id"],),
    )
    for riga in righe:
        if riga["stato"] == "richiesta" and mio_ruolo == "membro":
            continue
        persone.append(
            {
                "id": riga["id_utente"],
                "soprannome": riga["soprannome"],
                "avatar": json.loads(riga["avatar"]),
                "stato": riga["stato"],
                "ruolo": ruolo_nel_gruppo(gruppo, riga),
            }
        )
    return persone


def scheda_gruppo(db: Database, gruppo: dict, mio_posto: dict) -> dict:
    """Il gruppo come lo vede una persona. "gruppo" è quello di leggi_gruppo, con il fuso."""
    mio_ruolo = ruolo_nel_gruppo(gruppo, mio_posto)
    codice = ""
    if mio_posto["stato"] == "membro":
        codice = gruppo["codice"]
    streak = streak_insieme(gruppo)
    return {
        "id": gruppo["id"],
        "nome": gruppo["nome"],
        "codice": codice,
        "mascotte": gruppo["mascotte"],
        "foto": gruppo["foto"],
        "id_creatore": gruppo["creatore"],
        "mio_stato": mio_posto["stato"],
        "mio_ruolo": mio_ruolo,
        "persone": persone_visibili(db, gruppo, mio_posto["stato"], mio_ruolo),
        "attivo": len(membri_del_gruppo(db, gruppo["id"])) >= PERSONE_MINIME_GRUPPO,
        "streak": streak,
        "fatta_oggi": streak > 0 and giorni_da_ultima_insieme(gruppo) <= 0,
    }


def rileggi_gruppo(db: Database, id_gruppo: str, id_utente: str) -> dict:
    """La risposta delle rotte che hanno appena cambiato qualcosa."""
    return scheda_gruppo(db, leggi_gruppo(db, id_gruppo), posto_nel_gruppo(db, id_gruppo, id_utente))


def apri_da_amministratore(db: Database, id_gruppo: str, id_utente: str) -> dict:
    """Mette in fila le modifiche e controlla chi le fa. Restituisce il gruppo."""
    gruppo = blocca_gruppo(db, id_gruppo)
    posto = posto_nel_gruppo(db, id_gruppo, id_utente)
    if posto is None:
        # stessa risposta di un gruppo che non esiste
        raise errore(404, "gruppo_sconosciuto", "We can't find this group.")
    if posto["amministratore_dal"] == "":
        raise errore(403, "solo_amministratori", "Only group admins can do that.")
    return gruppo


def apri_da_creatore(db: Database, id_gruppo: str, id_utente: str) -> dict:
    gruppo = apri_da_amministratore(db, id_gruppo, id_utente)
    if gruppo["creatore"] != id_utente:
        raise errore(403, "solo_creatore", "Only the group's creator can do that.")
    return gruppo


def fa_parte_del_gruppo(id_gruppo: str, id_utente: str) -> bool:
    """Per stanze.py: vero solo per chi è davvero dentro, non per chi è invitato o in attesa."""
    with Database() as db:
        return id_utente in membri_del_gruppo(db, id_gruppo)


def controlla_posto_libero(db: Database, id_gruppo: str) -> None:
    """Gli inviti in attesa occupano già un posto. Le richieste no, o degli estranei riempirebbero il gruppo."""
    occupati = db.leggi_tutti(
        "SELECT id_utente FROM membri_gruppo WHERE id_gruppo = ? AND stato <> 'richiesta'",
        (id_gruppo,),
    )
    if len(occupati) >= PERSONE_MASSIME_GRUPPO:
        messaggio = f"A group can have up to {PERSONE_MASSIME_GRUPPO} people, including pending invites."
        raise errore(409, "gruppo_pieno", messaggio)


def fai_entrare(db: Database, id_gruppo: str, id_utente: str) -> None:
    """Chi era invitato o in attesa diventa membro."""
    db.esegui(
        "UPDATE membri_gruppo SET stato = 'membro', entrato = ? WHERE id_gruppo = ? AND id_utente = ?",
        (testo_ora(), id_gruppo, id_utente),
    )


def invita(db: Database, id_gruppo: str, chi_invita: str, id_utente: str) -> None:
    if not sono_amici(db, chi_invita, id_utente):
        raise errore(403, "non_amici", "You can only invite your friends.")
    posto = posto_nel_gruppo(db, id_gruppo, id_utente)
    if posto is not None and posto["stato"] != "richiesta":
        raise errore(409, "gia_nel_gruppo", "This friend is already in the group or has an invite waiting.")
    controlla_posto_libero(db, id_gruppo)
    if posto is not None:
        # aveva già chiesto di entrare: l'invito vale come un sì
        fai_entrare(db, id_gruppo, id_utente)
        return
    db.esegui(
        "INSERT INTO membri_gruppo (id_gruppo, id_utente, stato) VALUES (?, ?, 'invitato')",
        (id_gruppo, id_utente),
    )


@router.get("/gruppi")
def gruppi(utente: dict = Depends(utente_corrente)) -> list[dict]:
    """Quelli di cui la persona fa parte, quelli in cui è invitata e quelli a cui ha chiesto di entrare."""
    elenco = []
    with Database() as db:
        posti = db.leggi_tutti("SELECT * FROM membri_gruppo WHERE id_utente = ?", (utente["id"],))
        for posto in posti:
            gruppo = leggi_gruppo(db, posto["id_gruppo"])
            if gruppo is None:
                # cancellato un attimo fa
                continue
            elenco.append(scheda_gruppo(db, gruppo, posto))
    elenco.sort(key=nome_del_gruppo)
    return elenco


def nome_del_gruppo(scheda: dict) -> str:
    return scheda["nome"].lower()


def controlla_mascotte(id_mascotte: str) -> None:
    for mascotte_gruppo in MASCOTTE_GRUPPI:
        if mascotte_gruppo["id"] == id_mascotte:
            return
    raise errore(404, "mascotte_sconosciuta", "This mascot doesn't exist.")


@router.post("/gruppi")
def crea_gruppo(dati: NuovoGruppo, utente: dict = Depends(utente_corrente)) -> dict:
    controlla_nome_di(utente, dati.nome)
    controlla_mascotte(dati.mascotte)
    id_gruppo = nuovo_id()
    codice = secrets.token_hex(4).upper()
    adesso = testo_ora()
    with Database() as db:
        blocca_utente(db, utente["id"])
        creati = db.leggi_tutti("SELECT id FROM gruppi WHERE creatore = ?", (utente["id"],))
        if len(creati) >= GRUPPI_MASSIMI:
            messaggio = f"You can create up to {GRUPPI_MASSIMI} groups. Delete one to make another."
            raise errore(409, "troppi_gruppi", messaggio)
        db.esegui(
            "INSERT INTO gruppi (id, nome, codice, mascotte, creatore, creato) VALUES (?, ?, ?, ?, ?, ?)",
            (id_gruppo, dati.nome, codice, dati.mascotte, utente["id"], adesso),
        )
        db.esegui(
            """INSERT INTO membri_gruppo (id_gruppo, id_utente, stato, entrato, amministratore_dal)
               VALUES (?, ?, 'membro', ?, ?)""",
            (id_gruppo, utente["id"], adesso, adesso),
        )
        # se uno degli inviti non va bene si annulla tutto, anche il gruppo
        for id_amico in dati.invitati:
            invita(db, id_gruppo, utente["id"], id_amico)
        return rileggi_gruppo(db, id_gruppo, utente["id"])


@router.post("/gruppi/entra")
def chiedi_di_entrare(dati: CodiceGruppo, utente: dict = Depends(utente_corrente)) -> dict:
    """Manda una richiesta agli amministratori. Chi era già invitato entra subito."""
    with Database() as db:
        # chi è bloccato da un amministratore riceve la stessa risposta di un codice sbagliato
        trovato = db.leggi_uno(
            """SELECT id FROM gruppi WHERE codice = ? AND id NOT IN (
                   SELECT membri_gruppo.id_gruppo FROM membri_gruppo
                   JOIN blocchi ON blocchi.da = membri_gruppo.id_utente
                   WHERE blocchi.a = ? AND membri_gruppo.amministratore_dal <> '')""",
            (dati.codice.strip().upper(), utente["id"]),
        )
        if trovato is None or blocca_gruppo(db, trovato["id"]) is None:
            raise errore(404, "codice_sconosciuto", "No group has this code.")
        posto = posto_nel_gruppo(db, trovato["id"], utente["id"])
        if posto is None:
            db.esegui(
                "INSERT INTO membri_gruppo (id_gruppo, id_utente, stato) VALUES (?, ?, 'richiesta')",
                (trovato["id"], utente["id"]),
            )
        elif posto["stato"] == "invitato":
            fai_entrare(db, trovato["id"], utente["id"])
        return rileggi_gruppo(db, trovato["id"], utente["id"])


@router.post("/gruppi/{id_gruppo}/accetta")
def accetta_invito(id_gruppo: str, utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        blocca_gruppo(db, id_gruppo)
        posto = posto_nel_gruppo(db, id_gruppo, utente["id"])
        if posto is None or posto["stato"] != "invitato":
            raise errore(404, "invito_sconosciuto", "This invite is no longer there.")
        fai_entrare(db, id_gruppo, utente["id"])
        return rileggi_gruppo(db, id_gruppo, utente["id"])


@router.post("/gruppi/{id_gruppo}/esci")
def esci_dal_gruppo(id_gruppo: str, utente: dict = Depends(utente_corrente)) -> dict:
    """Vale per uscire, per rifiutare un invito e per ritirare la propria richiesta."""
    with Database() as db:
        lascia_gruppo(db, id_gruppo, utente["id"])
    return {"ok": True}


@router.get("/gruppi/{id_gruppo}/foto")
def foto_del_gruppo(id_gruppo: str, utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        foto = db.leggi_uno("SELECT immagine FROM foto_gruppi WHERE id_gruppo = ?", (id_gruppo,))
        if foto is None or posto_nel_gruppo(db, id_gruppo, utente["id"]) is None:
            raise errore(404, "foto_sconosciuta", "This group has no photo.")
    return foto


@router.patch("/gruppi/{id_gruppo}")
def modifica_gruppo(id_gruppo: str, dati: ModificaGruppo, utente: dict = Depends(utente_corrente)) -> dict:
    """Cambia solo i campi mandati dal sito."""
    if dati.nome is not None:
        controlla_nome_di(utente, dati.nome)
    if dati.mascotte is not None:
        controlla_mascotte(dati.mascotte)
    if dati.foto:
        controlla_immagine(dati.foto)
    with Database() as db:
        apri_da_amministratore(db, id_gruppo, utente["id"])
        if dati.nome is not None:
            db.esegui("UPDATE gruppi SET nome = ? WHERE id = ?", (dati.nome, id_gruppo))
        if dati.mascotte is not None:
            db.esegui("UPDATE gruppi SET mascotte = ? WHERE id = ?", (dati.mascotte, id_gruppo))
        if dati.foto is not None:
            salva_foto_gruppo(db, id_gruppo, dati.foto)
        return rileggi_gruppo(db, id_gruppo, utente["id"])


def salva_foto_gruppo(db: Database, id_gruppo: str, immagine: str) -> None:
    """Un testo vuoto toglie la foto."""
    db.esegui("DELETE FROM foto_gruppi WHERE id_gruppo = ?", (id_gruppo,))
    codice_foto = ""
    if immagine != "":
        db.esegui("INSERT INTO foto_gruppi (id_gruppo, immagine) VALUES (?, ?)", (id_gruppo, immagine))
        codice_foto = nuovo_id()
    db.esegui("UPDATE gruppi SET foto = ? WHERE id = ?", (codice_foto, id_gruppo))


@router.delete("/gruppi/{id_gruppo}")
def cancella_gruppo(id_gruppo: str, utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        apri_da_creatore(db, id_gruppo, utente["id"])
        db.esegui("DELETE FROM gruppi WHERE id = ?", (id_gruppo,))
    return {"ok": True}


@router.post("/gruppi/{id_gruppo}/invita")
def invita_nel_gruppo(id_gruppo: str, dati: Invito, utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        apri_da_amministratore(db, id_gruppo, utente["id"])
        invita(db, id_gruppo, utente["id"], dati.id_utente)
        return rileggi_gruppo(db, id_gruppo, utente["id"])


@router.post("/gruppi/{id_gruppo}/persone/{id_persona}/accetta")
def accetta_richiesta(id_gruppo: str, id_persona: str, utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        apri_da_amministratore(db, id_gruppo, utente["id"])
        posto = posto_nel_gruppo(db, id_gruppo, id_persona)
        if posto is None or posto["stato"] != "richiesta":
            raise errore(404, "persona_non_nel_gruppo", "This request is no longer there.")
        controlla_posto_libero(db, id_gruppo)
        fai_entrare(db, id_gruppo, id_persona)
        return rileggi_gruppo(db, id_gruppo, utente["id"])


@router.delete("/gruppi/{id_gruppo}/persone/{id_persona}")
def togli_dal_gruppo(id_gruppo: str, id_persona: str, utente: dict = Depends(utente_corrente)) -> dict:
    """Vale per togliere una persona, ritirare un invito e rifiutare una richiesta."""
    with Database() as db:
        gruppo = apri_da_amministratore(db, id_gruppo, utente["id"])
        if id_persona == gruppo["creatore"]:
            raise errore(403, "solo_creatore", "The group's creator can't be removed.")
        if id_persona == utente["id"] or posto_nel_gruppo(db, id_gruppo, id_persona) is None:
            # per togliere se stessi c'è la rotta "esci"
            raise errore(404, "persona_non_nel_gruppo", "This person isn't in the group.")
        lascia_gruppo(db, id_gruppo, id_persona)
        return rileggi_gruppo(db, id_gruppo, utente["id"])


@router.patch("/gruppi/{id_gruppo}/persone/{id_persona}")
def nomina_amministratore(
    id_gruppo: str, id_persona: str, dati: Nomina, utente: dict = Depends(utente_corrente)
) -> dict:
    with Database() as db:
        gruppo = apri_da_creatore(db, id_gruppo, utente["id"])
        posto = posto_nel_gruppo(db, id_gruppo, id_persona)
        if posto is None or posto["stato"] != "membro" or id_persona == gruppo["creatore"]:
            raise errore(404, "persona_non_nel_gruppo", "Only members can become admins.")
        dal = ""
        if dati.amministratore:
            dal = testo_ora()
            if posto["amministratore_dal"] != "":
                # lo era già: conta la prima nomina
                dal = posto["amministratore_dal"]
        db.esegui(
            "UPDATE membri_gruppo SET amministratore_dal = ? WHERE id_gruppo = ? AND id_utente = ?",
            (dal, id_gruppo, id_persona),
        )
        return rileggi_gruppo(db, id_gruppo, utente["id"])


# --- Amici: cosa stanno facendo ---


def presenza(db: Database, amico: dict) -> dict:
    """studying se ha una sessione viva, online se ha usato il sito da poco, altrimenti offline."""
    for sessione in sessioni_aperte(db, amico["id"]):
        if secondi_da(sessione["ultimo_battito"]) <= SECONDI_BUCO:
            corso = db.leggi_uno("SELECT nome FROM corsi WHERE id = ?", (sessione["id_corso"],))
            nome_corso = None
            if corso is not None:
                nome_corso = corso["nome"]
            return {
                "stato": "studying",
                "corso": nome_corso,
                "modalita": sessione["modalita"],
                "da": sessione["inizio"],
                "codice_stanza": sessione["codice_stanza"],
            }
    if amico["ultimo_segno"] != "" and secondi_da(amico["ultimo_segno"]) <= SECONDI_ONLINE:
        return {"stato": "online"}
    return {"stato": "offline"}


def leggi_utente(db: Database, id_utente: str) -> dict:
    return db.leggi_uno("SELECT * FROM utenti WHERE id = ?", (id_utente,))


@router.get("/amici")
def amici(utente: dict = Depends(utente_corrente)) -> list[dict]:
    elenco = []
    with Database() as db:
        for amicizia in leggi_amicizie(db, utente["id"]):
            amico = leggi_utente(db, altro_amico(amicizia, utente["id"]))
            elenco.append(
                {
                    "id": amico["id"],
                    "soprannome": amico["soprannome"],
                    "avatar": json.loads(amico["avatar"]),
                    "presenza": presenza(db, amico),
                    "streak": streak_di(db, amico),
                    "streak_insieme": streak_insieme(amicizia),
                }
            )
    return elenco


@router.get("/profilo/{id_utente}")
def profilo(id_utente: str, utente: dict = Depends(utente_corrente)) -> dict:
    """Il proprio profilo oppure quello di un amico: agli altri si risponde come se non esistesse."""
    with Database() as db:
        if id_utente != utente["id"] and not sono_amici(db, utente["id"], id_utente):
            raise errore(404, "profilo_privato", "Only friends can see this profile.")

        persona = leggi_utente(db, id_utente)
        totale = db.leggi_uno(
            "SELECT COALESCE(SUM(secondi), 0) AS secondi FROM giorni WHERE id_utente = ?",
            (id_utente,),
        )
        materie = []
        righe = db.leggi_tutti(
            "SELECT DISTINCT materia FROM corsi WHERE id_utente = ? ORDER BY materia",
            (id_utente,),
        )
        for riga in righe:
            materie.append(riga["materia"])
        streak = streak_di(db, persona)
        immagine = immagine_banner(db, persona)

    return {
        "id": persona["id"],
        "soprannome": persona["soprannome"],
        "avatar": json.loads(persona["avatar"]),
        "banner": persona["banner"],
        "immagine_banner": immagine,
        "streak": streak,
        "mascotte": mascotte(streak),
        "ore": round(totale["secondi"] / 3600, 1),
        "materie": materie,
    }


def chi_ha_dato_kudos(db: Database, id_sessione: str) -> list[str]:
    persone = []
    for riga in db.leggi_tutti("SELECT da FROM kudos WHERE id_sessione = ?", (id_sessione,)):
        persone.append(riga["da"])
    return persone


@router.get("/attivita")
def attivita(utente: dict = Depends(utente_corrente)) -> list[dict]:
    """Le sessioni finite dagli amici negli ultimi giorni, dalla più recente."""
    dal = ora() - timedelta(days=GIORNI_ATTIVITA)
    elenco = []
    with Database() as db:
        for amicizia in leggi_amicizie(db, utente["id"]):
            amico = leggi_utente(db, altro_amico(amicizia, utente["id"]))
            sessioni = db.leggi_tutti(
                """SELECT sessioni.*, corsi.nome AS corso FROM sessioni
                   LEFT JOIN corsi ON corsi.id = sessioni.id_corso
                   WHERE sessioni.id_utente = ? AND sessioni.stato = 'finita' AND sessioni.ultimo_battito > ?""",
                (amico["id"], dal.isoformat(timespec="seconds")),
            )
            for sessione in sessioni:
                if blocchi_fatti(sessione["secondi"]) == 0:
                    # le sessioni di pochi minuti non fanno notizia
                    continue
                kudos = chi_ha_dato_kudos(db, sessione["id"])
                elenco.append(
                    {
                        "id_sessione": sessione["id"],
                        "id_amico": amico["id"],
                        "soprannome": amico["soprannome"],
                        "avatar": json.loads(amico["avatar"]),
                        "modalita": sessione["modalita"],
                        "corso": sessione["corso"],
                        "minuti": sessione["secondi"] // 60,
                        "finita": sessione["ultimo_battito"],
                        "kudos": len(kudos),
                        "kudos_mio": utente["id"] in kudos,
                    }
                )
    elenco.sort(key=momento_finita, reverse=True)
    return elenco[:ATTIVITA_MASSIME]


def momento_finita(voce: dict) -> str:
    return voce["finita"]


@router.post("/attivita/{id_sessione}/kudos")
def dai_kudos(id_sessione: str, utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        sessione = db.leggi_uno(
            "SELECT id_utente FROM sessioni WHERE id = ? AND stato = 'finita'",
            (id_sessione,),
        )
        if sessione is None or not sono_amici(db, utente["id"], sessione["id_utente"]):
            raise errore(404, "sessione_sconosciuta", "We can't find this study session.")
        # un solo kudos a testa per sessione: il secondo non fa niente
        db.esegui(
            "INSERT INTO kudos (id_sessione, da, creato) VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
            (id_sessione, utente["id"], testo_ora()),
        )
    return {"ok": True}


def kudos_ricevuti(db: Database, id_utente: str) -> list[dict]:
    """I kudos degli ultimi giorni: il sito fa reagire l'avatar a quelli che non ha ancora mostrato."""
    dal = ora() - timedelta(days=GIORNI_ATTIVITA)
    return db.leggi_tutti(
        """SELECT kudos.id_sessione, utenti.soprannome, kudos.creato FROM kudos
           JOIN sessioni ON sessioni.id = kudos.id_sessione
           JOIN utenti ON utenti.id = kudos.da
           WHERE sessioni.id_utente = ? AND kudos.creato > ? ORDER BY kudos.creato DESC""",
        (id_utente, dal.isoformat(timespec="seconds")),
    )


# --- Progressi ---


def calendario(db: Database, utente: dict) -> list[dict]:
    """Gli ultimi giorni, dal più vecchio. I giorni senza niente non ci sono."""
    primo = oggi_di(utente) - timedelta(days=GIORNI_CALENDARIO)
    righe = db.leggi_tutti(
        "SELECT giorno, secondi, stato FROM giorni WHERE id_utente = ? AND giorno > ? ORDER BY giorno",
        (utente["id"], primo.isoformat()),
    )
    giorni = []
    for riga in righe:
        giorni.append({"giorno": riga["giorno"], "minuti": riga["secondi"] // 60, "stato": riga["stato"]})
    return giorni


def recupero(giorni: dict, minuti_oggi: int, oggi: date) -> dict | None:
    """Cosa offrire a chi ha appena perso la streak. None se non c'è niente da riparare."""
    da_riempire = giorni_da_recuperare(giorni, oggi)
    if len(da_riempire) == 0:
        return None
    riparati = dict(giorni)
    for giorno in da_riempire:
        riparati[giorno] = "recuperato"
    return {
        "streak": calcola_streak(riparati, oggi),
        "minuti_richiesti": MINUTI_PER_RECUPERARE,
        "minuti_fatti": minuti_oggi,
    }


@router.get("/progressi")
def progressi(utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        utente = blocca_utente(db, utente["id"])
        for sessione in sessioni_aperte(db, utente["id"]):
            if secondi_da(sessione["ultimo_battito"]) > MINUTI_ABBANDONO * 60:
                # ha chiuso il browser senza finire: le monete del tempo studiato gli spettano lo stesso
                chiudi_sessione(db, utente, sessione, FineSessione())

        oggi = oggi_di(utente)
        giorni = aggiorna_streak(db, utente)
        streak = calcola_streak(giorni, oggi)
        minuti_oggi = secondi_del_giorno(db, utente["id"], oggi) // 60

        riposo_usato = False
        for giorno in giorni:
            if giorni[giorno] == "riposo" and lunedi_di(giorno) == lunedi_di(oggi):
                riposo_usato = True

        streak_amici = []
        for amicizia in leggi_amicizie(db, utente["id"]):
            insieme = streak_insieme(amicizia)
            if insieme > 0:
                amico = leggi_utente(db, altro_amico(amicizia, utente["id"]))
                streak_amici.append(
                    {
                        "id": amico["id"],
                        "soprannome": amico["soprannome"],
                        "avatar": json.loads(amico["avatar"]),
                        "streak": insieme,
                        "fatta_oggi": giorni_da_ultima_insieme(amicizia) <= 0,
                    }
                )

        return {
            "streak": streak,
            "studiato_oggi": giorni.get(oggi) == "studiato",
            "protezioni": utente["protezioni"],
            "riposo_usato": riposo_usato,
            "recupero": recupero(giorni, minuti_oggi, oggi),
            "minuti_oggi": minuti_oggi,
            "obiettivo_minuti": utente["obiettivo_minuti"],
            "calendario": calendario(db, utente),
            "mascotte": mascotte(streak),
            "stanza_mese": stanza_del_mese(db, utente),
            "streak_amici": streak_amici,
            "kudos_ricevuti": kudos_ricevuti(db, utente["id"]),
            "pescata_gratis": pescata_gratis(db, utente),
        }


@router.post("/streak/protezione")
def compra_protezione(utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        utente = blocca_utente(db, utente["id"])
        # prima si chiudono i conti con i giorni passati: la protezione vale solo da oggi in poi
        aggiorna_streak(db, utente)
        if utente["protezioni"] >= PROTEZIONI_MASSIME:
            messaggio = f"You already have the maximum of {PROTEZIONI_MASSIME} streak freezes."
            raise errore(409, "protezioni_massime", messaggio)
        togli_monete(db, utente["id"], PREZZO_PROTEZIONE)
        db.esegui("UPDATE utenti SET protezioni = protezioni + 1 WHERE id = ?", (utente["id"],))
    return {"protezioni": utente["protezioni"] + 1, "monete": utente["monete"] - PREZZO_PROTEZIONE}


@router.post("/streak/recupera")
def recupera_streak(utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        utente = blocca_utente(db, utente["id"])
        oggi = oggi_di(utente)
        giorni = aggiorna_streak(db, utente)
        da_riempire = giorni_da_recuperare(giorni, oggi)
        if len(da_riempire) == 0:
            raise errore(409, "niente_da_recuperare", "There is no streak to repair right now.")
        if secondi_del_giorno(db, utente["id"], oggi) < MINUTI_PER_RECUPERARE * 60:
            messaggio = f"Study {MINUTI_PER_RECUPERARE} minutes today to repair your streak."
            raise errore(409, "minuti_insufficienti", messaggio)
        for giorno in da_riempire:
            segna_giorno(db, utente["id"], giorno, "recuperato")
            giorni[giorno] = "recuperato"
    return {"streak": calcola_streak(giorni, oggi)}

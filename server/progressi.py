"""Sessioni di studio, streak, monete, mascotte, gruppi, kudos, quello che fanno gli amici e le schede delle aule.

Il tempo lo conta sempre il server: il sito manda un battito ogni 30 secondi, e a ogni battito
si aggiunge il tempo passato dal battito prima.
"""

import json
import secrets
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

import aule
from database import Database, nuovo_id
from foto import controlla_foto
from numeri import (
    MINUTI_PAGATI,
    MINUTI_SCATTO,
    MOLTIPLICATORI,
    PERCENTO_GRUPPO,
    PREZZO_LUOGO,
    SECONDI_GIORNATA,
)
from utenti import (
    CATALOGO,
    LUOGHI,
    MASCOTTE_GRUPPI,
    SOPRANNOME,
    aggiungi_monete,
    blocca_gruppo,
    blocca_utente,
    controlla_nome_di,
    coppia,
    e_compleanno,
    errore,
    immagine_banner,
    lascia_gruppo,
    oggetti_posseduti,
    regali_possibili,
    sono_amici,
    togli_monete,
    usciti_dai_gruppi,
    utente_corrente,
)

router = APIRouter(prefix="/api")

# --- Regole del gioco: monete, prezzi e probabilità stanno in numeri.py ---

MODALITA = "^(sprint|pomodoro|flow|quiz_round|teach_it|flashcard_review|team_battle|exam_sim|libera)$"

# tempo
# il primo battito parte qualche secondo dopo il timer: senza tolleranza dieci minuti varrebbero nove
TOLLERANZA = 30
# una scheda in secondo piano manda un battito al minuto: i buchi più lunghi di così non si contano
SECONDI_BUCO = 120
MINUTI_ABBANDONO = 10
MINUTI_STANZA_ABBANDONATA = 60  # stanze rimaste nel database dopo un riavvio in cui non è tornato nessuno
SECONDI_ONLINE = 180

# streak
OBIETTIVO_DI_PARTENZA = 3  # giorni a settimana, per chi non ha ancora scelto
OBIETTIVO_MINIMO = 2  # con 1 bastavano i salva-streak: si poteva non studiare per un mese intero
# quanti giorni mancanti si possono coprire in un mese: il primo del mese tornano pieni
SALVA_STREAK = 4  # per una persona e per un gruppo
SALVA_STREAK_AMICI = 3  # per una coppia di amici
AMICI_CON_STREAK = 5

# gruppi
PERSONE_MINIME_GRUPPO = 3
PERSONE_MASSIME_GRUPPO = 6
GRUPPI_MASSIMI = 10  # creati dalla stessa persona
LUNGHEZZA_FOTO_GRUPPO = 100_000  # caratteri: circa 75 KB, una foto quadrata piccola

# elenchi mostrati nel sito
GIORNI_ATTIVITA = 7
ATTIVITA_MASSIME = 30
GIORNI_CALENDARIO = 35

# mascotte: il livello è l'ultima soglia di streak raggiunta
SOGLIE_MASCOTTE = [0, 1, 3, 7, 14, 30]
UMORI_MASCOTTE = ["assonnato", "sereno", "contento", "allegro", "entusiasta", "raggiante"]

# --- Tabelle ---

TABELLE = [
    # stato: aperta | finita. "monete" sono quelle dei minuti, "monete_extra" quelle in più del moltiplicatore:
    # si pagano quando la sessione finisce. Le colonne "certi" e "certe" sono il conto all'ultima risposta a
    # "Still here?": chi non risponde alla prossima torna a quello, vedi `togli_tempo`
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
        monete_extra INTEGER NOT NULL DEFAULT 0,
        secondi_certi INTEGER NOT NULL DEFAULT 0,
        monete_certe INTEGER NOT NULL DEFAULT 0,
        extra_certe INTEGER NOT NULL DEFAULT 0,
        in_gruppo INTEGER NOT NULL DEFAULT 0,
        stato TEXT NOT NULL DEFAULT 'aperta',
        riepilogo TEXT NOT NULL DEFAULT ''
    )""",
    # una riga per ogni giorno di una persona, nel suo fuso orario.
    # stato: iniziato (meno di dieci minuti) | studiato. Solo i giorni studiati contano per la streak
    """CREATE TABLE IF NOT EXISTS giorni (
        id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        giorno TEXT NOT NULL,
        secondi INTEGER NOT NULL DEFAULT 0,
        stato TEXT NOT NULL DEFAULT 'iniziato',
        PRIMARY KEY (id_utente, giorno)
    )""",
    # i giorni in cui due amici, o un gruppo, hanno studiato insieme
    """CREATE TABLE IF NOT EXISTS giorni_amici (
        primo TEXT NOT NULL,
        secondo TEXT NOT NULL,
        giorno TEXT NOT NULL,
        PRIMARY KEY (primo, secondo, giorno),
        FOREIGN KEY (primo, secondo) REFERENCES amicizie(primo, secondo) ON DELETE CASCADE
    )""",
    """CREATE TABLE IF NOT EXISTS giorni_gruppo (
        id_gruppo TEXT NOT NULL REFERENCES gruppi(id) ON DELETE CASCADE,
        giorno TEXT NOT NULL,
        PRIMARY KEY (id_gruppo, giorno)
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
    minuti_previsti: int = Field(default=0, ge=0, le=600)  # 0 nella stanza vuota, che non ha una durata
    codice_stanza: str = Field(default="", max_length=20)


class Obiettivo(BaseModel):
    giorni_settimana: int = Field(ge=OBIETTIVO_MINIMO, le=7)


class NuovoGruppo(BaseModel):
    nome: str = Field(pattern=SOPRANNOME, max_length=30)
    # il creatore non è nell'elenco, ma conta come persona
    invitati: list[str] = Field(default=[], max_length=PERSONE_MASSIME_GRUPPO - 1)
    # chi non sceglie ha la prima dell'elenco
    mascotte: str = MASCOTTE_GRUPPI[0]["id"]
    giorni_settimana: int = Field(default=OBIETTIVO_DI_PARTENZA, ge=OBIETTIVO_MINIMO, le=7)


class ModificaGruppo(BaseModel):
    nome: str | None = Field(default=None, pattern=SOPRANNOME, max_length=30)
    mascotte: str | None = None
    giorni_settimana: int | None = Field(default=None, ge=OBIETTIVO_MINIMO, le=7)
    foto: str | None = Field(default=None, max_length=LUNGHEZZA_FOTO_GRUPPO)
    ricorso: bool = False  # chiede il secondo controllo per una foto fermata: vedi foto.py


class SceltaLuogo(BaseModel):
    luogo: str
    prezzo: int  # quello che il sito ha mostrato a chi sceglie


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


def mese_di(giorno: date) -> str:
    return giorno.strftime("%Y-%m")


def secondi_da(momento: str) -> int:
    """Quanti secondi sono passati da un momento salvato nel database."""
    passato = ora() - datetime.fromisoformat(momento)
    return int(passato.total_seconds())


# --- Streak ---
# Le regole sono le stesse per una persona, per un gruppo e per una coppia di amici. Ogni settimana, da lunedì
# a domenica, ha un obiettivo di giorni da studiare. Il numero sale di uno al giorno sulla fiducia, anche nei giorni
# senza studio. A fine settimana si fa il conto: ogni giorno mancante costa un salva-streak, e se non bastano
# si riparte da zero. Il risultato non si salva: si ricalcola ogni volta dai giorni studiati, così è giusto anche
# per chi torna dopo un mese e non serve un programma che gira di notte.


def lunedi_di(giorno: date) -> date:
    return giorno - timedelta(days=giorno.weekday())


def giorni_fatti(studiati: set[date], lunedi: date) -> list[date]:
    """I giorni studiati nella settimana che comincia quel lunedì, in ordine."""
    fatti = []
    for numero in range(7):
        giorno = lunedi + timedelta(days=numero)
        if giorno in studiati:
            fatti.append(giorno)
    return fatti


def obiettivo_della_settimana(obiettivi: dict, lunedi: date) -> int:
    """In "obiettivi" c'è una voce per ogni cambio, {lunedì da cui vale: giorni}. Conta l'ultimo già cominciato."""
    giorni = OBIETTIVO_DI_PARTENZA
    for dal in sorted(obiettivi):
        if dal <= lunedi.isoformat():
            giorni = obiettivi[dal]
    # chi aveva scelto 1 quando si poteva passa al minimo di adesso
    return max(giorni, OBIETTIVO_MINIMO)


def conta_streak(studiati: set[date], obiettivi: dict, salva_al_mese: int, oggi: date) -> dict:
    """Rifà il conto di tutte le settimane, dal primo giorno studiato a oggi."""
    lunedi = lunedi_di(oggi)
    if len(studiati) > 0:
        # chi vola verso ovest può aver già studiato in un giorno che lì deve ancora arrivare
        oggi = max(oggi, max(studiati))
        lunedi = lunedi_di(min(studiati))
    questo_lunedi = lunedi_di(oggi)

    inizio = None  # il primo giorno della streak di adesso
    usati = Counter()  # quanti salva-streak in ogni mese
    while lunedi < questo_lunedi:
        fatti = giorni_fatti(studiati, lunedi)
        if inizio is None and len(fatti) > 0:
            inizio = fatti[0]
        # chi comincia a metà settimana non perde niente: per lui il primo conto è quello della settimana dopo
        if inizio is not None and inizio <= lunedi:
            mancanti = max(0, obiettivo_della_settimana(obiettivi, lunedi) - len(fatti))
            # una settimana a cavallo di due mesi si conta nel mese della sua domenica
            mese = mese_di(lunedi + timedelta(days=6))
            if mancanti <= salva_al_mese - usati[mese]:
                usati[mese] = usati[mese] + mancanti
            else:
                # non bastano: la streak si rompe, e quelli rimasti restano per la prossima
                inizio = None
        lunedi = lunedi + timedelta(days=7)

    fatti = giorni_fatti(studiati, questo_lunedi)
    if inizio is None and len(fatti) > 0:
        inizio = fatti[0]
    streak = 0
    partenza = oggi  # se non è ancora cominciata, il primo giorno possibile è oggi
    if inizio is not None:
        streak = (oggi - inizio).days + 1
        partenza = inizio
    return {
        "streak": streak,
        "persa": streak == 0 and len(studiati) > 0,
        "fatta_oggi": oggi in studiati,
        "settimana": {
            "fatti": len(fatti),
            "obiettivo": obiettivo_della_settimana(obiettivi, questo_lunedi),
            "obiettivo_prossimo": obiettivo_della_settimana(obiettivi, questo_lunedi + timedelta(days=7)),
            "salva_streak": salva_al_mese - usati[mese_di(oggi)],
            "libera": partenza > questo_lunedi,
        },
    }


def con_nuovo_obiettivo(obiettivi: str, giorni: int, streak: int, oggi: date) -> str:
    """Aggiunge un cambio agli obiettivi salvati, che nel database sono un testo JSON.

    Vale dal lunedì dopo, così nessuno abbassa l'obiettivo la domenica sera. Con la streak a zero
    non c'è niente da proteggere e vale subito: è il caso di chi sceglie appena iscritto.
    """
    dal = lunedi_di(oggi)
    if streak > 0:
        dal = dal + timedelta(days=7)
    tutti = json.loads(obiettivi)
    tutti[dal.isoformat()] = giorni
    return json.dumps(tutti)


def leggi_date(righe: list[dict]) -> set[date]:
    studiati = set()
    for riga in righe:
        studiati.add(date.fromisoformat(riga["giorno"]))
    return studiati


def streak_di(db: Database, utente: dict) -> dict:
    """La streak personale."""
    righe = db.leggi_tutti(
        "SELECT giorno FROM giorni WHERE id_utente = ? AND stato = 'studiato'",
        (utente["id"],),
    )
    return conta_streak(leggi_date(righe), json.loads(utente["obiettivi_giorni"]), SALVA_STREAK, oggi_di(utente))


def streak_insieme(db: Database, amicizia: dict) -> dict:
    """La streak di due amici. "amicizia" ha anche il fuso, come in leggi_amicizie."""
    righe = db.leggi_tutti(
        "SELECT giorno FROM giorni_amici WHERE primo = ? AND secondo = ?",
        (amicizia["primo"], amicizia["secondo"]),
    )
    obiettivi = json.loads(amicizia["obiettivi_giorni"])
    return conta_streak(leggi_date(righe), obiettivi, SALVA_STREAK_AMICI, oggi_in(amicizia["fuso"]))


def streak_gruppo(db: Database, gruppo: dict) -> dict:
    """La streak di un gruppo. "gruppo" ha anche il fuso, come in leggi_gruppo."""
    righe = db.leggi_tutti("SELECT giorno FROM giorni_gruppo WHERE id_gruppo = ?", (gruppo["id"],))
    obiettivi = json.loads(gruppo["obiettivi_giorni"])
    return conta_streak(leggi_date(righe), obiettivi, SALVA_STREAK, oggi_in(gruppo["fuso"]))


@router.patch("/streak")
def cambia_obiettivo(dati: Obiettivo, utente: dict = Depends(utente_corrente)) -> dict:
    """Quanti giorni a settimana vuole studiare la persona."""
    with Database() as db:
        utente = blocca_utente(db, utente["id"])
        streak = streak_di(db, utente)["streak"]
        nuovi = con_nuovo_obiettivo(utente["obiettivi_giorni"], dati.giorni_settimana, streak, oggi_di(utente))
        db.esegui("UPDATE utenti SET obiettivi_giorni = ? WHERE id = ?", (nuovi, utente["id"]))
        utente["obiettivi_giorni"] = nuovi
        return streak_di(db, utente)


def mascotte(streak: int, persa: bool = False) -> dict:
    """Più la streak è lunga, più la mascotte è allegra. A zero ha sonno: non è mai triste.

    Se la streak c'era e si è persa, Sid è spento: resta grigio fino al primo giorno che vale.
    """
    livello = 0
    for numero in range(len(SOGLIE_MASCOTTE)):
        if streak >= SOGLIE_MASCOTTE[numero]:
            livello = numero
    return {"livello": livello, "umore": UMORI_MASCOTTE[livello], "spenta": persa}


def dai_premi(db: Database, id_utente: str, streak: int) -> None:
    """I cosmetici di Sid che si sbloccano con i giorni di streak. Restano per sempre, anche se poi la streak si perde."""
    posseduti = oggetti_posseduti(db, id_utente)
    for oggetto in CATALOGO:
        if oggetto["rarita"] == "premio" and oggetto["giorni"] <= streak and oggetto["id"] not in posseduti:
            db.esegui(
                "INSERT INTO posseduti (id_utente, id_oggetto, avuto, da_vedere) VALUES (?, ?, ?, 1)",
                (id_utente, oggetto["id"], testo_ora()),
            )


def premi_da_vedere(db: Database, id_utente: str) -> list[str]:
    """I premi che il sito deve ancora annunciare, nell'ordine del percorso."""
    nuovi = []
    for riga in db.leggi_tutti(
        "SELECT id_oggetto FROM posseduti WHERE id_utente = ? AND da_vedere = 1", (id_utente,)
    ):
        nuovi.append(riga["id_oggetto"])
    in_ordine = []
    for oggetto in CATALOGO:
        if oggetto["id"] in nuovi:
            in_ordine.append(oggetto["id"])
    return in_ordine


@router.post("/premi/visti")
def premi_visti(utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        db.esegui("UPDATE posseduti SET da_vedere = 0 WHERE id_utente = ?", (utente["id"],))
    return {}


# --- Tempo e monete di una sessione ---

# (codice della stanza, id utente) di chi non ha risposto a "Still here?": il suo tempo non conta finché non torna.
# Lo tiene aggiornato stanze.py
assenti: set[tuple[str, str]] = set()


def monete_dei_minuti(minuti: int) -> dict:
    """Quanto valgono in tutto i primi minuti di una giornata: una moneta l'uno, più quelle del moltiplicatore."""
    base = min(minuti, MINUTI_PAGATI)
    extra = 0
    for numero in range(base):
        extra = extra + moltiplicatore(numero) - 1
    return {"base": base, "extra": int(extra)}


def moltiplicatore(minuti: int) -> float:
    """Quanto vale il prossimo minuto per chi oggi ne ha già studiati questi. 0 se per oggi le monete sono finite."""
    if minuti >= MINUTI_PAGATI:
        return 0
    scatti = min(minuti // MINUTI_SCATTO, len(MOLTIPLICATORI) - 1)
    return MOLTIPLICATORI[scatti]


def minuti_al_prossimo(minuti: int) -> int | None:
    """Tra quanti minuti sale il moltiplicatore. None se è già al massimo."""
    if minuti // MINUTI_SCATTO >= len(MOLTIPLICATORI) - 1:
        return None
    return MINUTI_SCATTO - minuti % MINUTI_SCATTO


def secondi_di_studio(db: Database, id_utente: str) -> int:
    """In tutto, da quando si è iscritta: di ogni giorno si contano al massimo i minuti pagati. Per le missioni."""
    massimo = MINUTI_PAGATI * 60
    riga = db.leggi_uno(
        """SELECT COALESCE(SUM(CASE WHEN secondi > ? THEN ? ELSE secondi END), 0) AS secondi
           FROM giorni WHERE id_utente = ?""",
        (massimo, massimo, id_utente),
    )
    return riga["secondi"]


def tempo_di_oggi(db: Database, utente: dict) -> dict:
    minuti = secondi_del_giorno(db, utente["id"], oggi_di(utente)) // 60
    return {
        "minuti_oggi": minuti,
        "moltiplicatore": moltiplicatore(minuti),
        "minuti_al_prossimo": minuti_al_prossimo(minuti),
    }


def abbastanza(secondi: int) -> bool:
    return secondi + TOLLERANZA >= SECONDI_GIORNATA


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
    if (sessione["codice_stanza"], utente["id"]) in assenti:
        passati = 0

    oggi = oggi_di(utente)
    prima = secondi_del_giorno(db, utente["id"], oggi)
    dopo = prima + passati
    pagate = monete_dei_minuti(prima // 60)
    da_pagare = monete_dei_minuti(dopo // 60)
    gia_valida = abbastanza(sessione["secondi"])

    sessione["secondi"] = sessione["secondi"] + passati
    sessione["monete"] = sessione["monete"] + da_pagare["base"] - pagate["base"]
    sessione["monete_extra"] = sessione["monete_extra"] + da_pagare["extra"] - pagate["extra"]
    sessione["ultimo_battito"] = testo_ora()
    db.esegui(
        "UPDATE sessioni SET secondi = ?, monete = ?, monete_extra = ?, ultimo_battito = ? WHERE id = ?",
        (
            sessione["secondi"],
            sessione["monete"],
            sessione["monete_extra"],
            sessione["ultimo_battito"],
            sessione["id"],
        ),
    )
    if passati > 0:  # chiudere oggi una sessione di ieri non deve segnare un giorno vuoto nel calendario
        db.esegui(
            """INSERT INTO giorni (id_utente, giorno, secondi) VALUES (?, ?, ?)
               ON CONFLICT (id_utente, giorno) DO UPDATE SET secondi = excluded.secondi""",
            (utente["id"], oggi.isoformat(), dopo),
        )

    # chi studia a cavallo della mezzanotte può non avere dieci minuti in nessuno dei due giorni:
    # se la sessione ci arriva adesso, vale per oggi
    appena_valida = abbastanza(sessione["secondi"]) and not gia_valida
    if abbastanza(dopo) or appena_valida:
        db.esegui(
            "UPDATE giorni SET stato = 'studiato' WHERE id_utente = ? AND giorno = ?",
            (utente["id"], oggi.isoformat()),
        )


def sessioni_nella_stanza(db: Database, codice_stanza: str, id_utente: str) -> list[dict]:
    """Quelle ancora aperte: è al massimo una. Va chiamata dopo blocca_utente."""
    return db.leggi_tutti(
        "SELECT * FROM sessioni WHERE id_utente = ? AND codice_stanza = ? AND stato = 'aperta'",
        (id_utente, codice_stanza),
    )


def conferma_tempo(codice_stanza: str, id_utente: str) -> None:
    """Ha risposto a "Still here?": minuti e monete fino a qui restano suoi, anche se alla prossima non risponde."""
    with Database() as db:
        utente = blocca_utente(db, id_utente)
        for sessione in sessioni_nella_stanza(db, codice_stanza, id_utente):
            conta_tempo(db, utente, sessione)
            db.esegui(
                """UPDATE sessioni SET secondi_certi = secondi, monete_certe = monete, extra_certe = monete_extra
                   WHERE id = ?""",
                (sessione["id"],),
            )


def togli_tempo(codice_stanza: str, id_utente: str) -> None:
    """Non ha risposto a "Still here?": via minuti e monete dall'ultima risposta.

    Il giorno resta studiato, e con lui le streak. Le sessioni già finite e pagate non si toccano.
    """
    with Database() as db:
        utente = blocca_utente(db, id_utente)
        for sessione in sessioni_nella_stanza(db, codice_stanza, id_utente):
            da_togliere = sessione["secondi"] - sessione["secondi_certi"]
            db.esegui(
                """UPDATE sessioni SET secondi = secondi_certi, monete = monete_certe, monete_extra = extra_certe
                   WHERE id = ?""",
                (sessione["id"],),
            )
            # a cavallo della mezzanotte una parte era stata contata ieri
            oggi = oggi_di(utente)
            for giorno in [oggi, oggi - timedelta(days=1)]:
                tolti = min(da_togliere, secondi_del_giorno(db, id_utente, giorno))
                db.esegui(
                    "UPDATE giorni SET secondi = secondi - ? WHERE id_utente = ? AND giorno = ?",
                    (tolti, id_utente, giorno.isoformat()),
                )
                da_togliere = da_togliere - tolti


def lascia_la_stanza(codice_stanza: str, id_utente: str) -> None:
    """Chi non è più nella stanza ha finito: la sessione si chiude e si paga, anche se il sito non l'ha detto."""
    uscita = testo_ora()
    try:
        with Database() as db:
            utente = blocca_utente(db, id_utente)
            for sessione in sessioni_nella_stanza(db, codice_stanza, id_utente):
                if sessione["inizio"] <= uscita:  # altrimenti è già rientrato, e questa è quella nuova
                    conta_tempo(db, utente, sessione)
                    chiudi_sessione(db, utente, sessione)
    finally:
        assenti.discard((codice_stanza, id_utente))  # dopo: `conta_tempo` deve ancora sapere se era assente


def studiato_oggi(db: Database, utente: dict) -> bool:
    giorno = db.leggi_uno(
        "SELECT giorno FROM giorni WHERE id_utente = ? AND giorno = ? AND stato = 'studiato'",
        (utente["id"], oggi_di(utente).isoformat()),
    )
    return giorno is not None


def pescata_gratis(db: Database, utente: dict) -> bool:
    """Una pescata gratis al giorno, dopo aver studiato i minuti che fanno valere la giornata.

    Il giorno resta valido anche a chi non ha risposto a "Still here?", ma i minuti tolti qui non bastano più.
    """
    oggi = oggi_di(utente)
    # ">=" e non "==": chi torna indietro di un giorno cambiando fuso non deve ripescare
    if utente["giorno_pesca_gratis"] >= oggi.isoformat():
        return False
    return studiato_oggi(db, utente) and abbastanza(secondi_del_giorno(db, utente["id"], oggi))


def chiudi_sessione(db: Database, utente: dict, sessione: dict) -> dict:
    """Paga le monete e salva il riepilogo da mostrare."""
    dettaglio = {"tempo": sessione["monete"], "moltiplicatore": sessione["monete_extra"], "gruppo": 0}
    if sessione["in_gruppo"]:
        dettaglio["gruppo"] = (sessione["monete"] + sessione["monete_extra"]) * PERCENTO_GRUPPO // 100

    monete = sum(dettaglio.values())
    aggiungi_monete(db, utente["id"], monete)
    streak = streak_di(db, utente)

    riepilogo = {
        "minuti": sessione["secondi"] // 60,
        "monete": monete,
        "dettaglio_monete": dettaglio,
        "streak": streak["streak"],
        "settimana": streak["settimana"],
        "pescata_gratis": pescata_gratis(db, utente),
    }
    db.esegui(
        "UPDATE sessioni SET stato = 'finita', riepilogo = ? WHERE id = ?",
        (json.dumps(riepilogo), sessione["id"]),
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
            conta_tempo(db, utente, vecchia)  # con due schede aperte si passano la mano: il tempo in mezzo è studiato
            chiudi_sessione(db, utente, vecchia)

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
        risposta = tempo_di_oggi(db, utente)
        # dai minuti non si capisce: a chi non risponde a "Still here?" si tolgono, ma il giorno resta
        risposta["studiato_oggi"] = studiato_oggi(db, utente)
    risposta["minuti"] = sessione["secondi"] // 60
    return risposta


@router.post("/sessioni/{id_sessione}/fine")
def fine_sessione(id_sessione: str, utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        utente = blocca_utente(db, utente["id"])
        sessione = trova_sessione(db, id_sessione, utente["id"])
        if sessione["stato"] == "finita":
            # doppio clic o rete che ripete la richiesta: stesso riepilogo, nessuna moneta in più
            return json.loads(sessione["riepilogo"])
        conta_tempo(db, utente, sessione)
        return chiudi_sessione(db, utente, sessione)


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


def cerca_amicizia(db: Database, uno: str, altro: str) -> dict | None:
    primo, secondo = coppia(uno, altro)
    for amicizia in leggi_amicizie(db, primo):
        if amicizia["secondo"] == secondo:
            return amicizia
    return None


def blocca_amicizia(db: Database, uno: str, altro: str) -> dict | None:
    """Come blocca_utente: mette in fila le modifiche alla stessa amicizia. None se non sono amici."""
    primo, secondo = coppia(uno, altro)
    db.esegui("UPDATE amicizie SET stato = stato WHERE primo = ? AND secondo = ?", (primo, secondo))
    return cerca_amicizia(db, primo, secondo)


def puo_iniziare_streak(db: Database, id_utente: str) -> bool:
    """Ogni persona può avere al massimo 5 streak con gli amici accese insieme."""
    accese = 0
    for amicizia in leggi_amicizie(db, id_utente):
        if streak_insieme(db, amicizia)["streak"] > 0:
            accese = accese + 1
    return accese < AMICI_CON_STREAK


def segna_giorno_amici(db: Database, primo: str, secondo: str) -> None:
    amicizia = blocca_amicizia(db, primo, secondo)
    if amicizia is None:
        # si sono tolti l'amicizia un attimo fa
        return
    if streak_insieme(db, amicizia)["streak"] == 0:
        if not puo_iniziare_streak(db, primo) or not puo_iniziare_streak(db, secondo):
            return
    db.esegui(
        "INSERT INTO giorni_amici (primo, secondo, giorno) VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
        (primo, secondo, oggi_in(amicizia["fuso"]).isoformat()),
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


def segna_giorno_gruppo(db: Database, id_gruppo: str, hanno_studiato: list[str]) -> None:
    if blocca_gruppo(db, id_gruppo) is None:
        # cancellato mentre studiavano
        return
    membri = membri_del_gruppo(db, id_gruppo)
    if len(membri) < PERSONE_MINIME_GRUPPO or not aule.abbastanza_presenti(membri, hanno_studiato):
        return
    gruppo = leggi_gruppo(db, id_gruppo)
    db.esegui(
        "INSERT INTO giorni_gruppo (id_gruppo, giorno) VALUES (?, ?) ON CONFLICT DO NOTHING",
        (id_gruppo, oggi_in(gruppo["fuso"]).isoformat()),
    )


def segna_giorno_aula(db: Database, aula: dict, hanno_studiato: list[str]) -> None:
    """L'oggetto di oggi: da soli basta aver studiato, insieme serve almeno la metà delle persone."""
    persone = []
    for persona in aule.persone_di(db, aula):
        persone.append(persona["id"])
    if aula["tipo"] == "solo":
        abbastanza = persone[0] in hanno_studiato
    else:
        abbastanza = aule.abbastanza_presenti(persone, hanno_studiato)
    if abbastanza:
        aule.dai_oggetto(db, aula, oggi_in(aula["fuso"]))


def ha_studiato_qui(db: Database, utente: dict, codice_stanza: str) -> bool:
    """Dieci minuti in questa stanza, anche in più sessioni: cambiando modalità ne comincia un'altra.

    La giornata deve già valere per lei: così chi è qui da ieri sera non fa contare subito anche oggi.
    """
    da_ieri = ora() - timedelta(days=1)
    qui = db.leggi_uno(
        """SELECT COALESCE(SUM(secondi), 0) AS secondi FROM sessioni
           WHERE id_utente = ? AND codice_stanza = ? AND ultimo_battito > ?""",
        (utente["id"], codice_stanza, da_ieri.isoformat(timespec="seconds")),
    )
    return abbastanza(qui["secondi"]) and studiato_oggi(db, utente)


def segna_studio(codice_stanza: str, id_presenti: list[str], id_aula: str) -> None:
    """La chiama stanze.py ogni mezzo minuto mentre si studia, e quando una sessione finisce. Non conta mai doppio.

    Contano solo le persone che in questa stanza hanno studiato abbastanza. Se sono almeno due, ricevono il bonus
    di gruppo e tra gli amici cresce la streak insieme. La streak di un gruppo cresce solo nella sua aula.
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
            if ha_studiato_qui(db, utente, codice_stanza):
                valide[id_utente] = sessione["id"]

        if len(valide) >= 2:
            for id_utente in valide:
                db.esegui("UPDATE sessioni SET in_gruppo = 1 WHERE id = ?", (valide[id_utente],))
                for amicizia in leggi_amicizie(db, id_utente):
                    amico = altro_amico(amicizia, id_utente)
                    # ogni coppia si guarda una volta sola
                    if amico in valide and id_utente < amico:
                        segna_giorno_amici(db, id_utente, amico)

        aula = aule.leggi_aula(db, id_aula)
        if aula is None:
            # due amici che erano dentro si sono appena tolti l'amicizia
            return
        if aula["id_gruppo"] is not None:
            segna_giorno_gruppo(db, aula["id_gruppo"], list(valide))
        segna_giorno_aula(db, aula, list(valide))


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


def prezzo_del_luogo(gruppo: dict) -> int:
    if gruppo["luogo"] == "":
        return 0
    return PREZZO_LUOGO


def luogo_gia_cambiato(gruppo: dict) -> bool:
    """Un solo cambio al mese. La prima scelta non è un cambio."""
    # ">=" e non "==": se il fuso torna indietro la sera del primo del mese non si deve poter cambiare di nuovo
    return gruppo["mese_luogo"] >= mese_di(oggi_in(gruppo["fuso"]))


def scheda_gruppo(db: Database, gruppo: dict, mio_posto: dict) -> dict:
    """Il gruppo come lo vede una persona. "gruppo" è quello di leggi_gruppo, con il fuso."""
    mio_ruolo = ruolo_nel_gruppo(gruppo, mio_posto)
    aula = aule.aula_del_gruppo(db, gruppo["id"])
    codice = ""
    id_aula = None
    codice_stanza = None
    if mio_posto["stato"] == "membro":
        codice = gruppo["codice"]
        id_aula = aula["id"]
        codice_stanza = stanza_aperta(db, id_aula)
    streak = streak_gruppo(db, gruppo)
    return {
        "id": gruppo["id"],
        "nome": gruppo["nome"],
        "codice": codice,
        "id_aula": id_aula,
        "codice_stanza": codice_stanza,
        "mascotte": gruppo["mascotte"],
        "luogo": gruppo["luogo"],
        "prezzo_luogo": prezzo_del_luogo(gruppo),
        "luogo_gia_cambiato": luogo_gia_cambiato(gruppo),
        "foto": gruppo["foto"],
        "id_creatore": gruppo["creatore"],
        "mio_stato": mio_posto["stato"],
        "mio_ruolo": mio_ruolo,
        "persone": persone_visibili(db, gruppo, mio_posto["stato"], mio_ruolo),
        "attivo": len(membri_del_gruppo(db, gruppo["id"])) >= PERSONE_MINIME_GRUPPO,
        "streak": streak["streak"],
        "fatta_oggi": streak["fatta_oggi"],
        "settimana": streak["settimana"],
        "umore_mascotte": mascotte(streak["streak"]),
        "stanza_mese": oggetti_di(db, aula),
    }


def limite_abbandono() -> str:
    """Anche per stanze.py: le stanze non più aggiornate da prima di quest'ora si considerano chiuse."""
    limite = ora() - timedelta(minutes=MINUTI_STANZA_ABBANDONATA)
    return limite.isoformat(timespec="seconds")


def stanza_aperta(db: Database, id_aula: str) -> str | None:
    """Il codice della stanza aperta adesso in quest'aula. Le due tabelle le riempie stanze.py."""
    riga = db.leggi_uno(
        """SELECT stanze.codice FROM stanze_aule JOIN stanze ON stanze.codice = stanze_aule.codice
           WHERE stanze_aule.id_aula = ? AND stanze.aggiornata > ?""",
        (id_aula, limite_abbandono()),
    )
    if riga is None:
        return None
    return riga["codice"]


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
    """Per appunti.py: vero solo per chi è davvero dentro, non per chi è invitato o in attesa."""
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
    usciti_dai_gruppi.discard((id_gruppo, id_utente))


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


def controlla_luogo(id_luogo: str) -> None:
    for luogo in LUOGHI:
        if luogo["id"] == id_luogo:
            return
    raise errore(404, "luogo_sconosciuto", "This place doesn't exist.")


def cambia_obiettivo_gruppo(db: Database, id_gruppo: str, giorni: int) -> None:
    gruppo = leggi_gruppo(db, id_gruppo)
    streak = streak_gruppo(db, gruppo)["streak"]
    nuovi = con_nuovo_obiettivo(gruppo["obiettivi_giorni"], giorni, streak, oggi_in(gruppo["fuso"]))
    db.esegui("UPDATE gruppi SET obiettivi_giorni = ? WHERE id = ?", (nuovi, id_gruppo))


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
        cambia_obiettivo_gruppo(db, id_gruppo, dati.giorni_settimana)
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
        controlla_foto(utente["id"], dati.foto, dati.ricorso)
    with Database() as db:
        apri_da_amministratore(db, id_gruppo, utente["id"])
        if dati.nome is not None:
            db.esegui("UPDATE gruppi SET nome = ? WHERE id = ?", (dati.nome, id_gruppo))
        if dati.mascotte is not None:
            db.esegui("UPDATE gruppi SET mascotte = ? WHERE id = ?", (dati.mascotte, id_gruppo))
        if dati.giorni_settimana is not None:
            cambia_obiettivo_gruppo(db, id_gruppo, dati.giorni_settimana)
        if dati.foto is not None:
            salva_foto_gruppo(db, id_gruppo, dati.foto)
        return rileggi_gruppo(db, id_gruppo, utente["id"])


@router.post("/gruppi/{id_gruppo}/luogo")
def scegli_luogo(id_gruppo: str, dati: SceltaLuogo, utente: dict = Depends(utente_corrente)) -> dict:
    """La prima scelta è gratis, un cambio lo paga l'amministratore che lo chiede."""
    controlla_luogo(dati.luogo)
    with Database() as db:
        # prima la persona e poi il gruppo, come dappertutto: due amministratori insieme si mettono in fila
        blocca_utente(db, utente["id"])
        apri_da_amministratore(db, id_gruppo, utente["id"])
        gruppo = leggi_gruppo(db, id_gruppo)
        if gruppo["luogo"] == dati.luogo:
            raise errore(409, "stesso_luogo", "Your group is already here.")
        prezzo = prezzo_del_luogo(gruppo)
        if dati.prezzo != prezzo:
            # un altro amministratore ha appena fatto la prima scelta: chi credeva fosse gratis non deve pagare
            messaggio = f"Another admin just picked a place. Changing it costs {prezzo} coins."
            raise errore(409, "prezzo_cambiato", messaggio)
        if prezzo > 0:
            if luogo_gia_cambiato(gruppo):
                messaggio = "Your group already moved this month. You can change place again next month."
                raise errore(409, "luogo_gia_cambiato", messaggio)
            togli_monete(db, utente["id"], prezzo)
            mese = mese_di(oggi_in(gruppo["fuso"]))
            db.esegui("UPDATE gruppi SET mese_luogo = ? WHERE id = ?", (mese, id_gruppo))
        db.esegui("UPDATE gruppi SET luogo = ? WHERE id = ?", (dati.luogo, id_gruppo))
        monete = leggi_utente(db, utente["id"])["monete"]
        return {"gruppo": rileggi_gruppo(db, id_gruppo, utente["id"]), "monete": monete}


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


def codice_per_raggiungerlo(db: Database, codice_stanza: str, mio_id: str) -> str:
    """Il codice della stanza dove sta studiando un amico, vuoto se è di un gruppo di cui non faccio parte."""
    di_un_gruppo = db.leggi_uno(
        """SELECT aule.id FROM stanze_aule JOIN aule ON aule.id = stanze_aule.id_aula
           WHERE stanze_aule.codice = ? AND aule.id_gruppo IS NOT NULL""",
        (codice_stanza,),
    )
    if di_un_gruppo is not None and not aule.ne_fa_parte(db, di_un_gruppo["id"], mio_id):
        return ""
    return codice_stanza


def presenza(db: Database, amico: dict, mio_id: str) -> dict:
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
                "codice_stanza": codice_per_raggiungerlo(db, sessione["codice_stanza"], mio_id),
            }
    if amico["ultimo_segno"] != "" and secondi_da(amico["ultimo_segno"]) <= SECONDI_ONLINE:
        return {"stato": "online"}
    return {"stato": "offline"}


def leggi_utente(db: Database, id_utente: str) -> dict:
    return db.leggi_uno("SELECT * FROM utenti WHERE id = ?", (id_utente,))


def scheda_amico(db: Database, amicizia: dict, mio_id: str) -> dict:
    amico = leggi_utente(db, altro_amico(amicizia, mio_id))
    insieme = streak_insieme(db, amicizia)
    aula = aula_della_coppia(db, amicizia)
    proposta = None
    if amicizia["proposti_da"] != "":
        proposta = {"giorni_settimana": amicizia["giorni_proposti"], "mia": amicizia["proposti_da"] == mio_id}
    return {
        "id": amico["id"],
        "soprannome": amico["soprannome"],
        "avatar": json.loads(amico["avatar"]),
        "presenza": presenza(db, amico, mio_id),
        # solo quel giorno, e senza dire quanti anni compie
        "compleanno_oggi": e_compleanno(amico, oggi_di(amico)),
        "streak": streak_di(db, amico)["streak"],
        "streak_insieme": insieme["streak"],
        "settimana_insieme": insieme["settimana"],
        "id_aula": aula["id"],
        "stanza_mese": oggetti_di(db, aula),
        "proposta": proposta,
    }


def aula_della_coppia(db: Database, amicizia: dict) -> dict:
    """Se nasce adesso, prende il fuso di chi ha chiesto l'amicizia: lo stesso della loro streak."""
    return aule.aula_di(db, [amicizia["chiesta_da"], altro_amico(amicizia, amicizia["chiesta_da"])])


@router.get("/amici")
def amici(utente: dict = Depends(utente_corrente)) -> list[dict]:
    elenco = []
    with Database() as db:
        for amicizia in leggi_amicizie(db, utente["id"]):
            elenco.append(scheda_amico(db, amicizia, utente["id"]))
    return elenco


def apri_amicizia(db: Database, uno: str, altro: str) -> dict:
    amicizia = blocca_amicizia(db, uno, altro)
    if amicizia is None:
        raise errore(403, "non_amici", "You can only do this with your friends.")
    return amicizia


@router.post("/amici/{id_utente}/obiettivo")
def proponi_obiettivo(id_utente: str, dati: Obiettivo, utente: dict = Depends(utente_corrente)) -> dict:
    """Propone quanti giorni a settimana studiare insieme. Si accetta proponendo lo stesso numero.

    Così nessuno può dire di sì a un numero che l'altro ha appena cambiato.
    """
    with Database() as db:
        amicizia = apri_amicizia(db, utente["id"], id_utente)
        giorni = dati.giorni_settimana
        if amicizia["proposti_da"] == id_utente and amicizia["giorni_proposti"] == giorni:
            streak = streak_insieme(db, amicizia)["streak"]
            nuovi = con_nuovo_obiettivo(amicizia["obiettivi_giorni"], giorni, streak, oggi_in(amicizia["fuso"]))
            db.esegui(
                "UPDATE amicizie SET obiettivi_giorni = ? WHERE primo = ? AND secondo = ?",
                (nuovi, amicizia["primo"], amicizia["secondo"]),
            )
            salva_proposta(db, amicizia, 0, "")
        else:
            salva_proposta(db, amicizia, giorni, utente["id"])
        return scheda_amico(db, blocca_amicizia(db, utente["id"], id_utente), utente["id"])


@router.delete("/amici/{id_utente}/obiettivo")
def togli_proposta(id_utente: str, utente: dict = Depends(utente_corrente)) -> dict:
    """Vale per rifiutare la proposta dell'altro e per ritirare la propria."""
    with Database() as db:
        amicizia = apri_amicizia(db, utente["id"], id_utente)
        salva_proposta(db, amicizia, 0, "")
        return scheda_amico(db, blocca_amicizia(db, utente["id"], id_utente), utente["id"])


def salva_proposta(db: Database, amicizia: dict, giorni: int, proposti_da: str) -> None:
    db.esegui(
        "UPDATE amicizie SET giorni_proposti = ?, proposti_da = ? WHERE primo = ? AND secondo = ?",
        (giorni, proposti_da, amicizia["primo"], amicizia["secondo"]),
    )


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
        "sid": json.loads(persona["sid"]),
        "banner": persona["banner"],
        "immagine_banner": immagine,
        "streak": streak["streak"],
        "mascotte": mascotte(streak["streak"], streak["persa"]),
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
                if not abbastanza(sessione["secondi"]):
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


# --- Aule ---
# Come le vede una persona. Le rotte stanno in stanze.py, che aggiunge chi c'è dentro in questo momento.


def oggetti_di(db: Database, aula: dict) -> dict:
    return aule.stanza_mese(db, aula, oggi_in(aula["fuso"]))


def streak_dell_aula(db: Database, aula: dict, persone: list[dict], utente: dict) -> dict:
    """Tre o più amici senza un gruppo non hanno una streak loro: solo quella di ogni coppia."""
    if aula["tipo"] == "solo":
        return streak_di(db, utente)
    if aula["tipo"] == "gruppo":
        return streak_gruppo(db, leggi_gruppo(db, aula["id_gruppo"]))
    if len(persone) == 2:
        amicizia = cerca_amicizia(db, persone[0]["id"], persone[1]["id"])
        if amicizia is not None:
            return streak_insieme(db, amicizia)
    return {"streak": None, "fatta_oggi": None}


def scheda_aula(db: Database, aula: dict, utente: dict) -> dict:
    persone = aule.persone_di(db, aula)
    for persona in persone:
        persona["avatar"] = json.loads(persona["avatar"])
    nome = ""
    luogo = aula["luogo"]
    if aula["id_gruppo"] is not None:
        gruppo = leggi_gruppo(db, aula["id_gruppo"])
        nome = gruppo["nome"]
        luogo = gruppo["luogo"]
    ultima_volta = None
    if aula["ultima_volta"] != "":
        ultima_volta = aula["ultima_volta"]
    streak = streak_dell_aula(db, aula, persone, utente)
    codice_stanza = stanza_aperta(db, aula["id"])
    # In una sessione ogni persona che entra fa nascere un'aula: Study Rooms non mostra quelle solo di passaggio.
    # Chi ha una streak è la propria, una coppia di amici o un gruppo, e si vede sempre
    nascosta = streak["streak"] is None and codice_stanza is None and not aule.da_ritrovare(db, aula)
    return {
        "id": aule.id_per_il_sito(aula),
        "tipo": aula["tipo"],
        "id_gruppo": aula["id_gruppo"],
        "nome": nome,
        "persone": persone,
        "luogo": luogo,
        "stanza_mese": oggetti_di(db, aula),
        "streak": streak["streak"],
        "fatta_oggi": streak["fatta_oggi"],
        "codice_stanza": codice_stanza,
        "ultima_volta": ultima_volta,
        "nascosta": nascosta,
    }


def schede_aule(utente: dict) -> list[dict]:
    """Tutte le aule di una persona, dall'ultima usata: prima nascono quelle che ancora mancano."""
    with Database() as db:
        aule.aula_di(db, [utente["id"]])
        for amicizia in leggi_amicizie(db, utente["id"]):
            aula_della_coppia(db, amicizia)
        gruppi_miei = db.leggi_tutti(
            "SELECT id_gruppo FROM membri_gruppo WHERE id_utente = ? AND stato = 'membro'", (utente["id"],)
        )
        for riga in gruppi_miei:
            aule.aula_del_gruppo(db, riga["id_gruppo"])
        schede = []
        for aula in aule.aule_di(db, utente["id"]):
            schede.append(scheda_aula(db, aula, utente))
    return schede


def apri_aula_con(utente: dict, id_amici: list[str]) -> dict:
    """L'aula con questi amici, che nasce adesso se non hanno mai studiato tutti insieme."""
    with Database() as db:
        for id_amico in id_amici:
            if not sono_amici(db, utente["id"], id_amico):
                raise errore(403, "non_amici", "You can only do this with your friends.")
        return scheda_aula(db, aule.apri_a_mano(db, [utente["id"]] + id_amici), utente)


# --- Progressi ---


def dividi_minuti(minuti_totali: int, secondi: Counter, campo: str) -> list[dict]:
    """Divide i minuti in proporzione ai secondi, dalla voce più lunga. Sotto il minuto una voce non compare."""
    voci = []
    if minuti_totali == 0 or secondi.total() == 0:
        return voci
    restano = minuti_totali
    for nome, quanti in secondi.most_common():
        minuti = minuti_totali * quanti // secondi.total()
        if minuti == 0 and len(voci) > 0:
            break
        voci.append({campo: nome, "minuti": minuti})
        restano -= minuti
    # i pochi minuti persi arrotondando vanno alla più lunga: la somma dev'essere quella mostrata
    voci[0]["minuti"] += restano
    return voci


def calendario(db: Database, utente: dict) -> dict:
    """Gli ultimi giorni, dal più vecchio, e gli stessi minuti divisi per materia e per modalità.

    I giorni senza niente non ci sono. Tutto questo lo vede solo la persona stessa.
    """
    primo = oggi_di(utente) - timedelta(days=GIORNI_CALENDARIO)
    righe = db.leggi_tutti(
        "SELECT giorno, secondi, stato FROM giorni WHERE id_utente = ? AND giorno > ? ORDER BY giorno DESC",
        (utente["id"], primo.isoformat()),
    )
    sessioni = db.leggi_tutti(
        """SELECT sessioni.modalita, sessioni.secondi, corsi.materia FROM sessioni
           LEFT JOIN corsi ON corsi.id = sessioni.id_corso
           WHERE sessioni.id_utente = ? ORDER BY sessioni.inizio""",
        (utente["id"],),
    )
    giorni = []
    minuti_totali = 0
    minuti_materie = Counter()
    secondi_modalita = Counter()
    # Ogni secondo sta sia in un giorno sia in una sessione, e di sessioni se ne fa una alla volta. Quindi, andando
    # indietro da oggi, ogni giorno si riempie con le ultime sessioni rimaste: quella a cavallo della mezzanotte dà
    # a un giorno solo i secondi che gli mancano, e il resto a quello prima
    for riga in righe:
        mancano = riga["secondi"]
        secondi_materie = Counter()
        while mancano > 0 and len(sessioni) > 0:
            sessione = sessioni[-1]
            presi = min(sessione["secondi"], mancano)
            secondi_materie[sessione["materia"]] += presi  # None se è senza corso o il corso è stato cancellato
            secondi_modalita[sessione["modalita"]] += presi
            mancano -= presi
            sessione["secondi"] -= presi
            if sessione["secondi"] == 0:
                sessioni.pop()

        minuti = riga["secondi"] // 60
        materie = dividi_minuti(minuti, secondi_materie, "materia")
        giorni.append({"giorno": riga["giorno"], "minuti": minuti, "stato": riga["stato"], "materie": materie})
        minuti_totali += minuti
        for voce in materie:
            minuti_materie[voce["materia"]] += voce["minuti"]

    giorni.reverse()
    per_materia = []
    for materia, minuti in minuti_materie.most_common():
        per_materia.append({"materia": materia, "minuti": minuti})
    return {
        "calendario": giorni,
        "per_materia": per_materia,
        "per_modalita": dividi_minuti(minuti_totali, secondi_modalita, "modalita"),
    }


@router.get("/progressi")
def progressi(utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        utente = blocca_utente(db, utente["id"])
        for sessione in sessioni_aperte(db, utente["id"]):
            if secondi_da(sessione["ultimo_battito"]) > MINUTI_ABBANDONO * 60:
                # ha chiuso il browser senza finire: le monete del tempo studiato gli spettano lo stesso
                chiudi_sessione(db, utente, sessione)

        streak = streak_di(db, utente)
        dai_premi(db, utente["id"], streak["streak"])
        tempo = calendario(db, utente)
        oggi = tempo_di_oggi(db, utente)

        streak_amici = []
        for amicizia in leggi_amicizie(db, utente["id"]):
            insieme = streak_insieme(db, amicizia)
            if insieme["streak"] > 0:
                amico = leggi_utente(db, altro_amico(amicizia, utente["id"]))
                streak_amici.append(
                    {
                        "id": amico["id"],
                        "soprannome": amico["soprannome"],
                        "avatar": json.loads(amico["avatar"]),
                        "streak": insieme["streak"],
                        "fatta_oggi": insieme["fatta_oggi"],
                        "settimana": insieme["settimana"],
                    }
                )

        return {
            "streak": streak["streak"],
            "studiato_oggi": streak["fatta_oggi"],
            "settimana": streak["settimana"],
            "minuti_oggi": oggi["minuti_oggi"],
            "moltiplicatore": oggi["moltiplicatore"],
            "minuti_al_prossimo": oggi["minuti_al_prossimo"],
            "obiettivo_minuti": utente["obiettivo_minuti"],
            "calendario": tempo["calendario"],
            "per_materia": tempo["per_materia"],
            "per_modalita": tempo["per_modalita"],
            "mascotte": mascotte(streak["streak"], streak["persa"]),
            "premi_nuovi": premi_da_vedere(db, utente["id"]),
            "stanza_mese": oggetti_di(db, aule.aula_di(db, [utente["id"]])),
            "streak_amici": streak_amici,
            "kudos_ricevuti": kudos_ricevuti(db, utente["id"]),
            "pescata_gratis": pescata_gratis(db, utente),
            "regalo_compleanno": len(regali_possibili(db, utente, oggi_di(utente))) > 0,
        }

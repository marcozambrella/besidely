"""Negozio dei cosmetici, pesca, pacchetti, missioni e regalo di compleanno.

Nel negozio si sceglie e si paga il prezzo pieno. Con la pesca e con i pacchetti si paga meno, ma decide la sorte.
Le monete non sono mai soldi veri: si guadagnano solo studiando. Le probabilità si mostrano sempre.
"""

import json
import random

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from database import Database, adesso, nuovo_id
from progressi import oggi_di, pescata_gratis, secondi_di_studio
from utenti import (
    CATALOGO,
    aggiungi_monete,
    blocca_utente,
    errore,
    oggetti_posseduti,
    regali_possibili,
    togli_monete,
    trova_oggetto,
    utente_corrente,
)

router = APIRouter(prefix="/api")

# la tabella degli oggetti posseduti sta in utenti.py, perché serve anche all'avatar
TABELLE = [
    # una riga per ogni missione già riscossa: "ore" dice quale
    """CREATE TABLE IF NOT EXISTS missioni_aperte (
        id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        ore INTEGER NOT NULL,
        PRIMARY KEY (id_utente, ore)
    )""",
    # gli oggetti usciti da un pacchetto "scelta", finché la persona non decide quale tenere
    """CREATE TABLE IF NOT EXISTS scelte (
        id TEXT PRIMARY KEY,
        id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        oggetti TEXT NOT NULL,
        creata TEXT NOT NULL
    )""",
]

# --- Numeri del gioco: si cambiano solo qui ---

# dalla meno alla più rara. "compleanno" non c'è: quegli oggetti non si pescano mai, vedi `apri_regalo_di_compleanno`
RARITA = ["comune", "non_comune", "raro", "epico", "leggendario", "segreto"]

PREZZO_PESCATA = 150

# quante volte su 100 esce ogni cosa: sono i numeri che il sito mostra a tutti
PROBABILITA = {
    "monete": 20,
    "comune": 60,
    "non_comune": 12,
    "raro": 5.5,
    "epico": 2,
    "leggendario": 0.45,
    "segreto": 0.05,
}

# dopo 9 pescate senza un raro o meglio, la decima ne dà uno per forza
PESCATE_PER_GARANZIA = 10

# quando escono monete: quante, e quante volte su 100. In media sono 63
MONETE_PESCATE = {
    25: 50,
    50: 35,
    150: 12,
    500: 3,
}

# un oggetto che hai già torna in monete. Devono restare basse: chi ha già tutto non deve poter aprire all'infinito
MONETE_DOPPIONE = {
    "comune": 40,
    "non_comune": 80,
    "raro": 200,
    "epico": 400,
    "leggendario": 800,
    "segreto": 1500,
}

# "probabilita" vale per ogni carta. Con "garantito", se le prime carte non arrivano a quella rarità ci pensa l'ultima.
# "probabilita_scelta": quante volte su 100 dentro c'è anche un pacchetto "scelta".
# Senza prezzo non si comprano: "missione" arriva dalle ore di studio, "scelta" anche dagli altri pacchetti
PACCHETTI = [
    {
        "tipo": "piccolo",
        "prezzo": 400,
        "quanti": 3,
        "si_sceglie": False,
        "garantito": None,
        "probabilita_scelta": 3,
        "probabilita": PROBABILITA,
    },
    {
        "tipo": "grande",
        "prezzo": 900,
        "quanti": 5,
        "si_sceglie": False,
        "garantito": "raro",
        "probabilita_scelta": 8,
        "probabilita": {
            "monete": 15,
            "comune": 50,
            "non_comune": 22,
            "raro": 10,
            "epico": 2.5,
            "leggendario": 0.45,
            "segreto": 0.05,
        },
    },
    {
        "tipo": "raro",
        "prezzo": 1200,
        "quanti": 3,
        "si_sceglie": False,
        "garantito": "raro",
        "probabilita_scelta": 15,
        "probabilita": {
            "monete": 0,
            "comune": 0,
            "non_comune": 45,
            "raro": 36,
            "epico": 15,
            "leggendario": 3.5,
            "segreto": 0.5,
        },
    },
    {
        "tipo": "missione",
        "prezzo": None,
        "quanti": 4,
        "si_sceglie": False,
        "garantito": "raro",
        "probabilita_scelta": 10,
        "probabilita": {
            "monete": 10,
            "comune": 25,
            "non_comune": 40,
            "raro": 17,
            "epico": 6.3,
            "leggendario": 1.5,
            "segreto": 0.2,
        },
    },
    {
        "tipo": "scelta",
        "prezzo": None,
        "quanti": 3,
        "si_sceglie": True,
        "garantito": None,
        "probabilita_scelta": 0,
        "probabilita": {
            "monete": 0,
            "comune": 0,
            "non_comune": 40,
            "raro": 42,
            "epico": 14.5,
            "leggendario": 3,
            "segreto": 0.5,
        },
    },
]

# a quante ore di studio in tutto si apre ogni missione, e che pacchetto dà. Non scadono mai
MISSIONI = {
    2: "missione",
    5: "scelta",
    10: "missione",
    20: "scelta",
    35: "missione",
    50: "scelta",
    75: "missione",
    100: "scelta",
    150: "missione",
    200: "scelta",
}

# il generatore di numeri del sistema operativo: nessuno può prevedere cosa uscirà
SORTE = random.SystemRandom()


class Acquisto(BaseModel):
    id_oggetto: str


class Pescata(BaseModel):
    gratis: bool


class OggettoScelto(BaseModel):
    oggetto: str


# --- Estrazione a sorte ---
# Queste funzioni non toccano il database. Il generatore "sorte" arriva da fuori:
# così le prove ne usano uno con il seme fisso e ottengono sempre gli stessi risultati.


def estrai_con_pesi(sorte: random.Random, pesi: dict):
    """Sceglie una voce del dizionario: più è alto il suo numero, più spesso esce."""
    voci = list(pesi.keys())
    numeri = list(pesi.values())
    return sorte.choices(voci, weights=numeri)[0]


def oggetti_da_pescare(rarita: str) -> list[dict]:
    """Quelli gratis li hanno già tutti, quindi non escono."""
    candidati = []
    for oggetto in CATALOGO:
        if oggetto["rarita"] == rarita and not oggetto["gratis"]:
            candidati.append(oggetto)
    return candidati


def pesi_possibili(pesi: dict, minimo: str | None = None) -> dict:
    """Le stesse proporzioni, rifatte su 100, senza le rarità che non hanno ancora oggetti.

    Con "minimo" restano solo quella rarità e le migliori: è la carta garantita.
    """
    restano = {}
    for voce in pesi:
        restano[voce] = pesi[voce]
        if voce == "monete":
            if minimo is not None:
                restano[voce] = 0
        elif len(oggetti_da_pescare(voce)) == 0:
            restano[voce] = 0
        elif minimo is not None and not almeno(voce, minimo):
            restano[voce] = 0
    totale = sum(restano.values())
    for voce in restano:
        restano[voce] = round(restano[voce] * 100 / totale, 2)
    return restano


def almeno(rarita: str | None, minimo: str) -> bool:
    """Questa rarità è quella o una migliore? None sono le monete."""
    return rarita is not None and RARITA.index(rarita) >= RARITA.index(minimo)


def mancano_alla_garanzia(pescate_senza_raro: int) -> int:
    """Tra quante pescate arriva quella garantita. 1 vuol dire che è la prossima."""
    return PESCATE_PER_GARANZIA - pescate_senza_raro


def estrai_carta(sorte: random.Random, pesi: dict, posseduti: list[str]) -> dict:
    uscito = estrai_con_pesi(sorte, pesi)
    if uscito == "monete":
        monete = estrai_con_pesi(sorte, MONETE_PESCATE)
        return {"tipo": "monete", "rarita": None, "oggetto": None, "doppione": False, "monete": monete}
    return carta_con(sorte.choice(oggetti_da_pescare(uscito)), posseduti)


def carta_con(oggetto: dict, posseduti: list[str]) -> dict:
    doppione = oggetto["id"] in posseduti
    monete = 0
    if doppione:
        monete = MONETE_DOPPIONE[oggetto["rarita"]]
    return {"tipo": "oggetto", "rarita": oggetto["rarita"], "oggetto": oggetto, "doppione": doppione, "monete": monete}


def estrai_pescata(sorte: random.Random, pescate_senza_raro: int, posseduti: list[str]) -> dict:
    """Decide cosa esce dall'acqua."""
    minimo = None
    if mancano_alla_garanzia(pescate_senza_raro) <= 1:
        minimo = "raro"
    return estrai_carta(sorte, pesi_possibili(PROBABILITA, minimo), posseduti)


def estrai_pacchetto(sorte: random.Random, pacchetto: dict, posseduti: list[str]) -> list[dict]:
    """Le carte di un pacchetto. La seconda copia uscita dallo stesso pacchetto è già un doppione."""
    avuti = list(posseduti)
    carte = []
    promessa = pacchetto["garantito"]  # None quando non c'è, o quando una carta l'ha già mantenuta
    for numero in range(pacchetto["quanti"]):
        ultima = numero == pacchetto["quanti"] - 1
        pesi = pesi_possibili(pacchetto["probabilita"])
        if ultima and promessa is not None:
            pesi = pesi_possibili(pacchetto["probabilita"], promessa)
        carta = estrai_carta(sorte, pesi, avuti)
        if promessa is not None and almeno(carta["rarita"], promessa):
            promessa = None
        if carta["tipo"] == "oggetto":
            avuti.append(carta["oggetto"]["id"])
        carte.append(carta)
    return carte


def estrai_scelta(sorte: random.Random, pacchetto: dict) -> list[str]:
    """Gli id di alcuni oggetti tutti diversi, tra cui se ne tiene uno."""
    pesi = pesi_possibili(pacchetto["probabilita"])
    usciti = []
    while len(usciti) < pacchetto["quanti"]:
        oggetto = sorte.choice(oggetti_da_pescare(estrai_con_pesi(sorte, pesi)))
        if oggetto["id"] not in usciti:
            usciti.append(oggetto["id"])
    return usciti


def conto_dopo(pescate_senza_raro: int, pescata: dict) -> int:
    """Un raro o meglio azzera il conto, anche se è un doppione. Tutto il resto lo fa salire di uno."""
    if almeno(pescata["rarita"], "raro"):
        return 0
    return pescate_senza_raro + 1


# --- Negozio ---


def dai_oggetto(db: Database, id_utente: str, id_oggetto: str) -> None:
    db.esegui(
        "INSERT INTO posseduti (id_utente, id_oggetto, avuto) VALUES (?, ?, ?)",
        (id_utente, id_oggetto, adesso()),
    )


def consegna(db: Database, id_utente: str, carta: dict) -> None:
    """L'oggetto nuovo, oppure le monete: quelle uscite o quelle del doppione."""
    if carta["tipo"] == "oggetto" and not carta["doppione"]:
        dai_oggetto(db, id_utente, carta["oggetto"]["id"])
    aggiungi_monete(db, id_utente, carta["monete"])


def leggi_monete(db: Database, id_utente: str) -> int:
    riga = db.leggi_uno("SELECT monete FROM utenti WHERE id = ?", (id_utente,))
    return riga["monete"]


@router.get("/negozio")
def negozio(utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        posseduti = oggetti_posseduti(db, utente["id"])
    return {"oggetti": CATALOGO, "posseduti": posseduti, "monete": utente["monete"]}


@router.post("/negozio/compra")
def compra(dati: Acquisto, utente: dict = Depends(utente_corrente)) -> dict:
    oggetto = trova_oggetto(dati.id_oggetto)
    if oggetto is None:
        raise errore(404, "oggetto_sconosciuto", "We can't find this item in the shop.")
    if oggetto["prezzo"] is None:
        raise errore(409, "non_in_vendita", "This one can't be bought. You can only find it.")

    with Database() as db:
        # da qui in poi un secondo clic aspetta che il primo abbia finito
        blocca_utente(db, utente["id"])
        if oggetto["id"] in oggetti_posseduti(db, utente["id"]):
            raise errore(409, "gia_tuo", "You already own this item.")
        togli_monete(db, utente["id"], oggetto["prezzo"])
        dai_oggetto(db, utente["id"], oggetto["id"])
        posseduti = oggetti_posseduti(db, utente["id"])
        monete = leggi_monete(db, utente["id"])
    return {"posseduti": posseduti, "monete": monete}


# --- Pesca ---


@router.get("/pesca")
def stato_pesca(utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        gratis_disponibile = pescata_gratis(db, utente)
    return {
        "probabilita": pesi_possibili(PROBABILITA),
        "prezzo": PREZZO_PESCATA,
        "gratis_disponibile": gratis_disponibile,
        "mancano_alla_garanzia": mancano_alla_garanzia(utente["pescate_senza_raro"]),
    }


@router.post("/pesca")
def pesca(dati: Pescata, utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        # i dati freschi: un'altra pescata può essere finita un attimo fa
        utente = blocca_utente(db, utente["id"])

        # 1. si paga, con le monete o con la pescata gratis di oggi
        if dati.gratis:
            if not pescata_gratis(db, utente):
                raise errore(409, "pescata_gratis_usata", "You get one free catch a day, after a study session.")
            db.esegui(
                "UPDATE utenti SET giorno_pesca_gratis = ? WHERE id = ?",
                (oggi_di(utente).isoformat(), utente["id"]),
            )
        else:
            togli_monete(db, utente["id"], PREZZO_PESCATA)

        # 2. si tira a sorte
        posseduti = oggetti_posseduti(db, utente["id"])
        pescata = estrai_pescata(SORTE, utente["pescate_senza_raro"], posseduti)

        # 3. si consegna quello che è uscito
        consegna(db, utente["id"], pescata)

        # 4. si aggiorna il conto verso la garanzia
        pescate_senza_raro = conto_dopo(utente["pescate_senza_raro"], pescata)
        db.esegui(
            "UPDATE utenti SET pescate_senza_raro = ? WHERE id = ?",
            (pescate_senza_raro, utente["id"]),
        )
        pescata["saldo"] = leggi_monete(db, utente["id"])

    pescata["mancano_alla_garanzia"] = mancano_alla_garanzia(pescate_senza_raro)
    return pescata


# --- Pacchetti ---


def trova_pacchetto(tipo: str) -> dict | None:
    for pacchetto in PACCHETTI:
        if pacchetto["tipo"] == tipo:
            return pacchetto
    return None


def leggi_scelta(riga: dict, posseduti: list[str]) -> dict:
    oggetti = []
    for id_oggetto in json.loads(riga["oggetti"]):
        oggetto = trova_oggetto(id_oggetto)
        oggetti.append({"oggetto": oggetto, "rarita": oggetto["rarita"], "posseduto": id_oggetto in posseduti})
    return {"id": riga["id"], "oggetti": oggetti}


def nuova_scelta(db: Database, id_utente: str) -> dict:
    """Si salva subito: se la persona chiude la pagina la ritrova, con dentro gli stessi oggetti."""
    usciti = estrai_scelta(SORTE, trova_pacchetto("scelta"))
    riga = {"id": nuovo_id(), "oggetti": json.dumps(usciti)}
    db.esegui(
        "INSERT INTO scelte (id, id_utente, oggetti, creata) VALUES (?, ?, ?, ?)",
        (riga["id"], id_utente, riga["oggetti"], adesso()),
    )
    return leggi_scelta(riga, oggetti_posseduti(db, id_utente))


def apri(db: Database, id_utente: str, pacchetto: dict) -> dict:
    """Va chiamata dopo blocca_utente, quando il pacchetto è già stato pagato o guadagnato."""
    carte = []
    scelta = None
    if pacchetto["si_sceglie"]:
        scelta = nuova_scelta(db, id_utente)
    else:
        carte = estrai_pacchetto(SORTE, pacchetto, oggetti_posseduti(db, id_utente))
        for carta in carte:
            consegna(db, id_utente, carta)
        if SORTE.random() * 100 < pacchetto["probabilita_scelta"]:
            scelta = nuova_scelta(db, id_utente)
    return {
        "tipo": pacchetto["tipo"],
        "pescate": carte,
        "da_scegliere": scelta,
        "saldo": leggi_monete(db, id_utente),
    }


def schede_pacchetti() -> list[dict]:
    """Come si mostrano: con le probabilità di quello che può uscire davvero oggi."""
    schede = []
    for pacchetto in PACCHETTI:
        scheda = dict(pacchetto)
        scheda["probabilita"] = pesi_possibili(pacchetto["probabilita"])
        schede.append(scheda)
    return schede


def missioni_aperte(db: Database, id_utente: str) -> list[int]:
    aperte = []
    for riga in db.leggi_tutti("SELECT ore FROM missioni_aperte WHERE id_utente = ?", (id_utente,)):
        aperte.append(riga["ore"])
    return aperte


@router.get("/pacchetti")
def pacchetti(utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        secondi = secondi_di_studio(db, utente["id"])
        aperte = missioni_aperte(db, utente["id"])
        posseduti = oggetti_posseduti(db, utente["id"])
        da_scegliere = []
        for riga in db.leggi_tutti("SELECT * FROM scelte WHERE id_utente = ? ORDER BY creata, id", (utente["id"],)):
            da_scegliere.append(leggi_scelta(riga, posseduti))

    missioni = []
    for ore in MISSIONI:
        fatta = secondi >= ore * 3600
        missioni.append({"ore": ore, "tipo": MISSIONI[ore], "fatta": fatta, "aperta": ore in aperte})
    return {
        "monete": utente["monete"],
        "pacchetti": schede_pacchetti(),
        "da_scegliere": da_scegliere,
        "missioni": missioni,
        # per difetto: non deve sembrare finita una missione a cui manca un minuto
        "ore": secondi // 360 / 10,
    }


@router.post("/pacchetti/{tipo}/compra")
def compra_pacchetto(tipo: str, utente: dict = Depends(utente_corrente)) -> dict:
    pacchetto = trova_pacchetto(tipo)
    if pacchetto is None:
        raise errore(404, "pacchetto_sconosciuto", "We can't find this pack.")
    if pacchetto["prezzo"] is None:
        raise errore(409, "non_in_vendita", "This one can't be bought. You can only find it.")
    with Database() as db:
        blocca_utente(db, utente["id"])
        togli_monete(db, utente["id"], pacchetto["prezzo"])
        return apri(db, utente["id"], pacchetto)


@router.post("/missioni/{ore}/apri")
def apri_missione(ore: int, utente: dict = Depends(utente_corrente)) -> dict:
    if ore not in MISSIONI:
        raise errore(404, "missione_sconosciuta", "We can't find this goal.")
    with Database() as db:
        blocca_utente(db, utente["id"])
        if secondi_di_studio(db, utente["id"]) < ore * 3600:
            raise errore(409, "missione_da_finire", f"This one opens after {ore} hours of studying.")
        if ore in missioni_aperte(db, utente["id"]):
            raise errore(409, "missione_gia_aperta", "You already opened this one.")
        db.esegui("INSERT INTO missioni_aperte (id_utente, ore) VALUES (?, ?)", (utente["id"], ore))
        return apri(db, utente["id"], trova_pacchetto(MISSIONI[ore]))


@router.post("/scelte/{id_scelta}")
def tieni_uno(id_scelta: str, dati: OggettoScelto, utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        blocca_utente(db, utente["id"])
        riga = db.leggi_uno("SELECT * FROM scelte WHERE id = ? AND id_utente = ?", (id_scelta, utente["id"]))
        if riga is None:
            raise errore(404, "scelta_sconosciuta", "You already made this pick.")
        if dati.oggetto not in json.loads(riga["oggetti"]):
            raise errore(404, "oggetto_sconosciuto", "This item isn't in your pick.")
        db.esegui("DELETE FROM scelte WHERE id = ?", (id_scelta,))
        carta = carta_con(trova_oggetto(dati.oggetto), oggetti_posseduti(db, utente["id"]))
        consegna(db, utente["id"], carta)
        carta["saldo"] = leggi_monete(db, utente["id"])
    return carta


# --- Compleanno ---


@router.post("/compleanno")
def apri_regalo_di_compleanno(utente: dict = Depends(utente_corrente)) -> dict:
    with Database() as db:
        utente = blocca_utente(db, utente["id"])
        oggi = oggi_di(utente)
        possibili = regali_possibili(db, utente, oggi)
        if len(possibili) == 0:
            raise errore(409, "niente_regalo", "There's no birthday gift to open right now.")
        oggetto = SORTE.choice(possibili)
        db.esegui("INSERT INTO regali_compleanno (id_utente, anno) VALUES (?, ?)", (utente["id"], oggi.year))
        dai_oggetto(db, utente["id"], oggetto["id"])
    return {"oggetto": oggetto}

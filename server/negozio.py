"""Negozio dei cosmetici e pesca.

Nel negozio si sceglie e si paga il prezzo pieno. Con la pesca si paga meno, ma decide la sorte.
Le monete non sono mai soldi veri: si guadagnano solo studiando.
"""

import random

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from database import Database, adesso
from progressi import oggi_di, pescata_gratis
from utenti import (
    CATALOGO,
    aggiungi_monete,
    blocca_utente,
    errore,
    oggetti_posseduti,
    togli_monete,
    trova_oggetto,
    utente_corrente,
)

router = APIRouter(prefix="/api")

# la tabella degli oggetti posseduti sta in utenti.py, perché serve anche all'avatar
TABELLE = []

PREZZO_PESCATA = 250

# quante volte su 100 esce ogni cosa: sono i numeri che il sito mostra a tutti
PROBABILITA = {
    "comune": 60,
    "monete": 20,
    "non_comune": 12,
    "raro": 5.5,
    "epico": 2,
    "leggendario": 0.5,
}

# dopo 9 pescate senza queste rarità, la decima ne dà una per forza
RARITA_GARANTITE = ["raro", "epico", "leggendario"]
PESCATE_PER_GARANZIA = 10

# quando escono monete: quante, e quante volte su 100. In media sono 105
MONETE_PESCATE = {
    50: 50,
    100: 35,
    250: 12,
    500: 3,
}

# un oggetto che hai già torna in monete: un quinto del suo prezzo nel negozio.
# deve restare bassa, altrimenti chi ha già tutto potrebbe pescare all'infinito
PARTE_DEL_DOPPIONE = 0.2

# il generatore di numeri del sistema operativo: nessuno può prevedere cosa uscirà
SORTE = random.SystemRandom()


class Acquisto(BaseModel):
    id_oggetto: str


class Pescata(BaseModel):
    gratis: bool


# --- Estrazione a sorte ---
# Queste funzioni non toccano il database. Il generatore "sorte" arriva da fuori:
# così le prove ne usano uno con il seme fisso e ottengono sempre gli stessi risultati.


def estrai_con_pesi(sorte: random.Random, pesi: dict):
    """Sceglie una voce del dizionario: più è alto il suo numero, più spesso esce."""
    voci = list(pesi.keys())
    numeri = list(pesi.values())
    return sorte.choices(voci, weights=numeri)[0]


def estrai_oggetto(sorte: random.Random, rarita: str) -> dict:
    """Un oggetto qualsiasi di quella rarità. Quelli gratis li hanno già tutti, quindi non escono."""
    candidati = []
    for oggetto in CATALOGO:
        if oggetto["rarita"] == rarita and not oggetto["gratis"]:
            candidati.append(oggetto)
    return sorte.choice(candidati)


def monete_del_doppione(oggetto: dict) -> int:
    return round(oggetto["prezzo"] * PARTE_DEL_DOPPIONE)


def mancano_alla_garanzia(pescate_senza_raro: int) -> int:
    """Tra quante pescate arriva quella garantita. 1 vuol dire che è la prossima."""
    return PESCATE_PER_GARANZIA - pescate_senza_raro


def estrai_pescata(sorte: random.Random, pescate_senza_raro: int, posseduti: list[str]) -> dict:
    """Decide cosa esce dall'acqua."""
    pesi = PROBABILITA
    if mancano_alla_garanzia(pescate_senza_raro) <= 1:
        # pescata garantita: restano solo le rarità alte, con le stesse proporzioni tra loro
        pesi = {}
        for rarita in RARITA_GARANTITE:
            pesi[rarita] = PROBABILITA[rarita]

    uscito = estrai_con_pesi(sorte, pesi)
    if uscito == "monete":
        monete = estrai_con_pesi(sorte, MONETE_PESCATE)
        return {"tipo": "monete", "rarita": None, "oggetto": None, "doppione": False, "monete": monete}

    oggetto = estrai_oggetto(sorte, uscito)
    doppione = oggetto["id"] in posseduti
    monete = 0
    if doppione:
        monete = monete_del_doppione(oggetto)
    return {"tipo": "oggetto", "rarita": uscito, "oggetto": oggetto, "doppione": doppione, "monete": monete}


def conto_dopo(pescate_senza_raro: int, pescata: dict) -> int:
    """Un raro o meglio azzera il conto, anche se è un doppione. Tutto il resto lo fa salire di uno."""
    if pescata["rarita"] in RARITA_GARANTITE:
        return 0
    return pescate_senza_raro + 1


# --- Negozio ---


def dai_oggetto(db: Database, id_utente: str, id_oggetto: str) -> None:
    db.esegui(
        "INSERT INTO posseduti (id_utente, id_oggetto, avuto) VALUES (?, ?, ?)",
        (id_utente, id_oggetto, adesso()),
    )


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
        "probabilita": PROBABILITA,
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
        if pescata["tipo"] == "oggetto" and not pescata["doppione"]:
            dai_oggetto(db, utente["id"], pescata["oggetto"]["id"])
        aggiungi_monete(db, utente["id"], pescata["monete"])

        # 4. si aggiorna il conto verso la garanzia
        pescate_senza_raro = conto_dopo(utente["pescate_senza_raro"], pescata)
        db.esegui(
            "UPDATE utenti SET pescate_senza_raro = ? WHERE id = ?",
            (pescate_senza_raro, utente["id"]),
        )
        pescata["saldo"] = leggi_monete(db, utente["id"])

    pescata["mancano_alla_garanzia"] = mancano_alla_garanzia(pescate_senza_raro)
    return pescata

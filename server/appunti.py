"""Assistente appunti: domande con pagina citata, mappe, schemi, flashcard e quiz.

Il file si legge dall'alto in basso: tabelle, documenti, ricerca, modello, domande, materiali, mazzi.
"""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from database import Database, adesso, nuovo_id
from utenti import errore, utente_corrente

router = APIRouter(prefix="/api")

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
        scatola = nuova_scatola(carta["scatola"], dati.voto)
        giorni = GIORNI_SCATOLA[scatola]
        # si conta da oggi, non dalla vecchia scadenza: chi è in ritardo riparte da adesso
        giorno = oggi_dello_studente(utente) + timedelta(days=giorni)
        scade = giorno.isoformat()
        db.esegui("UPDATE carte SET scatola = ?, scade = ? WHERE id = ?", (scatola, scade, id_carta))
    return {"scatola": scatola, "scade": scade, "giorni": giorni}

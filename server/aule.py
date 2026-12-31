"""Aule: una stanza di studio per ogni insieme di persone, con i suoi oggetti e i suoi materiali.

C'è quella di chi studia da solo, quella di ogni coppia di amici, quella di tre o più, quella di ogni gruppo. Se
cambiano le persone cambia l'aula. La chiamata dal vivo che si apre dentro un'aula è la "stanza" di stanze.py.
Qui non ci sono rotte: le aule le mostra stanze.py, che sa chi c'è dentro in questo momento.
"""

import secrets
from collections import Counter
from datetime import date

from database import Database, adesso, leggi_file_del_sito, nuovo_id

# il catalogo si allunga quando si vuole: basta il file, il server non va toccato
CATALOGO_OGGETTI = leggi_file_del_sito("oggetti_stanza.json")
OGGETTI = CATALOGO_OGGETTI["oggetti"]  # [{id, nome, tipo}]
PUNTI = CATALOGO_OGGETTI["punti"]  # quanti posti ha ogni luogo 3D per ciascun tipo di oggetto

# chi studia insieme fa valere la giornata dell'aula se c'è almeno la metà delle persone, mai meno di due
PERCENTO_PRESENTI = 50
PRESENTI_MINIMI = 2

TABELLE = [
    # tipo: solo | amici | gruppo. "chiave" dice di chi è l'aula, e impedisce di averne due per le stesse persone.
    # "fuso" decide quando comincia un giorno nuovo. "luogo" è l'ultimo scelto: i gruppi ne hanno uno loro.
    # "aperta_a_mano" è 1 per quelle scelte con "Open a new one", 0 per quelle nate da sole
    """CREATE TABLE IF NOT EXISTS aule (
        id TEXT PRIMARY KEY,
        tipo TEXT NOT NULL,
        chiave TEXT UNIQUE NOT NULL,
        id_gruppo TEXT REFERENCES gruppi(id) ON DELETE CASCADE,
        fuso TEXT NOT NULL,
        luogo TEXT NOT NULL DEFAULT '',
        ultima_volta TEXT NOT NULL DEFAULT '',
        aperta_a_mano INTEGER NOT NULL DEFAULT 0
    )""",
    # non per i gruppi: lì comanda membri_gruppo, dove si entra e si esce
    """CREATE TABLE IF NOT EXISTS persone_aula (
        id_aula TEXT NOT NULL REFERENCES aule(id) ON DELETE CASCADE,
        id_utente TEXT NOT NULL REFERENCES utenti(id) ON DELETE CASCADE,
        PRIMARY KEY (id_aula, id_utente)
    )""",
    # uno al giorno, e nello stesso mese mai due uguali: lo garantiscono le due chiavi
    """CREATE TABLE IF NOT EXISTS oggetti_aula (
        id_aula TEXT NOT NULL REFERENCES aule(id) ON DELETE CASCADE,
        giorno TEXT NOT NULL,
        mese TEXT NOT NULL,
        oggetto TEXT NOT NULL,
        PRIMARY KEY (id_aula, giorno),
        UNIQUE (id_aula, mese, oggetto)
    )""",
]

# Le aule di una persona, da mettere in "id_aula IN (...)". Vuole due volte l'id della persona
MIE_AULE = """SELECT id_aula FROM persone_aula WHERE id_utente = ?
    UNION SELECT aule.id FROM aule JOIN membri_gruppo ON membri_gruppo.id_gruppo = aule.id_gruppo
    WHERE membri_gruppo.id_utente = ? AND membri_gruppo.stato = 'membro'"""


# --- Trovare un'aula ---


def leggi_aula(db: Database, id_aula: str) -> dict | None:
    return db.leggi_uno("SELECT * FROM aule WHERE id = ?", (id_aula,))


def blocca_aula(db: Database, id_aula: str) -> dict | None:
    """Come blocca_utente: mette in fila le modifiche alla stessa aula. None se intanto è stata cancellata."""
    db.esegui("UPDATE aule SET luogo = luogo WHERE id = ?", (id_aula,))
    return leggi_aula(db, id_aula)


def chiave_di(persone: list[str]) -> str:
    """Le stesse persone danno sempre la stessa chiave, in qualunque ordine."""
    return "-".join(sorted(set(persone)))


def aula_di(db: Database, persone: list[str]) -> dict:
    """L'aula di queste persone. Se non c'è ancora nasce adesso, con il fuso della prima."""
    chiave = chiave_di(persone)
    aula = db.leggi_uno("SELECT * FROM aule WHERE chiave = ?", (chiave,))
    if aula is not None:
        return aula
    tipo = "amici"
    if chiave == persone[0]:
        tipo = "solo"
    db.esegui(
        """INSERT INTO aule (id, tipo, chiave, fuso) SELECT ?, ?, ?, fuso FROM utenti WHERE id = ?
           ON CONFLICT (chiave) DO NOTHING""",
        (nuovo_id(), tipo, chiave, persone[0]),
    )
    # se due richieste insieme l'hanno creata, da qui in poi usano tutte e due la stessa
    aula = db.leggi_uno("SELECT * FROM aule WHERE chiave = ?", (chiave,))
    for id_utente in sorted(set(persone)):
        db.esegui(
            "INSERT INTO persone_aula (id_aula, id_utente) VALUES (?, ?) ON CONFLICT DO NOTHING",
            (aula["id"], id_utente),
        )
    return aula


def apri_a_mano(db: Database, persone: list[str]) -> dict:
    aula = aula_di(db, persone)
    db.esegui("UPDATE aule SET aperta_a_mano = 1 WHERE id = ?", (aula["id"],))
    return leggi_aula(db, aula["id"])


def aula_del_gruppo(db: Database, id_gruppo: str) -> dict | None:
    """None se il gruppo non c'è più."""
    aula = db.leggi_uno("SELECT * FROM aule WHERE id_gruppo = ?", (id_gruppo,))
    if aula is not None:
        return aula
    db.esegui(
        """INSERT INTO aule (id, tipo, chiave, id_gruppo, fuso)
           SELECT ?, 'gruppo', gruppi.id, gruppi.id, utenti.fuso FROM gruppi
           JOIN utenti ON utenti.id = gruppi.creatore WHERE gruppi.id = ?
           ON CONFLICT (chiave) DO NOTHING""",
        (nuovo_id(), id_gruppo),
    )
    return db.leggi_uno("SELECT * FROM aule WHERE id_gruppo = ?", (id_gruppo,))


def id_per_il_sito(aula: dict) -> str | None:
    """Per il sito l'aula da solo non ha un id: null vuol dire "solo io" dappertutto, anche nei documenti."""
    if aula["tipo"] == "solo":
        return None
    return aula["id"]


def cambia_fuso(db: Database, id_utente: str, fuso: str) -> None:
    """Chi viaggia porta con sé i suoi giorni. Le aule con altre persone tengono il fuso con cui sono nate."""
    db.esegui("UPDATE aule SET fuso = ? WHERE chiave = ?", (fuso, id_utente))


def da_ritrovare(db: Database, aula: dict) -> bool:
    """Qualcuno l'ha scelta, ci ha fatto valere una giornata (e allora ha un oggetto) o ci ha messo i suoi appunti?"""
    if aula["aperta_a_mano"] == 1:
        return True
    for tabella in ["oggetti_aula", "documenti", "mazzi", "mappe"]:
        riga = db.leggi_uno(f"SELECT id_aula FROM {tabella} WHERE id_aula = ? LIMIT 1", (aula["id"],))
        if riga is not None:
            return True
    return False


def segna_apertura(db: Database, id_aula: str, luogo: str) -> None:
    db.esegui("UPDATE aule SET luogo = ?, ultima_volta = ? WHERE id = ?", (luogo, adesso(), id_aula))


# --- Chi ne fa parte ---


def persone_di(db: Database, aula: dict) -> list[dict]:
    """[{id, soprannome, avatar}], in ordine alfabetico. In un gruppo solo i membri: non gli invitati."""
    if aula["id_gruppo"] is not None:
        return db.leggi_tutti(
            """SELECT utenti.id, utenti.soprannome, utenti.avatar FROM membri_gruppo
               JOIN utenti ON utenti.id = membri_gruppo.id_utente
               WHERE membri_gruppo.id_gruppo = ? AND membri_gruppo.stato = 'membro'
               ORDER BY utenti.soprannome, utenti.id""",
            (aula["id_gruppo"],),
        )
    return db.leggi_tutti(
        """SELECT utenti.id, utenti.soprannome, utenti.avatar FROM persone_aula
           JOIN utenti ON utenti.id = persone_aula.id_utente
           WHERE persone_aula.id_aula = ? ORDER BY utenti.soprannome, utenti.id""",
        (aula["id"],),
    )


def aule_di(db: Database, id_utente: str) -> list[dict]:
    """Tutte le aule in cui una persona può entrare, dall'ultima usata."""
    return db.leggi_tutti(
        f"SELECT * FROM aule WHERE id IN ({MIE_AULE}) ORDER BY ultima_volta DESC, id",
        (id_utente, id_utente),
    )


def ne_fa_parte(db: Database, id_aula: str, id_utente: str) -> bool:
    riga = db.leggi_uno(
        f"SELECT id FROM aule WHERE id = ? AND id IN ({MIE_AULE})",
        (id_aula, id_utente, id_utente),
    )
    return riga is not None


def puo_comandare(db: Database, id_aula: str, id_utente: str) -> bool:
    """Gli amministratori di un gruppo possono togliere anche quello che hanno messo gli altri. Fra amici nessuno."""
    riga = db.leggi_uno(
        """SELECT aule.id FROM aule JOIN membri_gruppo ON membri_gruppo.id_gruppo = aule.id_gruppo
           WHERE aule.id = ? AND membri_gruppo.id_utente = ? AND membri_gruppo.amministratore_dal <> ''""",
        (id_aula, id_utente),
    )
    return riga is not None


def abbastanza_presenti(persone: list[str], hanno_studiato: list[str]) -> bool:
    """Chi ha studiato è almeno la metà delle persone, e almeno due? Chi non ne fa parte non conta."""
    presenti = 0
    for id_utente in persone:
        if id_utente in hanno_studiato:
            presenti = presenti + 1
    return presenti >= PRESENTI_MINIMI and presenti * 100 >= len(persone) * PERCENTO_PRESENTI


# --- Quando un'aula sparisce ---
# I documenti non vanno persi: in appunti.py restano a chi li ha caricati. Le aule dei gruppi seguono il gruppo.


def cancella_aula_di(db: Database, persone: list[str]) -> None:
    db.esegui("DELETE FROM aule WHERE chiave = ?", (chiave_di(persone),))


def cancella_aule_con(db: Database, id_utente: str) -> None:
    db.esegui(
        "DELETE FROM aule WHERE id_gruppo IS NULL AND id IN (SELECT id_aula FROM persone_aula WHERE id_utente = ?)",
        (id_utente,),
    )


def cancella_aule_insieme(db: Database, uno: str, altro: str) -> None:
    """Tutte quelle in cui ci sono sia l'uno sia l'altro."""
    db.esegui(
        """DELETE FROM aule WHERE id_gruppo IS NULL
           AND id IN (SELECT id_aula FROM persone_aula WHERE id_utente = ?)
           AND id IN (SELECT id_aula FROM persone_aula WHERE id_utente = ?)""",
        (uno, altro),
    )


# --- Oggetti ---
# Uno al giorno, a caso, e il primo del mese ogni aula riparte vuota da sola.


def tipi_degli_oggetti() -> dict[str, str]:
    tipi = {}
    for oggetto in OGGETTI:
        tipi[oggetto["id"]] = oggetto["tipo"]
    return tipi


TIPI = tipi_degli_oggetti()


def oggetti_totali() -> int:
    """Quanti ne entrano in un'aula: tutti i punti, o meno finché il catalogo ha pochi oggetti di un tipo."""
    quanti = Counter(TIPI.values())
    totale = 0
    for tipo in PUNTI:
        totale = totale + min(PUNTI[tipo], quanti[tipo])
    return totale


OGGETTI_TOTALI = oggetti_totali()


def stanza_mese(db: Database, aula: dict, oggi: date) -> dict:
    """Gli oggetti di questo mese, sempre in ordine di arrivo: ognuno prende il primo punto libero del suo tipo."""
    mese = oggi.strftime("%Y-%m")
    righe = db.leggi_tutti(
        "SELECT giorno, oggetto FROM oggetti_aula WHERE id_aula = ? AND mese = ? ORDER BY giorno",
        (aula["id"], mese),
    )
    avuti = []
    di_oggi = None
    for riga in righe:
        avuti.append(riga["oggetto"])
        if riga["giorno"] == oggi.isoformat():
            di_oggi = riga["oggetto"]
    return {"mese": mese, "oggetti": avuti, "oggetti_totali": OGGETTI_TOTALI, "oggetto_di_oggi": di_oggi}


def oggetti_possibili(avuti: list[str]) -> list[str]:
    """Quelli che mancano, se per il loro tipo c'è ancora un punto libero: un poster non può stare per terra."""
    occupati = Counter()
    for oggetto in avuti:
        occupati[TIPI.get(oggetto)] += 1  # None se nel frattempo è uscito dal catalogo
    possibili = []
    for oggetto in OGGETTI:
        if oggetto["id"] not in avuti and occupati[oggetto["tipo"]] < PUNTI[oggetto["tipo"]]:
            possibili.append(oggetto["id"])
    return possibili


def dai_oggetto(db: Database, aula: dict, oggi: date) -> None:
    """Si può chiamare tante volte: dopo il primo della giornata non fa più niente."""
    stanza = stanza_mese(db, aula, oggi)
    if stanza["oggetto_di_oggi"] is not None:
        return
    possibili = oggetti_possibili(stanza["oggetti"])
    if len(possibili) == 0:
        return
    db.esegui(
        "INSERT INTO oggetti_aula (id_aula, giorno, mese, oggetto) VALUES (?, ?, ?, ?) ON CONFLICT DO NOTHING",
        (aula["id"], oggi.isoformat(), stanza["mese"], secrets.choice(possibili)),
    )

"""Prove di documenti, ricerca, citazioni, mazzi e consigliere. Nessuna prova chiama il modello vero.

Per lanciarle: uv run pytest prove_ai.py
"""

import os
import tempfile
from datetime import datetime, timezone

# ogni giro di prove parte da un database vuoto, mai da quello vero
os.environ["DATABASE_URL"] = ""
os.environ["FILE_DATABASE"] = tempfile.mkdtemp() + "/prove.db"

import numpy as np  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import appunti  # noqa: E402
from app import app  # noqa: E402
from database import Database  # noqa: E402

client = TestClient(app)


def iscrivi(email: str) -> dict:
    """Crea un utente e restituisce l'intestazione da mettere nelle sue richieste."""
    dati = {
        "email": email,
        "password": "una-password-lunga",
        "soprannome": "Sam",
        "nascita": "2009-01-15",
        "livello": "high_school",
        "anno": "junior",
    }
    token = client.post("/api/registrati", json=dati).json()["token"]
    return {"Authorization": "Bearer " + token}


def test_le_tabelle_si_creano():
    assert client.get("/api/salute").json() == {"ok": True}


# ---------- Documenti e ricerca ----------

PAGINE = [
    "Photosynthesis happens in the chloroplast.\n\nPlants use sunlight, water and carbon dioxide to make sugar.",
    "Mitochondria release energy from sugar. This process is called cellular respiration.",
    "The French Revolution began in 1789 with the storming of the Bastille.",
]


def carica(io: dict, pagine: list[str]) -> str:
    """Carica un documento come fa il sito: una pagina alla volta, poi "pronto"."""
    id_documento = client.post("/api/documenti", json={"titolo": "Notes"}, headers=io).json()["id"]
    indirizzo = "/api/documenti/" + id_documento
    for numero, testo in enumerate(pagine, start=1):
        risposta = client.put(f"{indirizzo}/pagine/{numero}", json={"testo": testo}, headers=io)
        assert risposta.status_code == 200
    assert client.post(indirizzo + "/pronto", headers=io).status_code == 200
    return id_documento


def test_documento_caricato_e_cancellato():
    io = iscrivi("documenti@example.com")
    id_documento = carica(io, PAGINE)
    documento = client.get("/api/documenti", headers=io).json()[0]
    assert documento["pagine"] == 3
    assert documento["pronto"] is True

    client.delete("/api/documenti/" + id_documento, headers=io)
    assert client.get("/api/documenti", headers=io).json() == []


def test_il_documento_di_un_altro_non_esiste():
    id_documento = carica(iscrivi("padrona@example.com"), PAGINE)
    altro = iscrivi("curioso@example.com")
    assert client.delete("/api/documenti/" + id_documento, headers=altro).status_code == 404
    assert client.get("/api/documenti", headers=altro).json() == []


def test_limiti_del_documento():
    io = iscrivi("limiti@example.com")
    id_documento = client.post("/api/documenti", json={"titolo": "Long"}, headers=io).json()["id"]
    indirizzo = "/api/documenti/" + id_documento
    assert client.put(indirizzo + "/pagine/61", json={"testo": "x"}, headers=io).status_code == 400
    # senza testo non c'è niente da studiare
    assert client.post(indirizzo + "/pronto", headers=io).json()["detail"]["codice"] == "documento_vuoto"


def test_i_pezzi_rispettano_pagine_e_paragrafi():
    lungo = "First sentence about cells. " * 100
    pezzi = appunti.dividi_in_pezzi([{"numero": 1, "testo": "Title\n\nShort text."}, {"numero": 2, "testo": lungo}])
    assert pezzi[0]["testo"] == "Title\nShort text."
    assert pezzi[0]["pagina"] == 1
    for pezzo in pezzi[1:]:
        assert pezzo["pagina"] == 2
        assert len(pezzo["testo"].split()) <= appunti.PAROLE_PER_PEZZO
        # nessuna frase tagliata a metà
        assert pezzo["testo"].endswith("cells.")


def test_nessuna_parola_si_perde():
    # mille parole senza un punto, come in una tabella
    testo = "energy " * 1000
    pezzi = appunti.dividi_in_pezzi([{"numero": 1, "testo": testo}])
    parole = 0
    for pezzo in pezzi:
        parole += len(pezzo["testo"].split())
    assert parole == 1000


def test_caratteri_invisibili_tolti():
    assert appunti.pulisci_testo("a\u200bb\x00c\u202ed\n") == "abcd"


def pezzi_di_prova() -> list[dict]:
    pagine = []
    for numero, testo in enumerate(PAGINE, start=1):
        pagine.append({"numero": numero, "testo": testo})
    return appunti.dividi_in_pezzi(pagine)


def test_ricerca_per_parole():
    trovati = appunti.cerca(pezzi_di_prova(), "When did the French Revolution start?", 1)
    assert trovati[0]["pagina"] == 3
    assert appunti.parole_di("ﬁelds photo-\nsynthesis") == ["field", "photosynthesi"]


def test_ricerca_per_significato():
    # vettori scelti a mano: il secondo pezzo è il più vicino alla domanda
    pezzi = pezzi_di_prova()
    pezzi[0]["vettore"] = np.array([1.0, 0.0])
    pezzi[1]["vettore"] = np.array([0.0, 1.0])
    pezzi[2]["vettore"] = np.array([0.6, 0.8])
    assert appunti.cerca_per_significato(pezzi, np.array([0.0, 1.0])) == [1, 2, 0]


def test_unione_delle_classifiche():
    # il pezzo 2 è secondo in tutte e due, gli altri sono primi in una e ultimi nell'altra
    assert appunti.unisci_classifiche([[0, 2, 3, 1], [1, 2, 3, 0]])[0] == 2


# ---------- Mazzi e ripasso ----------


def test_regola_delle_scatole():
    # voto, scatola di partenza, scatola di arrivo
    casi = [
        ("again", 0, 0),
        ("again", 6, 0),
        ("hard", 0, 1),
        ("hard", 1, 1),
        ("hard", 6, 6),
        ("good", 0, 1),
        ("good", 5, 6),
        ("good", 6, 6),
        ("easy", 0, 2),
        ("easy", 4, 6),
        ("easy", 5, 6),
        ("easy", 6, 6),
    ]
    for voto, partenza, arrivo in casi:
        assert appunti.nuova_scatola(partenza, voto) == arrivo


def crea_mazzo(io: dict, nome: str = "Biology") -> str:
    return client.post("/api/mazzi", json={"nome": nome}, headers=io).json()["id"]


def crea_carta(io: dict, id_mazzo: str, fronte: str = "What is ATP?") -> str:
    carta = {"fronte": fronte, "retro": "The energy molecule of the cell."}
    return client.post("/api/mazzi/" + id_mazzo + "/carte", json=carta, headers=io).json()["id"]


def test_mazzo_scritto_a_mano():
    io = iscrivi("mazzo@example.com")
    id_mazzo = crea_mazzo(io)
    crea_mazzo(io, "Empty deck")
    id_carta = crea_carta(io, id_mazzo)

    mazzi = client.get("/api/mazzi", headers=io).json()
    assert len(mazzi) == 2
    conteggi = {}
    for mazzo in mazzi:
        conteggi[mazzo["nome"]] = (mazzo["carte"], mazzo["da_ripassare"])
    assert conteggi == {"Biology": (1, 1), "Empty deck": (0, 0)}

    mazzo = client.get("/api/mazzi/" + id_mazzo, headers=io).json()
    assert mazzo["nome"] == "Biology"
    assert mazzo["carte"][0]["id"] == id_carta
    assert mazzo["carte"][0]["scatola"] == 0
    assert mazzo["carte"][0]["pagina"] is None

    assert client.delete("/api/carte/" + id_carta, headers=io).status_code == 200
    assert client.get("/api/mazzi/" + id_mazzo, headers=io).json()["carte"] == []


def test_testi_vuoti_o_troppo_lunghi():
    io = iscrivi("lunghezze@example.com")
    indirizzo = "/api/mazzi/" + crea_mazzo(io) + "/carte"
    assert client.post("/api/mazzi", json={"nome": ""}, headers=io).status_code == 422
    assert client.post(indirizzo, json={"fronte": "", "retro": "a"}, headers=io).status_code == 422
    assert client.post(indirizzo, json={"fronte": "a" * 501, "retro": "a"}, headers=io).status_code == 422


def test_cancellando_il_mazzo_spariscono_le_carte():
    io = iscrivi("cancella@example.com")
    id_mazzo = crea_mazzo(io)
    crea_carta(io, id_mazzo)
    assert client.delete("/api/mazzi/" + id_mazzo, headers=io).status_code == 200
    assert client.get("/api/mazzi/" + id_mazzo, headers=io).status_code == 404
    with Database() as db:
        assert db.leggi_tutti("SELECT id FROM carte WHERE id_mazzo = ?", (id_mazzo,)) == []


class OrologioFinto(datetime):
    """Un orologio fermo sull'ora che decide la prova: così i giorni passano senza aspettare."""

    ora = datetime(2026, 12, 1, 17, 0, tzinfo=timezone.utc)

    @classmethod
    def now(cls, tz=None):
        return cls.ora.astimezone(tz)


@pytest.fixture
def orologio(monkeypatch):
    # finita la prova, pytest rimette a posto l'orologio vero
    monkeypatch.setattr(appunti, "datetime", OrologioFinto)
    return OrologioFinto


def da_ripassare(io: dict, id_mazzo: str = "") -> list:
    """I fronti delle carte da rivedere oggi, nell'ordine del server."""
    carte = client.get("/api/ripasso", params={"id_mazzo": id_mazzo}, headers=io).json()["carte"]
    fronti = []
    for carta in carte:
        fronti.append(carta["fronte"])
    return fronti


def vota(io: dict, id_carta: str, voto: str):
    return client.post("/api/carte/" + id_carta + "/voto", json={"voto": voto}, headers=io)


def test_la_carta_torna_il_giorno_giusto(orologio):
    orologio.ora = datetime(2026, 12, 1, 17, 0, tzinfo=timezone.utc)
    io = iscrivi("ripasso@example.com")
    id_carta = crea_carta(io, crea_mazzo(io), "Osmosis")
    assert da_ripassare(io) == ["Osmosis"]

    # good: dalla scatola 0 alla 1, si rivede domani
    assert vota(io, id_carta, "good").json() == {"scatola": 1, "scade": "2026-12-02", "giorni": 1}
    assert da_ripassare(io) == []
    # doppio clic: il secondo voto non conta
    assert vota(io, id_carta, "good").status_code == 409

    # il giorno dopo easy: dalla 1 alla 3, si rivede tra 4 giorni
    orologio.ora = datetime(2026, 12, 2, 17, 0, tzinfo=timezone.utc)
    assert da_ripassare(io) == ["Osmosis"]
    assert vota(io, id_carta, "easy").json() == {"scatola": 3, "scade": "2026-12-06", "giorni": 4}
    orologio.ora = datetime(2026, 12, 5, 17, 0, tzinfo=timezone.utc)
    assert da_ripassare(io) == []

    # in ritardo di due giorni e sbagliata: torna alla 0 e resta tra quelle di oggi
    orologio.ora = datetime(2026, 12, 8, 17, 0, tzinfo=timezone.utc)
    assert vota(io, id_carta, "again").json() == {"scatola": 0, "scade": "2026-12-08", "giorni": 0}
    assert da_ripassare(io) == ["Osmosis"]

    assert vota(io, id_carta, "perfect").status_code == 422


def test_ordine_e_filtro_del_ripasso(orologio):
    io = iscrivi("ordine@example.com")
    biologia = crea_mazzo(io, "Biology")
    storia = crea_mazzo(io, "History")
    # la carta creata per prima scade dopo: l'ordine deve seguire la scadenza
    orologio.ora = datetime(2026, 12, 3, 17, 0, tzinfo=timezone.utc)
    crea_carta(io, biologia, "Osmosis")
    orologio.ora = datetime(2026, 12, 1, 17, 0, tzinfo=timezone.utc)
    crea_carta(io, storia, "Magna Carta")

    orologio.ora = datetime(2026, 12, 4, 17, 0, tzinfo=timezone.utc)
    assert da_ripassare(io) == ["Magna Carta", "Osmosis"]
    assert da_ripassare(io, biologia) == ["Osmosis"]


def test_oggi_segue_il_fuso_dello_studente(orologio):
    # le 5 di mattina del 2 in UTC sono le 9 di sera dell'1 a Los Angeles e mezzanotte del 2 a New York
    orologio.ora = datetime(2026, 12, 2, 5, 0, tzinfo=timezone.utc)
    assert str(appunti.oggi_dello_studente({"fuso": "America/Los_Angeles"})) == "2026-12-01"
    assert str(appunti.oggi_dello_studente({"fuso": "UTC"})) == "2026-12-02"

    # un'ora prima a New York è ancora l'1: si vede che il fuso di riserva è quello e non UTC
    orologio.ora = datetime(2026, 12, 2, 4, 0, tzinfo=timezone.utc)
    assert str(appunti.oggi_dello_studente({"fuso": "Mars/Olympus"})) == "2026-12-01"
    assert str(appunti.oggi_dello_studente({"fuso": "../sbagliato"})) == "2026-12-01"
    assert str(appunti.oggi_dello_studente({"fuso": ""})) == "2026-12-01"


def test_ripasso_la_sera_a_los_angeles(orologio):
    io = iscrivi("losangeles@example.com")
    with Database() as db:
        db.esegui("UPDATE utenti SET fuso = ? WHERE email = ?", ("America/Los_Angeles", "losangeles@example.com"))
    orologio.ora = datetime(2026, 12, 2, 5, 0, tzinfo=timezone.utc)
    id_carta = crea_carta(io, crea_mazzo(io))
    assert vota(io, id_carta, "good").json()["scade"] == "2026-12-02"
    # in UTC è già il 2, ma per lo studente è ancora la sera dell'1
    assert da_ripassare(io) == []


def test_un_altro_utente_non_tocca_nulla():
    io = iscrivi("mia@example.com")
    altro = iscrivi("altro@example.com")
    id_mazzo = crea_mazzo(io)
    id_carta = crea_carta(io, id_mazzo, "Osmosis")
    mazzo = "/api/mazzi/" + id_mazzo
    carta = {"fronte": "a", "retro": "b"}

    assert client.get("/api/mazzi", headers=altro).json() == []
    assert da_ripassare(altro) == []
    assert client.get(mazzo, headers=altro).status_code == 404
    assert client.get("/api/ripasso", params={"id_mazzo": id_mazzo}, headers=altro).status_code == 404
    assert client.post(mazzo + "/carte", json=carta, headers=altro).status_code == 404
    assert vota(altro, id_carta, "easy").status_code == 404
    assert client.delete("/api/carte/" + id_carta, headers=altro).status_code == 404
    assert client.delete(mazzo, headers=altro).status_code == 404

    # per la proprietaria non è cambiato niente
    carte = client.get(mazzo, headers=io).json()["carte"]
    assert len(carte) == 1
    assert carte[0]["scatola"] == 0

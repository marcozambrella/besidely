"""Prove di documenti, ricerca, citazioni, mazzi e consigliere. Nessuna prova chiama il modello vero.

Per lanciarle: uv run pytest prove_ai.py
"""

import os
import tempfile

# ogni giro di prove parte da un database vuoto, mai da quello vero
os.environ["DATABASE_URL"] = ""
os.environ["FILE_DATABASE"] = tempfile.mkdtemp() + "/prove.db"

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

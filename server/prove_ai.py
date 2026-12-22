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

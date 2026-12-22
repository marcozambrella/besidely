"""Prove di documenti, ricerca, citazioni, mazzi e consigliere. Nessuna prova chiama il modello vero.

Per lanciarle: uv run pytest prove_ai.py
"""

import os
import tempfile

# ogni giro di prove parte da un database vuoto, mai da quello vero
os.environ["DATABASE_URL"] = ""
os.environ["FILE_DATABASE"] = tempfile.mkdtemp() + "/prove.db"

from fastapi.testclient import TestClient  # noqa: E402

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

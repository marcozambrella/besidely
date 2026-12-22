"""Prove di account, amici, streak, monete, negozio e pesca.

Per lanciarle: uv run pytest prove_persone.py
"""

import os
import tempfile

# ogni giro di prove parte da un database vuoto, mai da quello vero.
# con DATABASE_PROVE le stesse prove girano su un PostgreSQL di prova
os.environ["DATABASE_URL"] = os.environ.get("DATABASE_PROVE", "")
os.environ["FILE_DATABASE"] = tempfile.mkdtemp() + "/prove.db"

from fastapi.testclient import TestClient  # noqa: E402

import limiti  # noqa: E402
from app import app  # noqa: E402
from database import crea_tabelle  # noqa: E402

crea_tabelle([limiti])
client = TestClient(app)


def iscrivi(email: str, nascita: str = "2009-01-15"):
    dati = {
        "email": email,
        "password": "una-password-lunga",
        "soprannome": "Sam",
        "nascita": nascita,
        "livello": "high_school",
        "anno": "junior",
    }
    return client.post("/api/registrati", json=dati)


def nuovo_utente(nome: str) -> tuple[dict, dict]:
    """Iscrive una persona e restituisce i suoi dati e l'intestazione da mandare nelle richieste."""
    risposta = iscrivi(nome + "@example.com").json()
    intestazione = {"Authorization": "Bearer " + risposta["token"]}
    return risposta["utente"], intestazione


# --- Account ---


def test_iscrizione_e_accesso():
    risposta = iscrivi("sam@example.com")
    assert risposta.status_code == 200
    token = risposta.json()["token"]

    io = client.get("/api/io", headers={"Authorization": "Bearer " + token})
    assert io.json()["soprannome"] == "Sam"
    assert "password" not in io.json()

    sbagliata = client.post("/api/accedi", json={"email": "sam@example.com", "password": "no"})
    assert sbagliata.status_code == 401


def test_sotto_i_16_anni_non_entra():
    risposta = iscrivi("piccolo@example.com", nascita="2015-01-01")
    assert risposta.status_code == 403
    assert risposta.json()["detail"]["codice"] == "eta_minima"


def test_dopo_uscita_il_token_non_vale():
    token = iscrivi("esce@example.com").json()["token"]
    intestazione = {"Authorization": "Bearer " + token}
    client.post("/api/esci", headers=intestazione)
    assert client.get("/api/io", headers=intestazione).status_code == 401


# --- Negozio e pesca ---


# --- Limiti ---


# --- Richieste contemporanee ---

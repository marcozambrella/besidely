"""Prove di account, amici, streak, monete, negozio e pesca.

Per lanciarle: uv run pytest prove_persone.py
"""

import os
import tempfile

# ogni giro di prove parte da un database vuoto, mai da quello vero.
# con DATABASE_PROVE le stesse prove girano su un PostgreSQL di prova
os.environ["DATABASE_URL"] = os.environ.get("DATABASE_PROVE", "")
os.environ["FILE_DATABASE"] = tempfile.mkdtemp() + "/prove.db"

import pytest  # noqa: E402
from fastapi import Request  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import limiti  # noqa: E402
from app import app  # noqa: E402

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
# Queste prove chiamano le funzioni di limiti.py direttamente, con richieste costruite qui.


def richiesta_da(indirizzo: str, intestazioni: dict | None = None) -> Request:
    """Una richiesta finta che arriva da questo indirizzo."""
    coppie = []
    if intestazioni is not None:
        for nome, valore in intestazioni.items():
            coppie.append((nome.lower().encode(), valore.encode()))
    return Request({"type": "http", "headers": coppie, "client": (indirizzo, 5000)})


def richiesta_online(indirizzo: str) -> Request:
    """Come arriva su Render: l'indirizzo vero sta in CF-Connecting-IP, quello di rete è di un server di mezzo."""
    return richiesta_da("10.0.0.1", {"CF-Connecting-IP": indirizzo})


def test_su_render_vale_solo_cf_connecting_ip(monkeypatch):
    monkeypatch.setattr(limiti, "SU_RENDER", True)
    falsa = {"CF-Connecting-IP": "203.0.113.7", "X-Forwarded-For": "1.1.1.1", "True-Client-IP": "2.2.2.2"}
    assert limiti.indirizzo_vero(richiesta_da("10.0.0.1", falsa)) == "203.0.113.7"

    # senza CF-Connecting-IP nessun'altra intestazione prende il suo posto, e cambiarla non cambia l'impronta
    prima = richiesta_da("10.0.0.1", {"X-Forwarded-For": "1.1.1.1"})
    seconda = richiesta_da("10.0.0.2", {"X-Forwarded-For": "2.2.2.2"})
    assert limiti.indirizzo_vero(prima) == ""
    assert limiti.impronta_rete(prima) == limiti.impronta_rete(seconda)


def test_fuori_da_render_le_intestazioni_non_contano(monkeypatch):
    monkeypatch.setattr(limiti, "SU_RENDER", False)
    falsa = {"CF-Connecting-IP": "203.0.113.7", "X-Forwarded-For": "1.1.1.1"}
    assert limiti.indirizzo_vero(richiesta_da("192.0.2.5", falsa)) == "192.0.2.5"


def test_una_casa_ha_una_sola_impronta():
    stanza = limiti.impronta_rete(richiesta_da("2001:db8:1:2::10"))
    cucina = limiti.impronta_rete(richiesta_da("2001:db8:1:2:aaaa:bbbb:cccc:dddd"))
    vicino = limiti.impronta_rete(richiesta_da("2001:db8:1:3::10"))
    assert stanza == cucina
    assert stanza != vicino

    # lo stesso IPv4 scritto in due modi
    assert limiti.rete_di_casa("::ffff:1.2.3.4") == "1.2.3.4"
    assert limiti.impronta_rete(richiesta_da("1.2.3.4")) == limiti.impronta_rete(richiesta_da("::ffff:1.2.3.4"))
    assert limiti.impronta_rete(richiesta_da("1.2.3.4")) != limiti.impronta_rete(richiesta_da("1.2.3.5"))


def test_su_render_senza_segreto_il_server_non_parte(monkeypatch):
    monkeypatch.setenv("SEGRETO_INDIRIZZI", "")
    monkeypatch.setattr(limiti, "SU_RENDER", False)
    assert limiti.leggi_segreto() != ""
    monkeypatch.setattr(limiti, "SU_RENDER", True)
    with pytest.raises(RuntimeError):
        limiti.leggi_segreto()


# --- Richieste contemporanee ---

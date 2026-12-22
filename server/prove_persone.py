"""Prove di account, amici, streak, monete, negozio e pesca.

Per lanciarle: uv run pytest prove_persone.py
"""

import os
import tempfile
import threading

# ogni giro di prove parte da un database vuoto, mai da quello vero.
# con DATABASE_PROVE le stesse prove girano su un PostgreSQL di prova
os.environ["DATABASE_URL"] = os.environ.get("DATABASE_PROVE", "")
os.environ["FILE_DATABASE"] = tempfile.mkdtemp() + "/prove.db"

from fastapi.testclient import TestClient  # noqa: E402

import utenti  # noqa: E402
from app import app  # noqa: E402
from database import Database  # noqa: E402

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
# Ogni richiesta è un thread vero. Una barriera li fa partire nello stesso istante, come due dita su due telefoni.


def corri(barriera, risultati: list, posto: int, funzione, argomenti: tuple) -> None:
    """Il lavoro di un thread: aspetta gli altri, chiama la funzione e segna com'è andata."""
    barriera.wait(timeout=10)
    try:
        risultati[posto] = funzione(*argomenti)
    except Exception as problema:
        risultati[posto] = problema


def tutte_insieme(chiamate: list) -> list:
    """Riceve coppie (funzione, argomenti), le fa partire insieme e restituisce i risultati nello stesso ordine."""
    barriera = threading.Barrier(len(chiamate))
    risultati = [None] * len(chiamate)
    fili = []
    for posto in range(len(chiamate)):
        funzione, argomenti = chiamate[posto]
        filo = threading.Thread(target=corri, args=(barriera, risultati, posto, funzione, argomenti), daemon=True)
        fili.append(filo)
        filo.start()
    for filo in fili:
        filo.join(timeout=40)
        assert not filo.is_alive(), "una richiesta è rimasta bloccata"
    return risultati


def manda(metodo: str, indirizzo: str, intestazione: dict, dati: dict | None = None):
    """Una richiesta alle rotte, da usare dentro tutte_insieme."""
    return client.request(metodo, indirizzo, headers=intestazione, json=dati)


def conta_stati(risposte: list) -> dict:
    """Quante risposte per ogni codice, per esempio {200: 1, 409: 1}."""
    conto = {}
    for risposta in risposte:
        assert not isinstance(risposta, Exception), repr(risposta)
        stato = risposta.status_code
        conto[stato] = conto.get(stato, 0) + 1
    return conto


def dai_monete(id_utente: str, quante: int) -> None:
    with Database() as db:
        utenti.aggiungi_monete(db, id_utente, quante)


def leggi_utente(id_utente: str) -> dict:
    with Database() as db:
        return db.leggi_uno("SELECT * FROM utenti WHERE id = ?", (id_utente,))


def spendi(id_utente: str, quante: int) -> str:
    with Database() as db:
        utenti.togli_monete(db, id_utente, quante)
    return "riuscita"


def test_venti_spese_insieme_con_monete_per_tre():
    utente, _ = nuovo_utente("spende")
    dai_monete(utente["id"], 300)

    chiamate = []
    for _ in range(20):
        chiamate.append((spendi, (utente["id"], 100)))
    risultati = tutte_insieme(chiamate)

    riuscite = 0
    for risultato in risultati:
        if risultato == "riuscita":
            riuscite = riuscite + 1
        else:
            # le altre devono essere rifiutate per le monete, non per un errore del database
            assert getattr(risultato, "status_code", None) == 409, repr(risultato)
    assert riuscite == 3
    assert leggi_utente(utente["id"])["monete"] == 0


def test_guadagni_e_spese_insieme_tornano():
    utente, _ = nuovo_utente("guadagna")
    dai_monete(utente["id"], 1000)

    chiamate = []
    for _ in range(10):
        chiamate.append((dai_monete, (utente["id"], 50)))
        chiamate.append((spendi, (utente["id"], 100)))
    for risultato in tutte_insieme(chiamate):
        assert not isinstance(risultato, Exception), repr(risultato)
    # 1000 + 10 guadagni da 50 - 10 spese da 100
    assert leggi_utente(utente["id"])["monete"] == 500


def test_stessa_email_iscritta_due_volte_insieme():
    # la stessa email scritta in due modi: conta come uguale
    chiamate = [(iscrivi, ("doppia@example.com",)), (iscrivi, ("Doppia@Example.com",))]
    risposte = tutte_insieme(chiamate)
    assert conta_stati(risposte) == {200: 1, 409: 1}

"""Prove di account, amici, streak, monete, negozio e pesca.

Per lanciarle: uv run pytest prove_persone.py
"""

import os
import random
import tempfile
from collections import Counter

# ogni giro di prove parte da un database vuoto, mai da quello vero.
# con DATABASE_PROVE le stesse prove girano su un PostgreSQL di prova
os.environ["DATABASE_URL"] = os.environ.get("DATABASE_PROVE", "")
os.environ["FILE_DATABASE"] = tempfile.mkdtemp() + "/prove.db"

from fastapi.testclient import TestClient  # noqa: E402

import negozio  # noqa: E402
from app import app  # noqa: E402
from database import Database  # noqa: E402
from utenti import CATALOGO  # noqa: E402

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


def cambia_utente(utente: dict, colonna: str, valore) -> None:
    """Prepara una situazione di partenza scrivendo nel database (colonna la scelgono solo le prove)."""
    with Database() as db:
        db.esegui("UPDATE utenti SET " + colonna + " = ? WHERE id = ?", (valore, utente["id"]))


def oggetti_da_pescare() -> list[dict]:
    """Tutto il catalogo tranne gli oggetti gratis."""
    trovati = []
    for oggetto in CATALOGO:
        if not oggetto["gratis"]:
            trovati.append(oggetto)
    return trovati


def tutti_gli_id() -> list[str]:
    identificativi = []
    for oggetto in CATALOGO:
        identificativi.append(oggetto["id"])
    return identificativi


def test_catalogo_coerente():
    prezzi = {"comune": 300, "non_comune": 600, "raro": 1200, "epico": 2000, "leggendario": 3000}
    posti = ["testa", "viso", "corpo", "mano", "schiena", "banner"]
    for oggetto in CATALOGO:
        assert set(oggetto) == {"id", "nome", "posto", "rarita", "prezzo", "gratis"}
        assert oggetto["posto"] in posti
        if oggetto["gratis"]:
            assert oggetto["rarita"] == "comune"
            assert oggetto["prezzo"] == 0
        else:
            assert oggetto["prezzo"] == prezzi[oggetto["rarita"]]

    # nessun id ripetuto
    assert len(set(tutti_gli_id())) == len(CATALOGO)

    # la pesca deve trovare qualcosa per ogni rarità
    quanti = Counter()
    for oggetto in oggetti_da_pescare():
        quanti[oggetto["rarita"]] += 1
    assert quanti["comune"] >= 5
    for rarita in prezzi:
        assert quanti[rarita] >= 1


def test_compra_un_oggetto():
    utente, intestazione = nuovo_utente("compra")
    cambia_utente(utente, "monete", 1000)

    prima = client.get("/api/negozio", headers=intestazione).json()
    assert prima["oggetti"] == CATALOGO
    assert prima["monete"] == 1000
    assert "berretto" in prima["posseduti"]  # gratis, quindi già di tutti
    assert "cappellino" not in prima["posseduti"]

    risposta = client.post("/api/negozio/compra", json={"id_oggetto": "cappellino"}, headers=intestazione)
    assert risposta.status_code == 200
    assert risposta.json()["monete"] == 700
    assert "cappellino" in risposta.json()["posseduti"]

    # la seconda volta non si paga di nuovo, e un oggetto gratis non si compra
    for id_oggetto in ["cappellino", "berretto"]:
        risposta = client.post("/api/negozio/compra", json={"id_oggetto": id_oggetto}, headers=intestazione)
        assert risposta.status_code == 409
        assert risposta.json()["detail"]["codice"] == "gia_tuo"

    dopo = client.get("/api/negozio", headers=intestazione).json()
    assert dopo["monete"] == 700
    assert "cappellino" in dopo["posseduti"]


def test_compra_senza_monete():
    utente, intestazione = nuovo_utente("compra_senza_monete")
    cambia_utente(utente, "monete", 299)
    risposta = client.post("/api/negozio/compra", json={"id_oggetto": "cappellino"}, headers=intestazione)
    assert risposta.status_code == 409
    assert risposta.json()["detail"]["codice"] == "monete_insufficienti"

    negozio_dopo = client.get("/api/negozio", headers=intestazione).json()
    assert negozio_dopo["monete"] == 299
    assert "cappellino" not in negozio_dopo["posseduti"]


def test_compra_oggetto_inventato():
    utente, intestazione = nuovo_utente("compra_inventato")
    risposta = client.post("/api/negozio/compra", json={"id_oggetto": "spada_laser"}, headers=intestazione)
    assert risposta.status_code == 404
    assert risposta.json()["detail"]["codice"] == "oggetto_sconosciuto"


def test_probabilita_dichiarate():
    """200.000 pescate senza garanzia: le frequenze vere devono essere quelle mostrate dal sito."""
    assert sum(negozio.PROBABILITA.values()) == 100
    assert sum(negozio.MONETE_PESCATE.values()) == 100

    sorte = random.Random(2026)
    pescate = 200_000
    usciti = Counter()
    oggetti_usciti = Counter()
    for _ in range(pescate):
        # il conto resta sempre a zero, quindi la garanzia non scatta mai
        pescata = negozio.estrai_pescata(sorte, 0, [])
        if pescata["tipo"] == "monete":
            usciti["monete"] += 1
        else:
            usciti[pescata["rarita"]] += 1
            oggetti_usciti[pescata["oggetto"]["id"]] += 1

    for voce, dichiarata in negozio.PROBABILITA.items():
        misurata = usciti[voce] / pescate * 100
        print(voce, "dichiarata", dichiarata, "misurata", round(misurata, 2))
        # al massimo mezzo punto di scarto, ma per gli eventi rari un decimo della loro probabilità
        scarto_massimo = min(0.5, dichiarata * 0.1)
        assert abs(misurata - dichiarata) <= scarto_massimo

    # escono tutti gli oggetti da pescare, e mai uno gratis
    attesi = set()
    for oggetto in oggetti_da_pescare():
        attesi.add(oggetto["id"])
    assert set(oggetti_usciti) == attesi


def media_pesata(valori_e_pesi: list[tuple]) -> float:
    somma = 0
    somma_pesi = 0
    for valore, peso in valori_e_pesi:
        somma += valore * peso
        somma_pesi += peso
    return somma / somma_pesi


def ritorno_medio_di_chi_ha_tutto() -> float:
    """Quante monete tornano in media da una pescata quando ogni oggetto è un doppione."""
    monete_medie = media_pesata(list(negozio.MONETE_PESCATE.items()))
    rimborsi = {}
    for oggetto in oggetti_da_pescare():
        rimborsi[oggetto["rarita"]] = negozio.monete_del_doppione(oggetto)

    normale = [(monete_medie, negozio.PROBABILITA["monete"])]
    garantita = []
    probabilita_alta = 0
    for rarita, rimborso in rimborsi.items():
        peso = negozio.PROBABILITA[rarita]
        normale.append((rimborso, peso))
        if rarita in negozio.RARITA_GARANTITE:
            garantita.append((rimborso, peso))
            probabilita_alta += peso / 100

    # si segue una serie: comincia dopo un raro e finisce al raro successivo, al massimo alla decima.
    # "ci_arriva" è la probabilità che la serie duri fino a quella pescata
    ci_arriva = 1
    pescate = 0
    monete = 0
    for numero in range(1, 11):
        ritorno = media_pesata(normale)
        if numero == 10:
            ritorno = media_pesata(garantita)
        pescate += ci_arriva
        monete += ci_arriva * ritorno
        ci_arriva = ci_arriva * (1 - probabilita_alta)
    return monete / pescate


def test_mai_dieci_pescate_senza_raro():
    """200.000 pescate con la garanzia, da parte di una persona che ha già tutto."""
    sorte = random.Random(2026)
    pescate = 200_000
    posseduti = tutti_gli_id()
    pescate_senza_raro = 0
    serie_piu_lunga = 0
    alte = 0
    monete_tornate = 0
    for _ in range(pescate):
        pescata = negozio.estrai_pescata(sorte, pescate_senza_raro, posseduti)
        pescate_senza_raro = negozio.conto_dopo(pescate_senza_raro, pescata)
        serie_piu_lunga = max(serie_piu_lunga, pescate_senza_raro)
        monete_tornate += pescata["monete"]
        if pescata["rarita"] in negozio.RARITA_GARANTITE:
            alte += 1

    print("raro o meglio:", round(alte / pescate * 100, 2), "su 100")
    print("monete tornate in media:", round(monete_tornate / pescate, 1))
    # nove di fila capitano, dieci mai
    assert serie_piu_lunga == 9
    # il conto fatto a mano e quello simulato devono dire la stessa cosa
    assert abs(monete_tornate / pescate - ritorno_medio_di_chi_ha_tutto()) < 2


def test_la_pesca_non_si_ripaga_da_sola():
    """Chi ha già tutto deve riavere in media meno di metà di quello che spende."""
    ritorno = ritorno_medio_di_chi_ha_tutto()
    print("ritorno medio:", round(ritorno, 1), "monete su", negozio.PREZZO_PESCATA)
    assert ritorno < negozio.PREZZO_PESCATA / 2


# --- Limiti ---


# --- Richieste contemporanee ---

"""Prove di account, amici, streak, monete, negozio e pesca.

Per lanciarle: uv run pytest prove_persone.py
"""

import os
import tempfile
import threading
from datetime import date, datetime, timedelta, timezone

import pytest

# ogni giro di prove parte da un database vuoto, mai da quello vero.
# con DATABASE_PROVE le stesse prove girano su un PostgreSQL di prova
os.environ["DATABASE_URL"] = os.environ.get("DATABASE_PROVE", "")
os.environ["FILE_DATABASE"] = tempfile.mkdtemp() + "/prove.db"

from fastapi.testclient import TestClient  # noqa: E402

import progressi  # noqa: E402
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


def diventa_amici(uno: dict, altro: dict) -> None:
    """Scrive l'amicizia direttamente nel database: chi l'ha chiesta è il primo dei due."""
    primo, secondo = sorted([uno["id"], altro["id"]])
    with Database() as db:
        db.esegui(
            "INSERT INTO amicizie (primo, secondo, stato, chiesta_da, creata) VALUES (?, ?, 'amici', ?, ?)",
            (primo, secondo, uno["id"], "2026-01-01T00:00:00+00:00"),
        )


class Orologio:
    """Un orologio finto: il tempo passa solo quando lo dice la prova."""

    def __init__(self):
        # lunedì 12 gennaio 2026, le 10 di mattina a New York
        self.adesso = datetime(2026, 1, 12, 15, 0, tzinfo=timezone.utc)

    def ora(self) -> datetime:
        return self.adesso

    def avanti(self, giorni: int = 0, minuti: int = 0, secondi: int = 0) -> None:
        self.adesso = self.adesso + timedelta(days=giorni, minutes=minuti, seconds=secondi)


@pytest.fixture
def orologio(monkeypatch):
    finto = Orologio()
    monkeypatch.setattr(progressi, "ora", finto.ora)
    return finto


def inizia(intestazione: dict, stanza: str = "", modalita: str = "flow") -> str:
    dati = {"modalita": modalita, "minuti_previsti": 25, "codice_stanza": stanza}
    return client.post("/api/sessioni", json=dati, headers=intestazione).json()["id_sessione"]


def batti(orologio: Orologio, intestazione: dict, id_sessione: str, minuti: int) -> None:
    """Fa passare i minuti mandando un battito ogni minuto."""
    for _ in range(minuti):
        orologio.avanti(minuti=1)
        client.post(f"/api/sessioni/{id_sessione}/battito", headers=intestazione)


def studia(orologio: Orologio, intestazione: dict, minuti: int, **fine) -> dict:
    """Una sessione intera da soli: restituisce il riepilogo finale."""
    id_sessione = inizia(intestazione)
    batti(orologio, intestazione, id_sessione, minuti)
    return client.post(f"/api/sessioni/{id_sessione}/fine", json=fine, headers=intestazione).json()


def leggi_progressi(intestazione: dict) -> dict:
    return client.get("/api/progressi", headers=intestazione).json()


def regala_monete(utente: dict, quante: int) -> None:
    with Database() as db:
        db.esegui("UPDATE utenti SET monete = ? WHERE id = ?", (quante, utente["id"]))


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


def test_freno_ai_tentativi_di_accesso():
    iscrivi("freno@example.com")
    giuste = {"email": "freno@example.com", "password": "una-password-lunga"}
    sbagliate = {"email": "freno@example.com", "password": "indovino"}
    for _ in range(4):
        assert client.post("/api/accedi", json=sbagliate).status_code == 401
    # entrare con la password giusta azzera il conto
    assert client.post("/api/accedi", json=giuste).status_code == 200
    for _ in range(5):
        assert client.post("/api/accedi", json=sbagliate).status_code == 401
    fermato = client.post("/api/accedi", json=giuste)
    assert fermato.status_code == 429
    assert fermato.json()["detail"]["codice"] == "troppi_tentativi"

    # dopo un quarto d'ora si può riprovare
    with Database() as db:
        db.esegui("UPDATE tentativi_accesso SET quando = '2026-01-01T00:00:00+00:00'")
    assert client.post("/api/accedi", json=giuste).status_code == 200


def test_fuso_inventato_rifiutato():
    dati = {
        "email": "fuso@example.com",
        "password": "una-password-lunga",
        "soprannome": "Sam",
        "nascita": "2009-01-15",
        "livello": "high_school",
        "anno": "junior",
        "fuso": "Marte/Cratere",
    }
    assert client.post("/api/registrati", json=dati).status_code == 422


def test_modifica_profilo():
    _, intestazione = nuovo_utente("profilo")
    dati = {
        "soprannome": "Riley",
        "fuso": "America/Los_Angeles",
        "obiettivo_minuti": 45,
        "avatar": {"pelle": "#c68642", "capelli": "ricci", "testa": "berretto"},
        "preferenze": {"righello": True, "spaziatura": 1.4},
    }
    risposta = client.patch("/api/io", json=dati, headers=intestazione).json()
    assert risposta["soprannome"] == "Riley"
    assert risposta["obiettivo_minuti"] == 45
    assert risposta["avatar"] == dati["avatar"]
    assert risposta["preferenze"] == dati["preferenze"]
    # quello che non si manda resta com'era
    assert risposta["anno"] == "junior"


def test_non_si_indossa_quello_che_non_si_ha():
    _, intestazione = nuovo_utente("vanitoso")
    # la corona non è gratis, il berretto non va in mano, l'ultimo non esiste
    for avatar in [{"testa": "corona"}, {"mano": "berretto"}, {"testa": "inventato"}]:
        risposta = client.patch("/api/io", json={"avatar": avatar}, headers=intestazione)
        assert risposta.status_code == 403
        assert risposta.json()["detail"]["codice"] == "oggetto_non_tuo"
    strano = client.patch("/api/io", json={"avatar": {"testa": "<script>"}}, headers=intestazione)
    assert strano.status_code == 422


def test_banner_caricato():
    utente, intestazione = nuovo_utente("banner")
    foto = "data:image/png;base64,iVBORw0KGgo="
    risposta = client.patch("/api/io", json={"banner": foto}, headers=intestazione).json()
    assert risposta["banner"] == "caricato"
    profilo = client.get(f"/api/profilo/{utente['id']}", headers=intestazione).json()
    assert profilo["immagine_banner"] == foto

    svg = client.patch("/api/io", json={"banner": "data:image/svg+xml;base64,PHN2Zz4="}, headers=intestazione)
    assert svg.status_code == 400
    client.patch("/api/io", json={"banner": ""}, headers=intestazione)
    profilo = client.get(f"/api/profilo/{utente['id']}", headers=intestazione).json()
    assert profilo["immagine_banner"] is None


def test_corsi():
    _, intestazione = nuovo_utente("corsi")
    dati = {"nome": "AP Biology", "materia": "Biology", "tipo": "ap", "data_esame": "2027-05-03"}
    corso = client.post("/api/corsi", json=dati, headers=intestazione).json()
    assert client.get("/api/corsi", headers=intestazione).json() == [corso]

    _, altro = nuovo_utente("corsialtrui")
    client.delete(f"/api/corsi/{corso['id']}", headers=altro)
    assert len(client.get("/api/corsi", headers=intestazione).json()) == 1
    client.delete(f"/api/corsi/{corso['id']}", headers=intestazione)
    assert client.get("/api/corsi", headers=intestazione).json() == []


def test_cancellare_account_toglie_tutto(orologio):
    utente, intestazione = nuovo_utente("cancella")
    amico, amico_h = nuovo_utente("resta")
    diventa_amici(utente, amico)
    client.post("/api/corsi", json={"nome": "Art", "materia": "Art", "tipo": "regular"}, headers=intestazione)
    studia(orologio, intestazione, 15)
    client.delete("/api/io", headers=intestazione)
    assert client.get("/api/io", headers=intestazione).status_code == 401
    assert client.get("/api/amici", headers=amico_h).json() == []
    with Database() as db:
        for tabella in ["accessi", "corsi", "sessioni", "giorni", "oggetti_stanza"]:
            assert db.leggi_tutti(f"SELECT * FROM {tabella} WHERE id_utente = ?", (utente["id"],)) == []


# --- Amici ---


def chiedi_amicizia(chi: dict, a: dict):
    return client.post("/api/amici", json={"codice_amico": a["codice_amico"]}, headers=chi)


def test_richiesta_e_accettazione():
    kim, kim_h = nuovo_utente("kim")
    lou, lou_h = nuovo_utente("lou")
    assert chiedi_amicizia(kim_h, lou).json() == {"stato": "richiesta"}
    assert client.get("/api/amici/richieste", headers=lou_h).json()["ricevute"][0]["id"] == kim["id"]
    assert client.get("/api/amici/richieste", headers=kim_h).json()["inviate"][0]["id"] == lou["id"]

    # non si può accettare da soli la propria richiesta, e il profilo resta chiuso
    assert client.post(f"/api/amici/{lou['id']}/accetta", headers=kim_h).status_code == 404
    assert client.get(f"/api/profilo/{lou['id']}", headers=kim_h).status_code == 404

    assert client.post(f"/api/amici/{kim['id']}/accetta", headers=lou_h).json() == {"stato": "amici"}
    assert client.get("/api/amici", headers=kim_h).json()[0]["id"] == lou["id"]
    assert client.get(f"/api/profilo/{lou['id']}", headers=kim_h).json()["soprannome"] == "Sam"

    client.delete(f"/api/amici/{lou['id']}", headers=kim_h)
    assert client.get("/api/amici", headers=lou_h).json() == []


def test_due_richieste_incrociate_fanno_amicizia():
    mel, mel_h = nuovo_utente("mel")
    ned, ned_h = nuovo_utente("ned")
    chiedi_amicizia(mel_h, ned)
    # ripetere la propria richiesta non basta
    assert chiedi_amicizia(mel_h, ned).json() == {"stato": "richiesta"}
    assert chiedi_amicizia(ned_h, mel).json() == {"stato": "amici"}


def test_codice_sbagliato_o_mio():
    pat, pat_h = nuovo_utente("pat")
    assert chiedi_amicizia(pat_h, pat).json()["detail"]["codice"] == "sei_tu"
    assert chiedi_amicizia(pat_h, {"codice_amico": "ZZZZZZZZ"}).status_code == 404


def test_blocco_e_segnalazione():
    rio, rio_h = nuovo_utente("rio")
    sky, sky_h = nuovo_utente("sky")
    diventa_amici(rio, sky)
    segnalazione = client.post(f"/api/amici/{sky['id']}/segnala", json={"motivo": "Spam"}, headers=rio_h)
    assert segnalazione.status_code == 200
    client.post(f"/api/amici/{sky['id']}/blocca", headers=rio_h)
    assert client.get("/api/amici", headers=sky_h).json() == []
    # chi è bloccato riceve la stessa risposta di un codice sbagliato
    assert chiedi_amicizia(sky_h, rio).status_code == 404
    # se chi ha bloccato cambia idea, chiede lui l'amicizia
    assert chiedi_amicizia(rio_h, sky).json() == {"stato": "richiesta"}


# --- Sessioni e monete ---


def test_una_moneta_al_minuto_e_primo_oggetto(orologio):
    _, intestazione = nuovo_utente("minuti")
    riepilogo = studia(orologio, intestazione, 25)
    assert riepilogo["minuti"] == 25
    assert riepilogo["monete"] == 25
    assert riepilogo["streak"] == 1
    assert riepilogo["oggetti_stanza"] == ["tappeto"]
    assert riepilogo["pescata_gratis"] is True
    assert client.get("/api/io", headers=intestazione).json()["monete"] == 25


def test_sprint_vale_un_blocco_anche_se_parte_in_ritardo(orologio):
    _, intestazione = nuovo_utente("sprint")
    id_sessione = inizia(intestazione, modalita="sprint")
    batti(orologio, intestazione, id_sessione, 14)
    orologio.avanti(secondi=40)
    riepilogo = client.post(f"/api/sessioni/{id_sessione}/fine", json={}, headers=intestazione).json()
    assert riepilogo["streak"] == 1


def test_pochi_minuti_non_fanno_streak(orologio):
    _, intestazione = nuovo_utente("pochi")
    riepilogo = studia(orologio, intestazione, 10, risposte_giuste=20, ha_spiegato=True)
    assert riepilogo["monete"] == 10
    assert riepilogo["streak"] == 0
    assert riepilogo["oggetti_stanza"] == []
    assert riepilogo["pescata_gratis"] is False


def test_i_buchi_nel_battito_non_contano(orologio):
    _, intestazione = nuovo_utente("buco")
    id_sessione = inizia(intestazione)
    batti(orologio, intestazione, id_sessione, 5)
    orologio.avanti(minuti=60)
    batti(orologio, intestazione, id_sessione, 5)
    riepilogo = client.post(f"/api/sessioni/{id_sessione}/fine", json={}, headers=intestazione).json()
    # il primo battito dopo il buco non conta l'ora intera, gli altri quattro sì
    assert riepilogo["minuti"] == 9


def test_fine_due_volte_paga_una_volta(orologio):
    _, intestazione = nuovo_utente("doppiafine")
    id_sessione = inizia(intestazione)
    batti(orologio, intestazione, id_sessione, 20)
    prima = client.post(f"/api/sessioni/{id_sessione}/fine", json={}, headers=intestazione).json()
    seconda = client.post(f"/api/sessioni/{id_sessione}/fine", json={}, headers=intestazione).json()
    assert prima == seconda
    assert client.get("/api/io", headers=intestazione).json()["monete"] == 20


def test_tetto_delle_monete_in_un_giorno(orologio):
    assert progressi.monete_dei_minuti(180) == 180
    assert progressi.monete_dei_minuti(200) == 190
    assert progressi.monete_dei_minuti(300) == 240
    assert progressi.monete_dei_minuti(900) == 240

    _, intestazione = nuovo_utente("tetto")
    assert studia(orologio, intestazione, 170)["monete"] == 170
    assert studia(orologio, intestazione, 30)["monete"] == 20
    assert studia(orologio, intestazione, 150)["monete"] == 50
    assert studia(orologio, intestazione, 15)["monete"] == 0
    orologio.avanti(giorni=1)
    assert studia(orologio, intestazione, 15)["monete"] == 15


def test_bonus_con_massimo_al_giorno(orologio):
    _, intestazione = nuovo_utente("bonus")
    primo = studia(orologio, intestazione, 15, risposte_giuste=5, ha_spiegato=True)
    assert primo["dettaglio_monete"] == {"tempo": 15, "quiz": 15, "spiegazione": 20, "gruppo": 0}
    secondo = studia(orologio, intestazione, 15, risposte_giuste=5, ha_spiegato=True)
    assert secondo["dettaglio_monete"]["quiz"] == 15
    assert secondo["dettaglio_monete"]["spiegazione"] == 0
    studia(orologio, intestazione, 15, risposte_giuste=5)
    quarto = studia(orologio, intestazione, 15, risposte_giuste=5)
    assert quarto["dettaglio_monete"]["quiz"] == 0


def test_nuova_sessione_chiude_e_paga_quella_vecchia(orologio):
    _, intestazione = nuovo_utente("duesessioni")
    vecchia = inizia(intestazione)
    batti(orologio, intestazione, vecchia, 20)
    inizia(intestazione)
    battito = client.post(f"/api/sessioni/{vecchia}/battito", headers=intestazione)
    assert battito.status_code == 409
    assert client.get("/api/io", headers=intestazione).json()["monete"] == 20


def test_sessione_abbandonata_viene_pagata(orologio):
    _, intestazione = nuovo_utente("abbandona")
    id_sessione = inizia(intestazione)
    batti(orologio, intestazione, id_sessione, 20)
    orologio.avanti(minuti=11)
    progresso = leggi_progressi(intestazione)
    assert progresso["streak"] == 1
    assert client.get("/api/io", headers=intestazione).json()["monete"] == 20


def test_sessione_di_un_altro_non_si_tocca(orologio):
    _, mio = nuovo_utente("mia")
    _, altro = nuovo_utente("altrui")
    id_sessione = inizia(mio)
    assert client.post(f"/api/sessioni/{id_sessione}/battito", headers=altro).status_code == 404


# --- Streak ---


def test_streak_riposo_protezione_e_rottura():
    # lunedì studiato, poi più niente
    lunedi = date(2026, 1, 12)
    giorni = {lunedi: "studiato"}

    nuovi = progressi.copri_giorni_saltati(giorni, 0, lunedi + timedelta(days=2))
    assert nuovi == {date(2026, 1, 13): "riposo"}

    nuovi = progressi.copri_giorni_saltati(giorni, 0, lunedi + timedelta(days=3))
    assert nuovi == {date(2026, 1, 13): "riposo", date(2026, 1, 14): "perso"}

    nuovi = progressi.copri_giorni_saltati(giorni, 2, lunedi + timedelta(days=9))
    assert nuovi == {
        date(2026, 1, 13): "riposo",
        date(2026, 1, 14): "protetto",
        date(2026, 1, 15): "protetto",
        date(2026, 1, 16): "perso",
    }

    # il riposo torna ogni lunedì: con sei giorni studiati a settimana la streak dura per sempre
    giorni = {}
    giorno = lunedi
    for _ in range(60):
        if giorno.weekday() != 6:
            giorni[giorno] = "studiato"
        giorni.update(progressi.copri_giorni_saltati(giorni, 0, giorno + timedelta(days=1)))
        giorno = giorno + timedelta(days=1)
    assert "perso" not in giorni.values()


def test_streak_cresce_e_il_riposo_non_la_allunga(orologio):
    _, intestazione = nuovo_utente("cresce")
    studia(orologio, intestazione, 15)
    orologio.avanti(giorni=1)
    assert leggi_progressi(intestazione)["streak"] == 1
    assert studia(orologio, intestazione, 15)["streak"] == 2
    orologio.avanti(giorni=2)
    progresso = leggi_progressi(intestazione)
    assert progresso["streak"] == 2
    assert progresso["riposo_usato"] is True
    assert studia(orologio, intestazione, 15)["streak"] == 3


def test_protezione_comprata_e_consumata(orologio):
    utente, intestazione = nuovo_utente("protezione")
    assert client.post("/api/streak/protezione", headers=intestazione).status_code == 409
    regala_monete(utente, 1000)
    studia(orologio, intestazione, 15)
    client.post("/api/streak/protezione", headers=intestazione)
    risposta = client.post("/api/streak/protezione", headers=intestazione).json()
    assert risposta == {"protezioni": 2, "monete": 1015 - 400}
    terza = client.post("/api/streak/protezione", headers=intestazione)
    assert terza.json()["detail"]["codice"] == "protezioni_massime"

    # tre giorni saltati: un riposo e due protezioni
    orologio.avanti(giorni=4)
    progresso = leggi_progressi(intestazione)
    assert progresso["streak"] == 1
    assert progresso["protezioni"] == 0


def test_protezione_comprata_dopo_non_aggiusta(orologio):
    utente, intestazione = nuovo_utente("tardi")
    studia(orologio, intestazione, 15)
    regala_monete(utente, 200)
    orologio.avanti(giorni=3)
    # nessuno ha guardato i progressi nel frattempo: comprare adesso non deve salvare i giorni passati
    client.post("/api/streak/protezione", headers=intestazione)
    progresso = leggi_progressi(intestazione)
    assert progresso["streak"] == 0
    assert progresso["protezioni"] == 1


def test_recupero_entro_due_giorni(orologio):
    _, intestazione = nuovo_utente("recupera")
    studia(orologio, intestazione, 15)
    orologio.avanti(giorni=1)
    studia(orologio, intestazione, 15)
    # martedì studiato, mercoledì riposo, giovedì perso: venerdì e sabato si può ancora recuperare
    orologio.avanti(giorni=4)
    progresso = leggi_progressi(intestazione)
    assert progresso["streak"] == 0
    assert progresso["mascotte"] == {"livello": 0, "umore": "assonnato"}
    assert progresso["recupero"]["streak"] == 2

    presto = client.post("/api/streak/recupera", headers=intestazione)
    assert presto.json()["detail"]["codice"] == "minuti_insufficienti"
    studia(orologio, intestazione, 30)
    assert client.post("/api/streak/recupera", headers=intestazione).json() == {"streak": 3}
    dopo = client.post("/api/streak/recupera", headers=intestazione)
    assert dopo.json()["detail"]["codice"] == "niente_da_recuperare"


def test_recupero_troppo_tardi(orologio):
    _, intestazione = nuovo_utente("troppotardi")
    studia(orologio, intestazione, 15)
    # lunedì studiato, martedì riposo, mercoledì perso: sabato sono passati tre giorni
    orologio.avanti(giorni=5)
    studia(orologio, intestazione, 30)
    risposta = client.post("/api/streak/recupera", headers=intestazione)
    assert risposta.json()["detail"]["codice"] == "niente_da_recuperare"
    assert leggi_progressi(intestazione)["streak"] == 1


def test_mascotte_mai_triste():
    assert progressi.mascotte(0) == {"livello": 0, "umore": "assonnato"}
    assert progressi.mascotte(1)["livello"] == 1
    assert progressi.mascotte(6)["livello"] == 2
    assert progressi.mascotte(500) == {"livello": 5, "umore": "raggiante"}


def test_stanza_del_mese_riparte_vuota(orologio):
    _, intestazione = nuovo_utente("stanzamese")
    studia(orologio, intestazione, 15)
    studia(orologio, intestazione, 15)
    stanza = leggi_progressi(intestazione)["stanza_mese"]
    assert stanza["tema"] == "neve"
    assert stanza["oggetti"] == ["tappeto", "lampada"]
    orologio.avanti(giorni=25)
    stanza = leggi_progressi(intestazione)["stanza_mese"]
    assert stanza["mese"] == "2026-02"
    assert stanza["oggetti"] == []


# --- Studiare con gli amici ---


def test_streak_insieme_solo_con_sessione_condivisa(orologio):
    ada, ada_h = nuovo_utente("ada")
    ben, ben_h = nuovo_utente("ben")
    eva, eva_h = nuovo_utente("eva")
    diventa_amici(ada, ben)

    # Ada e Ben finiscono insieme, Eva è entrata negli ultimi minuti
    sessione_ada = inizia(ada_h, stanza="ABC")
    sessione_ben = inizia(ben_h, stanza="ABC")
    for _ in range(14):
        orologio.avanti(minuti=1)
        client.post(f"/api/sessioni/{sessione_ada}/battito", headers=ada_h)
        client.post(f"/api/sessioni/{sessione_ben}/battito", headers=ben_h)
    sessione_eva = inizia(eva_h, stanza="ABC")
    orologio.avanti(minuti=1)
    progressi.sessione_condivisa_finita("ABC", [ada["id"], ben["id"], eva["id"]])
    # chiamarla due volte lo stesso giorno non conta doppio
    progressi.sessione_condivisa_finita("ABC", [ada["id"], ben["id"], eva["id"]])

    fine_ada = client.post(f"/api/sessioni/{sessione_ada}/fine", json={}, headers=ada_h).json()
    fine_eva = client.post(f"/api/sessioni/{sessione_eva}/fine", json={}, headers=eva_h).json()
    assert fine_ada["dettaglio_monete"]["gruppo"] == 1
    assert fine_eva["dettaglio_monete"]["gruppo"] == 0

    insieme = leggi_progressi(ada_h)["streak_amici"]
    assert len(insieme) == 1
    assert insieme[0]["id"] == ben["id"]
    assert insieme[0]["streak"] == 1
    assert insieme[0]["fatta_oggi"] is True

    # si può saltare un giorno in mezzo, non due
    orologio.avanti(giorni=2)
    assert client.get("/api/amici", headers=ada_h).json()[0]["streak_insieme"] == 1
    orologio.avanti(giorni=1)
    assert client.get("/api/amici", headers=ada_h).json()[0]["streak_insieme"] == 0


def test_da_soli_nella_stanza_niente_streak_insieme(orologio):
    leo, leo_h = nuovo_utente("leo")
    mia, _ = nuovo_utente("miasola")
    diventa_amici(leo, mia)
    id_sessione = inizia(leo_h, stanza="SOLO")
    batti(orologio, leo_h, id_sessione, 20)
    progressi.sessione_condivisa_finita("SOLO", [leo["id"], mia["id"]])
    assert leggi_progressi(leo_h)["streak_amici"] == []


def test_massimo_cinque_streak_insieme(orologio):
    centro, centro_h = nuovo_utente("centro")
    persone = [(centro, centro_h)]
    for numero in range(6):
        persona = nuovo_utente(f"raggio{numero}")
        diventa_amici(centro, persona[0])
        persone.append(persona)

    sessioni = []
    presenti = []
    for persona, intestazione in persone:
        sessioni.append((inizia(intestazione, stanza="SEI"), intestazione))
        presenti.append(persona["id"])
    for _ in range(15):
        orologio.avanti(minuti=1)
        for id_sessione, intestazione in sessioni:
            client.post(f"/api/sessioni/{id_sessione}/battito", headers=intestazione)
    progressi.sessione_condivisa_finita("SEI", presenti)
    assert len(leggi_progressi(centro_h)["streak_amici"]) == 5


def test_attivita_e_kudos(orologio):
    nora, nora_h = nuovo_utente("nora")
    otto, otto_h = nuovo_utente("otto")
    _, estraneo_h = nuovo_utente("estraneo")
    diventa_amici(nora, otto)
    studia(orologio, nora_h, 25)

    voce = client.get("/api/attivita", headers=otto_h).json()[0]
    assert voce["minuti"] == 25
    assert voce["kudos"] == 0
    indirizzo = f"/api/attivita/{voce['id_sessione']}/kudos"
    assert client.post(indirizzo, headers=otto_h).status_code == 200
    assert client.post(indirizzo, headers=otto_h).status_code == 200
    assert client.post(indirizzo, headers=estraneo_h).status_code == 404

    voce = client.get("/api/attivita", headers=otto_h).json()[0]
    assert voce["kudos"] == 1
    assert voce["kudos_mio"] is True
    assert len(leggi_progressi(nora_h)["kudos_ricevuti"]) == 1


def test_presenza_e_chi_si_nasconde(orologio):
    ivy, ivy_h = nuovo_utente("ivy")
    jon, jon_h = nuovo_utente("jon")
    diventa_amici(ivy, jon)
    id_sessione = inizia(ivy_h, stanza="XYZ", modalita="pomodoro")
    batti(orologio, ivy_h, id_sessione, 15)

    presenza = client.get("/api/amici", headers=jon_h).json()[0]["presenza"]
    assert presenza["stato"] == "studying"
    assert presenza["modalita"] == "pomodoro"
    assert presenza["codice_stanza"] == "XYZ"

    client.post(f"/api/sessioni/{id_sessione}/fine", json={}, headers=ivy_h)
    client.patch("/api/io", json={"visibile": False}, headers=ivy_h)
    inizia(ivy_h)
    assert client.get("/api/amici", headers=jon_h).json()[0]["presenza"] == {"stato": "offline"}
    assert client.get("/api/attivita", headers=jon_h).json() == []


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

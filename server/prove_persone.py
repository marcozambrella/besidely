"""Prove di account, amici, streak, monete, negozio, pesca e limiti.

Per lanciarle: uv run pytest prove_persone.py
"""

import base64
import json
import os
import queue
import random
import re
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo

# ogni giro di prove parte da un database vuoto, mai da quello vero.
# con DATABASE_PROVE le stesse prove girano su un PostgreSQL di prova
os.environ["DATABASE_URL"] = os.environ.get("DATABASE_PROVE", "")
os.environ["FILE_DATABASE"] = tempfile.mkdtemp() + "/prove.db"

import httpx2  # noqa: E402
import pytest  # noqa: E402
from fastapi import HTTPException, Request  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

import aule  # noqa: E402
import database  # noqa: E402
import foto  # noqa: E402
import limiti  # noqa: E402
import negozio  # noqa: E402
import progressi  # noqa: E402
import utenti  # noqa: E402
from app import CON_TABELLE, app  # noqa: E402
from database import INDIRIZZO, Database, colonne_di, connessioni_libere, crea_tabelle  # noqa: E402
from database import prendi_connessione, restituisci_connessione  # noqa: E402
from nomi import nome_adatto  # noqa: E402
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


def inizia(intestazione: dict, stanza: str = "", modalita: str = "flow", corso: str | None = None) -> str:
    dati = {"modalita": modalita, "minuti_previsti": 25, "codice_stanza": stanza, "id_corso": corso}
    return client.post("/api/sessioni", json=dati, headers=intestazione).json()["id_sessione"]


def batti(orologio: Orologio, intestazione: dict, id_sessione: str, minuti: int) -> None:
    """Fa passare i minuti mandando un battito ogni minuto."""
    for _ in range(minuti):
        orologio.avanti(minuti=1)
        client.post(f"/api/sessioni/{id_sessione}/battito", headers=intestazione)


def studia(orologio: Orologio, intestazione: dict, minuti: int, modalita: str = "flow", **fine) -> dict:
    """Una sessione intera da soli: restituisce il riepilogo finale."""
    id_sessione = inizia(intestazione, modalita=modalita)
    batti(orologio, intestazione, id_sessione, minuti)
    return client.post(f"/api/sessioni/{id_sessione}/fine", json=fine, headers=intestazione).json()


def segna_studio(stanza: str, presenti: list[str], id_gruppo: str | None = None) -> None:
    """Come stanze.py: nell'aula del gruppo, oppure in quella di queste persone."""
    with Database() as db:
        if id_gruppo is None:
            aula = aule.aula_di(db, presenti)
        else:
            aula = aule.aula_del_gruppo(db, id_gruppo)
    id_aula = "cancellata"  # il gruppo può non esserci più mentre la stanza è ancora aperta
    if aula is not None:
        id_aula = aula["id"]
    progressi.segna_studio(stanza, presenti, id_aula)


def studia_in_aula(orologio: Orologio, utente: dict, intestazione: dict) -> dict:
    """Una sessione valida nella propria aula: l'oggetto arriva mentre si studia, prima di finire."""
    stanza = "SOLO-" + utente["id"][:4]
    id_sessione = inizia(intestazione, stanza)
    batti(orologio, intestazione, id_sessione, 15)
    segna_studio(stanza, [utente["id"]])
    return client.post(f"/api/sessioni/{id_sessione}/fine", json={}, headers=intestazione).json()


def leggi_progressi(intestazione: dict) -> dict:
    return client.get("/api/progressi", headers=intestazione).json()


def regala_monete(utente: dict, quante: int) -> None:
    with Database() as db:
        db.esegui("UPDATE utenti SET monete = ? WHERE id = ?", (quante, utente["id"]))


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


def test_le_password_si_calcolano_una_alla_volta(monkeypatch):
    """Ognuna occupa 16 MB: quaranta insieme supererebbero i 512 MB del server gratuito."""
    insieme = []
    massimo = []

    def scrypt_finto(*valori, **opzioni) -> bytes:
        insieme.append(1)
        massimo.append(len(insieme))
        time.sleep(0.02)
        insieme.pop()
        return b"chiave"

    monkeypatch.setattr(utenti.hashlib, "scrypt", scrypt_finto)
    chiamate = []
    for _ in range(8):
        chiamate.append((utenti.cifra_password, ("una-password-lunga", "00ff")))
    tutte_insieme(chiamate)
    assert max(massimo) == 1


def test_gli_accessi_scaduti_spariscono_quando_qualcuno_entra():
    token = iscrivi("scaduta@example.com").json()["token"]
    with Database() as db:
        db.esegui(
            "UPDATE accessi SET scade = '2026-01-01T00:00:00+00:00' WHERE impronta = ?",
            (utenti.impronta_token(token),),
        )
    valido = iscrivi("appena-entrata@example.com").json()["token"]
    with Database() as db:
        assert db.leggi_tutti("SELECT impronta FROM accessi WHERE scade < '2026-02-01'") == []
    assert client.get("/api/io", headers={"Authorization": "Bearer " + valido}).status_code == 200


# --- Password dimenticata ---


class PostaFinta:
    """Sta al posto di Brevo: tiene le email invece di spedirle."""

    def __init__(self, stato: int = 201):
        self.stato = stato
        self.email = []

    def post(self, indirizzo: str, json: dict, headers: dict, timeout: int):
        assert indirizzo == "https://api.brevo.com/v3/smtp/email"
        assert headers == {"api-key": "chiave-di-prova"}
        self.email.append(json)
        return httpx2.Response(self.stato, json={})


def accendi_posta(monkeypatch, stato: int = 201) -> PostaFinta:
    posta = PostaFinta(stato)
    monkeypatch.setenv("BREVO_API_KEY", "chiave-di-prova")
    monkeypatch.setenv("EMAIL_MITTENTE", "besidely@example.com")
    monkeypatch.setattr(httpx2, "post", posta.post)
    return posta


def chiedi_collegamento(email: str):
    return client.post("/api/password/dimenticata", json={"email": email})


def gettone_di(email: dict) -> str:
    """Il gettone scritto nel collegamento di un'email."""
    dopo = email["textContent"].split("http://localhost:5173/new-password#")[1]
    return dopo.split("\n")[0]


def cambia_password(gettone: str, password: str = "una-password-nuova"):
    return client.post("/api/password/nuova", json={"gettone": gettone, "password": password})


def test_password_dimenticata(monkeypatch):
    posta = accendi_posta(monkeypatch)
    _, vecchio_telefono = nuovo_utente("dimentica")
    # le maiuscole e gli spazi non contano, come quando si entra
    assert chiedi_collegamento(" Dimentica@Example.com ").json() == {"ok": True}
    assert len(posta.email) == 1
    email = posta.email[0]
    assert email["to"] == [{"email": "dimentica@example.com"}]
    assert email["sender"] == {"name": "Besidely", "email": "besidely@example.com"}
    gettone = gettone_di(email)
    assert gettone in email["htmlContent"]
    with Database() as db:
        salvati = db.leggi_tutti("SELECT impronta FROM password_dimenticate")
    assert gettone not in str(salvati)

    # finché il collegamento non si usa non cambia niente
    assert client.get("/api/io", headers=vecchio_telefono).status_code == 200
    # una password troppo corta non consuma il collegamento
    assert cambia_password(gettone, "corta").status_code == 422
    dentro = cambia_password(gettone)
    assert dentro.status_code == 200
    assert dentro.json()["utente"]["email"] == "dimentica@example.com"

    # si è già dentro, e gli altri dispositivi sono fuori
    nuovo_telefono = {"Authorization": "Bearer " + dentro.json()["token"]}
    assert client.get("/api/io", headers=nuovo_telefono).status_code == 200
    assert client.get("/api/io", headers=vecchio_telefono).status_code == 401
    vecchia = {"email": "dimentica@example.com", "password": "una-password-lunga"}
    nuova = {"email": "dimentica@example.com", "password": "una-password-nuova"}
    assert client.post("/api/accedi", json=vecchia).status_code == 401
    assert client.post("/api/accedi", json=nuova).status_code == 200

    # vale una volta sola
    di_nuovo = cambia_password(gettone)
    assert di_nuovo.status_code == 410
    assert di_nuovo.json()["detail"]["codice"] == "collegamento_scaduto"


def test_password_dimenticata_non_dice_chi_e_iscritto(monkeypatch):
    posta = accendi_posta(monkeypatch)
    nuovo_utente("iscritta")
    for _ in range(3):
        iscritta = chiedi_collegamento("iscritta@example.com")
        sconosciuta = chiedi_collegamento("sconosciuta@example.com")
        assert iscritta.status_code == sconosciuta.status_code == 200
        assert iscritta.json() == sconosciuta.json()
    # anche il limite arriva nello stesso momento
    iscritta = chiedi_collegamento("iscritta@example.com")
    sconosciuta = chiedi_collegamento("sconosciuta@example.com")
    assert iscritta.status_code == sconosciuta.status_code == 429
    assert iscritta.json() == sconosciuta.json()
    assert iscritta.json()["detail"]["codice"] == "troppi_tentativi"
    assert len(posta.email) == 3
    for email in posta.email:
        assert email["to"] == [{"email": "iscritta@example.com"}]


def test_password_dimenticata_limite_della_rete(monkeypatch):
    accendi_posta(monkeypatch)
    for numero in range(utenti.COLLEGAMENTI_PER_RETE):
        assert chiedi_collegamento(f"tante{numero}@example.com").status_code == 200
    assert chiedi_collegamento("ancora@example.com").status_code == 429


def test_collegamento_scaduto(monkeypatch):
    posta = accendi_posta(monkeypatch)
    utente, _ = nuovo_utente("tardi")
    chiedi_collegamento("tardi@example.com")
    with Database() as db:
        salvato = db.leggi_uno("SELECT scade FROM password_dimenticate WHERE id_utente = ?", (utente["id"],))
        mancano = datetime.fromisoformat(salvato["scade"]) - datetime.now(timezone.utc)
        assert timedelta(minutes=29) < mancano <= timedelta(minutes=30)
        db.esegui("UPDATE password_dimenticate SET scade = ?", (utenti.momento_fa(1),))
    assert cambia_password(gettone_di(posta.email[0])).status_code == 410
    assert cambia_password("inventato").status_code == 410

    # chiederne un altro toglie quelli scaduti
    chiedi_collegamento("tardi@example.com")
    with Database() as db:
        assert len(db.leggi_tutti("SELECT * FROM password_dimenticate WHERE id_utente = ?", (utente["id"],))) == 1
    assert cambia_password(gettone_di(posta.email[1])).status_code == 200


def test_usare_un_collegamento_annulla_gli_altri(monkeypatch):
    posta = accendi_posta(monkeypatch)
    nuovo_utente("dueemail")
    chiedi_collegamento("dueemail@example.com")
    chiedi_collegamento("dueemail@example.com")
    # vale anche la prima email: può arrivare tardi, quando la persona ne ha già chiesta un'altra
    assert cambia_password(gettone_di(posta.email[0])).status_code == 200
    assert cambia_password(gettone_di(posta.email[1])).status_code == 410


def test_password_nuova_toglie_il_blocco_dei_tentativi(monkeypatch):
    posta = accendi_posta(monkeypatch)
    nuovo_utente("bloccata")
    sbagliate = {"email": "bloccata@example.com", "password": "indovino"}
    for _ in range(6):
        fermato = client.post("/api/accedi", json=sbagliate)
    assert fermato.status_code == 429
    chiedi_collegamento("bloccata@example.com")
    cambia_password(gettone_di(posta.email[0]))
    giuste = {"email": "bloccata@example.com", "password": "una-password-nuova"}
    assert client.post("/api/accedi", json=giuste).status_code == 200


def test_collegamenti_usati_insieme(monkeypatch):
    """Quattro richieste nello stesso istante, con due collegamenti della stessa persona: ne passa una sola."""
    posta = accendi_posta(monkeypatch)
    utente, _ = nuovo_utente("insieme")
    chiedi_collegamento("insieme@example.com")
    chiedi_collegamento("insieme@example.com")
    chiamate = []
    for posto in range(4):
        gettone = gettone_di(posta.email[posto % 2])
        chiamate.append((cambia_password, (gettone, f"una-password-nuova-{posto}")))
    stati = []
    for risposta in tutte_insieme(chiamate):
        stati.append(risposta.status_code)
    assert sorted(stati) == [200, 410, 410, 410]
    with Database() as db:
        assert len(db.leggi_tutti("SELECT * FROM accessi WHERE id_utente = ?", (utente["id"],))) == 1


def test_posta_spenta_o_guasta(monkeypatch, caplog):
    nuovo_utente("senzaposta")
    spenta = chiedi_collegamento("senzaposta@example.com")
    assert spenta.status_code == 503
    assert spenta.json()["detail"]["codice"] == "email_spenta"
    assert client.get("/api/salute").json()["posta"] is False

    # se Brevo rifiuta, la persona riceve la solita risposta e nel registro non finiscono né l'email né la chiave
    accendi_posta(monkeypatch, stato=401)
    assert client.get("/api/salute").json()["posta"] is True
    assert chiedi_collegamento("senzaposta@example.com").status_code == 200
    assert "errore 401" in caplog.text

    def non_risponde(*valori, **opzioni):
        raise httpx2.ConnectTimeout("senzaposta@example.com chiave-di-prova")

    monkeypatch.setattr(httpx2, "post", non_risponde)
    assert chiedi_collegamento("senzaposta@example.com").status_code == 200
    assert "Brevo non risponde: ConnectTimeout" in caplog.text
    assert "senzaposta" not in caplog.text
    assert "chiave-di-prova" not in caplog.text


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
        "avatar": {
            "pelle": "#c68642",
            "capelli": "ricci",
            "maniche": "#f3e7d3",
            "pantaloni": "#2b3a55",
            "testa": "berretto",
        },
        "preferenze": {"righello": True, "spaziatura": 1.4},
    }
    risposta = client.patch("/api/io", json=dati, headers=intestazione).json()
    assert risposta["soprannome"] == "Riley"
    assert risposta["obiettivo_minuti"] == 45
    assert risposta["avatar"] == dati["avatar"]
    assert risposta["preferenze"] == dati["preferenze"]
    # quello che non si manda resta com'era
    assert risposta["anno"] == "junior"


def test_nomi_vietati_e_nomi_innocui():
    vietati = ["fuck", "xXfuckerXx", "Shit Squad", "sh1t", "$hit", "f u c k", "f.u.c.k", "fück", "dick69", "b1tches"]
    # cifre e segni infilati in mezzo per mascherare
    vietati.extend(["fu9ck", "s-h-1-t", "s9h1t", "f u 9 c k", "f4ck", "ni99er", "f*ck", "fu-ck", "fuuuck"])
    # altre lingue
    vietati.extend(["cabrón", "m1erda", "pend3jo", "c4zzo"])
    for nome in vietati:
        assert not nome_adatto(nome), nome
    # parole normali che ne contengono una vietata, anche a cavallo di due parole
    innocui = ["Class of 2027", "Therapist Club", "Yoshito", "Nazir", "Summa Cum Laude", "Hancock", "Rabbit Chess"]
    innocui.extend(["Scunthorpe", "Niger", "Orbit Chem", "J.J.", "José", "李雷", "2027"])
    innocui.extend(["Math 455", "CS 101", "K9s", "R2D2", "J4ck", "Sam_07", "Rabbit-Chess", "*** Stars"])
    for nome in innocui:
        assert nome_adatto(nome), nome


def test_soprannome_e_gruppo_passano_dal_filtro():
    dati = {
        "email": "parolaccia@example.com",
        "password": "una-password-lunga",
        "soprannome": "Sh1t",
        "nascita": "2009-01-15",
        "livello": "high_school",
        "anno": "junior",
    }
    risposta = client.post("/api/registrati", json=dati)
    assert risposta.status_code == 400
    assert risposta.json()["detail"]["codice"] == "nome_non_adatto"

    _, intestazione = nuovo_utente("educato")
    risposta = client.patch("/api/io", json={"soprannome": "Shithead"}, headers=intestazione)
    assert risposta.json()["detail"]["codice"] == "nome_non_adatto"
    assert client.get("/api/io", headers=intestazione).json()["soprannome"] == "Sam"
    gruppo = {"nome": "Bullshit Club", "invitati": ["uno", "due"]}
    risposta = client.post("/api/gruppi", json=gruppo, headers=intestazione)
    assert risposta.json()["detail"]["codice"] == "nome_non_adatto"


def test_chi_mette_parolacce_viene_ricordato():
    recidivo, recidivo_h = nuovo_utente("recidivo")
    # "Hancock" è un cognome vero: va bene a chi non ha mai provato a mettere parolacce
    assert client.patch("/api/io", json={"soprannome": "Hancock"}, headers=recidivo_h).status_code == 200
    assert codice_di(client.patch("/api/io", json={"soprannome": "sh1t"}, headers=recidivo_h)) == "nome_non_adatto"
    assert codice_di(client.post("/api/gruppi", json={"nome": "fu9ck"}, headers=recidivo_h)) == "nome_non_adatto"
    with Database() as db:
        riga = db.leggi_uno("SELECT nomi_vietati FROM utenti WHERE id = ?", (recidivo["id"],))
    assert riga["nomi_vietati"] == 2
    assert codice_di(client.patch("/api/io", json={"soprannome": "Hancock"}, headers=recidivo_h)) == "nome_non_adatto"
    assert client.patch("/api/io", json={"soprannome": "Nina"}, headers=recidivo_h).status_code == 200


def test_colore_della_felpa_sotto_la_sciarpa():
    utente, intestazione = nuovo_utente("sciarpa")
    amico, amico_h = nuovo_utente("sciarpaamico")
    diventa_amici(utente, amico)

    # un avatar salvato prima che ci fosse "maglia": si legge uguale, e si può rimandare com'è
    di_prima = {"pelle": "bruna", "corpo": "#6C8468", "maniche": "#F3E7D3"}
    with Database() as db:
        db.esegui("UPDATE utenti SET avatar = ? WHERE id = ?", (json.dumps(di_prima), utente["id"]))
    assert client.get("/api/io", headers=intestazione).json()["avatar"] == di_prima
    risposta = client.patch("/api/io", json={"avatar": di_prima}, headers=intestazione)
    assert risposta.json()["avatar"] == di_prima

    # con la sciarpa addosso restano tutti e due i colori, anche per gli amici
    vestito = {"pelle": "bruna", "corpo": "sciarpa", "maglia": "#6C8468", "maniche": "#F3E7D3"}
    risposta = client.patch("/api/io", json={"avatar": vestito}, headers=intestazione)
    assert risposta.json()["avatar"] == vestito
    assert client.get("/api/amici", headers=amico_h).json()[0]["avatar"] == vestito

    strano = client.patch("/api/io", json={"avatar": {"maglia": "red; x"}}, headers=intestazione)
    assert strano.status_code == 422


VOCI_DEL_PERSONAGGIO = {
    "occhi": "mandorla",
    "colore_occhi": "#5B3A21",
    "naso": "piccolo",
    "forma_viso": "tondo",
    "lentiggini": "si",
    "vestito": "salopette",
    "scarpe": "stivali",
    "colore_scarpe": "#D8483B",
    "statura": "alta",
    "corporatura": "robusta",
    "sopracciglia": "folte",
    "bocca": "denti",
    "barba": "baffi_manubrio",
    "guance": "si",
    "nei": "labbro",
}
CURSORI_DEL_PERSONAGGIO = {
    "occhi_grandezza": 100,
    "occhi_altezza": -100,
    "occhi_distanza": 35,
    "occhi_giro": 0,
    "sopracciglia_grandezza": -5,
    "sopracciglia_altezza": 80,
    "sopracciglia_distanza": -80,
    "sopracciglia_giro": 15,
    "naso_grandezza": 50,
    "naso_altezza": -50,
    "bocca_grandezza": 10,
    "bocca_altezza": -10,
    "altezza": -35,
    "larghezza": 33,
}


def test_personaggio_con_tutte_le_voci():
    _, intestazione = nuovo_utente("personaggio")
    avatar = {"pelle": "bruna", "capelli": "rasati"}
    avatar.update(VOCI_DEL_PERSONAGGIO)
    avatar.update(CURSORI_DEL_PERSONAGGIO)
    risposta = client.patch("/api/io", json={"avatar": avatar}, headers=intestazione)
    assert risposta.status_code == 200
    assert client.get("/api/io", headers=intestazione).json()["avatar"] == avatar


def test_personaggio_di_prima_senza_le_voci_nuove():
    _, intestazione = nuovo_utente("personaggiovecchio")
    avatar = {"pelle": "bruna", "capelli": "ricci", "maglia": "#6C8468"}
    risposta = client.patch("/api/io", json={"avatar": avatar}, headers=intestazione)
    # non compaiono nemmeno vuote: è il sito a scegliere occhi e scarpe di chi non li ha
    assert risposta.json()["avatar"] == avatar


def test_personaggio_con_una_voce_non_valida():
    _, intestazione = nuovo_utente("personaggiostrano")
    for voce in VOCI_DEL_PERSONAGGIO:
        for valore in ["<script>", "", "x" * 41, 3]:
            risposta = client.patch("/api/io", json={"avatar": {voce: valore}}, headers=intestazione)
            assert risposta.status_code == 422, voce
    assert client.get("/api/io", headers=intestazione).json()["avatar"] == {}


def test_personaggio_con_un_cursore_fuori_misura():
    _, intestazione = nuovo_utente("personaggiofuori")
    for cursore in CURSORI_DEL_PERSONAGGIO:
        for valore in [101, -101, 1.5, "10", True, "tanto"]:
            risposta = client.patch("/api/io", json={"avatar": {cursore: valore}}, headers=intestazione)
            assert risposta.status_code == 422, cursore
    assert client.get("/api/io", headers=intestazione).json()["avatar"] == {}


def test_non_si_indossa_quello_che_non_si_ha():
    _, intestazione = nuovo_utente("vanitoso")
    # la corona non è gratis, il berretto non va in mano, l'ultimo non esiste
    for avatar in [{"testa": "corona"}, {"mano": "berretto"}, {"testa": "inventato"}]:
        risposta = client.patch("/api/io", json={"avatar": avatar}, headers=intestazione)
        assert risposta.status_code == 403
        assert risposta.json()["detail"]["codice"] == "oggetto_non_tuo"
    strano = client.patch("/api/io", json={"avatar": {"testa": "<script>"}}, headers=intestazione)
    assert strano.status_code == 422


def una_foto(colore: str, lato: int = 64, formato: str = "JPEG") -> str:
    """Una foto di un colore solo, scritta come la manda il sito."""
    file = BytesIO()
    Image.new("RGB", (lato, lato), colore).save(file, formato)
    return "data:image/jpeg;base64," + base64.b64encode(file.getvalue()).decode()


def test_banner_caricato():
    utente, intestazione = nuovo_utente("banner")
    immagine = una_foto("blue")
    risposta = client.patch("/api/io", json={"banner": immagine}, headers=intestazione).json()
    assert risposta["banner"] == "caricato"
    profilo = client.get(f"/api/profilo/{utente['id']}", headers=intestazione).json()
    assert profilo["immagine_banner"] == immagine

    svg = client.patch("/api/io", json={"banner": "data:image/svg+xml;base64,PHN2Zz4="}, headers=intestazione)
    assert svg.status_code == 400
    client.patch("/api/io", json={"banner": ""}, headers=intestazione)
    profilo = client.get(f"/api/profilo/{utente['id']}", headers=intestazione).json()
    assert profilo["immagine_banner"] is None


def test_foto_che_non_si_aprono():
    _, intestazione = nuovo_utente("fotorotte")
    intera = una_foto("blue")
    sbagliate = [
        "data:image/png;base64," + intera.split(",")[1],  # il sito manda solo JPEG
        una_foto("blue", formato="PNG"),  # dice di essere un JPEG e non lo è
        una_foto("blue", formato="GIF"),
        una_foto("blue", lato=foto.LATO_MASSIMO + 1),
        intera[: len(intera) // 8 * 4],  # arrivata a metà
        "data:image/jpeg;base64,non-è-base64",
        "data:image/jpeg;base64,",
        "data:",
    ]
    for immagine in sbagliate:
        risposta = client.patch("/api/io", json={"banner": immagine}, headers=intestazione)
        assert codice_di(risposta) == "immagine_non_valida", immagine[:60]
    assert client.get("/api/io", headers=intestazione).json()["banner"] == ""


def test_quante_foto_al_giorno(monkeypatch):
    def sospetta(_) -> float:
        return 1

    def innocua(_) -> float:
        return 0

    monkeypatch.setattr(foto, "voto_piccolo", sospetta)
    monkeypatch.setattr(foto, "voto_grande", innocua)
    id_gruppo, (primo, secondo) = nuovo_gruppo("fotoconto", 2)

    def carica(colore: str, ricorso: bool, chi: dict = primo[1]):
        return client.patch("/api/io", json={"banner": una_foto(colore), "ricorso": ricorso}, headers=chi)

    for _ in range(foto.FOTO_AL_GIORNO - 1):
        assert codice_di(carica("blue", False)) == "foto_fermata"
    # la foto del gruppo sta nello stesso conto del banner
    dati = {"foto": una_foto("blue")}
    assert codice_di(client.patch("/api/gruppi/" + id_gruppo, json=dati, headers=primo[1])) == "foto_fermata"
    risposta = carica("blue", False)
    assert risposta.status_code == 429
    assert codice_di(risposta) == "troppe_foto"

    # i ricorsi si contano a parte: chi ha finito le foto può ancora far ricontrollare l'ultima
    for _ in range(foto.RICORSI_AL_GIORNO):
        assert carica("blue", True).status_code == 200
    assert codice_di(carica("blue", True)) == "troppe_foto"
    # il conto è di ogni persona, e togliere la foto o scegliere un banner del catalogo non è un caricamento
    assert codice_di(carica("blue", False, secondo[1])) == "foto_fermata"
    assert client.patch("/api/io", json={"banner": ""}, headers=primo[1]).status_code == 200


def test_foto_fermata_e_ricorso(monkeypatch):
    controlli = []

    def piccolo(immagine) -> float:
        # ferma tutto quello che è rosso
        controlli.append("piccolo")
        rosso, verde, _ = immagine.getpixel((0, 0))
        return float(rosso > 200)

    def grande(immagine) -> float:
        # lascia passare l'arancione
        controlli.append("grande")
        rosso, verde, _ = immagine.getpixel((0, 0))
        return float(verde < 100)

    monkeypatch.setattr(foto, "voto_piccolo", piccolo)
    monkeypatch.setattr(foto, "voto_grande", grande)
    monkeypatch.setattr(foto, "RICORSI_AL_GIORNO", 10)
    utente, intestazione = nuovo_utente("ricorso")

    def carica(colore: str, ricorso: bool):
        dati = {"banner": una_foto(colore), "ricorso": ricorso}
        return client.patch("/api/io", json=dati, headers=intestazione)

    def salvata() -> str | None:
        return client.get(f"/api/profilo/{utente['id']}", headers=intestazione).json()["immagine_banner"]

    # una foto normale non usa mai il modello pesante, nemmeno se si chiede il ricorso
    assert carica("blue", True).status_code == 200
    assert controlli == ["piccolo"]

    # fermata: resta quella di prima. Il ricorso la fa passare
    assert codice_di(carica("orange", False)) == "foto_fermata"
    assert salvata() == una_foto("blue")
    assert carica("orange", True).status_code == 200
    assert salvata() == una_foto("orange")

    # respinta anche dal secondo controllo: da lì in poi la stessa foto non si controlla più
    assert codice_di(carica("red", True)) == "foto_rifiutata"
    controlli.clear()
    assert codice_di(carica("red", True)) == "foto_rifiutata"
    assert codice_di(carica("red", False)) == "foto_rifiutata"
    assert controlli == []
    assert salvata() == una_foto("orange")

    # vale anche per la foto del gruppo, e il ricorso è di ogni persona
    id_gruppo, persone = nuovo_gruppo("ricorsogruppo", 2)
    indirizzo = f"/api/gruppi/{id_gruppo}"
    dati = {"foto": una_foto("red"), "ricorso": False}
    assert codice_di(client.patch(indirizzo, json=dati, headers=persone[0][1])) == "foto_fermata"
    dati["ricorso"] = True
    assert codice_di(client.patch(indirizzo, json=dati, headers=persone[0][1])) == "foto_rifiutata"
    assert leggi_gruppi(persone[0][1])[0]["foto"] == ""
    dati["foto"] = una_foto("orange")
    assert client.patch(indirizzo, json=dati, headers=persone[0][1]).json()["foto"] != ""


def test_un_controllo_alla_volta(monkeypatch):
    dentro = []
    quanti = []

    def lento_da_controllare(immagine) -> float:
        dentro.append(1)
        quanti.append(len(dentro))
        time.sleep(0.05)
        dentro.pop()
        return 0.0

    monkeypatch.setattr(foto, "voto_piccolo", lento_da_controllare)
    _, intestazione = nuovo_utente("fotoinsieme")
    chiamate = []
    for _ in range(6):
        chiamate.append((manda, ("PATCH", "/api/io", intestazione, {"banner": una_foto("blue")})))
    assert conta_stati(tutte_insieme(chiamate)) == {200: 6}
    assert quanti == [1] * 6


def test_i_due_modelli_si_aprono():
    immagine = foto.apri_foto(una_foto("blue"))
    assert foto.voto_piccolo(immagine) < foto.SOGLIA_PICCOLO
    assert foto.voto_grande(immagine) < foto.SOGLIA_GRANDE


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
        for tabella in ["accessi", "corsi", "sessioni", "giorni", "persone_aula"]:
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


def test_blocco():
    rio, rio_h = nuovo_utente("rio")
    sky, sky_h = nuovo_utente("sky")
    diventa_amici(rio, sky)
    # le segnalazioni non esistono più: resta solo il blocco
    segnalazione = client.post(f"/api/amici/{sky['id']}/segnala", json={"motivo": "Spam"}, headers=rio_h)
    assert segnalazione.status_code in [404, 405]
    assert "nome_da_cambiare" not in rio
    client.post(f"/api/amici/{sky['id']}/blocca", headers=rio_h)
    assert client.get("/api/amici", headers=sky_h).json() == []
    # chi è bloccato riceve la stessa risposta di un codice sbagliato
    assert chiedi_amicizia(sky_h, rio).status_code == 404
    # se chi ha bloccato cambia idea, chiede lui l'amicizia
    assert chiedi_amicizia(rio_h, sky).json() == {"stato": "richiesta"}


# --- Sessioni e monete ---


def test_una_moneta_al_minuto(orologio):
    _, intestazione = nuovo_utente("minuti")
    riepilogo = studia(orologio, intestazione, 25)
    assert riepilogo["minuti"] == 25
    assert riepilogo["monete"] == 25
    assert riepilogo["streak"] == 1
    assert riepilogo["pescata_gratis"] is True
    assert client.get("/api/io", headers=intestazione).json()["monete"] == 25


def test_dieci_minuti_valgono_anche_se_il_battito_parte_in_ritardo(orologio):
    _, intestazione = nuovo_utente("ritardo")
    id_sessione = inizia(intestazione)
    batti(orologio, intestazione, id_sessione, 9)
    orologio.avanti(secondi=40)
    riepilogo = client.post(f"/api/sessioni/{id_sessione}/fine", json={}, headers=intestazione).json()
    assert riepilogo["streak"] == 1


MODALITA = progressi.MODALITA.strip("^()$").split("|")


@pytest.mark.parametrize("modalita", MODALITA)
def test_dieci_minuti_in_ogni_modalita(orologio, modalita):
    """Anche in due volte: conta la giornata, e i minuti si pagano tutti."""
    _, intestazione = nuovo_utente(f"dieci{modalita.replace('_', '')}")
    poco = studia(orologio, intestazione, 9, modalita)
    assert [poco["minuti"], poco["monete"], poco["streak"], poco["pescata_gratis"]] == [9, 9, 0, False]
    assert leggi_progressi(intestazione)["studiato_oggi"] is False
    ancora = studia(orologio, intestazione, 1, modalita)
    assert [ancora["minuti"], ancora["monete"], ancora["streak"], ancora["pescata_gratis"]] == [1, 1, 1, True]
    assert leggi_progressi(intestazione)["studiato_oggi"] is True


def test_dieci_minuti_a_cavallo_della_mezzanotte(orologio):
    _, intestazione = nuovo_utente("cavallocorto")
    punta(orologio, "2026-04-14 23:54", NEW_YORK)
    assert studia(orologio, intestazione, 11)["streak"] == 1
    assert giorni_studiati(intestazione) == ["2026-04-15"]
    # chi era qui da due ore invece ha già avuto ieri: per oggi gli servono altri dieci minuti
    _, altro_h = nuovo_utente("cavallolungo")
    punta(orologio, "2026-04-15 22:00", NEW_YORK)
    id_sessione = inizia(altro_h)
    batti(orologio, altro_h, id_sessione, 125)
    assert giorni_studiati(altro_h) == ["2026-04-15"]
    batti(orologio, altro_h, id_sessione, 5)
    assert giorni_studiati(altro_h) == ["2026-04-15", "2026-04-16"]


def test_insieme_servono_dieci_minuti_nella_stanza(orologio):
    mia, mia_h = nuovo_utente("insiememia")
    teo, teo_h = nuovo_utente("insiemeteo")
    diventa_amici(mia, teo)
    # Teo ha già studiato per conto suo: per la streak insieme contano solo i minuti in questa stanza
    studia(orologio, teo_h, 30)
    # il secondo giro è un'altra modalità, quindi un'altra sessione: i minuti si sommano
    for modalita, minuti, streak in [("sprint", 9, 0), ("flow", 1, 1)]:
        sessioni = [(inizia(mia_h, "DUE", modalita), mia_h), (inizia(teo_h, "DUE", modalita), teo_h)]
        for _ in range(minuti):
            orologio.avanti(minuti=1)
            for id_sessione, intestazione in sessioni:
                client.post(f"/api/sessioni/{id_sessione}/battito", headers=intestazione)
        # si può contare quante volte si vuole: il giorno resta uno
        segna_studio("DUE", [mia["id"], teo["id"]])
        segna_studio("DUE", [mia["id"], teo["id"]])
        assert client.get("/api/amici", headers=mia_h).json()[0]["streak_insieme"] == streak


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


@pytest.fixture
def monete_fisse(monkeypatch):
    """Così le prove controllano la regola, e i numeri del gioco si possono cambiare senza toccarle."""
    monkeypatch.setattr(progressi, "MINUTI_SCATTO", 30)
    monkeypatch.setattr(progressi, "MOLTIPLICATORI", [1, 1.25, 1.5, 1.75, 2])
    monkeypatch.setattr(progressi, "MINUTI_PAGATI", 180)


def test_moltiplicatore_e_tetto_delle_monete(monete_fisse):
    # minuti di oggi: monete base, monete in più, quanto vale il prossimo minuto, tra quanto sale
    casi = {
        0: [0, 0, 1, 30],
        29: [29, 0, 1, 1],
        30: [30, 0, 1.25, 30],
        60: [60, 7, 1.5, 30],
        90: [90, 22, 1.75, 30],
        120: [120, 45, 2, None],
        179: [179, 104, 2, None],
        180: [180, 105, 0, None],
        1440: [180, 105, 0, None],
    }
    for minuti in casi:
        monete = progressi.monete_dei_minuti(minuti)
        prossimo = progressi.minuti_al_prossimo(minuti)
        assert [monete["base"], monete["extra"], progressi.moltiplicatore(minuti), prossimo] == casi[minuti], minuti


def test_il_moltiplicatore_sale_nella_giornata(orologio, monete_fisse):
    """Una pausa, una sessione nuova o un'altra modalità non lo fanno ripartire."""
    _, intestazione = nuovo_utente("moltiplica")
    prima = studia(orologio, intestazione, 20, "sprint")
    assert prima["dettaglio_monete"] == {"tempo": 20, "moltiplicatore": 0, "gruppo": 0}
    orologio.avanti(minuti=90)
    progresso = leggi_progressi(intestazione)
    assert [progresso["moltiplicatore"], progresso["minuti_al_prossimo"]] == [1, 10]

    id_sessione = inizia(intestazione, modalita="libera")
    batti(orologio, intestazione, id_sessione, 9)
    orologio.avanti(minuti=1)
    battito = client.post(f"/api/sessioni/{id_sessione}/battito", headers=intestazione).json()
    assert battito == {
        "minuti": 10,
        "minuti_oggi": 30,
        "studiato_oggi": True,
        "moltiplicatore": 1.25,
        "minuti_al_prossimo": 30,
    }
    batti(orologio, intestazione, id_sessione, 30)
    fine = client.post(f"/api/sessioni/{id_sessione}/fine", json={}, headers=intestazione).json()
    # quiz e spiegazioni non pagano più: il sito può ancora mandarli
    assert fine["dettaglio_monete"] == {"tempo": 40, "moltiplicatore": 7, "gruppo": 0}
    assert fine["monete"] == 47

    # dopo tre ore le monete di oggi sono finite, domani si riparte
    assert studia(orologio, intestazione, 200)["monete"] == 285 - 67
    assert leggi_progressi(intestazione)["moltiplicatore"] == 0
    assert studia(orologio, intestazione, 30)["monete"] == 0
    orologio.avanti(giorni=1)
    assert leggi_progressi(intestazione)["moltiplicatore"] == 1
    assert studia(orologio, intestazione, 30, risposte_giuste=5, ha_spiegato=True)["monete"] == 30


def leggi_sessione(id_sessione: str) -> dict:
    with Database() as db:
        return db.leggi_uno("SELECT * FROM sessioni WHERE id = ?", (id_sessione,))


def test_still_here_senza_risposta_toglie_solo_l_ultimo_pezzo(orologio, monete_fisse, monkeypatch):
    monkeypatch.setattr(progressi, "assenti", set())
    utente, intestazione = nuovo_utente("assente")
    id_sessione = inizia(intestazione, "SOLA-1")
    batti(orologio, intestazione, id_sessione, 45)
    progressi.conferma_tempo("SOLA-1", utente["id"])
    batti(orologio, intestazione, id_sessione, 50)
    assert leggi_sessione(id_sessione)["monete"] == 95

    # come fa stanze.py quando il tempo per rispondere finisce
    progressi.assenti.add(("SOLA-1", utente["id"]))
    progressi.togli_tempo("SOLA-1", utente["id"])
    batti(orologio, intestazione, id_sessione, 30)  # il sito manda ancora i battiti
    sessione = leggi_sessione(id_sessione)
    assert [sessione["secondi"], sessione["monete"], sessione["monete_extra"]] == [45 * 60, 45, 3]
    assert leggi_progressi(intestazione)["minuti_oggi"] == 45
    with Database() as db:
        assert progressi.secondi_di_studio(db, utente["id"]) == 45 * 60  # le ore delle missioni

    # torna: da qui si conta di nuovo, senza recuperare la mezz'ora di prima
    progressi.assenti.clear()
    batti(orologio, intestazione, id_sessione, 5)
    fine = client.post(f"/api/sessioni/{id_sessione}/fine", headers=intestazione).json()
    assert [fine["minuti"], fine["monete"], fine["streak"]] == [50, 55, 1]


def test_still_here_mai_risposto_ma_il_giorno_resta(orologio, monkeypatch):
    monkeypatch.setattr(progressi, "assenti", set())
    utente, intestazione = nuovo_utente("mairisposto")
    prima = studia(orologio, intestazione, 20)
    id_sessione = inizia(intestazione, "SOLA-2")
    batti(orologio, intestazione, id_sessione, 50)
    # nell'altra stanza, dove non è, non si tocca niente
    progressi.togli_tempo("SOLA-9", utente["id"])
    assert leggi_progressi(intestazione)["minuti_oggi"] == 70
    progressi.assenti.add(("SOLA-2", utente["id"]))
    progressi.togli_tempo("SOLA-2", utente["id"])

    progresso = leggi_progressi(intestazione)
    assert [progresso["minuti_oggi"], progresso["streak"]] == [20, 1]
    fine = client.post(f"/api/sessioni/{id_sessione}/fine", headers=intestazione).json()
    assert [fine["minuti"], fine["monete"]] == [0, 0]
    # le monete della sessione già finita restano
    assert leggi_utente(utente["id"])["monete"] == prima["monete"] == 20

    # stanza lasciata aperta tutta la notte: il giorno dopo non vale
    id_sessione = inizia(intestazione, "SOLA-2")
    batti(orologio, intestazione, id_sessione, 24 * 60)
    assert leggi_progressi(intestazione)["studiato_oggi"] is False


def test_still_here_senza_risposta_niente_pescata_gratis(orologio, monkeypatch):
    monkeypatch.setattr(progressi, "assenti", set())
    utente, intestazione = nuovo_utente("nientepesca")
    id_sessione = inizia(intestazione, "SOLA-4")
    batti(orologio, intestazione, id_sessione, 50)
    assert leggi_progressi(intestazione)["pescata_gratis"] is True
    progressi.togli_tempo("SOLA-4", utente["id"])

    # il giorno e la streak restano, la pescata no
    progresso = leggi_progressi(intestazione)
    assert [progresso["studiato_oggi"], progresso["streak"], progresso["pescata_gratis"]] == [True, 1, False]
    assert client.get("/api/pesca", headers=intestazione).json()["gratis_disponibile"] is False
    risposta = client.post("/api/pesca", json={"gratis": True}, headers=intestazione)
    assert codice_di(risposta) == "pescata_gratis_usata"

    # torna e studia davvero: bastano dieci minuti
    batti(orologio, intestazione, id_sessione, 10)
    assert client.post("/api/pesca", json={"gratis": True}, headers=intestazione).status_code == 200


def test_still_here_senza_risposta_dopo_mezzanotte(orologio, monkeypatch):
    monkeypatch.setattr(progressi, "assenti", set())
    utente, intestazione = nuovo_utente("mezzanotteassente")
    orologio.avanti(minuti=13 * 60 + 30)  # le 23:30 a New York
    id_sessione = inizia(intestazione, "SOLA-3")
    batti(orologio, intestazione, id_sessione, 50)
    progressi.togli_tempo("SOLA-3", utente["id"])
    with Database() as db:
        giorni = db.leggi_tutti("SELECT secondi, stato FROM giorni WHERE id_utente = ?", (utente["id"],))
    # venti minuti erano di oggi e trenta di ieri: via tutti, ma i due giorni restano studiati
    assert giorni == [{"secondi": 0, "stato": "studiato"}, {"secondi": 0, "stato": "studiato"}]


def oggi_dal_battito(orologio: Orologio, intestazione: dict, id_sessione: str, minuti: int) -> list:
    """Studia questi minuti: quello che l'ultimo battito dice di oggi, cioè i minuti e se il giorno vale già."""
    batti(orologio, intestazione, id_sessione, minuti)
    battito = client.post(f"/api/sessioni/{id_sessione}/battito", headers=intestazione).json()
    return [battito["minuti_oggi"], battito["studiato_oggi"]]


def test_battito_dice_se_oggi_vale_anche_senza_minuti(orologio, monkeypatch):
    monkeypatch.setattr(progressi, "assenti", set())
    utente, intestazione = nuovo_utente("valegia")
    id_sessione = inizia(intestazione, "SOLA-5", "libera")
    assert oggi_dal_battito(orologio, intestazione, id_sessione, 0) == [0, False]
    assert oggi_dal_battito(orologio, intestazione, id_sessione, 9) == [9, False]
    assert oggi_dal_battito(orologio, intestazione, id_sessione, 1) == [10, True]

    # non risponde a "Still here?": via i minuti, ma il giorno resta
    progressi.togli_tempo("SOLA-5", utente["id"])
    assert oggi_dal_battito(orologio, intestazione, id_sessione, 3) == [3, True]

    # domani si ricomincia
    client.post(f"/api/sessioni/{id_sessione}/fine", headers=intestazione)
    orologio.avanti(giorni=1)
    id_sessione = inizia(intestazione, "SOLA-5", "libera")
    assert oggi_dal_battito(orologio, intestazione, id_sessione, 3) == [3, False]


def test_battito_a_cavallo_di_mezzanotte(orologio):
    _, intestazione = nuovo_utente("cavallo")
    punta(orologio, "2026-04-14 23:54", NEW_YORK)
    id_sessione = inizia(intestazione, modalita="libera")
    assert oggi_dal_battito(orologio, intestazione, id_sessione, 5) == [5, False]
    # dopo mezzanotte il conto riparte, ma il giorno nuovo vale appena la sessione arriva a dieci
    assert oggi_dal_battito(orologio, intestazione, id_sessione, 4) == [4, False]
    assert oggi_dal_battito(orologio, intestazione, id_sessione, 1) == [5, True]

    # questa sessione ai dieci minuti c'era già arrivata prima: nel giorno nuovo ne servono altri dieci
    punta(orologio, "2026-04-15 23:44", NEW_YORK)
    id_sessione = inizia(intestazione, modalita="libera")
    assert oggi_dal_battito(orologio, intestazione, id_sessione, 15) == [20, True]
    assert oggi_dal_battito(orologio, intestazione, id_sessione, 9) == [9, False]
    assert oggi_dal_battito(orologio, intestazione, id_sessione, 1) == [10, True]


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


# --- Minuti per materia e per modalità ---


def nuovo_corso(intestazione: dict, materia: str, nome: str = "Class") -> str:
    dati = {"nome": nome, "materia": materia, "tipo": "regular"}
    return client.post("/api/corsi", json=dati, headers=intestazione).json()["id"]


def somma_minuti(voci: list[dict]) -> int:
    totale = 0
    for voce in voci:
        totale += voce["minuti"]
    return totale


def studia_corso(orologio, intestazione: dict, minuti: int, modalita: str, corso: str | None) -> None:
    id_sessione = inizia(intestazione, modalita=modalita, corso=corso)
    batti(orologio, intestazione, id_sessione, minuti)
    client.post(f"/api/sessioni/{id_sessione}/fine", json={}, headers=intestazione)


def test_minuti_per_materia_e_modalita(orologio):
    utente, intestazione = nuovo_utente("statistiche")
    amico, amico_h = nuovo_utente("statisticheamico")
    diventa_amici(utente, amico)
    vuoto = leggi_progressi(intestazione)
    assert [vuoto["per_materia"], vuoto["per_modalita"]] == [[], []]

    # due corsi della stessa materia si sommano
    algebra = nuovo_corso(intestazione, "Math", "Algebra 2")
    geometria = nuovo_corso(intestazione, "Math", "Geometry")
    chimica = nuovo_corso(intestazione, "Science", "Chemistry")
    studia_corso(orologio, intestazione, 20, "flow", algebra)
    studia_corso(orologio, intestazione, 25, "pomodoro", geometria)
    studia_corso(orologio, intestazione, 30, "flow", chimica)
    # le sessioni troppo corte per la streak stanno già nei minuti del calendario: ci sono anche qui
    studia_corso(orologio, intestazione, 4, "libera", None)
    # una sessione ancora aperta conta fino all'ultimo battito
    batti(orologio, intestazione, inizia(intestazione, modalita="pomodoro"), 6)

    progresso = leggi_progressi(intestazione)
    assert progresso["per_materia"] == [
        {"materia": "Math", "minuti": 45},
        {"materia": "Science", "minuti": 30},
        {"materia": None, "minuti": 10},
    ]
    assert progresso["per_modalita"] == [
        {"modalita": "flow", "minuti": 50},
        {"modalita": "pomodoro", "minuti": 31},
        {"modalita": "libera", "minuti": 4},
    ]
    assert somma_minuti(progresso["calendario"]) == 85

    # cancellando un corso i suoi minuti restano, senza materia
    client.delete(f"/api/corsi/{chimica}", headers=intestazione)
    assert leggi_progressi(intestazione)["per_materia"] == [
        {"materia": "Math", "minuti": 45},
        {"materia": None, "minuti": 40},
    ]

    # l'amico vede solo i suoi, e nella scheda dell'altro non ci sono
    assert leggi_progressi(amico_h)["per_materia"] == []
    schede = [client.get(f"/api/profilo/{utente['id']}", headers=amico_h).json()]
    schede.append(client.get("/api/amici", headers=amico_h).json()[0])
    for scheda in schede:
        assert scheda["id"] == utente["id"]
        assert "per_materia" not in scheda and "per_modalita" not in scheda


def test_minuti_divisi_al_confine_dei_35_giorni(orologio):
    _, intestazione = nuovo_utente("confine")
    corso = nuovo_corso(intestazione, "Math")
    # dalle 23:30 all'1:00: 29 minuti nel primo giorno e 61 nel secondo
    punta(orologio, "2026-04-14 23:30", NEW_YORK)
    studia_corso(orologio, intestazione, 90, "flow", corso)
    # chiuso il browser senza finire: la sessione si chiude settimane dopo, ma i minuti restano di quel giorno
    abbandonata = inizia(intestazione, modalita="sprint")
    batti(orologio, intestazione, abbandonata, 20)
    punta(orologio, "2026-05-10 12:00", NEW_YORK)
    studia_corso(orologio, intestazione, 10, "flow", None)

    attesi = [
        ("2026-05-18 12:00", [{"materia": "Math", "minuti": 90}, {"materia": None, "minuti": 30}]),
        ("2026-05-19 12:00", [{"materia": "Math", "minuti": 61}, {"materia": None, "minuti": 30}]),
        ("2026-05-20 12:00", [{"materia": None, "minuti": 10}]),
        ("2026-06-20 12:00", []),
    ]
    for momento, per_materia in attesi:
        punta(orologio, momento, NEW_YORK)
        progresso = leggi_progressi(intestazione)
        assert progresso["per_materia"] == per_materia
        assert somma_minuti(progresso["per_modalita"]) == somma_minuti(progresso["calendario"])


def test_materie_di_ogni_giorno(orologio):
    _, intestazione = nuovo_utente("materiegiorno")
    matematica = nuovo_corso(intestazione, "Math")
    scienze = nuovo_corso(intestazione, "Science")
    # 19 minuti prima di mezzanotte e 21 dopo
    punta(orologio, "2026-04-14 23:40", NEW_YORK)
    studia_corso(orologio, intestazione, 40, "flow", matematica)
    studia_corso(orologio, intestazione, 10, "sprint", scienze)
    studia_corso(orologio, intestazione, 30, "flow", None)
    # meno di un minuto: il giorno c'è, ma non ha niente da dividere
    punta(orologio, "2026-04-16 12:00", NEW_YORK)
    id_sessione = inizia(intestazione, corso=scienze)
    orologio.avanti(secondi=40)
    client.post(f"/api/sessioni/{id_sessione}/battito", headers=intestazione)

    progresso = leggi_progressi(intestazione)
    primo, secondo, terzo = progresso["calendario"]
    assert primo["materie"] == [{"materia": "Math", "minuti": 19}]
    assert secondo["materie"] == [
        {"materia": None, "minuti": 30},
        {"materia": "Math", "minuti": 21},
        {"materia": "Science", "minuti": 10},
    ]
    assert [terzo["minuti"], terzo["materie"]] == [0, []]
    assert progresso["per_materia"] == [
        {"materia": "Math", "minuti": 40},
        {"materia": None, "minuti": 30},
        {"materia": "Science", "minuti": 10},
    ]


def test_minuti_divisi_uguali_a_un_conto_fatto_a_parte(orologio):
    """Storie a caso: ogni battito si segna anche qui, con il suo giorno, e alla fine si confrontano i due conti."""
    caso = random.Random(35)
    for numero in range(4):
        _, intestazione = nuovo_utente(f"storia{numero}")
        corsi = {None: None}
        for materia in ["Math", "Science", "History"]:
            corsi[materia] = nuovo_corso(intestazione, materia)
        segnati = []
        punta(orologio, "2026-02-01 12:00", NEW_YORK)
        for _ in range(40):
            orologio.avanti(minuti=caso.randint(5, 3500))
            locale = orologio.adesso.astimezone(ZoneInfo(NEW_YORK))
            if caso.random() < 0.5 and locale.hour < 23:
                # tante sessioni devono passare la mezzanotte
                punta(orologio, f"{locale.date()} 23:52", NEW_YORK)
            materia = caso.choice(list(corsi))
            modalita = caso.choice(["flow", "sprint", "libera"])
            id_sessione = inizia(intestazione, modalita=modalita, corso=corsi[materia])
            for _ in range(caso.randint(0, 15)):
                secondi = caso.randint(20, 120)
                orologio.avanti(secondi=secondi)
                client.post(f"/api/sessioni/{id_sessione}/battito", headers=intestazione)
                giorno = orologio.adesso.astimezone(ZoneInfo(NEW_YORK)).date()
                segnati.append((giorno.isoformat(), materia, modalita, secondi))

        progresso = leggi_progressi(intestazione)
        oggi = orologio.adesso.astimezone(ZoneInfo(NEW_YORK)).date()
        confine = (oggi - timedelta(days=35)).isoformat()
        assert segnati[0][0] <= confine  # una parte della storia è più vecchia di 35 giorni

        modi = Counter()
        giorni = {}
        for giorno, materia, modalita, secondi in segnati:
            if giorno > confine:
                modi[modalita] += secondi
                if giorno not in giorni:
                    giorni[giorno] = Counter()
                giorni[giorno][materia] += secondi

        # ogni giorno: somma esatta, e ogni materia sbaglia al massimo di un minuto per ogni materia di quel giorno
        assert len(progresso["calendario"]) == len(giorni)
        dai_giorni = Counter()
        for giorno in progresso["calendario"]:
            veri = giorni[giorno["giorno"]]
            assert somma_minuti(giorno["materie"]) == giorno["minuti"] == veri.total() // 60
            mostrati = Counter()
            for voce in giorno["materie"]:
                mostrati[voce["materia"]] += voce["minuti"]
                dai_giorni[voce["materia"]] += voce["minuti"]
            for materia in veri:
                assert abs(mostrati[materia] - veri[materia] / 60) <= len(veri)

        # i due elenchi tornano con i giorni
        totale = somma_minuti(progresso["calendario"])
        assert len(progresso["per_materia"]) == len(dai_giorni)
        for voce in progresso["per_materia"]:
            assert voce["minuti"] == dai_giorni[voce["materia"]]
        assert somma_minuti(progresso["per_modalita"]) == totale
        # i secondi che avanzano ogni giorno il calendario non li mostra: qui si perdono in proporzione
        persi = modi.total() / 60 - totale
        for voce in progresso["per_modalita"]:
            assert abs(voce["minuti"] - modi[voce["modalita"]] / 60) <= persi + len(modi)


# --- Streak ---


# lunedì 11 gennaio 2027: gennaio ha le domeniche 17, 24 e 31 dopo questo lunedì
LUNEDI = date(2027, 1, 11)


def giorni_dal_lunedi(*numeri: int) -> set[date]:
    """giorni_dal_lunedi(0, 2, 7) sono lunedì, mercoledì e il lunedì dopo."""
    giorni = set()
    for numero in numeri:
        giorni.add(LUNEDI + timedelta(days=numero))
    return giorni


def conto(studiati: set, dopo: int, obiettivi: dict | None = None, salva: int = 4) -> dict:
    """Il conto visto "dopo" giorni dal lunedì, con obiettivo 3 se non si dice altro."""
    if obiettivi is None:
        obiettivi = {"2027-01-01": 3}
    return progressi.conta_streak(studiati, obiettivi, salva, LUNEDI + timedelta(days=dopo))


def test_streak_sale_sulla_fiducia_e_a_fine_settimana_si_fa_il_conto():
    lunedi_e_mercoledi = giorni_dal_lunedi(0, 2)
    # sale di uno al giorno, anche nei giorni senza studio
    for dopo in range(7):
        assert conto(giorni_dal_lunedi(0), dopo)["streak"] == dopo + 1
    domenica = conto(lunedi_e_mercoledi, 6)
    assert domenica["streak"] == 7
    assert domenica["settimana"]["fatti"] == 2
    assert domenica["settimana"]["salva_streak"] == 4

    # il lunedì manca un giorno: un salva-streak lo copre e la streak continua
    dopo = conto(lunedi_e_mercoledi, 7)
    assert dopo["streak"] == 8
    assert dopo["settimana"]["salva_streak"] == 3
    # senza salva-streak si riparte da zero
    assert conto(lunedi_e_mercoledi, 7, salva=0)["streak"] == 0
    # studiare più del necessario non dà salva-streak in più
    assert conto(giorni_dal_lunedi(0, 1, 2, 3, 4), 7)["settimana"]["salva_streak"] == 4


def test_salva_streak_finiti_e_non_sprecati():
    # obiettivo 6: la prima settimana ne mancano 3 su 4, la seconda ne mancano 2 e ne resta uno solo
    studiati = giorni_dal_lunedi(0, 1, 2, 7, 8, 9, 10)
    obiettivi = {"2027-01-01": 6}
    assert conto(studiati, 13, obiettivi)["streak"] == 14
    rotta = conto(studiati, 14, obiettivi)
    assert rotta["streak"] == 0
    # quello rimasto non si spreca: è lì per la streak nuova
    assert rotta["settimana"]["salva_streak"] == 1

    # riparte dal primo giorno studiato. Era un mercoledì: quella settimana non si conta
    ripresa = studiati | giorni_dal_lunedi(16)
    assert conto(ripresa, 16, obiettivi)["streak"] == 1
    assert conto(ripresa, 16, obiettivi)["settimana"]["libera"]
    assert conto(ripresa, 21, obiettivi)["streak"] == 6
    # la settimana dopo, senza studiare, si conta: domenica 7 febbraio i salva-streak nuovi sono 4 e ne servono 6
    assert conto(ripresa, 28, obiettivi)["streak"] == 0


def test_chi_torna_dopo_settimane_trova_il_conto_giusto():
    # obiettivo 2: la prima settimana va bene, poi più niente. Due settimane costano 4 salva-streak, la terza 2
    obiettivi = {"2027-01-01": 2}
    studiati = giorni_dal_lunedi(0, 1)
    assert conto(studiati, 14, obiettivi)["settimana"]["salva_streak"] == 2
    assert conto(studiati, 21, obiettivi)["settimana"]["salva_streak"] == 4  # è già febbraio
    assert conto(studiati, 21, obiettivi)["streak"] == 22
    # nessuno ha aperto l'app per due mesi: il conto viene come se l'avesse guardata ogni lunedì
    assert conto(studiati, 60, obiettivi)["streak"] == 0


def test_settimana_a_cavallo_di_due_mesi_e_di_due_anni():
    # da lunedì 28 dicembre a domenica 3 gennaio: si paga con i salva-streak di gennaio
    obiettivi = {"2026-12-01": 5}
    studiati = {date(2026, 12, 21), date(2026, 12, 22), date(2026, 12, 28)}
    # la settimana di Natale ne usa 3 di dicembre
    a_san_silvestro = progressi.conta_streak(studiati, obiettivi, 4, date(2026, 12, 31))
    assert a_san_silvestro["streak"] == 11
    assert a_san_silvestro["settimana"]["salva_streak"] == 1
    # il primo del mese tornano 4, e quello avanzato non si somma
    a_capodanno = progressi.conta_streak(studiati, obiettivi, 4, date(2027, 1, 1))
    assert a_capodanno["streak"] == 12
    assert a_capodanno["settimana"]["salva_streak"] == 4
    # ne mancano 3: con quello rimasto di dicembre non sarebbero bastati
    studiati.add(date(2027, 1, 2))
    lunedi_dopo = progressi.conta_streak(studiati, obiettivi, 4, date(2027, 1, 4))
    assert lunedi_dopo["streak"] == 15
    assert lunedi_dopo["settimana"]["salva_streak"] == 1

    # se la domenica è l'ultimo del mese si usano quelli di quel mese: lunedì 1 febbraio sono di nuovo 4
    febbraio = conto(giorni_dal_lunedi(14), 21)
    assert febbraio["streak"] == 8
    assert febbraio["settimana"]["salva_streak"] == 4


def test_chi_comincia_a_meta_settimana_non_perde_niente():
    # primo giorno giovedì, obiettivo 7 e nessun salva-streak: la settimana è libera
    obiettivi = {"2027-01-01": 7}
    giovedi = giorni_dal_lunedi(3)
    assert conto(giovedi, 3, obiettivi, 0)["settimana"]["libera"]
    assert conto(giovedi, 7, obiettivi, 0)["streak"] == 5
    assert not conto(giovedi, 7, obiettivi, 0)["settimana"]["libera"]
    assert conto(giovedi, 14, obiettivi, 0)["streak"] == 0
    # chi comincia di lunedì ha tutta la settimana davanti: per lui conta
    assert not conto(giorni_dal_lunedi(0), 0, obiettivi, 0)["settimana"]["libera"]
    assert conto(giorni_dal_lunedi(0), 7, obiettivi, 0)["streak"] == 0
    # chi non ha mai studiato non ha niente da perdere
    assert conto(set(), 40)["streak"] == 0


def test_obiettivo_cambiato_vale_dalla_settimana_dopo(orologio):
    _, intestazione = nuovo_utente("cambiaobiettivo")
    assert leggi_progressi(intestazione)["settimana"]["obiettivo"] == progressi.OBIETTIVO_DI_PARTENZA
    # appena iscritto sceglie: la streak è a zero e vale subito
    scelto = client.patch("/api/streak", json={"giorni_settimana": 6}, headers=intestazione).json()
    assert [scelto["settimana"]["obiettivo"], scelto["settimana"]["obiettivo_prossimo"]] == [6, 6]

    studia(orologio, intestazione, 15)
    # domenica prova ad abbassarlo: per questa settimana resta 6
    orologio.avanti(giorni=6)
    furbo = client.patch("/api/streak", json={"giorni_settimana": 2}, headers=intestazione).json()
    assert furbo["streak"] == 7
    assert [furbo["settimana"]["obiettivo"], furbo["settimana"]["obiettivo_prossimo"]] == [6, 2]
    # lunedì ne mancavano 5 su 6, e 4 salva-streak non bastano
    orologio.avanti(giorni=1)
    dopo = leggi_progressi(intestazione)
    assert dopo["streak"] == 0
    assert dopo["settimana"] == {
        "fatti": 0,
        "obiettivo": 2,
        "obiettivo_prossimo": 2,
        "salva_streak": 4,
        "libera": False,
    }
    for sbagliato in [0, 1, 8]:
        risposta = client.patch("/api/streak", json={"giorni_settimana": sbagliato}, headers=intestazione)
        assert risposta.status_code == 422


def test_cambi_di_obiettivo_nel_passato():
    # le settimane già passate tengono l'obiettivo di allora
    obiettivi = {"2027-01-01": 2, "2027-01-18": 5}
    studiati = giorni_dal_lunedi(0, 1, 7, 8, 9)
    dopo = conto(studiati, 14, obiettivi)
    assert dopo["streak"] == 15
    assert dopo["settimana"]["salva_streak"] == 2


def test_chi_aveva_scelto_un_giorno_passa_a_due():
    obiettivi = {"2027-01-01": 1}
    assert conto(giorni_dal_lunedi(0), 0, obiettivi)["settimana"]["obiettivo"] == 2
    # con un giorno solo a settimana si usa un salva-streak
    assert conto(giorni_dal_lunedi(0), 7, obiettivi)["settimana"]["salva_streak"] == 3
    # e un mese intero senza studiare non si copre più: ne servono 2 a settimana, e sono 4
    assert conto(giorni_dal_lunedi(-7, -6), 14, obiettivi)["settimana"]["salva_streak"] == 0
    assert conto(giorni_dal_lunedi(-7, -6), 21, obiettivi)["streak"] == 0


def test_streak_e_fiamma_nella_sessione(orologio):
    _, intestazione = nuovo_utente("fiamma")
    primo = studia(orologio, intestazione, 15)
    assert [primo["streak"], primo["settimana"]["fatti"]] == [1, 1]
    # una seconda sessione lo stesso giorno non allunga niente
    secondo = studia(orologio, intestazione, 15)
    assert [secondo["streak"], secondo["settimana"]["fatti"]] == [1, 1]
    orologio.avanti(giorni=2)
    progresso = leggi_progressi(intestazione)
    assert [progresso["streak"], progresso["studiato_oggi"]] == [3, False]
    assert progresso["mascotte"]["livello"] == 2
    terzo = studia(orologio, intestazione, 15)
    assert [terzo["streak"], terzo["settimana"]["fatti"]] == [3, 2]
    assert leggi_progressi(intestazione)["studiato_oggi"] is True


def test_mascotte_mai_triste():
    assert progressi.mascotte(0) == {"livello": 0, "umore": "assonnato", "spenta": False}
    assert progressi.mascotte(1)["livello"] == 1
    assert progressi.mascotte(6)["livello"] == 2
    assert progressi.mascotte(500) == {"livello": 5, "umore": "raggiante", "spenta": False}
    assert progressi.mascotte(0, True)["spenta"]


def test_sid_e_spento_solo_a_streak_persa(orologio):
    nato, intestazione = nuovo_utente("spento")
    assert leggi_progressi(intestazione)["mascotte"] == progressi.mascotte(0)  # mai cominciata: azzurro, non grigio
    studia(orologio, intestazione, 15)
    orologio.avanti(giorni=30)
    assert leggi_progressi(intestazione)["mascotte"] == progressi.mascotte(0, True)
    studia(orologio, intestazione, 5)  # troppo poco: il giorno non vale ancora
    assert leggi_progressi(intestazione)["mascotte"]["spenta"]
    studia(orologio, intestazione, 10)
    assert leggi_progressi(intestazione)["mascotte"] == progressi.mascotte(1)
    assert not client.get("/api/profilo/" + nato["id"], headers=intestazione).json()["mascotte"]["spenta"]


def test_premi_della_streak(orologio):
    nato, intestazione = nuovo_utente("premiato")
    rosa = {"sid": {"fiamma": "fiamma_rosa"}}
    assert client.patch("/api/io", headers=intestazione, json=rosa).status_code == 403
    studia(orologio, intestazione, 15)
    assert leggi_progressi(intestazione)["premi_nuovi"] == []
    orologio.avanti(giorni=3)  # quarto giorno: arrivano quelli del secondo e del quarto
    studia(orologio, intestazione, 15)
    assert leggi_progressi(intestazione)["premi_nuovi"] == ["prime_scintille", "fiamma_rosa"]
    assert leggi_progressi(intestazione)["premi_nuovi"] == ["prime_scintille", "fiamma_rosa"]  # non ancora annunciati
    assert client.post("/api/premi/visti", headers=intestazione).status_code == 200
    assert leggi_progressi(intestazione)["premi_nuovi"] == []

    assert client.patch("/api/io", headers=intestazione, json=rosa).json()["sid"] == rosa["sid"]
    amico, intestazione_amico = nuovo_utente("guarda_sid")
    diventa_amici(nato, amico)
    assert client.get("/api/profilo/" + nato["id"], headers=intestazione_amico).json()["sid"] == rosa["sid"]

    # persa la streak i premi restano, e non si annunciano una seconda volta
    orologio.avanti(giorni=60)
    assert leggi_progressi(intestazione)["mascotte"]["spenta"]
    studia(orologio, intestazione, 15)
    orologio.avanti(giorni=1)
    assert leggi_progressi(intestazione)["premi_nuovi"] == []
    posseduti = client.get("/api/negozio", headers=intestazione).json()["posseduti"]
    assert "prime_scintille" in posseduti and "fiamma_rosa" in posseduti


def test_vestiti_di_sid(orologio):
    _, intestazione = nuovo_utente("veste_sid")
    con_sciarpa = {"corpo": "sciarpa", "viso": "occhiali_tondi"}
    risposta = client.patch("/api/io", headers=intestazione, json={"sid": con_sciarpa})
    assert risposta.json()["sid"] == con_sciarpa
    for sbagliato in [{"corpo": "felpa_con_cappuccio"}, {"testa": "berretto"}]:  # suoi, ma non per Sid
        risposta = client.patch("/api/io", headers=intestazione, json={"sid": sbagliato})
        assert codice_di(risposta) == "non_per_sid"
    for non_suo in [{"viso": "sciarpa"}, {"testa": "fiocco"}, {"fiamma": "inventata"}]:
        risposta = client.patch("/api/io", headers=intestazione, json={"sid": non_suo})
        assert codice_di(risposta) == "oggetto_non_tuo"
    assert client.patch("/api/io", headers=intestazione, json={"sid": {"mano": "tazza"}}).status_code == 422
    assert client.patch("/api/io", headers=intestazione, json={"sid": {}}).json()["sid"] == {}


def test_i_premi_non_si_comprano_e_non_si_pescano():
    _, intestazione = nuovo_utente("furbo")
    premi = []
    for oggetto in utenti.CATALOGO:
        if oggetto["rarita"] == "premio":
            premi.append(oggetto["id"])
            assert oggetto["giorni"] > 0
    assert len(premi) > 0
    dati = {"id_oggetto": premi[0]}
    assert codice_di(client.post("/api/negozio/compra", headers=intestazione, json=dati)) == "non_in_vendita"
    for oggetto in oggetti_da_pescare():
        assert oggetto["id"] not in premi


# --- Aule e oggetti ---


def leggi_aule(intestazione: dict) -> list:
    return client.get("/api/aule", headers=intestazione).json()


def aula_con(intestazione: dict, tipo: str, chi: list[dict]) -> dict | None:
    """L'aula di queste persone come la vede una di loro, None se non c'è."""
    cercate = set()
    for utente in chi:
        cercate.add(utente["id"])
    for aula in leggi_aule(intestazione):
        persone = set()
        for persona in aula["persone"]:
            persone.add(persona["id"])
        if aula["tipo"] == tipo and persone == cercate:
            return aula
    return None


def quanti_oggetti(aula: dict) -> int:
    return len(aula["stanza_mese"]["oggetti"])


def test_un_oggetto_al_giorno_nella_propria_aula(orologio):
    utente, intestazione = nuovo_utente("oggettisolo")
    vuota = {"mese": "2026-01", "oggetti": [], "oggetti_totali": aule.OGGETTI_TOTALI, "oggetto_di_oggi": None}
    assert leggi_progressi(intestazione)["stanza_mese"] == vuota

    # si può segnare quante volte si vuole: finché non ha studiato abbastanza non arriva niente, dopo ne arriva uno
    id_sessione = inizia(intestazione, "SOLA")
    batti(orologio, intestazione, id_sessione, 4)
    segna_studio("SOLA", [utente["id"]])
    assert leggi_progressi(intestazione)["stanza_mese"] == vuota
    batti(orologio, intestazione, id_sessione, 11)
    for _ in range(3):
        segna_studio("SOLA", [utente["id"]])
    primo = leggi_progressi(intestazione)["stanza_mese"]
    assert primo["oggetti"] == [primo["oggetto_di_oggi"]]
    studia_in_aula(orologio, utente, intestazione)
    assert leggi_progressi(intestazione)["stanza_mese"] == primo

    # il giorno dopo la stanza è la stessa, e l'oggetto nuovo va in fondo
    arrivati = primo["oggetti"]
    for _ in range(6):
        orologio.avanti(giorni=1)
        prima = leggi_progressi(intestazione)["stanza_mese"]
        assert [prima["oggetti"], prima["oggetto_di_oggi"]] == [arrivati, None]
        studia_in_aula(orologio, utente, intestazione)
        dopo = leggi_progressi(intestazione)["stanza_mese"]
        arrivati = arrivati + [dopo["oggetto_di_oggi"]]
        assert dopo["oggetti"] == arrivati
    assert len(set(arrivati)) == 7

    orologio.avanti(giorni=20)
    vuota["mese"] = "2026-02"
    assert leggi_progressi(intestazione)["stanza_mese"] == vuota


def test_oggetti_a_caso_divisi_per_tipo(monkeypatch):
    """Con un catalogo grande: venti per aula, mai due uguali, mai più di quanti punti ha il loro tipo."""
    catalogo = []
    for tipo, quanti in [("tappeto", 4), ("terra", 14), ("piano", 14), ("parete", 10), ("appeso", 5)]:
        for numero in range(quanti):
            catalogo.append({"id": f"{tipo}{numero}", "nome": tipo, "tipo": tipo})
    monkeypatch.setattr(aule, "OGGETTI", catalogo)
    monkeypatch.setattr(aule, "TIPI", aule.tipi_degli_oggetti())
    assert aule.oggetti_totali() == 20

    aule_piene = set()
    for numero in range(3):
        utente, _ = nuovo_utente(f"oggettitipo{numero}")
        with Database() as db:
            aula = aule.aula_di(db, [utente["id"]])
            for giorno in range(1, 32):
                aule.dai_oggetto(db, aula, date(2026, 1, giorno))
            avuti = aule.stanza_mese(db, aula, date(2026, 1, 31))["oggetti"]
        assert len(avuti) == len(set(avuti)) == 20
        tipi = Counter()
        for oggetto in avuti:
            tipi[oggetto.rstrip("0123456789")] += 1
        assert tipi == {"tappeto": 1, "terra": 6, "piano": 6, "parete": 5, "appeso": 2}
        aule_piene.add(tuple(sorted(avuti)))
    assert len(aule_piene) == 3  # per caso uguali: una volta su milioni


def test_un_mese_di_studio_riempie_l_aula():
    """Con il catalogo vero: tutti i posti che si possono riempire, nessun doppione, ognuno al posto del suo tipo."""
    utente, _ = nuovo_utente("oggettiveri")
    with Database() as db:
        aula = aule.aula_di(db, [utente["id"]])
        for giorno in range(1, 32):
            aule.dai_oggetto(db, aula, date(2026, 1, giorno))
        stanza = aule.stanza_mese(db, aula, date(2026, 1, 31))
    avuti = stanza["oggetti"]
    assert len(avuti) == len(set(avuti)) == stanza["oggetti_totali"]

    tipo_di = {}
    nel_catalogo = Counter()
    for oggetto in aule.OGGETTI:
        tipo_di[oggetto["id"]] = oggetto["tipo"]
        nel_catalogo[oggetto["tipo"]] += 1
    nell_aula = Counter()
    for oggetto in avuti:
        nell_aula[tipo_di[oggetto]] += 1
    for tipo, posti in aule.PUNTI.items():
        assert nell_aula[tipo] == min(posti, nel_catalogo[tipo])


def test_il_catalogo_degli_oggetti_e_scritto_bene():
    nomi = set()
    for oggetto in aule.OGGETTI:
        assert set(oggetto) == {"id", "nome", "tipo"}
        assert oggetto["tipo"] in aule.PUNTI
        nomi.add(oggetto["id"])
    assert len(nomi) == len(aule.OGGETTI)
    assert sum(aule.PUNTI.values()) == 20


def test_ogni_insieme_di_persone_ha_la_sua_aula(orologio):
    id_gruppo, persone = nuovo_gruppo("aule", 3)
    capo, capo_h = persone[0]
    uno, uno_h = persone[1]
    due, due_h = persone[2]
    tutti = [capo, uno, due]
    diventa_amici(uno, due)

    # nascono da sole: io, ogni amico, il gruppo. I tre amici senza il gruppo ancora no
    solo = aula_con(capo_h, "solo", [capo])
    assert [solo["id"], solo["streak"], solo["fatta_oggi"], solo["nome"]] == [None, 0, False, ""]
    assert [solo["luogo"], solo["codice_stanza"], solo["dentro"], solo["ultima_volta"]] == ["", None, [], None]
    in_due = aula_con(capo_h, "amici", [capo, uno])
    del_gruppo = aula_con(capo_h, "gruppo", tutti)
    assert [del_gruppo["nome"], del_gruppo["id_gruppo"]] == ["Bio Squad", id_gruppo]
    assert len(leggi_aule(capo_h)) == 4
    # gli altri la vedono con lo stesso id, che è anche nella scheda dell'amico e in quella del gruppo
    assert aula_con(uno_h, "amici", [uno, capo])["id"] == in_due["id"]
    assert trova_amico(uno_h, capo)["id_aula"] == in_due["id"]
    assert leggi_gruppi(due_h)[0]["id_aula"] == del_gruppo["id"]

    # in tre senza il gruppo: la si può scegliere dalla pagina, e la seconda volta è la stessa
    scelti = {"persone": [uno["id"], due["id"]]}
    in_tre = client.post("/api/aule", json=scelti, headers=capo_h).json()
    assert [in_tre["tipo"], in_tre["streak"], in_tre["fatta_oggi"]] == ["amici", None, None]
    altri_scelti = {"persone": [due["id"], capo["id"], due["id"]]}
    assert client.post("/api/aule", json=altri_scelti, headers=uno_h).json()["id"] == in_tre["id"]
    assert len(leggi_aule(capo_h)) == 5
    _, estraneo_h = nuovo_utente("auleestraneo")
    assert codice_di(client.post("/api/aule", json=scelti, headers=estraneo_h)) == "non_amici"
    assert client.post("/api/aule", json={"persone": []}, headers=capo_h).status_code == 422

    # l'oggetto arriva dove si studia: in due, poi nel gruppo
    studiano_insieme(orologio, persone[:2], "COPPIA", None)
    in_due = aula_con(capo_h, "amici", [capo, uno])
    assert [quanti_oggetti(in_due), in_due["streak"], in_due["fatta_oggi"]] == [1, 1, True]
    assert trova_amico(uno_h, capo)["stanza_mese"] == in_due["stanza_mese"]
    assert quanti_oggetti(aula_con(capo_h, "solo", [capo])) == 0
    assert quanti_oggetti(aula_con(capo_h, "gruppo", tutti)) == 0
    studiano_insieme(orologio, persone, "GRUPPO", id_gruppo)
    del_gruppo = aula_con(due_h, "gruppo", tutti)
    assert [quanti_oggetti(del_gruppo), del_gruppo["streak"]] == [1, 1]
    assert leggi_gruppi(uno_h)[0]["stanza_mese"] == del_gruppo["stanza_mese"]
    assert quanti_oggetti(aula_con(capo_h, "amici", tutti)) == 0


def test_in_tre_bastano_due_e_in_cinque_ne_servono_tre():
    assert aule.abbastanza_presenti(["a", "b"], ["a"]) is False
    assert aule.abbastanza_presenti(["a", "b"], ["a", "b"]) is True
    assert aule.abbastanza_presenti(["a", "b", "c"], ["b", "c"]) is True
    assert aule.abbastanza_presenti(["a", "b", "c", "d", "e"], ["a", "b"]) is False
    assert aule.abbastanza_presenti(["a", "b", "c", "d", "e"], ["a", "b", "c"]) is True
    assert aule.abbastanza_presenti(["a", "b", "c"], ["a", "estraneo"]) is False


def test_quando_un_aula_sparisce(orologio):
    _, persone = nuovo_gruppo("aulevia", 3)
    capo, capo_h = persone[0]
    uno, uno_h = persone[1]
    due, due_h = persone[2]
    tutti = [capo, uno, due]
    client.post("/api/aule", json={"persone": [uno["id"], due["id"]]}, headers=capo_h)
    studiano_insieme(orologio, persone[:2], "VIA", None)

    # tolta l'amicizia sparisce l'aula in due, con i suoi oggetti. In tre e nel gruppo ci si trova ancora
    client.delete(f"/api/amici/{uno['id']}", headers=capo_h)
    assert aula_con(uno_h, "amici", [capo, uno]) is None
    assert aula_con(uno_h, "amici", tutti) is not None
    diventa_amici(capo, uno)
    assert quanti_oggetti(aula_con(uno_h, "amici", [capo, uno])) == 0

    # un blocco toglie anche quella in tre, il gruppo resta
    client.post(f"/api/amici/{uno['id']}/blocca", headers=capo_h)
    assert aula_con(due_h, "amici", tutti) is None
    assert aula_con(uno_h, "gruppo", tutti) is not None
    assert aula_con(capo_h, "amici", [capo, due]) is not None

    # chi cancella l'account porta via le sue
    client.delete("/api/io", headers=due_h)
    assert len(leggi_aule(capo_h)) == 2
    with Database() as db:
        assert db.leggi_tutti("SELECT * FROM persone_aula WHERE id_utente = ?", (due["id"],)) == []
        assert db.leggi_tutti("SELECT * FROM aule WHERE chiave LIKE ?", (f"%{due['id']}%",)) == []


def test_gli_ultimi_amici_non_hanno_streak_ma_l_aula_si(orologio):
    """La streak insieme vale per cinque amici, l'aula per tutti."""
    centro, centro_h = nuovo_utente("aulacentro")
    amici = []
    for numero in range(6):
        amico = nuovo_utente(f"aularaggio{numero}")
        diventa_amici(centro, amico[0])
        amici.append(amico)
        studiano_insieme(orologio, [(centro, centro_h), amico], f"RAGGIO{numero}", None)
    streak = []
    for amico, _ in amici:
        aula = aula_con(centro_h, "amici", [centro, amico])
        assert quanti_oggetti(aula) == 1
        streak.append(aula["streak"])
    assert sorted(streak) == [0, 1, 1, 1, 1, 1]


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
    segna_studio("ABC", [ada["id"], ben["id"], eva["id"]])
    # chiamarla due volte lo stesso giorno non conta doppio
    segna_studio("ABC", [ada["id"], ben["id"], eva["id"]])

    fine_ada = client.post(f"/api/sessioni/{sessione_ada}/fine", json={}, headers=ada_h).json()
    fine_eva = client.post(f"/api/sessioni/{sessione_eva}/fine", json={}, headers=eva_h).json()
    assert fine_ada["dettaglio_monete"]["gruppo"] == 1
    assert fine_eva["dettaglio_monete"]["gruppo"] == 0

    insieme = leggi_progressi(ada_h)["streak_amici"]
    assert len(insieme) == 1
    assert insieme[0]["id"] == ben["id"]
    assert insieme[0]["streak"] == 1
    assert insieme[0]["fatta_oggi"] is True
    assert insieme[0]["settimana"]["fatti"] == 1

    # era lunedì: domenica sono 7, poi mancano 2 giorni su 3 e i salva-streak degli amici sono 3
    orologio.avanti(giorni=6)
    assert client.get("/api/amici", headers=ada_h).json()[0]["streak_insieme"] == 7
    orologio.avanti(giorni=1)
    amico = client.get("/api/amici", headers=ada_h).json()[0]
    assert amico["streak_insieme"] == 8
    assert amico["settimana_insieme"]["salva_streak"] == 1
    # una settimana senza studiare insieme ne chiede 3
    orologio.avanti(giorni=7)
    assert client.get("/api/amici", headers=ada_h).json()[0]["streak_insieme"] == 0


def test_obiettivo_tra_amici_si_decide_in_due(orologio):
    ivo, ivo_h = nuovo_utente("ivo")
    gea, gea_h = nuovo_utente("gea")
    diventa_amici(ivo, gea)
    di_ivo = f"/api/amici/{gea['id']}/obiettivo"
    di_gea = f"/api/amici/{ivo['id']}/obiettivo"

    # Ivo propone 5: finché Gea non accetta resta quello di prima, e da solo non può accettare
    for _ in range(2):
        scheda = client.post(di_ivo, json={"giorni_settimana": 5}, headers=ivo_h).json()
        assert scheda["proposta"] == {"giorni_settimana": 5, "mia": True}
        assert scheda["settimana_insieme"]["obiettivo"] == progressi.OBIETTIVO_DI_PARTENZA
    vista = client.get("/api/amici", headers=gea_h).json()[0]
    assert vista["proposta"] == {"giorni_settimana": 5, "mia": False}
    # Gea risponde con un altro numero: adesso tocca a Ivo
    client.post(di_gea, json={"giorni_settimana": 2}, headers=gea_h)
    accettato = client.post(di_ivo, json={"giorni_settimana": 2}, headers=ivo_h).json()
    assert accettato["proposta"] is None
    assert accettato["settimana_insieme"]["obiettivo"] == 2

    # con la streak accesa il cambio vale dalla settimana dopo
    studiano_insieme(orologio, [(ivo, ivo_h), (gea, gea_h)], "OBIETTIVO", None)
    client.post(di_ivo, json={"giorni_settimana": 4}, headers=ivo_h)
    settimana = client.post(di_gea, json={"giorni_settimana": 4}, headers=gea_h).json()["settimana_insieme"]
    assert [settimana["obiettivo"], settimana["obiettivo_prossimo"]] == [2, 4]
    assert client.post(di_ivo, json={"giorni_settimana": 1}, headers=ivo_h).status_code == 422

    # una proposta si può rifiutare, e chi non è amico non ne fa
    client.post(di_ivo, json={"giorni_settimana": 7}, headers=ivo_h)
    assert client.delete(di_gea, headers=gea_h).json()["proposta"] is None
    _, estraneo_h = nuovo_utente("estraneobiettivo")
    assert codice_di(client.post(di_ivo, json={"giorni_settimana": 3}, headers=estraneo_h)) == "non_amici"


def test_da_soli_nella_stanza_niente_streak_insieme(orologio):
    leo, leo_h = nuovo_utente("leo")
    mia, _ = nuovo_utente("miasola")
    diventa_amici(leo, mia)
    id_sessione = inizia(leo_h, stanza="SOLO")
    batti(orologio, leo_h, id_sessione, 20)
    segna_studio("SOLO", [leo["id"], mia["id"]])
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
    segna_studio("SEI", presenti)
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


def test_presenza(orologio):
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
    assert client.get("/api/amici", headers=jon_h).json()[0]["presenza"]["stato"] != "studying"
    assert len(client.get("/api/attivita", headers=jon_h).json()) == 1


# --- Gruppi ---


def nuovo_gruppo(prefisso: str, quanti: int) -> tuple[str, list]:
    """Il creatore, primo dell'elenco, invita tutti gli altri e loro accettano."""
    persone = []
    for numero in range(quanti):
        persone.append(nuovo_utente(f"{prefisso}{numero}"))
    creatore, creatore_h = persone[0]
    invitati = []
    for persona, _ in persone[1:]:
        diventa_amici(creatore, persona)
        invitati.append(persona["id"])
    gruppo = client.post("/api/gruppi", json={"nome": "Bio Squad", "invitati": invitati}, headers=creatore_h).json()
    for _, intestazione in persone[1:]:
        assert client.post(f"/api/gruppi/{gruppo['id']}/accetta", headers=intestazione).status_code == 200
    return gruppo["id"], persone


def studiano_insieme(orologio: Orologio, persone: list, stanza: str, id_gruppo: str | None) -> None:
    """Un quarto d'ora nella stessa stanza, poi la stanza avvisa che è finita."""
    presenti = []
    sessioni = []
    for persona, intestazione in persone:
        presenti.append(persona["id"])
        sessioni.append((inizia(intestazione, stanza=stanza), intestazione))
    for _ in range(15):
        orologio.avanti(minuti=1)
        for id_sessione, intestazione in sessioni:
            client.post(f"/api/sessioni/{id_sessione}/battito", headers=intestazione)
    segna_studio(stanza, presenti, id_gruppo)


def trova_amico(intestazione: dict, persona: dict) -> dict:
    for amico in client.get("/api/amici", headers=intestazione).json():
        if amico["id"] == persona["id"]:
            return amico


def leggi_gruppi(intestazione: dict) -> list:
    return client.get("/api/gruppi", headers=intestazione).json()


def codice_di(risposta) -> str:
    return risposta.json()["detail"]["codice"]


def stati_nel_gruppo(gruppo: dict) -> dict:
    """{id della persona: (stato, ruolo)}"""
    stati = {}
    for persona in gruppo["persone"]:
        stati[persona["id"]] = (persona["stato"], persona["ruolo"])
    return stati


def test_gruppo_dall_invito_all_uscita():
    ann, ann_h = nuovo_utente("gruppoann")
    bob, bob_h = nuovo_utente("gruppobob")
    cam, cam_h = nuovo_utente("gruppocam")
    _, estraneo_h = nuovo_utente("gruppoestraneo")
    diventa_amici(ann, bob)
    diventa_amici(cam, ann)
    dati = {"nome": "Bio Squad", "invitati": [bob["id"], cam["id"]]}
    gruppo = client.post("/api/gruppi", json=dati, headers=ann_h).json()
    assert gruppo["nome"] == "Bio Squad"
    assert gruppo["id_creatore"] == ann["id"]
    assert (gruppo["mio_stato"], gruppo["mio_ruolo"]) == ("membro", "creatore")
    assert stati_nel_gruppo(gruppo)[bob["id"]] == ("invitato", "membro")
    assert gruppo["attivo"] is False

    # l'invitato vede il gruppo ma non il codice, e non è ancora dentro
    invito = leggi_gruppi(bob_h)[0]
    assert invito["mio_stato"] == "invitato"
    assert invito["codice"] == ""
    assert progressi.fa_parte_del_gruppo(gruppo["id"], bob["id"]) is False
    indirizzo = f"/api/gruppi/{gruppo['id']}"
    assert client.post(indirizzo + "/accetta", headers=bob_h).json()["codice"] == gruppo["codice"]
    assert client.post(indirizzo + "/accetta", headers=cam_h).json()["attivo"] is True
    assert progressi.fa_parte_del_gruppo(gruppo["id"], bob["id"]) is True
    assert codice_di(client.post(indirizzo + "/accetta", headers=bob_h)) == "invito_sconosciuto"

    # chi non c'entra non lo vede, e solo il creatore può cancellarlo
    assert leggi_gruppi(estraneo_h) == []
    assert codice_di(client.post(indirizzo + "/accetta", headers=estraneo_h)) == "invito_sconosciuto"
    assert codice_di(client.delete(indirizzo, headers=estraneo_h)) == "gruppo_sconosciuto"
    assert codice_di(client.delete(indirizzo, headers=bob_h)) == "solo_amministratori"

    assert client.post(indirizzo + "/esci", headers=bob_h).status_code == 200
    assert leggi_gruppi(bob_h) == []
    assert leggi_gruppi(ann_h)[0]["attivo"] is False
    assert client.delete(indirizzo, headers=ann_h).status_code == 200
    assert leggi_gruppi(cam_h) == []


def test_entrare_con_il_codice():
    id_gruppo, persone = nuovo_gruppo("colcodice", 3)
    capo, capo_h = persone[0]
    membro_h = persone[1][1]
    codice = leggi_gruppi(membro_h)[0]["codice"]
    dan, dan_h = nuovo_utente("colcodicedan")
    assert codice_di(client.post("/api/gruppi/entra", json={"codice": "ZZZZ"}, headers=dan_h)) == "codice_sconosciuto"

    # chi aspetta non vede le persone, e solo gli amministratori vedono chi aspetta
    richiesta = client.post("/api/gruppi/entra", json={"codice": codice.lower() + " "}, headers=dan_h).json()
    assert richiesta["mio_stato"] == "richiesta"
    assert richiesta["persone"] == []
    assert richiesta["codice"] == ""
    assert progressi.fa_parte_del_gruppo(id_gruppo, dan["id"]) is False
    assert dan["id"] not in stati_nel_gruppo(leggi_gruppi(membro_h)[0])
    assert stati_nel_gruppo(leggi_gruppi(capo_h)[0])[dan["id"]] == ("richiesta", "membro")

    # nessuno si fa entrare da solo, e un membro qualsiasi non basta
    accetta = f"/api/gruppi/{id_gruppo}/persone/{dan['id']}/accetta"
    assert codice_di(client.post(f"/api/gruppi/{id_gruppo}/accetta", headers=dan_h)) == "invito_sconosciuto"
    assert codice_di(client.post(accetta, headers=dan_h)) == "solo_amministratori"
    assert codice_di(client.post(accetta, headers=membro_h)) == "solo_amministratori"
    assert stati_nel_gruppo(client.post(accetta, headers=capo_h).json())[dan["id"]] == ("membro", "membro")
    assert codice_di(client.post(accetta, headers=capo_h)) == "persona_non_nel_gruppo"
    # chi è già dentro resta com'è
    assert client.post("/api/gruppi/entra", json={"codice": codice}, headers=dan_h).json()["mio_stato"] == "membro"

    # rifiutata una richiesta si può riprovare, ma non se un amministratore ha bloccato quella persona
    eve, eve_h = nuovo_utente("colcodiceeve")
    for _ in range(2):
        client.post("/api/gruppi/entra", json={"codice": codice}, headers=eve_h)
        client.delete(f"/api/gruppi/{id_gruppo}/persone/{eve['id']}", headers=capo_h)
        assert leggi_gruppi(eve_h) == []
    client.post(f"/api/amici/{eve['id']}/blocca", headers=capo_h)
    assert codice_di(client.post("/api/gruppi/entra", json={"codice": codice}, headers=eve_h)) == "codice_sconosciuto"


def test_invito_e_richiesta_si_incrociano():
    id_gruppo, persone = nuovo_gruppo("incrocio", 2)
    capo, capo_h = persone[0]
    codice = leggi_gruppi(capo_h)[0]["codice"]
    # prima l'invito, poi il codice
    fay, fay_h = nuovo_utente("incrociofay")
    diventa_amici(capo, fay)
    client.post(f"/api/gruppi/{id_gruppo}/invita", json={"id_utente": fay["id"]}, headers=capo_h)
    assert client.post("/api/gruppi/entra", json={"codice": codice}, headers=fay_h).json()["mio_stato"] == "membro"
    # prima il codice, poi l'invito
    gus, gus_h = nuovo_utente("incrociogus")
    diventa_amici(capo, gus)
    client.post("/api/gruppi/entra", json={"codice": codice}, headers=gus_h)
    client.post(f"/api/gruppi/{id_gruppo}/invita", json={"id_utente": gus["id"]}, headers=capo_h)
    assert leggi_gruppi(gus_h)[0]["mio_stato"] == "membro"


def test_posti_del_gruppo():
    id_gruppo, persone = nuovo_gruppo("posti", 3)
    capo, capo_h = persone[0]
    membro, membro_h = persone[1]
    codice = leggi_gruppi(capo_h)[0]["codice"]
    indirizzo = f"/api/gruppi/{id_gruppo}/invita"
    amici = []
    for numero in range(4):
        amico, _ = nuovo_utente(f"postiamico{numero}")
        amici.append(amico)

    assert codice_di(client.post(indirizzo, json={"id_utente": amici[0]["id"]}, headers=capo_h)) == "non_amici"
    for amico in amici:
        diventa_amici(capo, amico)
    di_un_membro = client.post(indirizzo, json={"id_utente": amici[0]["id"]}, headers=membro_h)
    assert codice_di(di_un_membro) == "solo_amministratori"
    for numero in range(3):
        assert client.post(indirizzo, json={"id_utente": amici[numero]["id"]}, headers=capo_h).status_code == 200
    assert codice_di(client.post(indirizzo, json={"id_utente": amici[3]["id"]}, headers=capo_h)) == "gruppo_pieno"
    assert codice_di(client.post(indirizzo, json={"id_utente": amici[0]["id"]}, headers=capo_h)) == "gia_nel_gruppo"

    # a gruppo pieno si può ancora chiedere, ma non accettare finché non si libera un posto
    hal, hal_h = nuovo_utente("postihal")
    assert client.post("/api/gruppi/entra", json={"codice": codice}, headers=hal_h).status_code == 200
    accetta = f"/api/gruppi/{id_gruppo}/persone/{hal['id']}/accetta"
    assert codice_di(client.post(accetta, headers=capo_h)) == "gruppo_pieno"
    client.delete(f"/api/gruppi/{id_gruppo}/persone/{amici[0]['id']}", headers=capo_h)  # ritira un invito
    assert client.post(accetta, headers=capo_h).status_code == 200


def test_gruppo_non_creato_se_un_invito_non_va():
    uno, uno_h = nuovo_utente("nogruppo1")
    due, _ = nuovo_utente("nogruppo2")
    tre, _ = nuovo_utente("nogruppo3")
    diventa_amici(uno, due)
    casi = [
        ([due["id"], tre["id"]], "non_amici"),
        ([due["id"], uno["id"]], "non_amici"),
        ([due["id"], due["id"]], "gia_nel_gruppo"),
        (["a", "b", "c", "d", "e", "f"], "dati_sbagliati"),
    ]
    for invitati, codice in casi:
        risposta = client.post("/api/gruppi", json={"nome": "Noi", "invitati": invitati}, headers=uno_h)
        assert codice_di(risposta) == codice
    assert leggi_gruppi(uno_h) == []
    # si può anche partire da soli e dare in giro il codice
    assert client.post("/api/gruppi", json={"nome": "Noi"}, headers=uno_h).status_code == 200


def test_massimo_gruppi_creati(monkeypatch):
    monkeypatch.setattr(progressi, "GRUPPI_MASSIMI", 1)
    _, persone = nuovo_gruppo("tantigruppi", 3)
    risposta = client.post("/api/gruppi", json={"nome": "Ancora"}, headers=persone[0][1])
    assert codice_di(risposta) == "troppi_gruppi"


def test_amministratori_del_gruppo():
    id_gruppo, persone = nuovo_gruppo("capi", 4)
    capo, capo_h = persone[0]
    vice, vice_h = persone[1]
    membro, membro_h = persone[2]
    altro, altro_h = persone[3]
    indirizzo = f"/api/gruppi/{id_gruppo}"

    di_vice = f"{indirizzo}/persone/{vice['id']}"
    assert codice_di(client.patch(di_vice, json={"amministratore": True}, headers=vice_h)) == "solo_amministratori"
    nominato = client.patch(di_vice, json={"amministratore": True}, headers=capo_h).json()
    assert stati_nel_gruppo(nominato)[vice["id"]] == ("membro", "amministratore")

    # il vice fa tutto, tranne quello che spetta al creatore
    zoe, _ = nuovo_utente("capizoe")
    diventa_amici(vice, zoe)
    assert client.post(indirizzo + "/invita", json={"id_utente": zoe["id"]}, headers=vice_h).status_code == 200
    assert client.patch(indirizzo, json={"nome": "Chem Squad"}, headers=vice_h).json()["nome"] == "Chem Squad"
    assert codice_di(client.patch(indirizzo, json={"nome": "Shit Squad"}, headers=vice_h)) == "nome_non_adatto"
    assert codice_di(client.patch(indirizzo, json={"nome": "Mio"}, headers=membro_h)) == "solo_amministratori"
    di_membro = f"{indirizzo}/persone/{membro['id']}"
    assert codice_di(client.patch(di_membro, json={"amministratore": True}, headers=vice_h)) == "solo_creatore"
    assert codice_di(client.delete(indirizzo, headers=vice_h)) == "solo_creatore"
    assert codice_di(client.delete(f"{indirizzo}/persone/{capo['id']}", headers=vice_h)) == "solo_creatore"

    # togliere una persona: lo può fare il vice, non un membro
    assert codice_di(client.delete(di_membro, headers=altro_h)) == "solo_amministratori"
    assert membro["id"] not in stati_nel_gruppo(client.delete(di_membro, headers=vice_h).json())
    assert leggi_gruppi(membro_h) == []
    assert codice_di(client.delete(di_membro, headers=vice_h)) == "persona_non_nel_gruppo"

    # un invitato non può diventare amministratore, e la nomina si può togliere
    di_zoe = f"{indirizzo}/persone/{zoe['id']}"
    assert codice_di(client.patch(di_zoe, json={"amministratore": True}, headers=capo_h)) == "persona_non_nel_gruppo"
    client.patch(di_vice, json={"amministratore": False}, headers=capo_h)
    assert codice_di(client.patch(indirizzo, json={"nome": "Mio"}, headers=vice_h)) == "solo_amministratori"


def test_a_chi_passa_il_gruppo_quando_il_creatore_esce(orologio):
    id_gruppo, persone = nuovo_gruppo("eredi", 4)
    # amministratori: prima il numero 3, il giorno dopo il numero 2. La seconda nomina del 3 non cambia la data
    for numero in [3, 2, 3]:
        indirizzo = f"/api/gruppi/{id_gruppo}/persone/{persone[numero][0]['id']}"
        client.patch(indirizzo, json={"amministratore": True}, headers=persone[0][1])
        orologio.avanti(giorni=1)

    client.post(f"/api/gruppi/{id_gruppo}/esci", headers=persone[0][1])
    assert leggi_gruppi(persone[1][1])[0]["id_creatore"] == persone[3][0]["id"]
    # vale anche per chi cancella l'account
    client.delete("/api/io", headers=persone[3][1])
    gruppo = leggi_gruppi(persone[1][1])[0]
    assert gruppo["id_creatore"] == persone[2][0]["id"]
    assert len(gruppo["persone"]) == 2
    # senza altri amministratori tocca a chi è rimasto, che lo diventa
    client.post(f"/api/gruppi/{id_gruppo}/esci", headers=persone[2][1])
    gruppo = leggi_gruppi(persone[1][1])[0]
    assert gruppo["mio_ruolo"] == "creatore"
    assert client.patch(f"/api/gruppi/{id_gruppo}", json={"nome": "Rimasti"}, headers=persone[1][1]).status_code == 200
    # uscito l'ultimo, il gruppo sparisce
    client.post(f"/api/gruppi/{id_gruppo}/esci", headers=persone[1][1])
    with Database() as db:
        assert db.leggi_uno("SELECT id FROM gruppi WHERE id = ?", (id_gruppo,)) is None


def test_senza_amministratori_passa_a_chi_e_entrato_per_primo(orologio):
    capo, capo_h = nuovo_utente("primocapo")
    amici = []
    invitati = []
    for numero in range(3):
        amico = nuovo_utente(f"primoamico{numero}")
        diventa_amici(capo, amico[0])
        amici.append(amico)
        invitati.append(amico[0]["id"])
    gruppo = client.post("/api/gruppi", json={"nome": "Noi", "invitati": invitati}, headers=capo_h).json()
    # entra prima il numero 2, poi l'1. Il numero 0 non ha mai accettato
    for numero in [2, 1]:
        orologio.avanti(minuti=5)
        client.post(f"/api/gruppi/{gruppo['id']}/accetta", headers=amici[numero][1])
    client.post(f"/api/gruppi/{gruppo['id']}/esci", headers=capo_h)
    assert leggi_gruppi(amici[1][1])[0]["id_creatore"] == amici[2][0]["id"]


def test_perdere_un_amicizia_non_toglie_dal_gruppo():
    id_gruppo, persone = nuovo_gruppo("rottura", 3)
    client.delete(f"/api/amici/{persone[1][0]['id']}", headers=persone[0][1])
    assert progressi.fa_parte_del_gruppo(id_gruppo, persone[1][0]["id"]) is True


def test_mascotte_del_gruppo():
    _, capo_h = nuovo_utente("mascottecapo")
    gruppo = client.post("/api/gruppi", json={"nome": "Noi"}, headers=capo_h).json()
    assert gruppo["mascotte"] == utenti.MASCOTTE_GRUPPI[0]["id"]
    ultima = utenti.MASCOTTE_GRUPPI[-1]["id"]
    indirizzo = f"/api/gruppi/{gruppo['id']}"
    assert client.patch(indirizzo, json={"mascotte": ultima}, headers=capo_h).json()["mascotte"] == ultima
    assert codice_di(client.patch(indirizzo, json={"mascotte": "unicorno"}, headers=capo_h)) == "mascotte_sconosciuta"
    dati = {"nome": "Noi", "mascotte": "unicorno"}
    assert codice_di(client.post("/api/gruppi", json=dati, headers=capo_h)) == "mascotte_sconosciuta"


def scegli_luogo(id_gruppo: str, intestazione: dict, luogo: str, prezzo: int):
    dati = {"luogo": luogo, "prezzo": prezzo}
    return client.post(f"/api/gruppi/{id_gruppo}/luogo", json=dati, headers=intestazione)


def test_luogo_del_gruppo(orologio):
    id_gruppo, persone = nuovo_gruppo("luogo", 3)
    capo, capo_h = persone[0]
    gruppo = leggi_gruppi(capo_h)[0]
    assert [gruppo["luogo"], gruppo["prezzo_luogo"], gruppo["luogo_gia_cambiato"]] == ["", 0, False]
    assert codice_di(scegli_luogo(id_gruppo, persone[1][1], "lofi", 0)) == "solo_amministratori"
    assert codice_di(scegli_luogo(id_gruppo, capo_h, "luna", 0)) == "luogo_sconosciuto"

    # la prima scelta è gratis e non conta come cambio del mese
    risposta = scegli_luogo(id_gruppo, capo_h, "lofi", 0).json()
    assert [risposta["gruppo"]["luogo"], risposta["gruppo"]["prezzo_luogo"], risposta["monete"]] == ["lofi", 500, 0]
    assert codice_di(scegli_luogo(id_gruppo, capo_h, "lofi", 500)) == "stesso_luogo"
    regala_monete(capo, 499)
    assert codice_di(scegli_luogo(id_gruppo, capo_h, "colosseo", 500)) == "monete_insufficienti"
    # chi ha visto "gratis" un attimo prima non deve trovarsi a pagare
    regala_monete(capo, 1200)
    assert codice_di(scegli_luogo(id_gruppo, capo_h, "colosseo", 0)) == "prezzo_cambiato"
    assert leggi_utente(capo["id"])["monete"] == 1200

    risposta = scegli_luogo(id_gruppo, capo_h, "colosseo", 500).json()
    assert [risposta["gruppo"]["luogo"], risposta["monete"]] == ["colosseo", 700]
    assert risposta["gruppo"]["luogo_gia_cambiato"]
    assert codice_di(scegli_luogo(id_gruppo, capo_h, "parigi", 500)) == "luogo_gia_cambiato"
    assert leggi_utente(capo["id"])["monete"] == 700

    # il 31 gennaio alle 23:30 per il creatore è ancora gennaio, anche se in UTC è già febbraio
    punta(orologio, "2026-01-31 23:30", NEW_YORK)
    assert codice_di(scegli_luogo(id_gruppo, capo_h, "parigi", 500)) == "luogo_gia_cambiato"
    punta(orologio, "2026-02-01 00:10", NEW_YORK)
    risposta = scegli_luogo(id_gruppo, capo_h, "parigi", 500).json()
    assert [risposta["gruppo"]["luogo"], risposta["monete"]] == ["parigi", 200]
    # tornare in un fuso dove è ancora gennaio non regala un altro cambio
    regala_monete(capo, 500)
    cambia_fuso(capo_h, LOS_ANGELES)
    assert codice_di(scegli_luogo(id_gruppo, capo_h, "spagna", 500)) == "luogo_gia_cambiato"


def test_foto_del_gruppo():
    id_gruppo, persone = nuovo_gruppo("foto", 2)
    capo_h = persone[0][1]
    _, estraneo_h = nuovo_utente("fotoestraneo")
    indirizzo = f"/api/gruppi/{id_gruppo}"
    assert client.get(indirizzo + "/foto", headers=capo_h).status_code == 404

    immagine = una_foto("blue")
    prima = client.patch(indirizzo, json={"foto": immagine}, headers=capo_h).json()["foto"]
    assert client.get(indirizzo + "/foto", headers=persone[1][1]).json() == {"immagine": immagine}
    assert client.get(indirizzo + "/foto", headers=estraneo_h).status_code == 404
    # ogni foto nuova cambia il codice, così il sito sa di doverla riscaricare
    seconda = client.patch(indirizzo, json={"foto": immagine}, headers=capo_h).json()["foto"]
    assert prima != seconda
    assert client.patch(indirizzo, json={"nome": "Foto Club"}, headers=capo_h).json()["foto"] == seconda

    svg = "data:image/svg+xml;base64,PHN2Zz4="
    assert codice_di(client.patch(indirizzo, json={"foto": svg}, headers=capo_h)) == "immagine_non_valida"
    assert client.patch(indirizzo, json={"foto": ""}, headers=capo_h).json()["foto"] == ""
    assert client.get(indirizzo + "/foto", headers=capo_h).status_code == 404


def test_streak_di_gruppo_solo_nella_stanza_del_gruppo(orologio):
    id_gruppo, persone = nuovo_gruppo("streakgruppo", 4)
    capo_h = persone[0][1]

    # stesse persone in una chiamata libera: cresce la streak fra amici, non quella del gruppo
    studiano_insieme(orologio, persone, "LIBERA", None)
    assert leggi_gruppi(capo_h)[0]["streak"] == 0
    assert len(leggi_progressi(capo_h)["streak_amici"]) == 3

    studiano_insieme(orologio, persone, "GRUPPO", id_gruppo)
    gruppo = leggi_gruppi(capo_h)[0]
    assert gruppo["streak"] == 1
    assert gruppo["fatta_oggi"] is True
    # una seconda sessione lo stesso giorno non conta
    studiano_insieme(orologio, persone, "GRUPPO2", id_gruppo)
    assert leggi_gruppi(capo_h)[0]["streak"] == 1

    orologio.avanti(giorni=2)
    assert leggi_gruppi(capo_h)[0]["fatta_oggi"] is False
    studiano_insieme(orologio, persone, "GRUPPO3", id_gruppo)
    gruppo = leggi_gruppi(capo_h)[0]
    assert [gruppo["streak"], gruppo["settimana"]["fatti"]] == [3, 2]
    # la mascotte del gruppo segue la streak del gruppo
    assert gruppo["umore_mascotte"] == progressi.mascotte(3)

    # la settimana dopo manca un giorno: il gruppo ha i suoi 4 salva-streak
    orologio.avanti(giorni=5)
    gruppo = leggi_gruppi(capo_h)[0]
    assert [gruppo["streak"], gruppo["settimana"]["salva_streak"]] == [8, 3]
    # poi una settimana vuota li finisce. La seguente chiude il primo febbraio e usa quelli nuovi, la terza la rompe
    orologio.avanti(giorni=7)
    assert leggi_gruppi(capo_h)[0]["settimana"]["salva_streak"] == 0
    orologio.avanti(giorni=7)
    assert leggi_gruppi(capo_h)[0]["settimana"]["salva_streak"] == 1
    orologio.avanti(giorni=7)
    gruppo = leggi_gruppi(capo_h)[0]
    assert [gruppo["streak"], gruppo["umore_mascotte"]["umore"]] == [0, "assonnato"]
    studiano_insieme(orologio, persone, "GRUPPO4", id_gruppo)
    assert leggi_gruppi(capo_h)[0]["streak"] == 1


def test_obiettivo_del_gruppo_lo_decidono_gli_amministratori(orologio):
    id_gruppo, persone = nuovo_gruppo("obiettivogruppo", 3)
    capo_h = persone[0][1]
    indirizzo = f"/api/gruppi/{id_gruppo}"
    cambio = client.patch(indirizzo, json={"giorni_settimana": 4}, headers=persone[1][1])
    assert codice_di(cambio) == "solo_amministratori"
    # il gruppo non ha ancora studiato: vale subito
    gruppo = client.patch(indirizzo, json={"giorni_settimana": 4}, headers=capo_h).json()
    assert gruppo["settimana"]["obiettivo"] == 4
    studiano_insieme(orologio, persone, "OBGRUPPO", id_gruppo)
    settimana = client.patch(indirizzo, json={"giorni_settimana": 2}, headers=capo_h).json()["settimana"]
    assert [settimana["obiettivo"], settimana["obiettivo_prossimo"]] == [4, 2]
    assert client.patch(indirizzo, json={"giorni_settimana": 1}, headers=capo_h).status_code == 422
    assert client.post("/api/gruppi", json={"nome": "Uno", "giorni_settimana": 1}, headers=capo_h).status_code == 422
    # si può scegliere anche creando il gruppo
    creato = client.post("/api/gruppi", json={"nome": "Noi", "giorni_settimana": 2}, headers=capo_h).json()
    assert creato["settimana"]["obiettivo"] == 2


def test_quante_persone_servono_per_la_streak_di_gruppo(orologio):
    # (persone del gruppo, quante studiano, la streak cresce)
    casi = [(3, 1, False), (3, 2, True), (5, 2, False), (5, 3, True), (6, 3, True)]
    for quanti, studiano, cresce in casi:
        id_gruppo, persone = nuovo_gruppo(f"presenti{quanti}x{studiano}x", quanti)
        ospite = nuovo_utente(f"ospite{quanti}x{studiano}")
        # l'ospite è nella stanza ma non nel gruppo: non deve contare
        studiano_insieme(orologio, persone[:studiano] + [ospite], f"C{quanti}{studiano}", id_gruppo)
        assert (leggi_gruppi(persone[0][1])[0]["streak"] == 1) is cresce, (quanti, studiano)


def test_gruppo_sotto_le_tre_persone_o_cancellato(orologio):
    id_gruppo, persone = nuovo_gruppo("pochi", 3)
    client.post(f"/api/gruppi/{id_gruppo}/esci", headers=persone[2][1])
    studiano_insieme(orologio, persone[:2], "POCHI", id_gruppo)
    assert leggi_gruppi(persone[0][1])[0]["streak"] == 0
    # se il gruppo non c'è più, bonus e streak fra amici restano
    client.delete(f"/api/gruppi/{id_gruppo}", headers=persone[0][1])
    studiano_insieme(orologio, persone[:2], "POCHI2", id_gruppo)
    assert leggi_progressi(persone[0][1])["streak_amici"][0]["streak"] == 1


# --- Negozio e pesca ---


def pescate_a_vuoto(utente: dict, quante: int) -> None:
    """Fa finta che la persona abbia già pescato tante volte senza trovare un raro."""
    with Database() as db:
        db.esegui("UPDATE utenti SET pescate_senza_raro = ? WHERE id = ?", (quante, utente["id"]))


def oggetti_da_pescare() -> list[dict]:
    """Tutto il catalogo tranne gli oggetti gratis e quelli di compleanno."""
    trovati = []
    for rarita in negozio.RARITA:
        trovati = trovati + negozio.oggetti_da_pescare(rarita)
    return trovati


@pytest.fixture
def con_segreti(monkeypatch):
    """Il catalogo di adesso più due segreti e, al posto dei regali di compleanno veri, due di prova."""
    catalogo = []
    for oggetto in CATALOGO:
        if oggetto["rarita"] != "compleanno":
            catalogo.append(oggetto)
    for rarita in ["segreto", "compleanno"]:
        for numero in range(2):
            nuovo = {"id": f"{rarita}{numero}", "nome": "New", "posto": "testa"}
            nuovo["rarita"] = rarita
            nuovo["prezzo"] = None
            nuovo["gratis"] = False
            catalogo.append(nuovo)
    monkeypatch.setattr(utenti, "CATALOGO", catalogo)
    monkeypatch.setattr(negozio, "CATALOGO", catalogo)


def tutti_gli_id() -> list[str]:
    identificativi = []
    for oggetto in CATALOGO:
        identificativi.append(oggetto["id"])
    return identificativi


def test_catalogo_coerente():
    prezzi = {"comune": 300, "non_comune": 600, "raro": 1200, "epico": 2000, "leggendario": 3000}
    posti = ["testa", "viso", "corpo", "mano", "schiena", "banner"]
    for oggetto in CATALOGO:
        voci = set(oggetto) - {"anche_sid"}
        if oggetto["rarita"] == "premio":
            assert voci == {"id", "nome", "posto", "rarita", "prezzo", "gratis", "giorni"}
            assert oggetto["posto"] in ["stile", "fiamma", "effetto"]
            assert oggetto["prezzo"] is None and not oggetto["gratis"]
            continue
        assert voci == {"id", "nome", "posto", "rarita", "prezzo", "gratis"}
        assert oggetto["posto"] in posti
        if oggetto["gratis"]:
            assert oggetto["rarita"] == "comune"
            assert oggetto["prezzo"] == 0
        elif oggetto["prezzo"] is None:
            # non in vendita: si trova soltanto
            assert oggetto["rarita"] in negozio.RARITA + ["compleanno"]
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
    regala_monete(utente, 1000)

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
    regala_monete(utente, 299)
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


def test_pescata_pagata():
    utente, intestazione = nuovo_utente("pesca_pagata")
    regala_monete(utente, negozio.PREZZO_PESCATA)

    stato = client.get("/api/pesca", headers=intestazione).json()
    assert stato["prezzo"] == negozio.PREZZO_PESCATA
    assert list(stato["probabilita"]) == ["monete"] + negozio.RARITA
    assert stato["gratis_disponibile"] is False  # oggi non ha ancora studiato
    assert stato["mancano_alla_garanzia"] == 10

    risposta = client.post("/api/pesca", json={"gratis": False}, headers=intestazione)
    assert risposta.status_code == 200
    pescata = risposta.json()
    # il conto era a zero dopo il pagamento: resta solo quello che è uscito
    assert pescata["saldo"] == pescata["monete"]
    assert pescata["doppione"] is False

    negozio_dopo = client.get("/api/negozio", headers=intestazione).json()
    assert negozio_dopo["monete"] == pescata["saldo"]
    if pescata["tipo"] == "oggetto":
        assert pescata["oggetto"]["id"] in negozio_dopo["posseduti"]
        assert pescata["oggetto"]["rarita"] == pescata["rarita"]
    else:
        assert pescata["rarita"] is None
        assert pescata["monete"] in negozio.MONETE_PESCATE


def test_pesca_senza_monete():
    utente, intestazione = nuovo_utente("pesca_senza_monete")
    regala_monete(utente, negozio.PREZZO_PESCATA - 1)
    pescate_a_vuoto(utente, 9)
    risposta = client.post("/api/pesca", json={"gratis": False}, headers=intestazione)
    assert risposta.status_code == 409
    assert risposta.json()["detail"]["codice"] == "monete_insufficienti"

    # non è cambiato niente, nemmeno il conto verso la garanzia
    assert client.get("/api/negozio", headers=intestazione).json()["monete"] == negozio.PREZZO_PESCATA - 1
    assert client.get("/api/pesca", headers=intestazione).json()["mancano_alla_garanzia"] == 1


def test_pescata_gratis_una_al_giorno_dopo_aver_studiato(orologio):
    utente, intestazione = nuovo_utente("pesca_gratis")

    # prima di studiare non c'è
    risposta = client.post("/api/pesca", json={"gratis": True}, headers=intestazione)
    assert risposta.status_code == 409
    assert risposta.json()["detail"]["codice"] == "pescata_gratis_usata"

    studia(orologio, intestazione, 15)
    monete_prima = client.get("/api/negozio", headers=intestazione).json()["monete"]
    assert client.get("/api/pesca", headers=intestazione).json()["gratis_disponibile"] is True

    risposta = client.post("/api/pesca", json={"gratis": True}, headers=intestazione)
    assert risposta.status_code == 200
    # non toglie niente: il saldo può solo salire, se sono uscite monete
    saldo = monete_prima + risposta.json()["monete"]
    assert risposta.json()["saldo"] == saldo

    # la seconda viene rifiutata, anche studiando ancora nello stesso giorno
    studia(orologio, intestazione, 15)
    assert client.get("/api/pesca", headers=intestazione).json()["gratis_disponibile"] is False
    risposta = client.post("/api/pesca", json={"gratis": True}, headers=intestazione)
    assert risposta.status_code == 409

    # il giorno dopo torna, ma solo dopo aver studiato
    orologio.avanti(giorni=1)
    assert client.get("/api/pesca", headers=intestazione).json()["gratis_disponibile"] is False
    studia(orologio, intestazione, 15)
    assert client.post("/api/pesca", json={"gratis": True}, headers=intestazione).status_code == 200


def test_decima_pescata_garantita():
    utente, intestazione = nuovo_utente("pesca_garanzia")
    regala_monete(utente, negozio.PREZZO_PESCATA)
    pescate_a_vuoto(utente, 9)
    assert client.get("/api/pesca", headers=intestazione).json()["mancano_alla_garanzia"] == 1

    pescata = client.post("/api/pesca", json={"gratis": False}, headers=intestazione).json()
    assert negozio.almeno(pescata["rarita"], "raro")
    assert pescata["mancano_alla_garanzia"] == 10
    assert client.get("/api/pesca", headers=intestazione).json()["mancano_alla_garanzia"] == 10


def test_doppione_restituisce_monete():
    utente, intestazione = nuovo_utente("pesca_doppione")
    with Database() as db:
        for oggetto in oggetti_da_pescare():
            negozio.dai_oggetto(db, utente["id"], oggetto["id"])
    regala_monete(utente, negozio.PREZZO_PESCATA)
    # con la garanzia esce di sicuro un oggetto, e questa persona li ha già tutti
    pescate_a_vuoto(utente, 9)

    pescata = client.post("/api/pesca", json={"gratis": False}, headers=intestazione).json()
    assert pescata["doppione"] is True
    assert pescata["monete"] == negozio.MONETE_DOPPIONE[pescata["rarita"]]
    assert pescata["saldo"] == pescata["monete"]
    # anche un doppione raro fa ripartire il conto
    assert pescata["mancano_alla_garanzia"] == 10


def controlla_frequenze(dichiarate: dict, carte: list[dict]) -> None:
    """Le frequenze vere devono essere quelle mostrate dal sito."""
    usciti = Counter()
    for carta in carte:
        if carta["tipo"] == "monete":
            usciti["monete"] += 1
        else:
            usciti[carta["rarita"]] += 1
    for voce in dichiarate:
        misurata = usciti[voce] / len(carte) * 100
        print(voce, "dichiarata", dichiarate[voce], "misurata", round(misurata, 3))
        # quattro volte lo scarto normale di tante estrazioni: per caso si supera una volta su 16.000
        scarto = (dichiarate[voce] * (100 - dichiarate[voce]) / len(carte)) ** 0.5
        assert abs(misurata - dichiarate[voce]) <= scarto * 4


def test_probabilita_dichiarate(con_segreti):
    assert sum(negozio.MONETE_PESCATE.values()) == 100
    sorte = random.Random(2026)
    pescate = []
    usciti = set()
    for _ in range(100_000):
        # il conto resta sempre a zero, quindi la garanzia non scatta mai
        pescata = negozio.estrai_pescata(sorte, 0, [])
        pescate.append(pescata)
        if pescata["tipo"] == "oggetto":
            usciti.add(pescata["oggetto"]["id"])
    controlla_frequenze(negozio.PROBABILITA, pescate)

    # escono tutti gli oggetti da pescare, e mai uno gratis o di compleanno
    attesi = set()
    for oggetto in oggetti_da_pescare():
        attesi.add(oggetto["id"])
    assert usciti == attesi
    assert "segreto1" in usciti


@pytest.mark.parametrize("pacchetto", negozio.PACCHETTI)
def test_probabilita_dei_pacchetti(con_segreti, pacchetto):
    assert round(sum(pacchetto["probabilita"].values()), 6) == 100
    assert list(pacchetto["probabilita"]) == ["monete"] + negozio.RARITA
    sorte = random.Random(2026)
    if pacchetto["si_sceglie"]:
        for _ in range(500):
            usciti = negozio.estrai_scelta(sorte, pacchetto)
            assert len(set(usciti)) == pacchetto["quanti"]
        return

    prime = []
    monete_tornate = 0
    tutti = []
    for oggetto in negozio.CATALOGO:
        tutti.append(oggetto["id"])
    quanti = 20_000
    for _ in range(quanti):
        carte = negozio.estrai_pacchetto(sorte, pacchetto, tutti)
        assert len(carte) == pacchetto["quanti"]
        for carta in carte:
            monete_tornate = monete_tornate + carta["monete"]
        if pacchetto["garantito"] is not None:
            migliori = 0
            for carta in carte:
                if negozio.almeno(carta["rarita"], pacchetto["garantito"]):
                    migliori = migliori + 1
            assert migliori >= 1
        # l'ultima può essere quella garantita, che ha altre probabilità
        prime = prime + carte[:1]
    controlla_frequenze(pacchetto["probabilita"], prime)
    # anche chi ha già tutto riceve meno di quello che spende
    if pacchetto["prezzo"] is not None:
        print(pacchetto["tipo"], "costa", pacchetto["prezzo"], "tornano", round(monete_tornate / quanti))
        assert monete_tornate / quanti < pacchetto["prezzo"] * 0.7


def test_una_rarita_senza_oggetti_non_si_promette(monkeypatch):
    for pacchetto in negozio.schede_pacchetti():
        assert pacchetto["probabilita"]["segreto"] > 0
    # senza segreti nel catalogo valgono zero, e gli altri si rifanno su cento
    senza_segreti = []
    for oggetto in CATALOGO:
        if oggetto["rarita"] != "segreto":
            senza_segreti.append(oggetto)
    monkeypatch.setattr(negozio, "CATALOGO", senza_segreti)
    for pacchetto in negozio.schede_pacchetti():
        assert abs(sum(pacchetto["probabilita"].values()) - 100) < 0.05
        assert pacchetto["probabilita"]["segreto"] == 0
    garantita = negozio.pesi_possibili(negozio.PROBABILITA, "raro")
    assert [garantita["monete"], garantita["comune"], garantita["non_comune"]] == [0, 0, 0]
    assert abs(sum(garantita.values()) - 100) < 0.05


def test_il_doppione_nello_stesso_pacchetto(monkeypatch):
    uno = negozio.oggetti_da_pescare("raro")[0]
    monkeypatch.setattr(negozio, "CATALOGO", [uno])
    carte = negozio.estrai_pacchetto(random.Random(1), negozio.trova_pacchetto("raro"), [])
    doppioni = []
    for carta in carte:
        doppioni.append([carta["doppione"], carta["monete"]])
    resa = negozio.MONETE_DOPPIONE["raro"]
    assert doppioni == [[False, 0], [True, resa], [True, resa]]


def leggi_pacchetti(intestazione: dict) -> dict:
    return client.get("/api/pacchetti", headers=intestazione).json()


def pacchetti_fissi(monkeypatch) -> None:
    """Prezzi che non cambiano con quelli del gioco, e dentro mai un pacchetto "scelta"."""
    prezzi = {"piccolo": 400, "grande": 900, "raro": 1200, "missione": None, "scelta": None}
    for pacchetto in negozio.PACCHETTI:
        monkeypatch.setitem(pacchetto, "prezzo", prezzi[pacchetto["tipo"]])
        monkeypatch.setitem(pacchetto, "probabilita_scelta", 0)
    missioni = {2: "missione", 5: "scelta", 10: "missione"}
    monkeypatch.setattr(negozio, "MISSIONI", missioni)


def test_compra_un_pacchetto(monkeypatch):
    pacchetti_fissi(monkeypatch)
    utente, intestazione = nuovo_utente("pacchetto")
    regala_monete(utente, 899)
    stato = leggi_pacchetti(intestazione)
    in_vendita = {}
    for pacchetto in stato["pacchetti"]:
        in_vendita[pacchetto["tipo"]] = pacchetto["prezzo"]
    assert in_vendita == {"piccolo": 400, "grande": 900, "raro": 1200, "missione": None, "scelta": None}
    assert [stato["monete"], stato["ore"], stato["da_scegliere"]] == [899, 0, []]

    casi = [("grande", "monete_insufficienti"), ("missione", "non_in_vendita"), ("scelta", "non_in_vendita")]
    casi.append(("gigante", "pacchetto_sconosciuto"))
    for tipo, atteso in casi:
        assert codice_di(client.post(f"/api/pacchetti/{tipo}/compra", headers=intestazione)) == atteso
    assert leggi_utente(utente["id"])["monete"] == 899

    apertura = client.post("/api/pacchetti/piccolo/compra", headers=intestazione).json()
    assert [apertura["tipo"], len(apertura["pescate"]), apertura["da_scegliere"]] == ["piccolo", 3, None]
    saldo = 499
    posseduti = client.get("/api/negozio", headers=intestazione).json()["posseduti"]
    for carta in apertura["pescate"]:
        saldo = saldo + carta["monete"]
        if carta["tipo"] == "oggetto":
            assert carta["oggetto"]["id"] in posseduti
    assert apertura["saldo"] == saldo == leggi_utente(utente["id"])["monete"]


def ha_studiato_ore(utente: dict, ore: float) -> None:
    """Un giorno al mese, tre ore al giorno: di più non si contano."""
    secondi = int(ore * 3600)
    mese = 1
    with Database() as db:
        db.esegui("DELETE FROM giorni WHERE id_utente = ?", (utente["id"],))
        while secondi > 0:
            db.esegui(
                "INSERT INTO giorni (id_utente, giorno, secondi) VALUES (?, ?, ?)",
                (utente["id"], f"20{mese:02}-01-01", min(secondi, 3 * 3600)),
            )
            secondi = secondi - 3 * 3600
            mese = mese + 1


def test_missioni(monkeypatch):
    pacchetti_fissi(monkeypatch)
    utente, intestazione = nuovo_utente("missioni")
    ha_studiato_ore(utente, 1.99)
    stato = leggi_pacchetti(intestazione)
    assert stato["ore"] == 1.9  # mai 2.0 se la missione non è ancora finita
    assert stato["missioni"][0] == {"ore": 2, "tipo": "missione", "fatta": False, "aperta": False}
    assert codice_di(client.post("/api/missioni/2/apri", headers=intestazione)) == "missione_da_finire"
    assert codice_di(client.post("/api/missioni/3/apri", headers=intestazione)) == "missione_sconosciuta"

    ha_studiato_ore(utente, 5)
    apertura = client.post("/api/missioni/2/apri", headers=intestazione).json()
    assert [apertura["tipo"], len(apertura["pescate"])] == ["missione", 4]
    assert codice_di(client.post("/api/missioni/2/apri", headers=intestazione)) == "missione_gia_aperta"
    fatte = []
    for missione in leggi_pacchetti(intestazione)["missioni"]:
        if missione["fatta"]:
            fatte.append([missione["ore"], missione["aperta"]])
    assert fatte == [[2, True], [5, False]]

    # chi lascia acceso tutto il giorno non finisce prima le missioni
    with Database() as db:
        db.esegui("UPDATE giorni SET secondi = 86400 WHERE id_utente = ? AND giorno = '2001-01-01'", (utente["id"],))
    assert leggi_pacchetti(intestazione)["ore"] == 5


def test_scegliere_un_oggetto_tra_quelli_usciti(monkeypatch):
    pacchetti_fissi(monkeypatch)
    utente, intestazione = nuovo_utente("scelta")
    _, estraneo_h = nuovo_utente("sceltaestraneo")
    ha_studiato_ore(utente, 5)
    apertura = client.post("/api/missioni/5/apri", headers=intestazione).json()
    scelta = apertura["da_scegliere"]
    assert [apertura["tipo"], apertura["pescate"], len(scelta["oggetti"])] == ["scelta", [], 3]
    # se chiude la pagina la ritrova uguale
    assert leggi_pacchetti(intestazione)["da_scegliere"] == [scelta]

    indirizzo = f"/api/scelte/{scelta['id']}"
    preso = scelta["oggetti"][1]
    voglio = {"oggetto": preso["oggetto"]["id"]}
    altro = {"oggetto": "berretto"}
    assert codice_di(client.post(indirizzo, json=altro, headers=intestazione)) == "oggetto_sconosciuto"
    assert codice_di(client.post(indirizzo, json=voglio, headers=estraneo_h)) == "scelta_sconosciuta"
    carta = client.post(indirizzo, json=voglio, headers=intestazione).json()
    assert [carta["oggetto"], carta["doppione"], carta["saldo"]] == [preso["oggetto"], False, 0]
    posseduti = client.get("/api/negozio", headers=intestazione).json()["posseduti"]
    assert preso["oggetto"]["id"] in posseduti
    # ne resta uno solo
    assert codice_di(client.post(indirizzo, json=voglio, headers=intestazione)) == "scelta_sconosciuta"
    for altro in [scelta["oggetti"][0], scelta["oggetti"][2]]:
        assert altro["oggetto"]["id"] not in posseduti
    assert leggi_pacchetti(intestazione)["da_scegliere"] == []


def test_un_oggetto_non_in_vendita_non_si_compra(con_segreti):
    utente, intestazione = nuovo_utente("nonvendita")
    regala_monete(utente, 10_000)
    for id_oggetto in ["segreto0", "compleanno1"]:
        risposta = client.post("/api/negozio/compra", json={"id_oggetto": id_oggetto}, headers=intestazione)
        assert codice_di(risposta) == "non_in_vendita"
    assert leggi_utente(utente["id"])["monete"] == 10_000


def test_mai_dieci_pescate_senza_raro():
    """100.000 pescate con la garanzia, da parte di una persona che ha già tutto."""
    sorte = random.Random(2026)
    pescate = 100_000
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
        if negozio.almeno(pescata["rarita"], "raro"):
            alte += 1

    print("raro o meglio:", round(alte / pescate * 100, 2), "su 100")
    print("monete tornate in media:", round(monete_tornate / pescate, 1))
    # nove di fila capitano, dieci mai
    assert serie_piu_lunga == 9
    # la pesca non si ripaga da sola: anche chi ha già tutto riceve molto meno di quello che spende
    assert monete_tornate / pescate < negozio.PREZZO_PESCATA * 0.7


# --- Compleanno ---


def nato_il(nascita: str, nome: str) -> tuple[dict, dict]:
    risposta = iscrivi(nome + "@example.com", nascita).json()
    return risposta["utente"], {"Authorization": "Bearer " + risposta["token"]}


def test_compleanno_agli_amici_e_regalo(orologio, con_segreti):
    lia, lia_h = nato_il("2009-04-15", "lia")
    ugo, ugo_h = nuovo_utente("ugocompleanno")
    diventa_amici(lia, ugo)

    for momento, atteso in [("2026-04-14 23:59", False), ("2026-04-15 00:01", True), ("2026-04-16 00:01", False)]:
        punta(orologio, momento, NEW_YORK)
        amica = client.get("/api/amici", headers=ugo_h).json()[0]
        assert amica["compleanno_oggi"] is atteso, momento
        assert "nascita" not in amica  # la data e l'età non si dicono mai
        assert leggi_progressi(lia_h)["regalo_compleanno"] is atteso, momento
    assert codice_di(client.post("/api/compleanno", headers=lia_h)) == "niente_regalo"
    assert client.get("/api/amici", headers=lia_h).json()[0]["compleanno_oggi"] is False

    # un regalo all'anno, sempre diverso, finché ce ne sono
    avuti = set()
    for anno in [2026, 2027]:
        punta(orologio, f"{anno}-04-15 12:00", NEW_YORK)
        assert codice_di(client.post("/api/compleanno", headers=ugo_h)) == "niente_regalo"
        oggetto = client.post("/api/compleanno", headers=lia_h).json()["oggetto"]
        assert oggetto["rarita"] == "compleanno"
        assert oggetto["id"] in client.get("/api/negozio", headers=lia_h).json()["posseduti"]
        assert codice_di(client.post("/api/compleanno", headers=lia_h)) == "niente_regalo"
        assert leggi_progressi(lia_h)["regalo_compleanno"] is False
        avuti.add(oggetto["id"])
    assert avuti == {"compleanno0", "compleanno1"}
    punta(orologio, "2028-04-15 12:00", NEW_YORK)
    assert leggi_progressi(lia_h)["regalo_compleanno"] is False


def test_chi_e_nato_il_29_febbraio():
    utente = {"nascita": "2008-02-29"}
    assert utenti.e_compleanno(utente, date(2026, 2, 28)) is True
    assert utenti.e_compleanno(utente, date(2026, 3, 1)) is False
    assert utenti.e_compleanno(utente, date(2028, 2, 28)) is False
    assert utenti.e_compleanno(utente, date(2028, 2, 29)) is True
    assert utenti.e_compleanno({"nascita": "2008-02-28"}, date(2028, 2, 28)) is True


def test_regalo_aperto_piu_volte_insieme(orologio, con_segreti):
    utente, intestazione = nato_il("2009-04-15", "regaloinsieme")
    punta(orologio, "2026-04-15 12:00", NEW_YORK)
    chiamate = []
    for _ in range(8):
        chiamate.append((manda, ("POST", "/api/compleanno", intestazione)))
    assert conta_stati(tutte_insieme(chiamate)) == {200: 1, 409: 7}
    assert quanti_posseduti(utente["id"]) == 1


# --- Limiti ---
# Queste prove chiamano le funzioni di limiti.py direttamente, con richieste costruite qui.


def niente_rete(*valori, **opzioni):
    pytest.fail("le prove non devono andare in rete")


@pytest.fixture(autouse=True)
def limiti_puliti(monkeypatch):
    """Prima di ogni prova: AI accesa, nessuna chiave vera, conti a zero e rete chiusa."""
    monkeypatch.setattr(limiti, "SU_RENDER", False)
    monkeypatch.setattr(limiti, "SEGRETO_INDIRIZZI", "segreto-di-prova")
    monkeypatch.setenv("AI_ACCESA", "1")
    monkeypatch.setenv("TURNSTILE_SECRET", "")
    monkeypatch.setenv("CODICE_GIUDICI", "")
    monkeypatch.setenv("PROXYCHECK_KEY", "")
    monkeypatch.setenv("BREVO_API_KEY", "")
    monkeypatch.setattr(limiti.httpx2, "post", niente_rete)
    monkeypatch.setattr(limiti.httpx2, "get", niente_rete)
    with Database() as db:
        db.esegui("DELETE FROM uso_giornaliero")
        db.esegui("DELETE FROM prove_ospiti")
        db.esegui("DELETE FROM reti_controllate")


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
    assert limiti.leggi_segreto() != ""
    monkeypatch.setattr(limiti, "SU_RENDER", True)
    with pytest.raises(RuntimeError):
        limiti.leggi_segreto()


def codice_errore(funzione, *valori) -> str:
    """Chiama la funzione e restituisce il codice dell'errore che lancia, oppure "" se va tutto bene."""
    try:
        funzione(*valori)
    except HTTPException as lanciato:
        return lanciato.detail["codice"]
    return ""


class OraFissa:
    """Prende il posto di "adesso", che in limiti.py dà l'ora come testo."""

    def __init__(self, momento: str):
        self.momento = momento

    def adesso(self) -> str:
        return self.momento


def usati_oggi(chi: str, funzione: str) -> int:
    with Database() as db:
        riga = db.leggi_uno("SELECT usati FROM uso_giornaliero WHERE chi = ? AND funzione = ?", (chi, funzione))
    if riga is None:
        return 0
    return riga["usati"]


CASA = richiesta_da("198.51.100.1")
SAM = {"id": "sam", "giudice": 0}
ALEX = {"id": "alex", "giudice": 0}


def test_interruttore_letto_ogni_volta(monkeypatch):
    monkeypatch.setenv("AI_ACCESA", "0")
    assert codice_errore(limiti.controlla_limite, CASA, SAM, "domanda") == "ai_spenta"
    monkeypatch.delenv("AI_ACCESA")
    assert codice_errore(limiti.controlla_limite, CASA, SAM, "domanda") == "ai_spenta"
    monkeypatch.setenv("AI_ACCESA", "1")
    assert codice_errore(limiti.controlla_limite, CASA, SAM, "domanda") == ""


def test_tetto_della_persona():
    for _ in range(limiti.TETTI_PERSONA["consigliere"]):
        assert codice_errore(limiti.controlla_limite, CASA, SAM, "consigliere") == ""
    assert codice_errore(limiti.controlla_limite, CASA, SAM, "consigliere") == "limite_raggiunto"
    # le altre funzioni e le altre persone hanno i loro conti
    assert codice_errore(limiti.controlla_limite, CASA, SAM, "materiale") == ""
    assert codice_errore(limiti.controlla_limite, CASA, ALEX, "consigliere") == ""


def test_tetto_di_tutta_l_app(monkeypatch):
    monkeypatch.setattr(limiti, "TETTO_APP", 1)
    assert codice_errore(limiti.controlla_limite, CASA, SAM, "domanda") == ""
    assert codice_errore(limiti.controlla_limite, CASA, ALEX, "domanda") == "quota_finita"
    # Alex è stato fermato dal tetto dell'app: il suo conto personale non è cambiato
    assert usati_oggi("alex", "domanda") == 0


def test_richieste_insieme_non_superano_il_tetto():
    chiamate = []
    for _ in range(20):
        chiamate.append((codice_errore, (limiti.controlla_limite, CASA, SAM, "domanda")))
    codici = tutte_insieme(chiamate)
    assert codici.count("") == limiti.TETTI_PERSONA["domanda"]
    assert codici.count("limite_raggiunto") == 20 - limiti.TETTI_PERSONA["domanda"]
    assert usati_oggi("app", "tutte") == limiti.TETTI_PERSONA["domanda"]


def test_se_l_ai_fallisce_la_richiesta_non_conta():
    limiti.controlla_limite(CASA, SAM, "materiale")
    assert usati_oggi("sam", "materiale") == 1
    limiti.restituisci_prova(CASA, SAM, "materiale")
    assert usati_oggi("sam", "materiale") == 0
    assert usati_oggi("app", "tutte") == 0
    # un conto non può andare sotto zero
    limiti.restituisci_prova(CASA, SAM, "materiale")
    assert usati_oggi("sam", "materiale") == 0


def test_il_giorno_dopo_si_riparte():
    with Database() as db:
        db.esegui(
            "INSERT INTO uso_giornaliero (giorno, chi, funzione, usati) VALUES (?, ?, ?, ?)",
            ("2026-01-01", "sam", "consigliere", 99),
        )
    assert codice_errore(limiti.controlla_limite, CASA, SAM, "consigliere") == ""
    # la riga vecchia è stata cancellata, resta solo quella di oggi
    assert usati_oggi("sam", "consigliere") == 1


def test_domande_sugli_appunti_a_settimana(monkeypatch):
    # venerdì, poi domenica sera, poi lunedì mattina in UTC
    monkeypatch.setattr(limiti, "adesso", OraFissa("2027-01-15T12:00:00+00:00").adesso)
    for _ in range(3):
        assert codice_errore(limiti.controlla_limite, CASA, SAM, "domanda") == ""
    assert codice_errore(limiti.controlla_limite, CASA, SAM, "consigliere") == ""
    monkeypatch.setattr(limiti, "adesso", OraFissa("2027-01-17T23:59:00+00:00").adesso)
    assert codice_errore(limiti.controlla_limite, CASA, SAM, "domanda") == ""
    with pytest.raises(HTTPException) as fermato:
        limiti.controlla_limite(CASA, SAM, "domanda")
    # la persona deve capire che è una demo e quando si riparte
    assert "demo" in fermato.value.detail["messaggio"]
    assert "You get 4 questions about your notes a week" in fermato.value.detail["messaggio"]
    assert "Monday" in fermato.value.detail["messaggio"]
    # se l'AI fallisce la domanda torna disponibile, anche se le altre sono dei giorni prima
    limiti.restituisci_prova(CASA, SAM, "domanda")
    assert codice_errore(limiti.controlla_limite, CASA, SAM, "domanda") == ""
    # il consigliere invece riparte ogni giorno
    for _ in range(limiti.TETTI_PERSONA["consigliere"]):
        assert codice_errore(limiti.controlla_limite, CASA, SAM, "consigliere") == ""

    monkeypatch.setattr(limiti, "adesso", OraFissa("2027-01-18T00:01:00+00:00").adesso)
    assert codice_errore(limiti.controlla_limite, CASA, SAM, "domanda") == ""


def materiale_di_gruppo(utente: dict) -> str:
    """Un materiale nuovo nel gruppo "bio": il messaggio dell'errore, oppure un testo vuoto se è permesso."""
    try:
        limiti.controlla_limite(CASA, utente, "materiale", "bio")
    except HTTPException as fermato:
        return fermato.detail["messaggio"]
    return ""


def test_materiali_di_un_gruppo():
    a_testa = limiti.TETTI_PERSONA["materiale"]
    membri = []
    for numero in range(4):
        membri.append({"id": f"membro{numero}", "giudice": 0})
    # due membri usano tutti i loro e finiscono anche quelli del gruppo
    for membro in membri[:2]:
        for _ in range(a_testa):
            assert materiale_di_gruppo(membro) == ""
    assert usati_oggi("aula:bio", "materiale") == limiti.MATERIALI_AULA
    # il messaggio dice di chi è la quota finita
    assert "You get 4 new maps" in materiale_di_gruppo(membri[0])
    assert "This study room gets 8 new maps" in materiale_di_gruppo(membri[2])
    # chi è fermato dal gruppo non perde i suoi: li ha ancora per i documenti personali e per gli altri gruppi
    assert usati_oggi("membro2", "materiale") == 0
    assert codice_errore(limiti.controlla_limite, CASA, membri[2], "materiale") == ""
    assert codice_errore(limiti.controlla_limite, CASA, membri[2], "materiale", "chimica") == ""

    # un guasto dell'AI restituisce il posto a tutti e due
    limiti.restituisci_prova(CASA, membri[0], "materiale", "bio")
    assert usati_oggi("membro0", "materiale") == a_testa - 1
    assert usati_oggi("aula:bio", "materiale") == limiti.MATERIALI_AULA - 1
    assert materiale_di_gruppo(membri[3]) == ""

    # un giudice passa sempre, e se a lui l'AI si guasta il conto degli altri non cambia
    giudice = {"id": "giudicedigruppo", "giudice": 1}
    assert materiale_di_gruppo(giudice) == ""
    limiti.restituisci_prova(CASA, giudice, "materiale", "bio")
    assert usati_oggi("aula:bio", "materiale") == limiti.MATERIALI_AULA


def test_consigliere_diviso_per_rete():
    # cinque account della stessa casa: insieme hanno la quota di quattro persone
    a_testa = limiti.TETTI_PERSONA["consigliere"]
    codici = []
    for numero in range(5):
        for _ in range(a_testa):
            persona = {"id": f"casa{numero}", "giudice": 0}
            codici.append(codice_errore(limiti.controlla_limite, CASA, persona, "consigliere"))
    assert codici == [""] * 4 * a_testa + ["limite_raggiunto"] * a_testa
    # chi è stato fermato dalla rete non ha perso le sue domande: da un'altra rete le ha ancora
    altra_casa = richiesta_da("198.51.100.2")
    ultimo = {"id": "casa4", "giudice": 0}
    assert codice_errore(limiti.controlla_limite, altra_casa, ultimo, "consigliere") == ""
    # una risposta mai arrivata si restituisce anche alla rete
    limiti.restituisci_prova(CASA, {"id": "casa0", "giudice": 0}, "consigliere")
    assert codice_errore(limiti.controlla_limite, CASA, {"id": "casa0", "giudice": 0}, "consigliere") == ""
    # le altre funzioni non sono divise per rete
    assert codice_errore(limiti.controlla_limite, CASA, ultimo, "materiale") == ""


def test_consigliere_con_vpn(monkeypatch):
    monkeypatch.setenv("PROXYCHECK_KEY", "chiave-di-prova")
    monkeypatch.setattr(limiti, "chiedi_proxycheck", proxycheck_dice_vpn)
    assert codice_errore(limiti.controlla_limite, CASA, SAM, "consigliere") == "proxy"
    assert usati_oggi("sam", "consigliere") == 0
    # le funzioni che si contano solo per account non guardano la rete
    assert codice_errore(limiti.controlla_limite, CASA, SAM, "materiale") == ""


def test_i_giudici_non_hanno_limiti_personali(monkeypatch):
    monkeypatch.setenv("CODICE_GIUDICI", "codice-di-prova")
    iscrivi_da("203.0.113.50", "giudiceiscritto", "codice-di-prova")
    # questo si era iscritto senza codice e lo mette dopo
    tardi, tardi_h = nuovo_utente("giudicetardi")
    client.patch("/api/io", json={"codice_giudici": "indovino"}, headers=tardi_h)
    assert leggi_utente(tardi["id"])["giudice"] == 0
    client.patch("/api/io", json={"codice_giudici": "codice-di-prova"}, headers=tardi_h)
    giudici = [leggi_utente(tardi["id"])]
    with Database() as db:
        giudici.append(db.leggi_uno("SELECT * FROM utenti WHERE email = 'giudiceiscritto@example.com'"))
    for giudice in giudici:
        for funzione in ["domanda", "consigliere"]:
            for _ in range(limiti.TETTO_RETE_CONSIGLIERE + 1):
                assert codice_errore(limiti.controlla_limite, CASA, giudice, funzione) == ""
    # il tetto di tutta l'app invece vale anche per loro: la quota gratuita è quella
    monkeypatch.setattr(limiti, "TETTO_APP", 1)
    assert codice_errore(limiti.controlla_limite, CASA, giudici[0], "domanda") == "quota_finita"


def test_ospite_una_prova_per_funzione_per_rete():
    casa = richiesta_da("2001:db8:5:5::1")
    stessa_casa = richiesta_da("2001:db8:5:5::2")
    altra_casa = richiesta_da("2001:db8:5:6::1")
    assert codice_errore(limiti.controlla_ospite, casa, "quiz", "", "") == ""
    assert codice_errore(limiti.controlla_ospite, stessa_casa, "quiz", "", "") == "limite_raggiunto"
    assert codice_errore(limiti.controlla_ospite, stessa_casa, "mappa", "", "") == ""
    assert codice_errore(limiti.controlla_ospite, altra_casa, "quiz", "", "") == ""
    # un nome inventato non regala un'altra prova, e le pagine scansionate sono solo per chi ha un account
    assert codice_errore(limiti.controlla_ospite, casa, "quiz2", "", "") == "funzione_sconosciuta"
    assert codice_errore(limiti.controlla_ospite, casa, "pagina", "", "") == "funzione_sconosciuta"


def test_ospite_non_scavalca_il_limite_con_intestazioni_false(monkeypatch):
    monkeypatch.setattr(limiti, "SU_RENDER", True)
    monkeypatch.setenv("TURNSTILE_SECRET", "chiave-di-prova")
    monkeypatch.setattr(limiti, "chiedi_turnstile", turnstile_dice_si)
    prima = richiesta_da("10.0.0.1", {"CF-Connecting-IP": "203.0.113.7", "X-Forwarded-For": "1.1.1.1"})
    seconda = richiesta_da("10.0.0.2", {"CF-Connecting-IP": "203.0.113.7", "X-Forwarded-For": "2.2.2.2"})
    assert codice_errore(limiti.controlla_ospite, prima, "quiz", "gettone", "") == ""
    assert codice_errore(limiti.controlla_ospite, seconda, "quiz", "gettone", "") == "limite_raggiunto"


def test_ospiti_insieme_passa_uno_solo():
    chiamate = []
    for _ in range(20):
        chiamate.append((codice_errore, (limiti.controlla_ospite, CASA, "schema", "", "")))
    codici = tutte_insieme(chiamate)
    assert codici.count("") == 1
    assert codici.count("limite_raggiunto") == 19
    assert usati_oggi("ospiti", "tutte") == 1


def test_tetto_degli_ospiti_non_consuma_la_prova(monkeypatch):
    monkeypatch.setattr(limiti, "TETTO_OSPITI", 0)
    assert codice_errore(limiti.controlla_ospite, CASA, "quiz", "", "") == "quota_finita"
    # chi ha un account può ancora usare l'AI
    assert codice_errore(limiti.controlla_limite, CASA, SAM, "materiale") == ""
    # quando c'è di nuovo posto, la prova dell'ospite è ancora lì
    monkeypatch.setattr(limiti, "TETTO_OSPITI", 5)
    assert codice_errore(limiti.controlla_ospite, CASA, "quiz", "", "") == ""


def test_prova_restituita_all_ospite():
    limiti.controlla_ospite(CASA, "quiz", "", "")
    limiti.restituisci_prova(CASA, None, "quiz")
    assert usati_oggi("ospiti", "tutte") == 0
    assert codice_errore(limiti.controlla_ospite, CASA, "quiz", "", "") == ""


def test_dopo_30_giorni_la_rete_viene_dimenticata():
    limiti.controlla_ospite(CASA, "quiz", "", "")
    with Database() as db:
        righe = db.leggi_tutti("SELECT * FROM prove_ospiti")
        # nel database c'è l'impronta, mai l'indirizzo
        assert "198.51.100.1" not in str(righe)
        trentuno_giorni_fa = datetime.now(timezone.utc) - timedelta(days=31)
        db.esegui("UPDATE prove_ospiti SET quando = ?", (trentuno_giorni_fa.isoformat(timespec="seconds"),))
    # basta la richiesta di chiunque altro per cancellare le righe scadute
    limiti.controlla_limite(CASA, SAM, "domanda")
    with Database() as db:
        assert db.leggi_tutti("SELECT * FROM prove_ospiti") == []
    assert codice_errore(limiti.controlla_ospite, CASA, "quiz", "", "") == ""


def turnstile_dice_si(gettone, indirizzo, chiave) -> dict:
    return {"success": True, "error-codes": []}


def turnstile_dice_no(gettone, indirizzo, chiave) -> dict:
    return {"success": False, "error-codes": ["timeout-or-duplicate"]}


def servizio_guasto(*valori) -> dict:
    # un messaggio con dentro dei segreti, per controllare che non finisca nel registro
    raise httpx2.ConnectTimeout("https://servizio.example/198.51.100.1?key=chiave-di-prova")


def test_controllo_robot(monkeypatch, caplog):
    # senza chiave: in locale si salta, su Render si rifiuta
    assert codice_errore(limiti.controlla_ospite, CASA, "quiz", "", "") == ""
    monkeypatch.setattr(limiti, "SU_RENDER", True)
    assert codice_errore(limiti.controlla_ospite, richiesta_online("203.0.113.1"), "mappa", "", "") == "robot"
    monkeypatch.setattr(limiti, "SU_RENDER", False)

    monkeypatch.setenv("TURNSTILE_SECRET", "chiave-di-prova")
    # senza gettone non si chiama nemmeno Cloudflare (niente_rete farebbe fallire la prova)
    assert codice_errore(limiti.controlla_ospite, CASA, "mappa", "", "") == "robot"
    assert codice_errore(limiti.controlla_ospite, CASA, "mappa", None, None) == "robot"
    monkeypatch.setattr(limiti, "chiedi_turnstile", turnstile_dice_no)
    assert codice_errore(limiti.controlla_ospite, CASA, "mappa", "gettone", "") == "robot"
    monkeypatch.setattr(limiti, "chiedi_turnstile", servizio_guasto)
    assert codice_errore(limiti.controlla_ospite, CASA, "mappa", "gettone", "") == "robot"
    assert "ConnectTimeout" in caplog.text
    assert "chiave-di-prova" not in caplog.text
    assert "198.51.100.1" not in caplog.text
    # i rifiuti non hanno consumato la prova
    monkeypatch.setattr(limiti, "chiedi_turnstile", turnstile_dice_si)
    assert codice_errore(limiti.controlla_ospite, CASA, "mappa", "gettone", "") == ""


def test_codice_dei_giudici(monkeypatch):
    # se il codice non è impostato non lo indovina nessuno, nemmeno col testo vuoto
    assert not limiti.codice_giudici_giusto("")
    assert not limiti.codice_giudici_giusto(None)
    monkeypatch.setenv("CODICE_GIUDICI", "codice-di-prova")
    assert not limiti.codice_giudici_giusto("")
    assert not limiti.codice_giudici_giusto("sbagliato é")
    assert limiti.codice_giudici_giusto("codice-di-prova ")

    # il giudice ripete la stessa funzione quante volte vuole
    for _ in range(3):
        assert codice_errore(limiti.controlla_ospite, CASA, "quiz", "", "codice-di-prova") == ""
    assert usati_oggi("ospiti", "tutte") == 3
    # ma interruttore, robot e tetti valgono anche per lui
    monkeypatch.setattr(limiti, "TETTO_OSPITI", 3)
    assert codice_errore(limiti.controlla_ospite, CASA, "quiz", "", "codice-di-prova") == "quota_finita"
    monkeypatch.setenv("TURNSTILE_SECRET", "chiave-di-prova")
    assert codice_errore(limiti.controlla_ospite, CASA, "quiz", "", "codice-di-prova") == "robot"
    monkeypatch.setenv("AI_ACCESA", "0")
    assert codice_errore(limiti.controlla_ospite, CASA, "quiz", "", "codice-di-prova") == "ai_spenta"


def scheda_proxycheck(tipo_rete: str, trovati: list[str], sicurezza: int | None) -> dict:
    """La parte che ci serve di una risposta vera di proxycheck.io, con i nomi della loro documentazione."""
    campi = {"confidence": sicurezza}
    for nome in ["anonymous", "proxy", "vpn", "tor", "hosting", "scraper", "compromised"]:
        campi[nome] = nome in trovati
    return {"network": {"type": tipo_rete}, "detections": campi}


def test_quali_reti_sono_proxy():
    vpn = scheda_proxycheck("Hosting", ["anonymous", "vpn", "hosting"], 95)
    assert limiti.scheda_dice_proxy(vpn)
    assert limiti.scheda_dice_proxy(scheda_proxycheck("Residential", ["anonymous", "proxy"], 100))
    assert limiti.scheda_dice_proxy(scheda_proxycheck("Hosting", ["anonymous", "tor"], 100))

    # operatore mobile, rete di scuola filtrata, computer infetto a scuola, sospetto vecchio, casa normale
    assert not limiti.scheda_dice_proxy(scheda_proxycheck("Wireless", ["anonymous", "proxy"], 100))
    assert not limiti.scheda_dice_proxy(scheda_proxycheck("Hosting", ["hosting"], None))
    assert not limiti.scheda_dice_proxy(scheda_proxycheck("Business", ["scraper", "compromised"], 100))
    assert not limiti.scheda_dice_proxy(scheda_proxycheck("Business", ["anonymous", "proxy"], 60))
    assert not limiti.scheda_dice_proxy(scheda_proxycheck("Residential", [], None))

    assert limiti.scheda_dice_mobile(scheda_proxycheck("Wireless", [], None))
    assert not limiti.scheda_dice_mobile(scheda_proxycheck("Residential", [], None))


# gli indirizzi chiesti a proxycheck.io dalle funzioni finte qui sotto
INDIRIZZI_CHIESTI = []


def proxycheck_dice_vpn(indirizzo, chiave) -> dict:
    INDIRIZZI_CHIESTI.append(indirizzo)
    return {"status": "ok", indirizzo: scheda_proxycheck("Hosting", ["anonymous", "vpn"], 95)}


def proxycheck_ha_finito_la_quota(indirizzo, chiave) -> dict:
    return {"status": "denied", "message": "1,000 Free queries exhausted."}


def proxycheck_risponde_a_meta(indirizzo, chiave) -> dict:
    return {"status": "ok"}


def test_ospite_con_proxy(monkeypatch):
    INDIRIZZI_CHIESTI.clear()
    monkeypatch.setenv("PROXYCHECK_KEY", "chiave-di-prova")
    monkeypatch.setenv("CODICE_GIUDICI", "codice-di-prova")
    monkeypatch.setattr(limiti, "chiedi_proxycheck", proxycheck_dice_vpn)
    assert codice_errore(limiti.controlla_ospite, CASA, "quiz", "", "") == "proxy"
    # la seconda volta la risposta arriva dal database, dove c'è solo l'impronta
    assert codice_errore(limiti.controlla_ospite, CASA, "quiz", "", "") == "proxy"
    assert INDIRIZZI_CHIESTI == ["198.51.100.1"]
    with Database() as db:
        righe = db.leggi_tutti("SELECT * FROM reti_controllate")
        assert len(righe) == 1
        assert "198.51.100.1" not in str(righe)
    # il giudice passa anche con la VPN, e un proxy non consuma né la prova né i tetti
    assert usati_oggi("ospiti", "tutte") == 0
    assert codice_errore(limiti.controlla_ospite, CASA, "quiz", "", "codice-di-prova") == ""

    # passata l'ora la risposta vecchia sparisce e si chiede di nuovo
    due_ore_fa = datetime.now(timezone.utc) - timedelta(hours=2)
    with Database() as db:
        db.esegui("UPDATE reti_controllate SET quando = ?", (due_ore_fa.isoformat(timespec="seconds"),))
    assert codice_errore(limiti.controlla_ospite, CASA, "quiz", "", "") == "proxy"
    assert len(INDIRIZZI_CHIESTI) == 2


def test_se_proxycheck_non_va_si_passa(monkeypatch, caplog):
    monkeypatch.setenv("PROXYCHECK_KEY", "chiave-di-prova")
    monkeypatch.setattr(limiti, "chiedi_proxycheck", servizio_guasto)
    assert codice_errore(limiti.controlla_ospite, CASA, "quiz", "", "") == ""
    monkeypatch.setattr(limiti, "chiedi_proxycheck", proxycheck_ha_finito_la_quota)
    assert codice_errore(limiti.controlla_ospite, CASA, "mappa", "", "") == ""
    monkeypatch.setattr(limiti, "chiedi_proxycheck", proxycheck_risponde_a_meta)
    assert codice_errore(limiti.controlla_ospite, CASA, "schema", "", "") == ""

    # i guasti sono annotati, senza indirizzo e senza chiave
    assert "ConnectTimeout" in caplog.text
    assert "denied" in caplog.text
    assert "198.51.100.1" not in caplog.text
    assert "chiave-di-prova" not in caplog.text
    # un guasto non si ricorda: la prossima volta si riprova
    with Database() as db:
        assert db.leggi_tutti("SELECT * FROM reti_controllate") == []


def iscrivi_da(indirizzo: str, nome: str, codice_giudici: str = ""):
    """Un'iscrizione come arriva su Render, da questa rete."""
    dati = {
        "email": nome + "@example.com",
        "password": "una-password-lunga",
        "soprannome": "Sam",
        "nascita": "2009-01-15",
        "livello": "high_school",
        "anno": "junior",
        "codice_giudici": codice_giudici,
    }
    return client.post("/api/registrati", json=dati, headers={"CF-Connecting-IP": indirizzo})


def test_account_liberi_dalla_stessa_rete(monkeypatch):
    monkeypatch.setattr(limiti, "SU_RENDER", True)
    for numero in range(6):
        assert iscrivi_da("203.0.113.10", f"casa{numero}").status_code == 200


def test_iscrizione_con_vpn_rifiutata(monkeypatch):
    monkeypatch.setattr(limiti, "SU_RENDER", True)
    monkeypatch.setenv("PROXYCHECK_KEY", "chiave-di-prova")
    monkeypatch.setenv("CODICE_GIUDICI", "codice-di-prova")
    monkeypatch.setattr(limiti, "chiedi_proxycheck", proxycheck_dice_vpn)
    rifiutata = iscrivi_da("203.0.113.20", "vpn")
    assert rifiutata.status_code == 403
    assert rifiutata.json()["detail"]["codice"] == "proxy"
    assert iscrivi_da("203.0.113.20", "vpn", "codice-di-prova").status_code == 200
    # se proxycheck.io non risponde ci si iscrive lo stesso
    monkeypatch.setattr(limiti, "chiedi_proxycheck", servizio_guasto)
    assert iscrivi_da("203.0.113.21", "guasto").status_code == 200


def test_una_rete_non_crea_account_senza_fine(monkeypatch):
    monkeypatch.setattr(limiti, "SU_RENDER", True)
    monkeypatch.setattr(limiti, "ISCRIZIONI_PER_RETE", 3)
    monkeypatch.setenv("CODICE_GIUDICI", "codice-di-prova")
    for numero in range(3):
        assert iscrivi_da("203.0.113.30", f"scuola{numero}").status_code == 200
    rifiutata = iscrivi_da("203.0.113.30", "scuola3")
    assert rifiutata.status_code == 429
    assert rifiutata.json()["detail"]["codice"] == "troppe_iscrizioni"
    # le altre reti e i giudici entrano lo stesso
    assert iscrivi_da("203.0.113.31", "scuola3").status_code == 200
    assert iscrivi_da("203.0.113.30", "giudice3", "codice-di-prova").status_code == 200


def test_una_richiesta_enorme_non_riempie_la_memoria():
    enorme = "x" * (limiti.MASSIMO_CORPO + 1)
    risposta = client.post("/api/accedi", json={"email": enorme, "password": "no"})
    assert risposta.status_code == 413
    assert risposta.json()["detail"]["codice"] == "troppo_grande"
    # a pezzi, senza dire prima quanto è lunga
    pezzi = [b"x" * 100_000] * (limiti.MASSIMO_CORPO // 100_000 + 1)
    assert client.post("/api/accedi", content=iter(pezzi)).status_code == 413
    # il più grande che il sito può mandare davvero passa: qui si ferma solo perché non c'è un account
    pagina = {"immagine": "data:image/jpeg;base64," + "x" * 1_990_000}
    assert client.put("/api/documenti/uno/pagine/1", json=pagina).status_code == 401


# --- Richieste contemporanee ---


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


def test_consigliere_chiesto_insieme_da_tutta_la_casa():
    # 24 persone della stessa rete nello stesso istante: ne passano 20
    chiamate = []
    for numero in range(limiti.TETTO_RETE_CONSIGLIERE + 4):
        persona = {"id": f"insieme{numero}", "giudice": 0}
        chiamate.append((codice_errore, (limiti.controlla_limite, CASA, persona, "consigliere")))
    codici = tutte_insieme(chiamate)
    assert codici.count("") == limiti.TETTO_RETE_CONSIGLIERE
    assert codici.count("limite_raggiunto") == 4
    assert usati_oggi("app", "tutte") == limiti.TETTO_RETE_CONSIGLIERE


class OrologioLento(Orologio):
    """Un orologio finto che, se ha una pausa, ci mette un attimo a dire l'ora.

    Così le richieste contemporanee si accavallano di più: se manca una protezione la prova se ne accorge.
    """

    def __init__(self):
        super().__init__()
        self.pausa = 0

    def ora(self) -> datetime:
        time.sleep(random.random() * self.pausa)
        return self.adesso


PAUSA = 0.02  # secondi, al massimo


@pytest.fixture
def lento(monkeypatch):
    finto = OrologioLento()
    monkeypatch.setattr(progressi, "ora", finto.ora)
    return finto


def leggi_sessioni(id_utente: str) -> list[dict]:
    with Database() as db:
        return db.leggi_tutti("SELECT * FROM sessioni WHERE id_utente = ?", (id_utente,))


def test_battiti_insieme_non_contano_doppio(lento):
    utente, intestazione = nuovo_utente("battitiinsieme")
    id_sessione = inizia(intestazione)

    lento.pausa = PAUSA
    # cinque minuti, e ogni minuto otto battiti nello stesso istante
    for _ in range(5):
        lento.avanti(minuti=1)
        chiamate = []
        for _ in range(8):
            chiamate.append((manda, ("POST", f"/api/sessioni/{id_sessione}/battito", intestazione)))
        assert conta_stati(tutte_insieme(chiamate)) == {200: 8}

    sessione = leggi_sessioni(utente["id"])[0]
    assert sessione["secondi"] == 300
    assert sessione["monete"] == 5
    assert leggi_progressi(intestazione)["minuti_oggi"] == 5


def test_fine_chiamata_piu_volte_insieme_paga_una_volta(lento):
    utente, intestazione = nuovo_utente("fineinsieme")
    id_sessione = inizia(intestazione)
    batti(lento, intestazione, id_sessione, 15)

    lento.pausa = PAUSA
    chiamate = []
    for _ in range(8):
        dati = {"risposte_giuste": 5, "ha_spiegato": True}
        chiamate.append((manda, ("POST", f"/api/sessioni/{id_sessione}/fine", intestazione, dati)))
    risposte = tutte_insieme(chiamate)

    assert conta_stati(risposte) == {200: 8}
    # chi arriva dopo riceve lo stesso riepilogo del primo
    for risposta in risposte:
        assert risposta.json() == risposte[0].json()
    assert risposte[0].json()["monete"] == 15
    assert leggi_utente(utente["id"])["monete"] == 15


def test_battito_e_fine_insieme(lento):
    utente, intestazione = nuovo_utente("battitofine")
    id_sessione = inizia(intestazione)
    batti(lento, intestazione, id_sessione, 14)
    lento.avanti(minuti=1)

    lento.pausa = PAUSA
    chiamate = [
        (manda, ("POST", f"/api/sessioni/{id_sessione}/battito", intestazione)),
        (manda, ("POST", f"/api/sessioni/{id_sessione}/fine", intestazione, {})),
    ]
    battito, fine = tutte_insieme(chiamate)
    # se la fine arriva per prima il battito trova la sessione chiusa
    assert battito.status_code in [200, 409]
    assert fine.json()["minuti"] == 15
    assert leggi_utente(utente["id"])["monete"] == 15


def test_sessioni_aperte_insieme_ne_resta_una(lento):
    utente, intestazione = nuovo_utente("apreinsieme")
    # una sessione vecchia lasciata aperta: va pagata una volta sola
    batti(lento, intestazione, inizia(intestazione), 15)

    lento.pausa = PAUSA
    chiamate = []
    for _ in range(6):
        dati = {"modalita": "flow", "minuti_previsti": 30}
        chiamate.append((manda, ("POST", "/api/sessioni", intestazione, dati)))
    assert conta_stati(tutte_insieme(chiamate)) == {200: 6}

    aperte = 0
    for sessione in leggi_sessioni(utente["id"]):
        if sessione["stato"] == "aperta":
            aperte = aperte + 1
    assert aperte == 1
    assert leggi_utente(utente["id"])["monete"] == 15


def test_obiettivi_cambiati_insieme(lento):
    # otto cambi nello stesso istante: ne vale uno, e nessuno rovina gli altri dati
    utente, intestazione = nuovo_utente("obiettiviinsieme")
    lento.pausa = PAUSA
    chiamate = []
    for numero in range(8):
        dati = {"giorni_settimana": numero % 6 + 2}
        chiamate.append((manda, ("PATCH", "/api/streak", intestazione, dati)))
    assert conta_stati(tutte_insieme(chiamate)) == {200: 8}
    assert len(json.loads(leggi_utente(utente["id"])["obiettivi_giorni"])) == 1


def test_proposta_accettata_mentre_cambia(lento):
    # Gea accetta 5 nell'istante in cui Ivo la cambia in 7: non deve ritrovarsi con 7
    ivo, ivo_h = nuovo_utente("ivoinsieme")
    gea, gea_h = nuovo_utente("geainsieme")
    diventa_amici(ivo, gea)
    di_ivo = f"/api/amici/{gea['id']}/obiettivo"
    di_gea = f"/api/amici/{ivo['id']}/obiettivo"
    for _ in range(5):
        client.post(di_ivo, json={"giorni_settimana": 5}, headers=ivo_h)
        chiamate = [
            (manda, ("POST", di_ivo, ivo_h, {"giorni_settimana": 7})),
            (manda, ("POST", di_gea, gea_h, {"giorni_settimana": 5})),
        ]
        assert conta_stati(tutte_insieme(chiamate)) == {200: 2}
        scheda = client.get("/api/amici", headers=gea_h).json()[0]
        assert scheda["settimana_insieme"]["obiettivo"] in [3, 5]
        assert scheda["proposta"] is not None


def test_amicizie_incrociate_nello_stesso_istante():
    # la corsa dura pochissimo: si ripete con coppie nuove
    for numero in range(5):
        uno, uno_h = nuovo_utente(f"incrociouno{numero}")
        due, due_h = nuovo_utente(f"incrociodue{numero}")
        chiamate = [
            (manda, ("POST", "/api/amici", uno_h, {"codice_amico": due["codice_amico"]})),
            (manda, ("POST", "/api/amici", due_h, {"codice_amico": uno["codice_amico"]})),
        ]
        assert conta_stati(tutte_insieme(chiamate)) == {200: 2}
        # chiunque arrivi secondo trova la richiesta dell'altro: devono finire amici, con una riga sola
        assert len(client.get("/api/amici", headers=uno_h).json()) == 1
        assert len(client.get("/api/amici", headers=due_h).json()) == 1


def test_kudos_uguali_insieme_ne_resta_uno(lento):
    nina, nina_h = nuovo_utente("ninakudos")
    olga, olga_h = nuovo_utente("olgakudos")
    diventa_amici(nina, olga)
    studia(lento, nina_h, 15)
    id_sessione = leggi_sessioni(nina["id"])[0]["id"]

    lento.pausa = PAUSA
    chiamate = []
    for _ in range(8):
        chiamate.append((manda, ("POST", f"/api/attivita/{id_sessione}/kudos", olga_h)))
    assert conta_stati(tutte_insieme(chiamate)) == {200: 8}
    assert client.get("/api/attivita", headers=olga_h).json()[0]["kudos"] == 1


def test_gruppo_chiuso_piu_volte_insieme_senza_stalli(lento):
    # quattro amici nella stessa stanza, tutti amici tra loro
    persone = []
    for numero in range(4):
        persone.append(nuovo_utente(f"gruppo{numero}"))
    for primo in range(4):
        for secondo in range(primo + 1, 4):
            diventa_amici(persone[primo][0], persone[secondo][0])

    presenti = []
    sessioni = []
    for persona, intestazione in persone:
        presenti.append(persona["id"])
        sessioni.append(inizia(intestazione, stanza="GRUPPO"))
    for _ in range(15):
        lento.avanti(minuti=1)
        for numero in range(4):
            manda("POST", f"/api/sessioni/{sessioni[numero]}/battito", persone[numero][1])

    # la stanza finisce più volte nello stesso istante, con le persone in ordine opposto.
    # Se i blocchi seguissero quell'ordine, su PostgreSQL uno aspetterebbe l'altro per sempre
    al_contrario = presenti[::-1]
    lento.pausa = PAUSA
    chiamate = []
    for _ in range(4):
        chiamate.append((segna_studio, ("GRUPPO", presenti)))
        chiamate.append((segna_studio, ("GRUPPO", al_contrario)))
    for risultato in tutte_insieme(chiamate):
        assert not isinstance(risultato, Exception), repr(risultato)
    lento.pausa = 0

    for numero in range(4):
        intestazione = persone[numero][1]
        fine = manda("POST", f"/api/sessioni/{sessioni[numero]}/fine", intestazione, {}).json()
        assert fine["dettaglio_monete"]["gruppo"] == 1
        insieme = leggi_progressi(intestazione)["streak_amici"]
        assert len(insieme) == 3
        for amico in insieme:
            assert amico["streak"] == 1


def test_inviti_insieme_non_superano_i_posti():
    # due amministratori invitano ognuno i propri amici nello stesso istante: resta posto per tre
    id_gruppo, persone = nuovo_gruppo("postigruppo", 3)
    di_vice = f"/api/gruppi/{id_gruppo}/persone/{persone[1][0]['id']}"
    client.patch(di_vice, json={"amministratore": True}, headers=persone[0][1])
    chiamate = []
    for numero in range(8):
        amministratore, intestazione = persone[numero % 2]
        amico, _ = nuovo_utente(f"postinsieme{numero}")
        diventa_amici(amministratore, amico)
        dati = {"id_utente": amico["id"]}
        chiamate.append((manda, ("POST", f"/api/gruppi/{id_gruppo}/invita", intestazione, dati)))
    assert conta_stati(tutte_insieme(chiamate)) == {200: 3, 409: 5}
    assert len(leggi_gruppi(persone[0][1])[0]["persone"]) == 6


def test_luogo_scelto_insieme_da_due_amministratori():
    id_gruppo, persone = nuovo_gruppo("luogoinsieme", 3)
    di_vice = f"/api/gruppi/{id_gruppo}/persone/{persone[1][0]['id']}"
    client.patch(di_vice, json={"amministratore": True}, headers=persone[0][1])
    for persona, _ in persone[:2]:
        regala_monete(persona, 2000)
    luoghi = ["gaming", "lofi", "salotto", "colosseo", "parigi", "spagna"]

    # prima scelta: per uno è gratis, gli altri si fermano perché il prezzo non è più quello che hanno visto
    # poi un cambio: uno solo paga
    for prezzo, speso in [(0, 0), (500, 500)]:
        chiamate = []
        for numero in range(6):
            luogo = luoghi[(numero + prezzo) % 6]
            chiamate.append((scegli_luogo, (id_gruppo, persone[numero % 2][1], luogo, prezzo)))
        assert conta_stati(tutte_insieme(chiamate)) == {200: 1, 409: 5}
        insieme = leggi_utente(persone[0][0]["id"])["monete"] + leggi_utente(persone[1][0]["id"])["monete"]
        assert insieme == 4000 - speso


def test_tutti_escono_insieme():
    for giro in range(3):
        id_gruppo, persone = nuovo_gruppo(f"fuga{giro}x", 5)
        chiamate = []
        for numero in range(4):
            chiamate.append((manda, ("POST", f"/api/gruppi/{id_gruppo}/esci", persone[numero][1])))
        # il creatore cancella l'account mentre gli altri escono
        chiamate[0] = (manda, ("DELETE", "/api/io", persone[0][1]))
        assert conta_stati(tutte_insieme(chiamate)) == {200: 4}
        gruppo = leggi_gruppi(persone[4][1])[0]
        assert gruppo["mio_ruolo"] == "creatore"
        assert len(gruppo["persone"]) == 1


def test_gruppo_finito_in_due_stanze_insieme_conta_una_volta(lento):
    id_gruppo, persone = nuovo_gruppo("duestanze", 4)
    presenti = [[], []]
    sessioni = []
    for numero in range(4):
        persona, intestazione = persone[numero]
        stanza = numero % 2
        presenti[stanza].append(persona["id"])
        sessioni.append((inizia(intestazione, stanza=f"META{stanza}"), intestazione))
    for _ in range(15):
        lento.avanti(minuti=1)
        for id_sessione, intestazione in sessioni:
            manda("POST", f"/api/sessioni/{id_sessione}/battito", intestazione)

    lento.pausa = PAUSA
    chiamate = []
    for _ in range(3):
        for stanza in range(2):
            chiamate.append((segna_studio, (f"META{stanza}", presenti[stanza], id_gruppo)))
    for risultato in tutte_insieme(chiamate):
        assert not isinstance(risultato, Exception), repr(risultato)
    lento.pausa = 0
    gruppo = leggi_gruppi(persone[0][1])[0]
    assert gruppo["streak"] == 1
    assert len(gruppo["stanza_mese"]["oggetti"]) == 1


def test_venti_password_sbagliate_insieme():
    iscrivi("assalto@example.com")
    sbagliate = {"email": "assalto@example.com", "password": "indovino"}
    chiamate = []
    for _ in range(20):
        chiamate.append((manda, ("POST", "/api/accedi", {}, sbagliate)))
    stati = conta_stati(tutte_insieme(chiamate))
    # un 401 vuol dire che la password è stata davvero confrontata
    assert stati.get(401, 0) <= utenti.TENTATIVI_PER_PERSONA
    assert stati.get(401, 0) + stati.get(429, 0) == 20

    # le altre prove usano la stessa rete: si riparte da zero
    with Database() as db:
        db.esegui("DELETE FROM tentativi_accesso")


def quanti_posseduti(id_utente: str) -> int:
    with Database() as db:
        return len(db.leggi_tutti("SELECT id_oggetto FROM posseduti WHERE id_utente = ?", (id_utente,)))


def test_stesso_oggetto_comprato_piu_volte_insieme():
    utente, intestazione = nuovo_utente("compradoppio")
    oggetto = utenti.trova_oggetto("cappellino")
    # monete per tutti: gli altri clic vanno fermati perché l'oggetto è già suo, non perché mancano le monete
    regala_monete(utente, oggetto["prezzo"] * 8)

    chiamate = []
    for _ in range(8):
        chiamate.append((manda, ("POST", "/api/negozio/compra", intestazione, {"id_oggetto": "cappellino"})))
    assert conta_stati(tutte_insieme(chiamate)) == {200: 1, 409: 7}
    assert leggi_utente(utente["id"])["monete"] == oggetto["prezzo"] * 7
    assert quanti_posseduti(utente["id"]) == 1


def pescata_sempre_uguale(sorte, pescate_senza_raro: int, posseduti: list[str]) -> dict:
    """Al posto della sorte: esce sempre lo stesso cappellino e i doppioni non ridanno monete."""
    oggetto = utenti.trova_oggetto("cappellino")
    doppione = "cappellino" in posseduti
    return {"tipo": "oggetto", "rarita": "comune", "oggetto": oggetto, "doppione": doppione, "monete": 0}


def test_dieci_pescate_insieme_con_monete_per_tre(monkeypatch):
    monkeypatch.setattr(negozio, "estrai_pescata", pescata_sempre_uguale)
    utente, intestazione = nuovo_utente("pescadieci")
    regala_monete(utente, negozio.PREZZO_PESCATA * 3)

    chiamate = []
    for _ in range(10):
        chiamate.append((manda, ("POST", "/api/pesca", intestazione, {"gratis": False})))
    assert conta_stati(tutte_insieme(chiamate)) == {200: 3, 409: 7}
    dopo = leggi_utente(utente["id"])
    assert dopo["monete"] == 0
    # il conto verso la garanzia deve salire di tre: se due pescate si sovrappongono ne perde una
    assert dopo["pescate_senza_raro"] == 3
    assert quanti_posseduti(utente["id"]) == 1


def test_pescata_gratis_usata_piu_volte_insieme(lento, monkeypatch):
    monkeypatch.setattr(negozio, "estrai_pescata", pescata_sempre_uguale)
    utente, intestazione = nuovo_utente("pescagratis")
    assert studia(lento, intestazione, 15)["pescata_gratis"] is True

    lento.pausa = PAUSA
    chiamate = []
    for _ in range(8):
        chiamate.append((manda, ("POST", "/api/pesca", intestazione, {"gratis": True})))
    assert conta_stati(tutte_insieme(chiamate)) == {200: 1, 409: 7}
    assert leggi_utente(utente["id"])["pescate_senza_raro"] == 1


def test_missione_e_scelta_usate_piu_volte_insieme(monkeypatch):
    pacchetti_fissi(monkeypatch)
    utente, intestazione = nuovo_utente("missioneinsieme")
    ha_studiato_ore(utente, 5)
    chiamate = []
    for _ in range(8):
        chiamate.append((manda, ("POST", "/api/missioni/5/apri", intestazione)))
    assert conta_stati(tutte_insieme(chiamate)) == {200: 1, 409: 7}

    # nello stesso istante prova a tenerli tutti e tre
    [scelta] = leggi_pacchetti(intestazione)["da_scegliere"]
    chiamate = []
    for numero in range(6):
        voglio = {"oggetto": scelta["oggetti"][numero % 3]["oggetto"]["id"]}
        chiamate.append((manda, ("POST", f"/api/scelte/{scelta['id']}", intestazione, voglio)))
    assert conta_stati(tutte_insieme(chiamate)) == {200: 1, 404: 5}
    assert quanti_posseduti(utente["id"]) == 1


def test_pacchetti_comprati_insieme_con_monete_per_due(monkeypatch):
    # carte sempre uguali e senza valore: così il conto finale è sicuro
    def carte_uguali(sorte, pacchetto: dict, posseduti: list[str]) -> list[dict]:
        return [pescata_sempre_uguale(sorte, 0, posseduti)]

    pacchetti_fissi(monkeypatch)
    monkeypatch.setattr(negozio, "estrai_pacchetto", carte_uguali)
    utente, intestazione = nuovo_utente("pacchettiinsieme")
    regala_monete(utente, 900)
    chiamate = []
    for _ in range(8):
        chiamate.append((manda, ("POST", "/api/pacchetti/piccolo/compra", intestazione)))
    assert conta_stati(tutte_insieme(chiamate)) == {200: 2, 409: 6}
    assert leggi_utente(utente["id"])["monete"] == 100
    assert quanti_posseduti(utente["id"]) == 1


# --- Fusi orari e calendario ---
# Nel 2026 gli Stati Uniti spostano l'ora l'8 marzo (giorno di 23 ore) e il 1 novembre (giorno di 25 ore).

NEW_YORK = "America/New_York"
LOS_ANGELES = "America/Los_Angeles"
ARIZONA = "America/Phoenix"
HAWAII = "Pacific/Honolulu"


def punta(orologio: Orologio, momento: str, fuso: str) -> None:
    """Mette l'orologio a un'ora locale, per esempio punta(orologio, "2026-03-08 23:30", NEW_YORK)."""
    locale = datetime.fromisoformat(momento).replace(tzinfo=ZoneInfo(fuso))
    orologio.adesso = locale.astimezone(timezone.utc)


def cambia_fuso(intestazione: dict, fuso: str) -> None:
    assert client.patch("/api/io", json={"fuso": fuso}, headers=intestazione).status_code == 200


def giorni_studiati(intestazione: dict) -> list[str]:
    giorni = []
    for giorno in leggi_progressi(intestazione)["calendario"]:
        if giorno["stato"] == "studiato":
            giorni.append(giorno["giorno"])
    return giorni


def test_streak_nelle_notti_del_cambio_dell_ora(orologio):
    numero = 0
    for fuso in [NEW_YORK, LOS_ANGELES, ARIZONA, HAWAII]:
        numero = numero + 1
        _, intestazione = nuovo_utente(f"cambioora{numero}")
        cambia_fuso(intestazione, fuso)

        # il giorno di 23 ore, dalla sera prima a poco dopo la mezzanotte seguente
        for momento in ["2026-03-07 23:30", "2026-03-08 23:30", "2026-03-09 00:10"]:
            punta(orologio, momento, fuso)
            riepilogo = studia(orologio, intestazione, 15)
        assert riepilogo["streak"] == 3
        assert giorni_studiati(intestazione) == ["2026-03-07", "2026-03-08", "2026-03-09"]

        # il giorno di 25 ore: la prima e l'ultima mezz'ora sono lo stesso giorno. La streak di marzo è finita da mesi
        for momento in ["2026-10-31 23:30", "2026-11-01 00:10", "2026-11-01 23:30"]:
            punta(orologio, momento, fuso)
            riepilogo = studia(orologio, intestazione, 15)
        assert riepilogo["streak"] == 2
        assert giorni_studiati(intestazione) == ["2026-10-31", "2026-11-01"]


def test_minuti_giusti_mentre_l_ora_si_sposta(orologio):
    _, intestazione = nuovo_utente("orasispostata")
    # a marzo dalle 1:50 si passa alle 3:10, a novembre dalle 1:50 si torna alle 1:10: sono sempre 20 minuti
    for momento in ["2026-03-08 01:50", "2026-11-01 01:50"]:
        punta(orologio, momento, NEW_YORK)
        assert studia(orologio, intestazione, 20)["minuti"] == 20


def test_sessione_a_cavallo_della_mezzanotte(orologio):
    _, intestazione = nuovo_utente("mezzanotte")
    punta(orologio, "2026-04-14 23:50", NEW_YORK)
    riepilogo = studia(orologio, intestazione, 30)
    assert riepilogo["minuti"] == 30
    assert riepilogo["monete"] == 30
    assert riepilogo["streak"] == 1

    # ogni battito va nel giorno in cui arriva
    assert leggi_progressi(intestazione)["calendario"] == [
        {"giorno": "2026-04-14", "minuti": 9, "stato": "iniziato", "materie": [{"materia": None, "minuti": 9}]},
        {"giorno": "2026-04-15", "minuti": 21, "stato": "studiato", "materie": [{"materia": None, "minuti": 21}]},
    ]


def test_chi_viaggia_non_perde_la_streak(orologio):
    _, intestazione = nuovo_utente("viaggia")
    punta(orologio, "2026-04-14 20:00", NEW_YORK)
    studia(orologio, intestazione, 15)
    punta(orologio, "2026-04-16 00:10", NEW_YORK)
    studia(orologio, intestazione, 15)
    # arriva a Los Angeles, dove è ancora il 15: la streak non scende, e può studiare anche quel giorno
    cambia_fuso(intestazione, LOS_ANGELES)
    assert leggi_progressi(intestazione)["streak"] == 3
    studia(orologio, intestazione, 15)
    assert leggi_progressi(intestazione)["streak"] == 3
    assert giorni_studiati(intestazione) == ["2026-04-14", "2026-04-15", "2026-04-16"]
    punta(orologio, "2026-04-17 12:00", LOS_ANGELES)
    assert studia(orologio, intestazione, 15)["streak"] == 4

    # verso est si salta quasi un giorno: il numero segue il calendario di dove si trova
    cambia_fuso(intestazione, "Asia/Tokyo")
    punta(orologio, "2026-04-19 09:00", "Asia/Tokyo")
    assert studia(orologio, intestazione, 15)["streak"] == 6


def test_domenica_di_qua_lunedi_di_la(orologio):
    """Una settimana non deve chiudersi prima che la domenica sia finita nel fuso della persona."""
    _, intestazione = nuovo_utente("domenicasera")
    punta(orologio, "2026-04-06 20:00", NEW_YORK)
    client.patch("/api/streak", json={"giorni_settimana": 7}, headers=intestazione)
    studia(orologio, intestazione, 15)
    # domenica alle 23:30 in UTC è già lunedì, ma qui la settimana è ancora aperta
    punta(orologio, "2026-04-12 23:30", NEW_YORK)
    assert leggi_progressi(intestazione)["streak"] == 7
    punta(orologio, "2026-04-13 00:05", NEW_YORK)
    assert leggi_progressi(intestazione)["streak"] == 0

    # chi ha già studiato il lunedì e vola dove è ancora domenica resta nella settimana nuova
    studia(orologio, intestazione, 15)
    cambia_fuso(intestazione, LOS_ANGELES)
    progresso = leggi_progressi(intestazione)
    assert [progresso["streak"], progresso["settimana"]["fatti"]] == [1, 1]


def test_amici_in_fusi_diversi(orologio):
    est, est_h = nuovo_utente("costaest")
    ovest, ovest_h = nuovo_utente("costaovest")
    cambia_fuso(ovest_h, LOS_ANGELES)
    # l'amicizia l'ha chiesta chi sta a New York: i giorni della streak insieme sono i suoi
    diventa_amici(est, ovest)

    casi = [
        ("2026-04-15 00:30", 1),  # a Los Angeles è ancora il 14
        ("2026-04-15 21:00", 1),  # stesso giorno a New York, anche se a Los Angeles è un altro
        ("2026-04-16 00:30", 2),
    ]
    for momento, attesa in casi:
        punta(orologio, momento, NEW_YORK)
        sessione_est = inizia(est_h, stanza="COSTE")
        sessione_ovest = inizia(ovest_h, stanza="COSTE")
        for _ in range(15):
            orologio.avanti(minuti=1)
            client.post(f"/api/sessioni/{sessione_est}/battito", headers=est_h)
            client.post(f"/api/sessioni/{sessione_ovest}/battito", headers=ovest_h)
        segna_studio("COSTE", [est["id"], ovest["id"]])
        # tutti e due vedono lo stesso numero
        assert leggi_progressi(est_h)["streak_amici"][0]["streak"] == attesa, momento
        assert leggi_progressi(ovest_h)["streak_amici"][0]["streak"] == attesa, momento

    # la streak personale invece segue l'orologio di ognuno
    assert giorni_studiati(est_h) == ["2026-04-15", "2026-04-16"]
    assert giorni_studiati(ovest_h) == ["2026-04-14", "2026-04-15"]


def test_stanza_cambia_mese_a_mezzanotte_locale(orologio):
    est, est_h = nuovo_utente("meseest")
    ovest, ovest_h = nuovo_utente("meseovest")
    cambia_fuso(ovest_h, LOS_ANGELES)

    # la sera del 31 gennaio in UTC è già febbraio, ma per loro no
    punta(orologio, "2026-01-31 20:00", NEW_YORK)
    studia_in_aula(orologio, est, est_h)
    studia_in_aula(orologio, ovest, ovest_h)
    assert leggi_progressi(est_h)["stanza_mese"]["mese"] == "2026-01"

    # mezzanotte e mezza a New York: qui la stanza è nuova, a Los Angeles è ancora quella di gennaio
    punta(orologio, "2026-02-01 00:30", NEW_YORK)
    stanza_est = leggi_progressi(est_h)["stanza_mese"]
    assert [stanza_est["mese"], stanza_est["oggetti"]] == ["2026-02", []]
    stanza_ovest = leggi_progressi(ovest_h)["stanza_mese"]
    assert [stanza_ovest["mese"], len(stanza_ovest["oggetti"])] == ["2026-01", 1]


def test_anno_nuovo(orologio):
    utente, intestazione = nuovo_utente("capodanno")
    punta(orologio, "2026-12-31 20:00", NEW_YORK)
    studia_in_aula(orologio, utente, intestazione)
    stanza = leggi_progressi(intestazione)["stanza_mese"]
    assert [stanza["mese"], len(stanza["oggetti"])] == ["2026-12", 1]

    punta(orologio, "2027-01-01 00:10", NEW_YORK)
    assert studia_in_aula(orologio, utente, intestazione)["streak"] == 2
    stanza = leggi_progressi(intestazione)["stanza_mese"]
    assert [stanza["mese"], len(stanza["oggetti"])] == ["2027-01", 1]


def test_29_febbraio(orologio):
    utente, intestazione = nuovo_utente("bisestile")
    for momento in ["2028-02-28 20:00", "2028-02-29 20:00"]:
        punta(orologio, momento, NEW_YORK)
        studia_in_aula(orologio, utente, intestazione)
    assert len(leggi_progressi(intestazione)["stanza_mese"]["oggetti"]) == 2

    punta(orologio, "2028-03-01 20:00", NEW_YORK)
    assert studia_in_aula(orologio, utente, intestazione)["streak"] == 3
    assert giorni_studiati(intestazione) == ["2028-02-28", "2028-02-29", "2028-03-01"]
    assert len(leggi_progressi(intestazione)["stanza_mese"]["oggetti"]) == 1


def test_cambiare_fuso_non_regala_pescate(orologio):
    _, intestazione = nuovo_utente("furbo")
    cambia_fuso(intestazione, LOS_ANGELES)
    punta(orologio, "2026-04-14 20:00", LOS_ANGELES)
    studia(orologio, intestazione, 15)
    # poco dopo a New York è già il 15, mentre a Los Angeles è ancora il 14: ha studiato in tutti e due i giorni
    cambia_fuso(intestazione, NEW_YORK)
    punta(orologio, "2026-04-15 00:30", NEW_YORK)
    studia(orologio, intestazione, 15)

    riuscite = 0
    for fuso in [NEW_YORK, LOS_ANGELES, NEW_YORK, LOS_ANGELES]:
        cambia_fuso(intestazione, fuso)
        if client.post("/api/pesca", json={"gratis": True}, headers=intestazione).status_code == 200:
            riuscite = riuscite + 1
    assert riuscite == 1


def test_dati_sbagliati_nella_forma_comune():
    risposta = client.post("/api/registrati", json={"email": "senza-chiocciola"})
    assert risposta.status_code == 422
    assert risposta.json()["detail"]["codice"] == "dati_sbagliati"
    assert "email" in risposta.json()["detail"]["campi"]


# --- Messa online ---


def accendi_come_su_render(variabili: dict) -> str:
    """Carica il server in un programma a parte, con solo queste variabili, e restituisce quello che scrive."""
    ambiente = {"PATH": os.environ["PATH"], "RENDER": "true"}
    ambiente.update(variabili)
    # si parte da una cartella vuota: un eventuale file .env con le chiavi vere non deve entrare nella prova
    comando = [sys.executable, "-c", "import app; print('acceso')"]
    ambiente["PYTHONPATH"] = os.path.dirname(os.path.abspath(__file__))
    ambiente["PYTHON_DOTENV_DISABLED"] = "1"
    esito = subprocess.run(comando, env=ambiente, cwd=tempfile.mkdtemp(), capture_output=True, text=True, timeout=60)
    return esito.stdout + esito.stderr


def test_su_render_dice_quale_variabile_manca():
    variabili = {}
    assert "Manca DATABASE_URL" in accendi_come_su_render(variabili)
    # un indirizzo dove non risponde nessuno: qui si guarda solo quale controllo si ferma prima
    variabili["DATABASE_URL"] = "postgresql://nessuno@127.0.0.1:1/niente"
    assert "Manca SEGRETO_INDIRIZZI" in accendi_come_su_render(variabili)
    variabili["SEGRETO_INDIRIZZI"] = "segreto-di-prova"
    assert "Manca INDIRIZZO_SITO" in accendi_come_su_render(variabili)


@pytest.fixture
def database_vecchio(monkeypatch):
    """Un database già online da tempo: durante questa prova il server usa solo quello."""
    if INDIRIZZO:
        with Database() as db:
            db.esegui("DROP SCHEMA IF EXISTS vecchio CASCADE")
            db.esegui("CREATE SCHEMA vecchio")
        monkeypatch.setattr(database, "INDIRIZZO", INDIRIZZO + "&options=-csearch_path%3Dvecchio")
        monkeypatch.setattr(database, "connessioni_libere", queue.LifoQueue(10))
    else:
        monkeypatch.setattr(database, "FILE_LOCALE", tempfile.mkdtemp() + "/vecchio.db")

    file_schema = Path(__file__).parent / "schema_vecchio.sql"
    with Database() as db:
        for comando in file_schema.read_text(encoding="utf-8").split(";"):
            if comando.strip() != "":
                db.esegui(comando)


def test_chi_era_gia_iscritto_non_perde_niente(database_vecchio, orologio):
    with Database() as db:
        db.esegui(
            """INSERT INTO utenti (id, email, password, soprannome, nascita, livello, anno, fuso, codice_amico,
                                   monete, creato)
               VALUES ('ada', 'ada@example.com', ?, 'Ada', '2009-01-15', 'high_school', 'junior',
                       'America/New_York', 'ADA-1', 120, '2026-01-01T00:00:00+00:00')""",
            (utenti.cifra_password("una-password-lunga", "00ff"),),
        )
        db.esegui(
            """INSERT INTO sessioni (id, id_utente, modalita, minuti_previsti, codice_stanza, inizio, ultimo_battito,
                                     secondi)
               VALUES ('di-prima', 'ada', 'flow', 25, 'OTTER-1000', ?, ?, 600)""",
            (progressi.testo_ora(), progressi.testo_ora()),
        )

    crea_tabelle(CON_TABELLE)
    crea_tabelle(CON_TABELLE)  # il secondo avvio non trova più niente da aggiungere

    accesso = client.post("/api/accedi", json={"email": "ada@example.com", "password": "una-password-lunga"}).json()
    ada = {"Authorization": "Bearer " + accesso["token"]}
    assert accesso["utente"]["monete"] == 120
    batti(orologio, ada, "di-prima", 5)
    progressi.conferma_tempo("OTTER-1000", "ada")
    batti(orologio, ada, "di-prima", 3)
    progressi.togli_tempo("OTTER-1000", "ada")  # si torna ai minuti dell'ultima risposta
    assert client.post("/api/sessioni/di-prima/fine", json={}, headers=ada).json()["minuti"] == 15
    # anche una sessione nuova funziona
    assert studia(orologio, ada, 10)["minuti"] == 10


def test_ogni_colonna_nuova_arriva_anche_sui_database_vecchi(database_vecchio, monkeypatch):
    """Se è rossa, c'è una colonna nuova in una tabella che manca in COLONNE_NUOVE, in database.py."""
    crea_tabelle(CON_TABELLE)
    aggiornate = colonne_di_tutte()
    monkeypatch.undo()  # si torna al database delle altre prove, nato con le tabelle di adesso
    for tabella, colonne in colonne_di_tutte().items():
        for colonna in colonne:
            assert colonna in aggiornate[tabella], tabella


def colonne_di_tutte() -> dict[str, list[str]]:
    trovate = {}
    with Database() as db:
        for modulo in CON_TABELLE:
            for sql in modulo.TABELLE:
                tabella = re.search(r"CREATE TABLE IF NOT EXISTS (\w+)", sql)
                if tabella is not None:
                    trovate[tabella[1]] = colonne_di(db, tabella[1])
    return trovate


@pytest.mark.skipif(INDIRIZZO == "", reason="solo su PostgreSQL")
def test_connessioni_riusate():
    with Database() as db:
        prima = db.leggi_uno("SELECT pg_backend_pid() AS numero")
    with Database() as db:
        assert db.leggi_uno("SELECT pg_backend_pid() AS numero") == prima
    # un'operazione sbagliata viene annullata e la connessione si può riusare
    with pytest.raises(ZeroDivisionError):
        with Database() as db:
            db.esegui("INSERT INTO reti_controllate (rete, proxy, quando) VALUES ('rete-annullata', 1, '')")
            raise ZeroDivisionError
    with Database() as db:
        assert db.leggi_uno("SELECT pg_backend_pid() AS numero") == prima
        assert db.leggi_uno("SELECT rete FROM reti_controllate WHERE rete = 'rete-annullata'") is None


@pytest.mark.skipif(INDIRIZZO == "", reason="solo su PostgreSQL")
def test_neon_si_addormenta_e_chiude_le_connessioni():
    # dodici aperte insieme, come in un momento con tante richieste: se ne tengono solo dieci
    aperte = []
    for _ in range(12):
        aperte.append(prendi_connessione())
    for connessione in aperte:
        connessione.commit()
        restituisci_connessione(connessione)
    assert connessioni_libere.qsize() == 10

    # quando si addormenta, Neon le chiude tutte: qui lo fa una connessione che chiude le altre
    with Database() as db:
        db.esegui(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity"
            " WHERE datname = current_database() AND pid <> pg_backend_pid()"
        )
        # la prossima richiesta deve trovare solo connessioni morte
        db.esegui("SELECT pg_sleep(0.2)")
        aperta = db.connessione
    aperta.close()
    inizio = time.monotonic()
    with Database() as db:
        assert db.leggi_uno("SELECT 1 AS uno") == {"uno": 1}
    assert time.monotonic() - inizio < 1


@pytest.mark.skipif(INDIRIZZO == "", reason="solo su PostgreSQL")
def test_connessione_caduta_a_meta():
    with pytest.raises(Exception):
        with Database() as db:
            db.esegui("SELECT pg_terminate_backend(pg_backend_pid())")
    with Database() as db:
        assert db.leggi_uno("SELECT 1 AS uno") == {"uno": 1}

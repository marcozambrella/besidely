"""Prove di account, amici, streak, monete, negozio e pesca.

Per lanciarle: uv run pytest prove_persone.py
"""

import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

# ogni giro di prove parte da un database vuoto, mai da quello vero.
# con DATABASE_PROVE le stesse prove girano su un PostgreSQL di prova
os.environ["DATABASE_URL"] = os.environ.get("DATABASE_PROVE", "")
os.environ["FILE_DATABASE"] = tempfile.mkdtemp() + "/prove.db"

import httpx2  # noqa: E402
import pytest  # noqa: E402
from fastapi import HTTPException, Request  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import limiti  # noqa: E402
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


def usati_oggi(chi: str, funzione: str) -> int:
    with Database() as db:
        riga = db.leggi_uno("SELECT usati FROM uso_giornaliero WHERE chi = ? AND funzione = ?", (chi, funzione))
    if riga is None:
        return 0
    return riga["usati"]


def insieme(funzione, *valori) -> list[str]:
    """Venti chiamate uguali nello stesso momento: restituisce i codici degli errori, "" per chi è passato."""
    with ThreadPoolExecutor(max_workers=20) as gruppo:
        lavori = []
        for _ in range(20):
            lavori.append(gruppo.submit(codice_errore, funzione, *valori))
    codici = []
    for lavoro in lavori:
        codici.append(lavoro.result())
    return codici


CASA = richiesta_da("198.51.100.1")
SAM = {"id": "sam"}


def test_interruttore_letto_ogni_volta(monkeypatch):
    monkeypatch.setenv("AI_ACCESA", "0")
    assert codice_errore(limiti.controlla_limite, CASA, SAM, "domanda") == "ai_spenta"
    monkeypatch.delenv("AI_ACCESA")
    assert codice_errore(limiti.controlla_limite, CASA, SAM, "domanda") == "ai_spenta"
    monkeypatch.setenv("AI_ACCESA", "1")
    assert codice_errore(limiti.controlla_limite, CASA, SAM, "domanda") == ""


def test_tetto_della_persona():
    for _ in range(limiti.TETTI_PERSONA["mappa"]):
        assert codice_errore(limiti.controlla_limite, CASA, SAM, "mappa") == ""
    assert codice_errore(limiti.controlla_limite, CASA, SAM, "mappa") == "limite_raggiunto"
    # le altre funzioni e le altre persone hanno i loro conti
    assert codice_errore(limiti.controlla_limite, CASA, SAM, "quiz") == ""
    assert codice_errore(limiti.controlla_limite, CASA, {"id": "alex"}, "mappa") == ""


def test_tetto_di_tutta_l_app(monkeypatch):
    monkeypatch.setattr(limiti, "TETTO_APP", 1)
    assert codice_errore(limiti.controlla_limite, CASA, SAM, "domanda") == ""
    assert codice_errore(limiti.controlla_limite, CASA, {"id": "alex"}, "domanda") == "quota_finita"
    # Alex è stato fermato dal tetto dell'app: il suo conto personale non è cambiato
    assert usati_oggi("alex", "domanda") == 0


def test_richieste_insieme_non_superano_il_tetto():
    codici = insieme(limiti.controlla_limite, CASA, SAM, "domanda")
    assert codici.count("") == limiti.TETTI_PERSONA["domanda"]
    assert codici.count("limite_raggiunto") == 20 - limiti.TETTI_PERSONA["domanda"]
    assert usati_oggi("app", "tutte") == limiti.TETTI_PERSONA["domanda"]


def test_se_l_ai_fallisce_la_richiesta_non_conta():
    limiti.controlla_limite(CASA, SAM, "quiz")
    limiti.restituisci_prova(CASA, SAM, "quiz")
    assert usati_oggi("sam", "quiz") == 0
    assert usati_oggi("app", "tutte") == 0
    # un conto non può andare sotto zero
    limiti.restituisci_prova(CASA, SAM, "quiz")
    assert usati_oggi("sam", "quiz") == 0


def test_il_giorno_dopo_si_riparte():
    with Database() as db:
        db.esegui("INSERT INTO uso_giornaliero (giorno, chi, funzione, usati) VALUES ('2026-01-01', 'sam', 'quiz', 99)")
    assert codice_errore(limiti.controlla_limite, CASA, SAM, "quiz") == ""
    # la riga vecchia è stata cancellata, resta solo quella di oggi
    assert usati_oggi("sam", "quiz") == 1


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
    codici = insieme(limiti.controlla_ospite, CASA, "schema", "", "")
    assert codici.count("") == 1
    assert codici.count("limite_raggiunto") == 19
    assert usati_oggi("ospiti", "tutte") == 1


def test_tetto_degli_ospiti_non_consuma_la_prova(monkeypatch):
    monkeypatch.setattr(limiti, "TETTO_OSPITI", 0)
    assert codice_errore(limiti.controlla_ospite, CASA, "quiz", "", "") == "quota_finita"
    # chi ha un account può ancora usare l'AI
    assert codice_errore(limiti.controlla_limite, CASA, SAM, "quiz") == ""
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


# --- Richieste contemporanee ---

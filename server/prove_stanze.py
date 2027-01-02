"""Prove delle stanze: ingresso, ruoli, permessi, cadute, lavagna, modalità e chiamata.

Per lanciarle: uv run pytest prove_stanze.py
"""

import asyncio
import json
import os
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

# ogni giro di prove parte da un database vuoto, mai da quello vero, e senza voce.
# DATABASE_PROVE serve a ripeterle su un PostgreSQL usa e getta
os.environ["DATABASE_URL"] = os.environ.get("DATABASE_PROVE", "")
os.environ["FILE_DATABASE"] = tempfile.mkdtemp() + "/prove.db"
os.environ["LIVEKIT_URL"] = ""

import time  # noqa: E402

import jwt  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from livekit import api  # noqa: E402
from starlette.websockets import WebSocketDisconnect  # noqa: E402

import modalita  # noqa: E402
import progressi  # noqa: E402
import stanze  # noqa: E402
from app import app  # noqa: E402
from database import Database  # noqa: E402
from numeri import MONETE_BENVENUTO  # noqa: E402
from utenti import LUOGHI, POSTI_AVATAR, Avatar  # noqa: E402

# nelle prove l'orologio e i salvataggi li facciamo scattare noi, vedi `passano`
stanze.PASSO_OROLOGIO = 3600
stanze.SECONDI_TRA_SALVATAGGI = 3600
# nessuna attesa tra un messaggio e l'altro, tranne in chat dove la pausa si prova
stanze.PAUSE = {"chat": 0.5}

client = TestClient(app)
canali_aperti = []


class OrologioFinto:
    """Prende il posto del modulo `time` dentro modalita.py: così un'ora passa subito."""

    def __init__(self):
        self.avanti = 0

    def time(self) -> float:
        return time.time() + self.avanti


@pytest.fixture(autouse=True)
def server_acceso():
    """Accende il server prima di ogni prova e lo spegne dopo."""
    modalita.time = OrologioFinto()
    progressi.assenti.clear()
    stanze.apertura = asyncio.Lock()  # quella di prima appartiene al server della prova precedente
    with client:
        yield
        # il server finto si spegne solo quando tutti i canali sono chiusi
        for canale in list(canali_aperti):
            chiudi(canale)
    modalita.time = time


def chiudi(canale) -> None:
    canali_aperti.remove(canale)
    canale.__exit__(None, None, None)


def passano(secondi: int) -> None:
    """Sposta l'orologio e fa il giro che il server farebbe da solo."""
    modalita.time.avanti = modalita.time.avanti + secondi
    for stanza in list(stanze.stanze_aperte.values()):
        client.portal.call(stanze.controlla_stanza, stanza)
    client.portal.call(stanze.sistema_archivio)


def aspetta_compiti() -> None:
    """Le scritture partite in sottofondo devono essere finite prima di guardare il database."""
    while stanze.compiti_in_corso:
        time.sleep(0.01)


class Amico:
    """Uno studente con il suo account e il suo canale."""

    quanti = 0

    def __init__(self, soprannome: str):
        Amico.quanti = Amico.quanti + 1
        dati = {
            "email": f"{soprannome.lower()}{Amico.quanti}@example.com",
            "password": "una-password-lunga",
            "soprannome": soprannome,
            "nascita": "2009-01-15",
            "livello": "high_school",
            "anno": "junior",
        }
        risposta = client.post("/api/registrati", json=dati).json()
        self.id = risposta["utente"]["id"]
        self.codice_amico = risposta["utente"]["codice_amico"]
        self.token = risposta["token"]
        self.intestazione = {"Authorization": "Bearer " + self.token}
        self.ricevuti = []  # i messaggi arrivati con l'ultimo `leggi`

    def crea(self, modalita_scelta: str = "sprint", impostazioni: dict | None = None, id_aula=None) -> str:
        dati = {"nome": "Bio study", "modalita": modalita_scelta, "id_aula": id_aula}
        if impostazioni is not None:
            dati["impostazioni"] = impostazioni
        risposta = client.post("/api/stanze", json=dati, headers=self.intestazione)
        assert risposta.status_code == 200, risposta.text
        return risposta.json()["codice"]

    def entra(self, codice: str) -> dict:
        """Entra e restituisce il primo messaggio: `benvenuto` oppure `errore`."""
        self.canale = client.websocket_connect(f"/api/stanze/{codice}/canale")
        self.canale.__enter__()
        canali_aperti.append(self.canale)
        self.canale.send_json({"tipo": "entra", "token": self.token})
        return self.canale.receive_json()

    def cade(self) -> None:
        """Il canale si chiude senza `esci`, come quando salta la rete."""
        chiudi(self.canale)

    def leggi(self) -> list[dict]:
        """Tutto quello che è arrivato finora.

        Manda un messaggio che non esiste: quando torna il suo errore, prima è già arrivato tutto il resto.
        """
        self.ricevuti = []
        self.canale.send_json({"tipo": "segnaposto_delle_prove"})
        while True:
            messaggio = self.canale.receive_json()
            if messaggio["tipo"] == "errore" and messaggio["codice"] == "messaggio_sbagliato":
                return self.ricevuti
            self.ricevuti.append(messaggio)

    def fa(self, tipo: str, **campi) -> list[dict]:
        """Manda un messaggio, aspetta che il server l'abbia eseguito e restituisce le risposte."""
        self.canale.send_json({"tipo": tipo, **campi})
        return self.leggi()

    def rifiutato(self, tipo: str, **campi) -> str:
        """Come `fa`, ma si aspetta un errore e ne restituisce il codice."""
        for messaggio in self.fa(tipo, **campi):
            if messaggio["tipo"] == "errore":
                return messaggio["codice"]
        raise AssertionError("il server ha accettato " + tipo)

    def ricevuto(self, tipo: str) -> dict | None:
        """L'ultimo messaggio di questo tipo tra quelli arrivati adesso, oppure None."""
        trovato = None
        for messaggio in self.leggi():
            if messaggio["tipo"] == tipo:
                trovato = messaggio
        return trovato


def se_ne_vanno(*amici: Amico) -> None:
    """Escono tutti e passa il tempo dopo cui una stanza vuota si chiude."""
    for amico in amici:
        amico.cade()
    passano(stanze.SECONDI_STANZA_VUOTA + 1)


def stato_di(codice: str) -> dict:
    """Lo stato che il sito riceverebbe in questo momento."""
    return stanze.stato_pubblico(stanze.stanze_aperte[codice])


def scheda(codice: str, amico: Amico) -> dict:
    for persona in stato_di(codice)["persone"]:
        if persona["id"] == amico.id:
            return persona
    raise AssertionError("non è nella stanza")


def in_tre(modalita_scelta: str = "sprint", impostazioni: dict | None = None):
    """La situazione di partenza più comune: Ana è l'host, Ben e Cleo sono student."""
    ana = Amico("Ana")
    ben = Amico("Ben")
    cleo = Amico("Cleo")
    codice = ana.crea(modalita_scelta, impostazioni)
    for amico in [ana, ben, cleo]:
        amico.entra(codice)
    for amico in [ana, ben, cleo]:
        amico.leggi()
    return codice, ana, ben, cleo


# --- ingresso e uscita ---


def test_riassunto_e_ingresso():
    ana = Amico("Ana")
    ben = Amico("Ben")
    codice = ana.crea()
    benvenuto = ana.entra(codice)
    assert benvenuto["tipo"] == "benvenuto"
    assert benvenuto["livekit"] is None
    assert benvenuto["stato"]["persone"][0]["ruolo"] == "host"

    # il codice vale anche scritto in un altro modo
    storpiato = codice.replace("-", " ").lower()
    riassunto = client.get("/api/stanze/" + storpiato, headers=ben.intestazione).json()
    assert riassunto["codice"] == codice
    assert riassunto["persone"][0]["soprannome"] == "Ana"
    assert riassunto["posti_liberi"] == 5

    ben.entra(codice)
    ben.leggi()
    stato = ana.ricevuto("stato")["stato"]
    assert [stato["persone"][0]["ruolo"], stato["persone"][1]["ruolo"]] == ["host", "student"]


def test_il_nome_della_stanza_passa_dal_filtro():
    ana = Amico("Ana")
    # "Hancock" è un cognome vero, ma chi ha già provato una parolaccia passa da un controllo più severo
    nomi = [("Hancock house", 200), ("Bullsh1t Club", 400), ("Hancock house", 400), ("Call with Ana", 200)]
    for nome, stato in nomi:
        dati = {"nome": nome, "modalita": "flow"}
        risposta = client.post("/api/stanze", json=dati, headers=ana.intestazione)
        assert risposta.status_code == stato, nome
        if stato == 400:
            assert risposta.json()["detail"]["codice"] == "nome_non_adatto"


def test_luogo_della_stanza():
    for luogo in LUOGHI:
        ana = Amico("Ana")
        dati = {"nome": "Bio study", "modalita": "libera", "luogo": luogo["id"]}
        codice = client.post("/api/stanze", json=dati, headers=ana.intestazione).json()["codice"]
        assert ana.entra(codice)["stato"]["luogo"] == luogo["id"]

    # si vede anche nella chiamata che squilla e prima di entrare, pure dopo un riavvio
    ben = Amico("Ben")
    diventano_amici(ana, ben)
    client.post(f"/api/stanze/{codice}/invita", json={"id_amici": [ben.id]}, headers=ana.intestazione)
    assert client.get("/api/inviti", headers=ben.intestazione).json()[0]["luogo"] == luogo["id"]
    passano(1)
    stanze.stanze_aperte.clear()
    riassunto = client.get(f"/api/stanze/{codice}", headers=ben.intestazione).json()
    assert riassunto["luogo"] == luogo["id"]

    dati["luogo"] = "luna"
    risposta = client.post("/api/stanze", json=dati, headers=ana.intestazione)
    assert risposta.json()["detail"]["codice"] == "luogo_sconosciuto"
    del dati["luogo"]
    assert client.post("/api/stanze", json=dati, headers=ana.intestazione).status_code == 200


def test_nella_stanza_di_un_gruppo_vale_il_luogo_del_gruppo():
    ana = Amico("Ana")
    gruppo = client.post("/api/gruppi", json={"nome": "Bio Squad"}, headers=ana.intestazione).json()
    dati = {"nome": "Bio study", "modalita": "sprint", "luogo": "parigi", "id_aula": gruppo["id_aula"]}
    codice = client.post("/api/stanze", json=dati, headers=ana.intestazione).json()["codice"]
    assert ana.entra(codice)["stato"]["luogo"] == "parigi"  # il gruppo non ha ancora scelto

    scelta = {"luogo": "lofi", "prezzo": 0}
    risposta = client.post(f"/api/gruppi/{gruppo['id']}/luogo", json=scelta, headers=ana.intestazione)
    assert risposta.status_code == 200, risposta.text
    assert stato_di(codice)["luogo"] == "parigi"  # la scena non cambia sotto gli occhi di chi sta studiando
    se_ne_vanno(ana)
    codice = client.post("/api/stanze", json=dati, headers=ana.intestazione).json()["codice"]
    assert ana.entra(codice)["stato"]["luogo"] == "lofi"


def test_senza_scegliere_si_torna_nell_ultimo_luogo():
    ana = Amico("Ana")
    codice = ana.crea("libera")
    assert ana.entra(codice)["stato"]["luogo"] == stanze.LUOGO_DI_PARTENZA
    se_ne_vanno(ana)
    dati = {"nome": "Bio study", "modalita": "libera", "luogo": "parigi"}
    codice = client.post("/api/stanze", json=dati, headers=ana.intestazione).json()["codice"]
    # non è ancora entrata e cambia idea: vale l'ultima scelta
    dati["luogo"] = "spagna"
    assert client.post("/api/stanze", json=dati, headers=ana.intestazione).json()["codice"] == codice
    assert ana.entra(codice)["stato"]["luogo"] == "spagna"
    se_ne_vanno(ana)
    assert le_mie_aule(ana)[0]["luogo"] == "spagna"
    assert ana.entra(ana.crea("libera"))["stato"]["luogo"] == "spagna"


def le_mie_aule(amico: Amico) -> list[dict]:
    return client.get("/api/aule", headers=amico.intestazione).json()


def aula_del_gruppo(amico: Amico, id_gruppo: str) -> str:
    for gruppo in client.get("/api/gruppi", headers=amico.intestazione).json():
        if gruppo["id"] == id_gruppo:
            return gruppo["id_aula"]
    raise AssertionError("non è nel gruppo")


def aula_con(amico: Amico, *altri: Amico) -> str:
    """L'aula di queste persone, scelte dalla pagina."""
    persone = []
    for altro in altri:
        persone.append(altro.id)
    risposta = client.post("/api/aule", json={"persone": persone}, headers=amico.intestazione)
    assert risposta.status_code == 200, risposta.text
    return risposta.json()["id"]


def studia_insieme(amico: Amico, id_gruppo: str, modalita_scelta: str = "libera") -> str:
    """Il pulsante del gruppo."""
    return amico.crea(modalita_scelta, id_aula=aula_del_gruppo(amico, id_gruppo))


def stanza_del_gruppo(amico: Amico) -> str | None:
    """Quella che si legge nella pagina dei gruppi."""
    return client.get("/api/gruppi", headers=amico.intestazione).json()[0]["codice_stanza"]


def test_un_gruppo_ha_una_sola_stanza_aperta():
    id_gruppo, ana, ben, cleo = gruppo_di_tre()
    assert stanza_del_gruppo(ana) is None
    codice = studia_insieme(ana, id_gruppo)
    assert [stanza_del_gruppo(ana), stanza_del_gruppo(ben), stanza_del_gruppo(cleo)] == [codice] * 3
    assert studia_insieme(ben, id_gruppo, "sprint") == codice
    assert ben.crea("sprint") != codice  # una chiamata senza gruppo resta una stanza a parte

    # chi è solo invitato, o ha solo chiesto di entrare, non deve sapere che stanno studiando
    dario = Amico("Dario")
    emma = Amico("Emma")
    diventano_amici(ana, dario)
    client.post(f"/api/gruppi/{id_gruppo}/invita", json={"id_utente": dario.id}, headers=ana.intestazione)
    codice_gruppo = client.get("/api/gruppi", headers=ana.intestazione).json()[0]["codice"]
    client.post("/api/gruppi/entra", json={"codice": codice_gruppo}, headers=emma.intestazione)
    assert [stanza_del_gruppo(dario), stanza_del_gruppo(emma)] == [None, None]

    # la modalità resta quella di chi l'ha aperta, e quando si chiude il gruppo ne può aprire un'altra
    ana.entra(codice)
    assert studia_insieme(ben, id_gruppo, "sprint") == codice
    assert stato_di(codice)["modalita"] == "libera"
    se_ne_vanno(ana)
    assert stanza_del_gruppo(ben) is None
    nuova = studia_insieme(ben, id_gruppo)
    assert nuova != codice
    assert stanza_del_gruppo(cleo) == nuova


def test_due_premono_studia_insieme_nello_stesso_istante():
    id_gruppo, ana, ben, cleo = gruppo_di_tre()
    for _ in range(10):
        with ThreadPoolExecutor() as fili:
            codici = list(fili.map(studia_insieme, [ana, ben, cleo], [id_gruppo] * 3))
        assert codici[0] == codici[1] == codici[2] == stanza_del_gruppo(ana)
        ana.entra(codici[0])
        se_ne_vanno(ana)
        assert stanza_del_gruppo(ana) is None


def test_i_minuti_della_stanza_vuota_ripartono_per_chi_la_chiede():
    id_gruppo, ana, ben, cleo = gruppo_di_tre()
    codice = studia_insieme(ana, id_gruppo, "exam_sim")
    ana.entra(codice)
    ana.fa("tratto", **tratto("a1", [[0.1, 0.1]]))
    ana.fa("timer", azione="avvia")
    ana.cade()
    passano(stanze.SECONDI_STANZA_VUOTA - 5)  # intanto Ana ha perso anche il posto: non c'è più nessuno

    assert studia_insieme(ben, id_gruppo, "sprint") == codice
    passano(60)
    assert ben.entra(codice)["tipo"] == "benvenuto"
    # non si ritrova a metà dell'esame di Ana, ma la lavagna è rimasta
    assert stato_di(codice)["modalita"] == "sprint"
    assert fase_di(codice) == "attesa"
    assert scheda(codice, ben)["ruolo"] == "host"
    assert list(disegno_di(codice)) == ["a1"]


def test_chi_arriva_mentre_la_stanza_si_cancella(monkeypatch):
    """La cancellazione si ferma a metà: chi preme il pulsante e chi entra col codice devono aspettare la fine."""
    cancella_davvero = stanze.cancella_stanza
    a_meta = threading.Event()
    continua = threading.Event()

    def lenta(codice: str) -> None:
        a_meta.set()
        assert continua.wait(10)
        cancella_davvero(codice)

    id_gruppo, ana, ben, cleo = gruppo_di_tre()
    vecchia = studia_insieme(ana, id_gruppo)
    ana.entra(vecchia)
    ana.cade()
    monkeypatch.setattr(stanze, "cancella_stanza", lenta)
    modalita.time.avanti = modalita.time.avanti + stanze.SECONDI_STANZA_VUOTA + 1
    chiusura = client.portal.start_task_soon(stanze.sistema_archivio)
    assert a_meta.wait(10)

    with ThreadPoolExecutor() as fili:
        nuova = fili.submit(studia_insieme, ben, id_gruppo)
        entrata = fili.submit(cleo.entra, vecchia)
        time.sleep(0.3)  # il tempo di arrivare davanti alla porta
        assert not nuova.done()
        assert not entrata.done()
        continua.set()
        assert entrata.result(10)["codice"] == "stanza_non_trovata"
        codice = nuova.result(10)
    chiusura.result(10)

    assert codice != vecchia
    assert stanza_del_gruppo(ana) == codice
    assert ben.entra(codice)["tipo"] == "benvenuto"


def test_una_stanza_abbandonata_non_blocca_il_gruppo():
    """Il server si è riavviato e per un'ora non è tornato nessuno."""
    id_gruppo, ana, ben, cleo = gruppo_di_tre()
    vecchia = studia_insieme(ana, id_gruppo)
    with Database() as db:
        db.esegui("UPDATE stanze SET aggiornata = ? WHERE codice = ?", ("2026-01-01T00:00:00+00:00", vecchia))
    assert stanza_del_gruppo(ana) is None
    nuova = studia_insieme(ben, id_gruppo)
    assert nuova != vecchia
    assert stanza_del_gruppo(ana) == nuova


def test_senza_token_valido_non_si_entra():
    ana = Amico("Ana")
    codice = ana.crea()
    ana.token = "inventato"
    assert ana.entra(codice)["codice"] == "accesso_scaduto"
    with pytest.raises(WebSocketDisconnect) as chiusura:
        ana.canale.receive_json()
    assert chiusura.value.code == stanze.CHIUSURA_DEFINITIVA


def test_codice_inesistente_e_troppi_tentativi():
    ana = Amico("Ana")
    for _ in range(stanze.MASSIMO_CODICI_SBAGLIATI):
        risposta = client.get("/api/stanze/OTTER-0000", headers=ana.intestazione)
        assert risposta.json()["detail"]["codice"] == "stanza_non_trovata"
    risposta = client.get("/api/stanze/OTTER-0000", headers=ana.intestazione)
    assert risposta.json()["detail"]["codice"] == "troppi_tentativi"


def test_dopo_troppi_codici_sbagliati_neanche_quello_giusto(monkeypatch):
    """Altrimenti un programma continua a tirare a caso, e capisce dalla risposta quando ha trovato una stanza."""
    monkeypatch.setattr(stanze, "codici_sbagliati", {})
    codice, ana, ben, cleo = in_tre()
    dario = Amico("Dario")
    for _ in range(stanze.MASSIMO_CODICI_SBAGLIATI):
        client.get("/api/stanze/OTTER-0000", headers=dario.intestazione)
    risposta = client.get("/api/stanze/" + codice, headers=dario.intestazione)
    assert risposta.json()["detail"]["codice"] == "troppi_tentativi"
    assert dario.entra(codice)["codice"] == "troppi_tentativi"
    passano(601)
    assert client.get("/api/stanze/" + codice, headers=dario.intestazione).status_code == 200

    # chi ha già un posto nella stanza rientra sempre, e i codici giusti non si contano
    for _ in range(stanze.MASSIMO_CODICI_SBAGLIATI):
        client.get("/api/stanze/OTTER-0000", headers=ben.intestazione)
    ben.cade()
    assert ben.entra(codice)["tipo"] == "benvenuto"
    for _ in range(stanze.MASSIMO_CODICI_SBAGLIATI + 1):
        assert client.get("/api/stanze/" + codice, headers=dario.intestazione).status_code == 200


def test_aprire_tanti_account_non_da_piu_codici(monkeypatch):
    monkeypatch.setattr(stanze, "codici_sbagliati", {})
    monkeypatch.setattr(stanze, "MASSIMO_CODICI_RETE", 3)
    for numero in range(3):
        risposta = client.get("/api/stanze/OTTER-0000", headers=Amico("Robot").intestazione)
        assert risposta.json()["detail"]["codice"] == "stanza_non_trovata"
    risposta = client.get("/api/stanze/OTTER-0000", headers=Amico("Robot").intestazione)
    assert risposta.json()["detail"]["codice"] == "troppi_tentativi"


def test_cento_codici_nello_stesso_istante(monkeypatch):
    monkeypatch.setattr(stanze, "codici_sbagliati", {})
    dario = Amico("Dario")
    with ThreadPoolExecutor(20) as fili:
        lavori = []
        for _ in range(60):
            lavori.append(fili.submit(client.get, "/api/stanze/OTTER-0000", headers=dario.intestazione))
    provati = 0
    for lavoro in lavori:
        if lavoro.result().json()["detail"]["codice"] == "stanza_non_trovata":
            provati = provati + 1
    assert provati == stanze.MASSIMO_CODICI_SBAGLIATI


def test_la_settima_persona_resta_fuori():
    host = Amico("Host")
    codice = host.crea()
    host.entra(codice)
    for numero in range(5):
        altro = Amico("Amico" + str(numero))
        assert altro.entra(codice)["tipo"] == "benvenuto"
    ultimo = Amico("Ultimo")
    assert ultimo.entra(codice)["codice"] == "stanza_piena"


def test_uscita_libera_il_posto_e_passa_il_ruolo():
    codice, ana, ben, cleo = in_tre()
    ana.canale.send_json({"tipo": "esci"})
    with pytest.raises(WebSocketDisconnect):
        while True:
            ana.canale.receive_json()
    assert len(stato_di(codice)["persone"]) == 2
    assert scheda(codice, ben)["ruolo"] == "host"


def test_chi_e_bloccato_dall_host_non_trova_la_stanza():
    codice, ana, ben, cleo = in_tre()
    dario = Amico("Dario")
    client.post(f"/api/amici/{dario.id}/blocca", headers=ben.intestazione)
    assert dario.entra(codice)["tipo"] == "benvenuto"  # conta solo l'host, non gli altri
    dario.cade()
    client.post(f"/api/amici/{dario.id}/blocca", headers=ana.intestazione)
    # la stessa risposta di un codice inventato
    assert dario.entra(codice)["codice"] == "stanza_non_trovata"
    riassunto = client.get(f"/api/stanze/{codice}", headers=dario.intestazione)
    assert riassunto.status_code == 404
    assert riassunto.json()["detail"]["codice"] == "stanza_non_trovata"


# --- chiamare gli amici ---


def diventano_amici(uno: Amico, altro: Amico) -> None:
    # quando ognuno ha chiesto all'altro, l'amicizia è fatta
    client.post("/api/amici", json={"codice_amico": altro.codice_amico}, headers=uno.intestazione)
    risposta = client.post("/api/amici", json={"codice_amico": uno.codice_amico}, headers=altro.intestazione)
    assert risposta.json()["stato"] == "amici"


def chiede(codice: str, chi: Amico, a_chi: Amico) -> str:
    """Preme "Add friend" nella stanza. Restituisce lo stato dell'amicizia, oppure il codice dell'errore."""
    risposta = client.post(f"/api/stanze/{codice}/amici/{a_chi.id}", headers=chi.intestazione)
    if risposta.status_code == 200:
        return risposta.json()["stato"]
    return risposta.json()["detail"]["codice"]


def richieste_di(amico: Amico) -> list[list[str]]:
    """[chi l'ha chiesto a me, a chi l'ho chiesto io]"""
    elenchi = client.get("/api/amici/richieste", headers=amico.intestazione).json()
    risultato = []
    for quali in ["ricevute", "inviate"]:
        nomi = []
        for persona in elenchi[quali]:
            nomi.append(persona["soprannome"])
        risultato.append(nomi)
    return risultato


def bloccati_da(amico: Amico) -> list[str]:
    return client.get("/api/amici/richieste", headers=amico.intestazione).json()["bloccati"]


def test_chiedere_l_amicizia_nella_stanza():
    codice, ana, ben, cleo = in_tre()
    assert chiede(codice, ben, ana) == "richiesta"
    assert chiede(codice, ben, ana) == "richiesta"  # due volte è come una
    assert [richieste_di(ben), richieste_di(ana)] == [[[], ["Ana"]], [["Ben"], []]]
    # nessuno diventa amico da solo: finché Ana non risponde, Ben non la può chiamare
    assert client.get("/api/amici", headers=ben.intestazione).json() == []
    # Ana preme lo stesso tasto: vale come un sì
    assert chiede(codice, ana, ben) == "amici"
    assert chiede(codice, ben, ana) == "amici"
    assert [richieste_di(ben), richieste_di(ana)] == [[[], []], [[], []]]
    # la richiesta arrivata dalla stanza si accetta anche dalla pagina Friends, come le altre
    chiede(codice, cleo, ana)
    risposta = client.post(f"/api/amici/{cleo.id}/accetta", headers=ana.intestazione)
    assert risposta.json()["stato"] == "amici"


def test_l_amicizia_si_chiede_solo_a_chi_e_nella_stanza():
    codice, ana, ben, cleo = in_tre()
    dario = Amico("Dario")
    assert chiede(codice, ana, dario) == "non_e_qui"  # Dario c'è, ma non in questa stanza
    assert chiede(codice, dario, ana) == "non_e_qui"  # e chi ha solo il codice non può chiedere a chi è dentro
    assert chiede("OTTER-0000", ana, ben) == "non_e_qui"
    assert chiede(codice, ana, ana) == "sei_tu"
    with pytest.raises(WebSocketDisconnect):
        ben.fa("esci")
    assert chiede(codice, ana, ben) == "non_e_qui"
    assert client.post(f"/api/stanze/{codice}/amici/{cleo.id}").status_code == 401
    for amico in [ana, ben, cleo, dario]:
        assert richieste_di(amico) == [[], []]


@pytest.mark.parametrize("strada", ["stanza", "codice amico"])
def test_chi_e_bloccato_non_lo_scopre_chiedendo_l_amicizia(strada):
    codice, ana, ben, cleo = in_tre()
    client.post(f"/api/amici/{ben.id}/blocca", headers=cleo.intestazione)
    # Ana non l'ha bloccato, Cleo sì: Ben deve vedere la stessa cosa, anche richiedendola e anche ricaricando
    for amico in [ana, cleo, cleo]:
        if strada == "stanza":
            assert chiede(codice, ben, amico) == "richiesta"
        else:
            dati = {"codice_amico": amico.codice_amico}
            risposta = client.post("/api/amici", json=dati, headers=ben.intestazione)
            assert risposta.json() == {"stato": "richiesta"}
    assert richieste_di(ben) == [[], ["Ana", "Cleo"]]
    assert [bloccati_da(ben), bloccati_da(cleo)] == [[], [ben.id]]
    # Cleo non la vede, e non la può accettare nemmeno da una pagina rimasta aperta
    assert richieste_di(cleo) == [[], []]
    risposta = client.post(f"/api/amici/{ben.id}/accetta", headers=cleo.intestazione)
    assert risposta.json()["detail"]["codice"] == "richiesta_sconosciuta"
    assert client.get("/api/amici", headers=ben.intestazione).json() == []


def test_nella_stanza_non_si_sblocca_con_un_tocco():
    codice, ana, ben, cleo = in_tre()
    client.post(f"/api/amici/{ben.id}/blocca", headers=cleo.intestazione)
    assert chiede(codice, cleo, ben) == "bloccato_da_te"
    assert [bloccati_da(cleo), richieste_di(ben)] == [[ben.id], [[], []]]
    # con il codice amico, scritto apposta, si toglie come prima
    client.post("/api/amici", json={"codice_amico": ben.codice_amico}, headers=cleo.intestazione)
    assert [bloccati_da(cleo), richieste_di(ben)] == [[], [["Cleo"], []]]
    assert chiede(codice, ben, cleo) == "amici"


def test_chi_sblocca_chi_gliel_aveva_chiesta_diventa_subito_amico():
    codice, ana, ben, cleo = in_tre()
    client.post(f"/api/amici/{ben.id}/blocca", headers=cleo.intestazione)
    chiede(codice, ben, cleo)
    # Cleo scrive il codice di Ben: lo vuole lei, e lui l'aveva già chiesto
    risposta = client.post("/api/amici", json={"codice_amico": ben.codice_amico}, headers=cleo.intestazione)
    assert risposta.json() == {"stato": "amici"}
    assert [bloccati_da(cleo), richieste_di(cleo), richieste_di(ben)] == [[], [[], []], [[], []]]


def aule_con(chi: Amico, altro: Amico) -> int:
    """Quante aule ha questa persona in cui c'è anche l'altra."""
    quante = 0
    for aula in client.get("/api/aule", headers=chi.intestazione).json():
        for persona in aula["persone"]:
            if persona["id"] == altro.id:
                quante = quante + 1
    return quante


def test_rifiutare_o_ritirare_una_richiesta_non_cancella_l_aula():
    ana = Amico("Ana")
    ben = Amico("Ben")
    codice = ana.crea()
    ana.entra(codice)
    ben.entra(codice)
    assert [aule_con(ana, ben), aule_con(ben, ana)] == [1, 1]
    chiede(codice, ben, ana)
    client.delete(f"/api/amici/{ben.id}", headers=ana.intestazione)  # Ana rifiuta
    assert [richieste_di(ana), aule_con(ana, ben), aule_con(ben, ana)] == [[[], []], 1, 1]
    chiede(codice, ben, ana)
    client.delete(f"/api/amici/{ana.id}", headers=ben.intestazione)  # Ben ci ripensa
    assert [richieste_di(ana), aule_con(ana, ben), aule_con(ben, ana)] == [[[], []], 1, 1]
    # togliere un amico vero invece la cancella
    diventano_amici(ana, ben)
    client.delete(f"/api/amici/{ben.id}", headers=ana.intestazione)
    assert [aule_con(ana, ben), aule_con(ben, ana)] == [0, 0]


def test_ritirare_la_richiesta_mentre_l_altro_accetta():
    ana = Amico("Ana")
    ben = Amico("Ben")
    codice = ana.crea()
    ana.entra(codice)
    ben.entra(codice)
    chiede(codice, ben, ana)
    with ThreadPoolExecutor() as fili:
        with Database() as db:
            # Ana ha accettato, ma il database non ha ancora finito di salvare
            db.esegui("UPDATE amicizie SET stato = 'amici' WHERE chiesta_da = ?", (ben.id,))
            ritiro = fili.submit(client.delete, f"/api/amici/{ana.id}", headers=ben.intestazione)
            time.sleep(0.3)  # il tempo di arrivare davanti alla riga
            assert not ritiro.done()
        assert ritiro.result(10).status_code == 200
    # è finita un'amicizia vera: se ne va anche l'aula
    assert client.get("/api/amici", headers=ana.intestazione).json() == []
    assert [aule_con(ana, ben), aule_con(ben, ana)] == [0, 0]


@pytest.mark.parametrize("prima", ["sconosciuti", "richiesta", "amici"])
def test_bloccare_cancella_sempre_le_aule_insieme(prima):
    codice, ana, ben, cleo = in_tre()
    if prima == "richiesta":
        chiede(codice, ben, ana)
    if prima == "amici":
        diventano_amici(ana, ben)
    assert aule_con(ana, ben) == 2  # loro due, e tutti e tre
    client.post(f"/api/amici/{ben.id}/blocca", headers=ana.intestazione)
    assert [aule_con(ana, ben), aule_con(ben, ana)] == [0, 0]
    assert richieste_di(ana) == [[], []]


def chiama(codice: str, chi_chiama: Amico, *amici: Amico) -> str:
    """Manda l'invito e restituisce "ok" oppure il codice dell'errore."""
    id_amici = []
    for amico in amici:
        id_amici.append(amico.id)
    indirizzo = f"/api/stanze/{codice}/invita"
    risposta = client.post(indirizzo, json={"id_amici": id_amici}, headers=chi_chiama.intestazione)
    if risposta.status_code == 200:
        return "ok"
    return risposta.json()["detail"]["codice"]


def squilla(amico: Amico) -> list[dict]:
    return client.get("/api/inviti", headers=amico.intestazione).json()


def in_chiamata_da_sola():
    """Ana è entrata nella sua stanza; Ben è suo amico, Cleo è amica solo di Ben."""
    ana = Amico("Ana")
    ben = Amico("Ben")
    cleo = Amico("Cleo")
    diventano_amici(ana, ben)
    diventano_amici(ben, cleo)
    codice = ana.crea("flow")
    ana.entra(codice)
    return codice, ana, ben, cleo


def test_chiamare_un_amico_che_poi_ne_aggiunge_un_altro():
    codice, ana, ben, cleo = in_chiamata_da_sola()
    assert squilla(ben) == []
    assert chiama(codice, ana, ben) == "ok"
    [invito] = squilla(ben)
    assert invito["codice"] == codice
    assert [invito["da"]["id"], invito["da"]["soprannome"]] == [ana.id, "Ana"]
    assert invito["persone"][0]["soprannome"] == "Ana"
    assert 0 < invito["scade_tra"] <= 120
    assert ana.ricevuto("stato")["stato"]["inviti"][0]["soprannome"] == "Ben"

    assert ben.entra(codice)["tipo"] == "benvenuto"
    assert squilla(ben) == []
    assert stato_di(codice)["inviti"] == []
    # Cleo non è amica di Ana, ma di Ben sì: chi è dentro può aggiungere i suoi amici
    assert chiama(codice, ana, cleo) == "non_amici"
    assert chiama(codice, ben, cleo) == "ok"
    assert squilla(cleo)[0]["da"]["id"] == ben.id
    cleo.entra(codice)
    assert len(stato_di(codice)["persone"]) == 3


def test_chi_non_si_puo_chiamare():
    codice, ana, ben, cleo = in_chiamata_da_sola()
    assert chiama(codice, ben, cleo) == "permesso_negato"  # Ben non è in stanza
    assert chiama("OTTER-0000", ana, ben) == "permesso_negato"
    assert chiama(codice, ana, ben, cleo) == "non_amici"
    assert squilla(ben) == []  # un nome sbagliato ferma tutto l'invito
    assert chiama(codice, ana) == "dati_sbagliati"

    ben.entra(codice)
    assert chiama(codice, ana, ben) == "ok"  # è già dentro: non succede niente
    assert stato_di(codice)["inviti"] == []
    ana.fa("allontana", id_utente=ben.id)
    assert chiama(codice, ana, ben) == "allontanato"


def test_chiamata_senza_risposta_o_rifiutata():
    codice, ana, ben, cleo = in_chiamata_da_sola()
    chiama(codice, ana, ben)
    passano(119)
    assert len(squilla(ben)) == 1
    passano(1)
    assert squilla(ben) == []
    assert ana.ricevuto("stato")["stato"]["inviti"] == []  # la stanza smette di aspettarlo

    chiama(codice, ana, ben)
    client.delete(f"/api/inviti/{codice}", headers=ben.intestazione)
    assert squilla(ben) == []
    assert ana.ricevuto("stato")["stato"]["inviti"] == []
    # si può richiamare quante volte si vuole, ma non a raffica
    assert chiama(codice, ana, ben) == "troppo_veloce"
    for _ in range(4):
        passano(stanze.SECONDI_TRA_CHIAMATE)
        assert chiama(codice, ana, ben) == "ok"
        assert len(squilla(ben)) == 1
        client.delete(f"/api/inviti/{codice}", headers=ben.intestazione)
        assert squilla(ben) == []
    # aprire un'altra stanza non serve ad aggirare la pausa
    altro_codice = ana.crea("flow", id_aula=aula_con(ana, ben))
    ana.entra(altro_codice)
    assert chiama(altro_codice, ana, ben) == "troppo_veloce"
    # può comunque ripensarci ed entrare. Rifiutare due volte, o un codice inventato, non rompe niente
    client.delete(f"/api/inviti/{codice}", headers=ben.intestazione)
    assert client.delete("/api/inviti/OTTER-0000", headers=ben.intestazione).status_code == 200
    assert ben.entra(codice)["tipo"] == "benvenuto"


def test_chi_blocca_o_riattacca_ferma_la_chiamata():
    codice, ana, ben, cleo = in_chiamata_da_sola()
    chiama(codice, ana, ben)
    ana.cade()
    assert squilla(ben) == []  # nella stanza non c'è più nessuno
    ana.entra(codice)
    assert len(squilla(ben)) == 1
    client.post(f"/api/amici/{ana.id}/blocca", headers=ben.intestazione)
    assert squilla(ben) == []
    assert chiama(codice, ana, ben) == "non_amici"


def test_chi_e_bloccato_dall_host_non_riceve_la_chiamata():
    codice, ana, ben, cleo = in_chiamata_da_sola()
    ben.entra(codice)
    client.post(f"/api/amici/{cleo.id}/blocca", headers=ana.intestazione)
    # Ben non viene a sapere del blocco: per lui Cleo semplicemente non risponde
    assert chiama(codice, ben, cleo) == "ok"
    assert squilla(cleo) == []
    assert cleo.entra(codice)["codice"] == "stanza_non_trovata"


def gruppo_di_tre():
    """Ana ha creato il gruppo; Ben e Cleo hanno accettato ma non sono amici tra loro."""
    ana = Amico("Ana")
    ben = Amico("Ben")
    cleo = Amico("Cleo")
    diventano_amici(ana, ben)
    diventano_amici(ana, cleo)
    dati = {"nome": "Bio Squad", "invitati": [ben.id, cleo.id]}
    gruppo = client.post("/api/gruppi", json=dati, headers=ana.intestazione).json()
    for amico in [ben, cleo]:
        client.post(f"/api/gruppi/{gruppo['id']}/accetta", headers=amico.intestazione)
    return gruppo["id"], ana, ben, cleo


def test_nella_stanza_di_gruppo_si_chiama_tutto_il_gruppo():
    id_gruppo, ana, ben, cleo = gruppo_di_tre()
    dario = Amico("Dario")
    diventano_amici(ben, dario)
    codice_libero = ben.crea("flow")
    ben.entra(codice_libero)
    assert chiama(codice_libero, ben, cleo) == "non_amici"  # fuori dalla stanza del gruppo non cambia niente

    codice = studia_insieme(ben, id_gruppo)
    ben.entra(codice)
    assert chiama(codice, ben, ana, cleo) == "ok"  # con Cleo non è amico, ma sono nello stesso gruppo
    assert squilla(cleo)[0]["da"]["soprannome"] == "Ben"
    assert len(squilla(ana)) == 1


def test_in_un_gruppo_non_entra_nessuno_da_fuori():
    id_gruppo, ana, ben, cleo = gruppo_di_tre()
    dario = Amico("Dario")
    diventano_amici(ana, dario)
    codice = studia_insieme(ana, id_gruppo)
    ana.entra(codice)
    # nemmeno un amico di chi comanda, nemmeno col codice, nemmeno se è già stato invitato nel gruppo
    client.post(f"/api/gruppi/{id_gruppo}/invita", json={"id_utente": dario.id}, headers=ana.intestazione)
    assert chiama(codice, ana, dario) == "solo_del_gruppo"
    assert squilla(dario) == []
    risposta = client.get(f"/api/stanze/{codice}", headers=dario.intestazione)
    assert [risposta.status_code, risposta.json()["detail"]["codice"]] == [403, "solo_del_gruppo"]
    assert dario.entra(codice)["codice"] == "solo_del_gruppo"
    with pytest.raises(WebSocketDisconnect) as chiusura:
        dario.canale.receive_json()
    assert chiusura.value.code == stanze.CHIUSURA_DEFINITIVA
    # e chi non ne fa parte non può nemmeno aprirla
    dati = {"nome": "Bio study", "modalita": "libera", "id_aula": aula_del_gruppo(ana, id_gruppo)}
    risposta = client.post("/api/stanze", json=dati, headers=dario.intestazione)
    assert [risposta.status_code, risposta.json()["detail"]["codice"]] == [404, "aula_sconosciuta"]

    # quando accetta l'invito entra come gli altri, e l'aula resta quella del gruppo
    prima = stato_di(codice)["id_aula"]
    client.post(f"/api/gruppi/{id_gruppo}/accetta", headers=dario.intestazione)
    assert dario.entra(codice)["tipo"] == "benvenuto"
    assert [stato_di(codice)["id_aula"], stato_di(codice)["id_gruppo"]] == [prima, id_gruppo]


def avatar_tra(persone: list[dict], id_utente: str) -> dict | None:
    """L'avatar di questa persona in un elenco mandato dal server. None se non c'è."""
    for persona in persone:
        if persona["id"] == id_utente:
            return persona["avatar"]
    return None


def test_il_personaggio_arriva_intero_agli_altri():
    """Ogni voce dell'avatar deve uscire da tutti i posti dove gli amici lo vedono."""
    id_gruppo, ana, ben, cleo = gruppo_di_tre()
    avatar = {}
    for voce, campo in Avatar.model_fields.items():
        if voce in POSTI_AVATAR:  # quelli sono oggetti del catalogo, da possedere
            continue
        if "int" in str(campo.annotation):  # i cursori del personaggio
            avatar[voce] = 40
        else:
            avatar[voce] = "voce_" + voce
    assert client.patch("/api/io", json={"avatar": avatar}, headers=ana.intestazione).status_code == 200

    assert avatar_tra(client.get("/api/amici", headers=ben.intestazione).json(), ana.id) == avatar
    gruppo = client.get("/api/gruppi", headers=ben.intestazione).json()[0]
    assert avatar_tra(gruppo["persone"], ana.id) == avatar
    trovati = []
    for aula in client.get("/api/aule", headers=ben.intestazione).json():
        trovati.append(avatar_tra(aula["persone"], ana.id))
    assert trovati.count(avatar) == 2  # l'aula noi due e quella del gruppo: in quella da solo non c'è
    assert client.get("/api/profilo/" + ana.id, headers=ben.intestazione).json()["avatar"] == avatar

    codice = studia_insieme(ana, id_gruppo)
    ana.entra(codice)
    fuori = client.get("/api/stanze/" + codice, headers=ben.intestazione).json()
    assert fuori["persone"][0]["avatar"] == avatar
    dentro = ben.entra(codice)["stato"]
    assert avatar_tra(dentro["persone"], ana.id) == avatar


def test_chi_viene_tolto_dal_gruppo_esce_anche_dalla_stanza():
    id_gruppo, ana, ben, cleo = gruppo_di_tre()
    codice = studia_insieme(ana, id_gruppo)
    for amico in [ana, ben, cleo]:
        amico.entra(codice)
    client.delete(f"/api/gruppi/{id_gruppo}/persone/{ben.id}", headers=ana.intestazione)
    client.post(f"/api/gruppi/{id_gruppo}/esci", headers=cleo.intestazione)
    passano(1)
    assert list(stanze.stanze_aperte[codice]["persone"]) == [ana.id]
    assert ben.entra(codice)["codice"] == "solo_del_gruppo"
    # se il gruppo lo riprende torna come gli altri, e ci resta
    client.post(f"/api/gruppi/{id_gruppo}/invita", json={"id_utente": ben.id}, headers=ana.intestazione)
    client.post(f"/api/gruppi/{id_gruppo}/accetta", headers=ben.intestazione)
    assert ben.entra(codice)["tipo"] == "benvenuto"
    passano(1)
    assert list(stanze.stanze_aperte[codice]["persone"]) == [ana.id, ben.id]


def test_chi_e_bloccato_entra_lo_stesso_nella_stanza_del_gruppo():
    id_gruppo, ana, ben, cleo = gruppo_di_tre()
    client.post(f"/api/amici/{ben.id}/blocca", headers=ana.intestazione)
    codice = studia_insieme(ana, id_gruppo)
    ana.entra(codice)
    # la chiamata di Ana non gli arriva, quella di Cleo sì anche se comanda Ana
    assert chiama(codice, ana, ben) == "ok"
    assert squilla(ben) == []
    cleo.entra(codice)
    passano(stanze.SECONDI_INVITO)
    assert chiama(codice, cleo, ben) == "ok"
    assert len(squilla(ben)) == 1
    assert ben.entra(codice)["tipo"] == "benvenuto"


def test_nel_gruppo_un_blocco_ferma_la_chiamata_in_silenzio():
    id_gruppo, ana, ben, cleo = gruppo_di_tre()
    client.post(f"/api/amici/{ben.id}/blocca", headers=cleo.intestazione)
    codice = studia_insieme(ben, id_gruppo)
    ben.entra(codice)
    assert chiama(codice, ben, cleo) == "ok"  # Ben non viene a sapere del blocco
    assert squilla(cleo) == []
    passano(stanze.SECONDI_INVITO)
    assert stato_di(codice)["inviti"] == []

    # la stanza di un'altra persona non cambia niente: conta chi sta chiamando
    se_ne_vanno(ben)
    codice = studia_insieme(ana, id_gruppo)
    ana.entra(codice)
    ben.entra(codice)
    assert chiama(codice, ben, cleo) == "ok"
    assert squilla(cleo) == []
    passano(stanze.SECONDI_INVITO)
    assert chiama(codice, ana, cleo) == "ok"
    assert len(squilla(cleo)) == 1

    # vale anche al contrario: chi ha bloccato non può chiamare la persona bloccata
    se_ne_vanno(ana, ben)
    codice = studia_insieme(cleo, id_gruppo)
    cleo.entra(codice)
    assert chiama(codice, cleo, ben) == "ok"
    assert squilla(ben) == []


def test_i_posti_contano_anche_chi_sta_squillando():
    ana = Amico("Ana")
    amici = []
    for nome in ["Ben", "Cleo", "Dario", "Eva", "Fay", "Gus"]:
        amico = Amico(nome)
        diventano_amici(ana, amico)
        amici.append(amico)
    codice = ana.crea("flow")
    ana.entra(codice)
    assert chiama(codice, ana, *amici) == "dati_sbagliati"  # mai più di cinque insieme
    assert chiama(codice, ana, *amici[:5]) == "ok"
    assert chiama(codice, ana, amici[5]) == "stanza_piena"
    client.delete(f"/api/inviti/{codice}", headers=amici[0].intestazione)
    assert chiama(codice, ana, amici[5]) == "ok"
    for amico in amici[1:]:
        assert amico.entra(codice)["tipo"] == "benvenuto"


# --- cadute e rientri ---


def test_caduta_e_rientro_senza_perdere_niente():
    codice, ana, ben, cleo = in_tre()
    ana.fa("ruolo", id_utente=ben.id, ruolo="teacher")
    cleo.fa("mano", alzata=True)
    ana.fa("rispondi_permesso", id_utente=cleo.id, cosa="lavagna", concesso=True)
    cleo.cade()
    ben.cade()
    assert scheda(codice, cleo)["collegato"] is False

    passano(60)
    assert cleo.entra(codice)["tipo"] == "benvenuto"
    ben.entra(codice)
    assert scheda(codice, cleo)["mano_alzata"] is True
    assert scheda(codice, cleo)["permessi"] == ["lavagna"]
    assert scheda(codice, ben)["ruolo"] == "teacher"


def test_dopo_tre_minuti_il_posto_si_libera():
    codice, ana, ben, cleo = in_tre()
    ben.cade()
    passano(stanze.SECONDI_PER_RIENTRARE - 5)
    assert len(stato_di(codice)["persone"]) == 3
    passano(10)
    assert len(stato_di(codice)["persone"]) == 2


def test_host_caduto_sostituito_e_poi_tornato():
    codice, ana, ben, cleo = in_tre()
    ana.fa("ruolo", id_utente=cleo.id, ruolo="teacher")
    ana.cade()
    passano(5)
    passano(5)
    assert scheda(codice, cleo)["ruolo"] == "teacher"  # può essere solo un attimo senza rete
    passano(15)
    assert scheda(codice, cleo)["ruolo"] == "host"  # prima i teacher, anche se Ben è entrato prima
    assert cleo.rifiutato("ruolo", id_utente=ben.id, ruolo="host") == "mossa_non_valida"

    ana.entra(codice)
    assert scheda(codice, ana)["ruolo"] == "host"
    assert scheda(codice, cleo)["ruolo"] == "teacher"


def test_host_che_non_torna():
    codice, ana, ben, cleo = in_tre()
    ana.cade()
    passano(5)
    passano(20)
    passano(stanze.SECONDI_PER_RIENTRARE)
    assert scheda(codice, ben)["ruolo"] == "host"
    ana.entra(codice)
    assert scheda(codice, ana)["ruolo"] == "student"


def test_seconda_scheda_chiude_la_prima():
    codice, ana, ben, cleo = in_tre()
    prima_scheda = ben.canale
    ben.entra(codice)
    ultimo = None
    with pytest.raises(WebSocketDisconnect) as chiusura:
        while True:
            ultimo = prima_scheda.receive_json()
    assert ultimo["codice"] == "altro_dispositivo"
    assert chiusura.value.code == stanze.CHIUSURA_DEFINITIVA
    assert scheda(codice, ben)["collegato"] is True


def test_riavvio_del_server():
    codice, ana, ben, cleo = in_tre()
    ana.fa("ruolo", id_utente=ben.id, ruolo="teacher")
    passano(1)  # il salvataggio periodico
    stanze.stanze_aperte.clear()  # come se il processo fosse morto di colpo
    ben.entra(codice)
    assert scheda(codice, ben)["ruolo"] == "teacher"
    ana.entra(codice)
    assert scheda(codice, ana)["ruolo"] == "host"


def test_stanza_vuota_si_chiude():
    codice, ana, ben, cleo = in_tre()
    for amico in [ana, ben, cleo]:
        amico.cade()
    passano(stanze.SECONDI_STANZA_VUOTA + 1)
    assert codice not in stanze.stanze_aperte
    assert ana.entra(codice)["codice"] == "stanza_non_trovata"


def test_chi_ha_la_rete_lenta_risulta_caduto():
    codice, ana, ben, cleo = in_tre()
    posta_piena = asyncio.Queue(maxsize=1)
    posta_piena.put_nowait("un messaggio mai consegnato")
    stanze.stanze_aperte[codice]["posta"][ben.id] = posta_piena
    ana.fa("chat", testo="hi!")  # la chat non fa partire uno `stato`: deve partire per la caduta
    assert cleo.ricevuto("stato")["stato"]["persone"][1]["collegato"] is False


def test_la_posta_di_chi_non_legge_non_riempie_la_memoria(monkeypatch):
    monkeypatch.setattr(stanze, "MASSIMO_PESO_POSTA", 100_000)
    codice, ana, ben, cleo = in_tre()
    ferma = stanze.Posta()  # quella di chi ha smesso di leggere: nessuno la svuota
    stanze.stanze_aperte[codice]["posta"][ben.id] = ferma
    foto = "data:image/jpeg;base64," + "aaaa" * 10_000
    for _ in range(4):
        ana.fa("mostra", cosa="foto", immagine=foto)
    assert ferma.qsize() < 10
    assert cleo.ricevuto("stato")["stato"]["persone"][1]["collegato"] is False


def test_stanza_salvata_da_una_versione_di_prima():
    """Dopo una pubblicazione nel database possono restare stanze a cui manca qualcosa: se ne apre una nuova."""
    ana = Amico("Ana")
    codice = ana.crea()
    ana.entra(codice)
    ana.cade()
    client.portal.call(stanze.salva, stanze.stanze_aperte[codice])
    stanze.stanze_aperte.clear()
    with Database() as db:
        stato = json.loads(db.leggi_uno("SELECT stato FROM stanze WHERE codice = ?", (codice,))["stato"])
        del stato["persone"][ana.id]["presenza"]
        db.esegui("UPDATE stanze SET stato = ? WHERE codice = ?", (json.dumps(stato), codice))
    assert ana.entra(codice)["codice"] == "stanza_non_trovata"
    nuova = ana.crea()
    assert ana.entra(nuova)["tipo"] == "benvenuto"


def test_un_account_cancellato_non_blocca_la_porta():
    ana = Amico("Ana")
    codice = ana.crea()
    ana.entra(codice)
    ben = Amico("Ben")
    ben.entra(codice)
    ben.cade()  # il suo posto resta per tre minuti
    client.delete("/api/io", headers=ben.intestazione)
    assert Amico("Cleo").entra(codice)["tipo"] == "benvenuto"
    # anche se il posto rimasto è quello di chi aveva aperto la stanza
    ana.cade()
    client.delete("/api/io", headers=ana.intestazione)
    assert Amico("Dario").entra(codice)["tipo"] == "benvenuto"


# --- ruoli, mani e permessi ---


def test_coda_delle_mani_e_turno():
    codice, ana, ben, cleo = in_tre()
    cleo.fa("mano", alzata=True)
    ben.fa("mano", alzata=True)
    cleo.fa("mano", alzata=True)  # alzarla due volte non fa perdere il posto
    assert stato_di(codice)["coda_mani"] == [cleo.id, ben.id]

    assert ben.rifiutato("passa_turno", id_utente=ben.id) == "permesso_negato"
    ana.fa("passa_turno", id_utente=cleo.id)
    assert stato_di(codice)["turno"] == cleo.id
    assert stato_di(codice)["coda_mani"] == [ben.id]
    assert ben.rifiutato("passa_turno", id_utente=None) == "permesso_negato"
    cleo.fa("passa_turno", id_utente=None)  # chi ha il turno può chiuderlo da solo
    assert stato_di(codice)["turno"] is None


def test_solo_host_assegna_ruoli_e_allontana():
    codice, ana, ben, cleo = in_tre()
    ana.fa("ruolo", id_utente=ben.id, ruolo="teacher")
    assert ben.rifiutato("ruolo", id_utente=cleo.id, ruolo="teacher") == "permesso_negato"
    assert ben.rifiutato("allontana", id_utente=cleo.id) == "permesso_negato"
    assert cleo.rifiutato("ruolo", id_utente=cleo.id, ruolo="host") == "permesso_negato"

    ana.fa("ruolo", id_utente=ben.id, ruolo="host")
    assert scheda(codice, ben)["ruolo"] == "host"
    assert scheda(codice, ana)["ruolo"] == "teacher"
    ben.fa("allontana", id_utente=cleo.id)
    assert len(stato_di(codice)["persone"]) == 2
    assert cleo.entra(codice)["codice"] == "allontanato"


def test_chi_se_ne_va_da_solo_si_saluta_e_chi_e_mandato_via_no():
    codice, ana, ben, cleo = in_tre()
    ana.fa("allontana", id_utente=ben.id)
    assert cleo.ricevuto("uscito") is None
    with pytest.raises(WebSocketDisconnect):
        cleo.fa("esci")
    assert ana.ricevuto("uscito") == {"tipo": "uscito", "id_utente": cleo.id}
    # chi cade e non torna conta come chi esce
    cleo.entra(codice)
    ana.leggi()
    cleo.cade()
    passano(stanze.SECONDI_PER_RIENTRARE)
    assert ana.ricevuto("uscito") == {"tipo": "uscito", "id_utente": cleo.id}


def test_chiedere_dare_e_togliere_un_permesso():
    codice, ana, ben, cleo = in_tre()
    cleo.fa("chiedi_permesso", cosa="lavagna")
    assert stato_di(codice)["richieste"] == [{"id_utente": cleo.id, "cosa": "lavagna"}]
    assert ben.rifiutato("rispondi_permesso", id_utente=cleo.id, cosa="lavagna", concesso=True) == "permesso_negato"

    ana.fa("rispondi_permesso", id_utente=cleo.id, cosa="lavagna", concesso=True)
    assert stato_di(codice)["richieste"] == []
    assert scheda(codice, cleo)["permessi"] == ["lavagna"]

    ana.fa("togli_permesso", id_utente=cleo.id, cosa="lavagna")
    assert scheda(codice, cleo)["permessi"] == []


def test_chat_e_reazioni_arrivano_agli_altri():
    codice, ana, ben, cleo = in_tre()
    ana.fa("chat", testo="hi!")
    assert ana.ricevuto("chat") is None
    assert ben.ricevuto("chat") == {"tipo": "chat", "da": ana.id, "testo": "hi!"}
    assert ana.rifiutato("chat", testo="again") == "troppo_veloce"
    ben.fa("reazione", nome="clap")
    assert cleo.ricevuto("reazione")["nome"] == "clap"


# --- mostrare foto, cartelli e schermo ---

FOTO = "data:image/png;base64,iVBORw0KGgo="


def test_foto_arriva_a_tutti_ma_non_si_salva():
    codice, ana, ben, cleo = in_tre()
    ben.fa("mostra", cosa="foto", immagine=FOTO, dal_vivo=True)
    assert ana.ricevuto("mostra") == {"tipo": "mostra", "da": ben.id, "cosa": "foto", "immagine": FOTO}
    assert scheda(codice, ben)["mostra"] == {"cosa": "foto", "testo": "", "dal_vivo": True}

    # chi rientra la rivede
    cleo.cade()
    cleo.entra(codice)
    assert cleo.ricevuto("mostra")["immagine"] == FOTO

    # nel database non c'è, e dopo un riavvio l'avatar ha le mani vuote
    passano(1)
    with Database() as db:
        riga = db.leggi_uno("SELECT stato FROM stanze WHERE codice = ?", (codice,))
    assert "iVBOR" not in riga["stato"]
    stanze.stanze_aperte.clear()
    ana.entra(codice)
    assert scheda(codice, ben)["mostra"] is None


def test_foto_non_valide():
    codice, ana, ben, cleo = in_tre()
    svg = "data:image/svg+xml;base64,PHN2Zz4="
    for immagine in ["", "https://example.com/foto.png", svg, "data:image/png;base64,non-è-base64"]:
        ben.canale.send_json({"tipo": "mostra", "cosa": "foto", "immagine": immagine})
        assert ben.canale.receive_json()["codice"] == "immagine_non_valida"
    assert scheda(codice, ben)["mostra"] is None


def test_chi_mostra_piu_cose_di_fila_aspetta_ma_non_ne_perde(monkeypatch):
    codice, ana, ben, cleo = in_tre()
    monkeypatch.setitem(stanze.PAUSE, "mostra", 0.2)
    ben.canale.send_json({"tipo": "mostra", "cosa": "video"})
    ben.canale.send_json({"tipo": "mostra", "cosa": "niente"})
    ben.fa("mostra", cosa="cartello", testo="Quiz?")
    assert ben.ricevuto("errore") is None
    assert scheda(codice, ben)["mostra"]["testo"] == "Quiz?"


def test_allontanato_mentre_il_server_lo_fa_aspettare(monkeypatch):
    codice, ana, ben, cleo = in_tre()
    monkeypatch.setitem(stanze.PAUSE, "mostra", 0.3)
    ben.canale.send_json({"tipo": "mostra", "cosa": "cartello", "testo": "uno"})
    ben.canale.send_json({"tipo": "mostra", "cosa": "cartello", "testo": "due"})
    ana.fa("allontana", id_utente=ben.id)
    time.sleep(0.4)
    assert ben.id not in stanze.stanze_aperte[codice]["persone"]
    ana.fa("chat", testo="still working")


def test_uno_schermo_alla_volta_e_solo_col_permesso():
    codice, ana, ben, cleo = in_tre()
    assert ben.rifiutato("mostra", cosa="schermo") == "permesso_negato"
    ana.fa("rispondi_permesso", id_utente=ben.id, cosa="schermo", concesso=True)
    ben.fa("mostra", cosa="schermo")
    assert ana.rifiutato("mostra", cosa="schermo") == "schermo_occupato"

    # sullo schermo di Ben decide solo Ben, nemmeno l'host
    cleo.fa("chiedi_permesso", cosa="scrivi_su_schermo")
    risposta = {"id_utente": cleo.id, "cosa": "scrivi_su_schermo", "concesso": True}
    assert ana.rifiutato("rispondi_permesso", **risposta) == "permesso_negato"
    ben.fa("rispondi_permesso", **risposta)
    assert scheda(codice, cleo)["permessi"] == ["scrivi_su_schermo"]

    # se chi condivide cade, il posto dello schermo è subito libero per un altro
    ben.cade()
    ana.fa("mostra", cosa="schermo")
    assert scheda(codice, ana)["mostra"]["cosa"] == "schermo"
    ana.fa("mostra", cosa="niente")
    ben.entra(codice)
    ben.fa("mostra", cosa="schermo")
    ben.fa("rispondi_permesso", **risposta)

    # tolto il permesso, la condivisione finisce e con lei quello di scriverci sopra
    ana.fa("togli_permesso", id_utente=ben.id, cosa="schermo")
    assert scheda(codice, ben)["mostra"] is None
    assert scheda(codice, cleo)["permessi"] == []


# --- fine della sessione ---


def test_fine_della_sessione_condivisa(monkeypatch):
    chiamate = []

    def finta(codice_stanza: str, id_presenti: list[str], id_aula: str) -> None:
        chiamate.append((codice_stanza, id_presenti, id_aula))

    monkeypatch.setattr(progressi, "segna_studio", finta)
    codice, ana, ben, cleo = in_tre()
    cleo.cade()  # chi non c'è alla fine non conta
    stanze.stanze_aperte[codice]["timer"]["fase"] = "fine"
    ana.fa("mano", alzata=True)
    ana.fa("mano", alzata=False)
    finita = ben.canale.receive_json()
    while finita["tipo"] != "sessione_finita":
        finita = ben.canale.receive_json()
    assert finita["presenti"] == [ana.id, ben.id]
    assert chiamate == [(codice, [ana.id, ben.id], stato_di(codice)["id_aula"])]  # una volta sola


def apre_sessione(amico: Amico, codice: str, secondi: int, modalita_scelta: str = "sprint") -> str:
    """Una sessione personale in questa stanza, come se avesse già studiato per `secondi`."""
    dati = {"modalita": modalita_scelta, "codice_stanza": codice}
    risposta = client.post("/api/sessioni", json=dati, headers=amico.intestazione)
    id_sessione = risposta.json()["id_sessione"]
    ha_gia_studiato(amico, id_sessione, secondi)
    return id_sessione


def ha_gia_studiato(amico: Amico, id_sessione: str, secondi: int) -> None:
    with Database() as db:
        db.esegui("UPDATE sessioni SET secondi = ?, monete = 30 WHERE id = ?", (secondi, id_sessione))
        db.esegui(
            """INSERT INTO giorni (id_utente, giorno, secondi) VALUES (?, ?, ?)
               ON CONFLICT (id_utente, giorno) DO UPDATE SET secondi = excluded.secondi""",
            (amico.id, progressi.oggi_in("America/New_York").isoformat(), secondi),
        )


def finiscono_insieme(host: Amico, amici: list[Amico]) -> None:
    """L'host avvia e conclude la sessione, poi si aspetta che a tutti arrivi `sessione_finita`."""
    host.fa("timer", azione="avvia")
    host.canale.send_json({"tipo": "timer", "azione": "salta"})
    for amico in amici:
        messaggio = amico.canale.receive_json()
        while messaggio["tipo"] != "sessione_finita":
            messaggio = amico.canale.receive_json()


def test_chi_finisce_insieme_riceve_il_bonus_di_gruppo():
    """Con il vero progressi.py: dalla fine del timer alle monete."""
    codice, ana, ben, cleo = in_tre()
    sessioni = {}
    for amico, secondi in [(ana, 600), (ben, 600), (cleo, 60)]:
        sessioni[amico.id] = apre_sessione(amico, codice, secondi)
    finiscono_insieme(ana, [ana, ben, cleo])
    bonus = {}
    for amico in [ana, ben, cleo]:
        indirizzo = f"/api/sessioni/{sessioni[amico.id]}/fine"
        riepilogo = client.post(indirizzo, json={}, headers=amico.intestazione).json()
        bonus[amico.id] = riepilogo["dettaglio_monete"]["gruppo"]
    assert bonus == {ana.id: 3, ben.id: 3, cleo.id: 0}


def test_la_streak_di_gruppo_cresce_solo_nella_stanza_del_gruppo():
    ana = Amico("Ana")
    ben = Amico("Ben")
    cleo = Amico("Cleo")
    diventano_amici(ana, ben)
    diventano_amici(ana, cleo)
    dati = {"nome": "Bio Squad", "invitati": [ben.id, cleo.id]}
    gruppo = client.post("/api/gruppi", json=dati, headers=ana.intestazione).json()

    stanza_del_gruppo = {"nome": "Bio study", "modalita": "sprint", "id_aula": gruppo["id_aula"]}

    # chi non ha ancora accettato, o non c'entra niente, non può aprire la stanza del gruppo
    for estraneo in [ben, Amico("Dario")]:
        risposta = client.post("/api/stanze", json=stanza_del_gruppo, headers=estraneo.intestazione)
        assert risposta.status_code == 404
        assert risposta.json()["detail"]["codice"] == "aula_sconosciuta"
    for amico in [ben, cleo]:
        client.post(f"/api/gruppi/{gruppo['id']}/accetta", headers=amico.intestazione)

    # le stesse tre persone, prima in una chiamata libera e poi nella stanza del gruppo
    codice_libero = ana.crea()
    risposta = client.post("/api/stanze", json=stanza_del_gruppo, headers=ana.intestazione)
    codice_di_gruppo = risposta.json()["codice"]
    for codice, streak in [(codice_libero, 0), (codice_di_gruppo, 1)]:
        for amico in [ana, ben, cleo]:
            amico.entra(codice)
            apre_sessione(amico, codice, 900)
        finiscono_insieme(ana, [ana, ben, cleo])
        gruppi = client.get("/api/gruppi", headers=ana.intestazione).json()
        assert gruppi[0]["streak"] == streak
    assert stato_di(codice_libero)["id_gruppo"] is None
    assert stato_di(codice_di_gruppo)["id_gruppo"] == gruppo["id"]


# --- messaggi rotti o enormi ---


def test_messaggi_rotti_non_fanno_cadere_nessuno():
    codice, ana, ben, cleo = in_tre()
    rotti = ["", "ciao", "[]", "3", "null", '{"tipo": 5}', '{"tipo": "chat"}', '{"tipo": "mano", "alzata": []}']
    rotti.append('{"tipo": "modalita", "modalita": "tombola"}')
    rotti.append("[" * 100_000)
    for testo in rotti:
        ben.canale.send_text(testo)
        assert ben.canale.receive_json()["tipo"] == "errore"
    ben.canale.send_bytes(b"\x00\xff")
    assert ben.canale.receive_json()["codice"] == "messaggio_sbagliato"
    ben.fa("mano", alzata=True)
    assert stato_di(codice)["coda_mani"] == [ben.id]


def test_messaggi_enormi():
    codice, ana, ben, cleo = in_tre()
    assert ben.rifiutato("chat", testo="a" * 50_000) == "troppo_grande"
    assert ben.rifiutato("mostra", immagine="a" * 600_000) == "troppo_grande"
    assert ana.ricevuto("chat") is None


# --- timer e modalità ---


def fase_di(codice: str) -> str:
    return stato_di(codice)["timer"]["fase"]


def secondi_rimasti(codice: str) -> int:
    return round(stanze.stanze_aperte[codice]["timer"]["finisce"] - modalita.ora_adesso())


def test_sprint_solo_chi_guida_comanda_il_timer():
    codice, ana, ben, cleo = in_tre("sprint")
    assert ben.rifiutato("timer", azione="avvia") == "permesso_negato"
    assert ana.rifiutato("timer", azione="pausa") == "mossa_non_valida"
    ana.fa("timer", azione="avvia")
    assert ben.ricevuto("stato")["stato"]["timer"]["fase"] == "focus"
    assert secondi_rimasti(codice) == 15 * 60
    ana.fa("timer", azione="avvia")  # premuto due volte: non riparte da capo
    passano(15 * 60 - 5)
    assert fase_di(codice) == "focus"
    passano(5)
    assert fase_di(codice) == "fine"
    ana.fa("timer", azione="avvia")  # si può ricominciare
    assert fase_di(codice) == "focus"


def test_pausa_e_ripresa():
    codice, ana, ben, cleo = in_tre("sprint", {"minuti": 10})
    ana.fa("timer", azione="avvia")
    passano(60)
    ana.fa("timer", azione="pausa")
    timer = cleo.ricevuto("stato")["stato"]["timer"]
    assert timer["in_pausa"] is True
    assert timer["in_pausa_da"].endswith("+00:00")
    passano(1000)
    assert fase_di(codice) == "focus"
    ana.fa("timer", azione="avvia")
    assert stato_di(codice)["timer"]["in_pausa"] is False
    assert secondi_rimasti(codice) == 9 * 60


def test_pomodoro_intero_da_soli():
    ana = Amico("Ana")
    codice = ana.crea("pomodoro")
    ana.entra(codice)
    ana.fa("timer", azione="avvia")
    fasi = []
    while fase_di(codice) != "fine":
        timer = stato_di(codice)["timer"]
        fasi.append([timer["fase"], timer["giro"], timer["giri"], secondi_rimasti(codice)])
        passano(secondi_rimasti(codice))
    assert fasi == [
        ["focus", 1, 4, 1500],
        ["riposo", 1, 4, 300],
        ["focus", 2, 4, 1500],
        ["riposo", 2, 4, 300],
        ["focus", 3, 4, 1500],
        ["riposo", 3, 4, 300],
        ["focus", 4, 4, 1500],
    ]


def test_flow_finisce_solo_quando_lo_decide_chi_guida():
    codice, ana, ben, cleo = in_tre("flow")
    ana.fa("timer", azione="avvia")
    passano(5 * 3600)
    assert stato_di(codice)["timer"]["finisce"] is None
    assert fase_di(codice) == "focus"
    ana.fa("timer", azione="salta")
    assert fase_di(codice) == "fine"
    assert ana.rifiutato("timer", azione="salta") == "mossa_non_valida"


def test_dopo_un_riavvio_si_recuperano_le_fasi_passate():
    codice, ana, ben, cleo = in_tre("pomodoro")
    ana.fa("timer", azione="avvia")
    passano(1)
    stanze.stanze_aperte.clear()  # come se il processo fosse morto di colpo
    modalita.time.avanti = modalita.time.avanti + 40 * 60  # focus 25, riposo 5, e 10 minuti del secondo focus
    ben.entra(codice)
    passano(0)
    assert [fase_di(codice), stato_di(codice)["timer"]["giro"]] == ["focus", 2]
    assert abs(secondi_rimasti(codice) - 15 * 60) <= 2  # nessuna deriva


DOMANDE = [
    {"testo": "2 + 2?", "scelte": ["3", "4", "5"], "giusta": 1, "spiegazione": "SEGRETO: two and two"},
    {"testo": "Capital of France?", "scelte": ["Paris", "Rome"], "giusta": 0, "spiegazione": "SEGRETO: it is Paris"},
    {"testo": "H2O?", "scelte": ["Salt", "Water"], "giusta": 1, "spiegazione": "SEGRETO: water"},
]


def gioco_di(codice: str) -> dict:
    return stato_di(codice)["gioco"]


def assert_niente_risposte(messaggi: list[dict]) -> None:
    """Prima della fase `risposta` la soluzione non deve uscire, nemmeno nascosta in un campo qualsiasi."""
    controllati = 0
    for messaggio in messaggi:
        grezzo = json.dumps(messaggio)
        assert grezzo.count("SEGRETO") <= 1  # insieme a una soluzione non devono uscire le prossime
        if messaggio["tipo"] == "stato" and messaggio["stato"]["timer"]["fase"] != "risposta":
            controllati = controllati + 1
            assert "SEGRETO" not in grezzo
            assert '"giusta"' not in grezzo
            assert messaggio["stato"]["gioco"]["esito"] is None
    assert controllati > 0


def test_quiz_round_in_tre():
    codice, ana, ben, cleo = in_tre("quiz_round")
    assert ana.rifiutato("timer", azione="avvia") == "mancano_domande"
    assert ben.rifiutato("gioco", azione="prepara", domande=DOMANDE) == "permesso_negato"
    senza_giusta = [{"testo": "?", "scelte": ["a", "b"], "giusta": 2}]
    assert ana.rifiutato("gioco", azione="prepara", domande=senza_giusta) == "mossa_non_valida"
    ana.fa("gioco", azione="prepara", domande=DOMANDE)
    ana.fa("timer", azione="avvia")
    assert gioco_di(codice)["turno"] == ana.id
    assert gioco_di(codice)["domanda"] == {"testo": "2 + 2?", "scelte": ["3", "4", "5"]}

    ana.fa("gioco", azione="rispondi", numero=1, scelta=1)
    assert ana.rifiutato("gioco", azione="rispondi", numero=1, scelta=0) == "gia_risposto"
    assert ben.rifiutato("gioco", azione="rispondi", numero=1, scelta=9) == "mossa_non_valida"
    ben.fa("gioco", azione="rispondi", numero=1, scelta=1)
    assert gioco_di(codice)["hanno_risposto"] == [ana.id, ben.id]
    assert_niente_risposte(cleo.leggi())

    # con l'ultima risposta si passa subito alla soluzione
    cleo.fa("gioco", azione="rispondi", numero=1, scelta=0)
    esito = ben.ricevuto("stato")["stato"]["gioco"]["esito"]
    assert esito["giusta"] == 1
    assert esito["scelte"] == {ana.id: 1, ben.id: 1, cleo.id: 0}
    assert gioco_di(codice)["punti"] == {ana.id: 10, ben.id: 3}
    cleo.leggi()

    passano(modalita.SECONDI_RISPOSTA)
    assert gioco_di(codice)["turno"] == ben.id
    assert cleo.rifiutato("gioco", azione="rispondi", numero=1, scelta=1) == "domanda_chiusa"  # in ritardo
    assert_niente_risposte(cleo.ricevuti)
    passano(30)  # nessuno risponde: si va avanti lo stesso
    assert fase_di(codice) == "risposta"
    ana.fa("timer", azione="salta")
    assert gioco_di(codice)["turno"] == cleo.id
    ana.fa("timer", azione="salta")
    passano(modalita.SECONDI_RISPOSTA)
    assert fase_di(codice) == "fine"
    assert gioco_di(codice)["giuste"] == {ana.id: 1, ben.id: 1}
    assert_niente_risposte(cleo.leggi())


def test_quiz_in_pausa_e_con_chi_cade():
    codice, ana, ben, cleo = in_tre("quiz_round")
    ana.fa("gioco", azione="prepara", domande=DOMANDE)
    ana.fa("timer", azione="avvia")
    ana.fa("timer", azione="pausa")
    assert ben.rifiutato("gioco", azione="rispondi", numero=1, scelta=1) == "in_pausa"
    assert ana.rifiutato("gioco", azione="prepara", domande=DOMANDE) == "mossa_non_valida"
    ana.fa("timer", azione="avvia")
    ana.fa("gioco", azione="rispondi", numero=1, scelta=1)
    ben.fa("gioco", azione="rispondi", numero=1, scelta=1)
    cleo.cade()  # mancava solo lei: non si aspetta tutto il tempo
    passano(1)
    assert fase_di(codice) == "risposta"


def test_quiz_dopo_un_riavvio_e_risposta_fuori_tempo():
    codice, ana, ben, cleo = in_tre("quiz_round")
    ana.fa("gioco", azione="prepara", domande=DOMANDE * 20)  # più di 50: rifiutate
    assert gioco_di(codice)["totale"] == 0
    ana.fa("gioco", azione="prepara", domande=DOMANDE)
    ana.fa("timer", azione="avvia")
    ana.fa("gioco", azione="rispondi", numero=1, scelta=1)
    passano(1)  # il salvataggio periodico
    stanze.stanze_aperte.clear()  # come se il processo fosse morto di colpo
    benvenuto = json.dumps(ana.entra(codice))
    assert "SEGRETO" not in benvenuto
    assert '"giusta"' not in benvenuto
    ben.entra(codice)
    assert ana.rifiutato("gioco", azione="rispondi", numero=1, scelta=1) == "gia_risposto"

    # il tempo è scaduto ma l'orologio non è ancora passato: la risposta non vale lo stesso
    ben.leggi()
    modalita.time.avanti = modalita.time.avanti + 30
    assert ben.rifiutato("gioco", azione="rispondi", numero=1, scelta=1) == "domanda_chiusa"
    assert ana.ricevuto("stato")["stato"]["timer"]["fase"] == "risposta"
    assert gioco_di(codice)["punti"] == {ana.id: 10}


def test_chi_arriva_a_meta_non_ha_tutti_i_turni():
    codice, ana, ben, cleo = in_tre("quiz_round")
    ana.fa("gioco", azione="prepara", domande=DOMANDE + DOMANDE)
    cleo.cade()
    ana.fa("timer", azione="avvia")
    turni = []
    for numero in range(1, 7):
        turni.append(gioco_di(codice)["turno"])
        if numero == 3:
            cleo.entra(codice)
        ana.fa("timer", azione="salta")
        ana.fa("timer", azione="salta")
    assert turni == [ana.id, ben.id, ana.id, cleo.id, ben.id, ana.id]


def test_quiz_da_un_mazzo_di_carte_e_da_soli():
    ana = Amico("Ana")
    codice = ana.crea("quiz_round")
    ana.entra(codice)
    uguali = [{"fronte": "a", "retro": "Same"}, {"fronte": "b", "retro": "same "}]
    assert ana.rifiutato("gioco", azione="prepara", carte=uguali) == "mancano_domande"
    carte = []
    for numero in range(5):
        carte.append({"id": str(numero), "fronte": "front" + str(numero), "retro": "back" + str(numero)})
    ana.fa("gioco", azione="prepara", carte=carte)
    ana.fa("timer", azione="avvia")
    for numero in range(1, 6):
        domanda = gioco_di(codice)["domanda"]
        assert len(domanda["scelte"]) == 4
        giusta = domanda["scelte"].index("back" + str(numero - 1))
        ana.fa("gioco", azione="rispondi", numero=numero, scelta=giusta)
        assert fase_di(codice) == "risposta"
        passano(modalita.SECONDI_RISPOSTA)
    assert fase_di(codice) == "fine"
    assert gioco_di(codice)["punti"] == {ana.id: 50}


def test_team_battle_in_tre():
    codice, ana, ben, cleo = in_tre("team_battle")
    passano(1)
    assert gioco_di(codice)["squadre"] == {ana.id: "A", ben.id: "B", cleo.id: "A"}
    assert ben.rifiutato("gioco", azione="squadra", id_utente=ben.id, squadra="A") == "permesso_negato"
    ana.fa("gioco", azione="squadra", id_utente=ana.id, squadra="B")
    ana.fa("gioco", azione="prepara", domande=DOMANDE)
    ana.fa("timer", azione="avvia")
    assert gioco_di(codice)["squadre"] == {ana.id: "B", ben.id: "B", cleo.id: "A"}
    assert ana.rifiutato("gioco", azione="squadra", id_utente=ana.id, squadra="A") == "mossa_non_valida"

    dora = Amico("Dora")  # arriva a partita iniziata: va dove sono in meno
    dora.entra(codice)
    passano(1)
    assert gioco_di(codice)["squadre"][dora.id] == "A"
    for amico, scelta in [(ana, 1), (ben, 0), (cleo, 1), (dora, 1)]:
        amico.fa("gioco", azione="rispondi", numero=1, scelta=scelta)
    assert fase_di(codice) == "risposta"
    assert gioco_di(codice)["punti_squadre"] == {"A": 10, "B": 5}
    assert_niente_risposte(ben.leggi())


def test_team_battle_da_soli_contro_il_mazzo():
    ana = Amico("Ana")
    codice = ana.crea("team_battle")
    ana.entra(codice)
    ana.fa("gioco", azione="prepara", domande=DOMANDE)
    ana.fa("timer", azione="avvia")
    for numero, scelta in [(1, 1), (2, 1), (3, 0)]:  # una giusta e due sbagliate
        ana.fa("gioco", azione="rispondi", numero=numero, scelta=scelta)
        passano(modalita.SECONDI_RISPOSTA)
    assert fase_di(codice) == "fine"
    assert gioco_di(codice)["punti_squadre"] == {"A": 10, "B": 20}


def test_mosse_di_gioco_fuori_posto():
    codice, ana, ben, cleo = in_tre("sprint")
    assert ana.rifiutato("gioco", azione="rispondi", numero=1, scelta=1) == "mossa_non_valida"
    ana.canale.send_json({"tipo": "gioco", "azione": "inventata"})
    assert ana.canale.receive_json()["codice"] == "messaggio_sbagliato"


CARTE = [
    {"id": "c1", "fronte": "Mitosis", "retro": "SEGRETO one"},
    {"id": "c2", "fronte": "Meiosis", "retro": "SEGRETO two"},
]


def test_flashcard_in_tre():
    codice, ana, ben, cleo = in_tre("flashcard_review")
    assert ana.rifiutato("timer", azione="avvia") == "mancano_domande"
    ana.fa("gioco", azione="prepara", carte=CARTE)
    ana.fa("timer", azione="avvia")
    assert ben.rifiutato("gioco", azione="voto", voto="easy") == "mossa_non_valida"
    ana.fa("gioco", azione="gira")
    ana.fa("gioco", azione="gira")  # due volte vale una
    ben.fa("gioco", azione="gira")
    for messaggio in cleo.leggi():
        assert "SEGRETO" not in json.dumps(messaggio)
    assert gioco_di(codice)["carta"] == {"id": "c1", "fronte": "Mitosis", "retro": None}

    cleo.fa("gioco", azione="gira")
    assert fase_di(codice) == "retro"
    assert gioco_di(codice)["carta"]["retro"] == "SEGRETO one"
    ana.fa("gioco", azione="voto", voto="easy")
    ben.fa("gioco", azione="voto", voto="again")
    assert gioco_di(codice)["hanno_votato"] == [ana.id, ben.id]
    cleo.fa("gioco", azione="voto", voto="good")

    # la seconda carta finisce il tempo da sola, senza voti
    assert gioco_di(codice)["carta"]["id"] == "c2"
    passano(2 * modalita.SECONDI_CARTA)

    # la prima torna in fondo, ma una volta sola
    assert gioco_di(codice)["carta"]["id"] == "c1"
    assert [gioco_di(codice)["numero"], gioco_di(codice)["totale"]] == [3, 3]
    passano(modalita.SECONDI_CARTA)
    for amico in [ana, ben, cleo]:
        amico.fa("gioco", azione="voto", voto="again")
    assert fase_di(codice) == "fine"


def test_flashcard_da_soli():
    ana = Amico("Ana")
    codice = ana.crea("flashcard_review")
    ana.entra(codice)
    ana.fa("gioco", azione="prepara", carte=CARTE)
    ana.fa("timer", azione="avvia")
    for _ in CARTE:
        ana.fa("gioco", azione="gira")
        ana.fa("gioco", azione="voto", voto="good")
    assert fase_di(codice) == "fine"
    ana.fa("timer", azione="avvia")  # lo stesso mazzo da capo
    assert gioco_di(codice)["numero"] == 1


def test_teach_it_in_tre():
    codice, ana, ben, cleo = in_tre("teach_it")
    cleo.fa("gioco", azione="argomento", testo="Photosynthesis")
    ana.fa("timer", azione="avvia")
    assert gioco_di(codice) == {"chi": ana.id, "argomenti": {cleo.id: "Photosynthesis"}, "prossimi": [ben.id, cleo.id]}
    assert [fase_di(codice), secondi_rimasti(codice)] == ["spiega", 300]
    passano(300)
    assert [fase_di(codice), secondi_rimasti(codice)] == ["domande", 180]
    passano(180)

    # tocca a Ben: può scrivere e dare la parola anche se è uno student, solo finché spiega
    assert gioco_di(codice)["chi"] == ben.id
    assert scheda(codice, ben)["permessi"] == ["lavagna", "schermo"]
    ben.fa("passa_turno", id_utente=cleo.id)
    assert stato_di(codice)["turno"] == cleo.id

    ben.canale.send_json({"tipo": "esci"})  # se ne va a metà: si passa subito a chi viene dopo
    ana.leggi()
    passano(1)
    assert [fase_di(codice), gioco_di(codice)["chi"]] == ["spiega", cleo.id]
    assert stato_di(codice)["turno"] is None  # la parola data da Ben finisce con lui
    ana.fa("timer", azione="salta")
    ana.fa("timer", azione="salta")
    assert fase_di(codice) == "fine"
    assert gioco_di(codice)["chi"] is None
    assert scheda(codice, cleo)["permessi"] == []


def test_teach_it_da_soli_e_chi_cade_tiene_il_turno():
    ana = Amico("Ana")
    codice = ana.crea("teach_it", {"minuti_spiega": 2, "minuti_domande": 1})
    ana.entra(codice)
    ana.fa("timer", azione="avvia")
    ana.cade()
    passano(60)
    assert fase_di(codice) == "spiega"
    ana.entra(codice)
    passano(60)
    assert fase_di(codice) == "domande"
    passano(60)
    assert fase_di(codice) == "fine"


def minuti_totali(id_esame: str, tempo_extra: str, con_riposi: bool) -> float:
    totale = 0
    for titolo, minuti in modalita.sezioni_esame(id_esame, tempo_extra):
        if con_riposi or titolo != modalita.RIPOSO:
            totale = totale + minuti
    return totale


def test_tempi_degli_esami():
    assert minuti_totali("sat", "1", False) == 134  # le 2 ore e 14 del SAT vero
    assert minuti_totali("sat", "1", True) == 144
    assert minuti_totali("sat", "1.5", False) == 202
    assert minuti_totali("sat", "1.5", True) == 222
    assert minuti_totali("sat", "2", False) == 268
    assert minuti_totali("sat", "2", True) == 298
    assert minuti_totali("act", "1", False) == 125
    assert minuti_totali("act_science", "1", False) == 165
    assert minuti_totali("act", "1.5", True) == 125 * 1.5 + 15
    totali_ap = {
        "ap_calculus_ab": 190,
        "ap_statistics": 180,
        "ap_biology": 180,
        "ap_chemistry": 195,
        "ap_physics_1": 180,
        "ap_computer_science_a": 180,
        "ap_us_history": 195,
        "ap_world_history": 195,
        "ap_us_government": 180,
        "ap_human_geography": 135,
        "ap_psychology": 160,
        "ap_english_language": 195,
    }
    for id_esame, totale in totali_ap.items():
        assert minuti_totali(id_esame, "1", False) == totale
        assert minuti_totali(id_esame, "2", True) == totale * 2 + 10
    assert len(totali_ap) + 3 == len(modalita.ESAMI)


def test_rotta_esami():
    ana = Amico("Ana")
    assert client.get("/api/esami").status_code == 401
    elenco = client.get("/api/esami", headers=ana.intestazione).json()
    assert elenco[0]["id"] == "sat"
    assert elenco[0]["sezioni"][2] == {"titolo": "Break", "minuti": 10, "riposo": True}
    dati = {"nome": "x", "modalita": "exam_sim", "impostazioni": {"esame": "inventato"}}
    assert client.post("/api/stanze", json=dati, headers=ana.intestazione).status_code == 422


def test_exam_sim_in_tre():
    codice, ana, ben, cleo = in_tre("exam_sim", {"esame": "act", "tempo_extra": "1.5"})
    ana.fa("timer", azione="avvia")
    timer = cleo.ricevuto("stato")["stato"]["timer"]
    assert [timer["fase"], timer["titolo"], timer["giro"], timer["giri"]] == ["esame", "English", 1, 3]
    assert secondi_rimasti(codice) == 52.5 * 60
    assert ana.rifiutato("timer", azione="pausa") == "mossa_non_valida"
    assert ben.rifiutato("chat", testo="what is number 4?") == "silenzio"
    ana.fa("timer", azione="salta")
    passano(75 * 60)
    assert [fase_di(codice), secondi_rimasti(codice)] == ["riposo", 15 * 60]
    time.sleep(stanze.PAUSE["chat"])
    ben.fa("chat", testo="that was hard")
    assert cleo.ricevuto("chat")["testo"] == "that was hard"
    passano(15 * 60)
    assert stato_di(codice)["timer"]["titolo"] == "Reading"
    passano(60 * 60)
    assert fase_di(codice) == "fine"


def test_exam_sim_da_soli_con_pause_libere():
    ana = Amico("Ana")
    codice = ana.crea("exam_sim", {"esame": "sat", "tempo_extra": "2", "pause_libere": True})
    ana.entra(codice)
    ana.fa("timer", azione="avvia")
    ana.fa("timer", azione="pausa")
    passano(600)
    ana.fa("timer", azione="avvia")
    assert secondi_rimasti(codice) == 64 * 60
    passano(298 * 60)  # recupera tutte le sezioni in un colpo solo
    assert fase_di(codice) == "fine"


def test_cambiare_modalita_senza_uscire():
    codice, ana, ben, cleo = in_tre()
    ana.fa("ruolo", id_utente=ben.id, ruolo="teacher")
    ana.fa("tratto", **tratto("a1", [[0.1, 0.1]]))
    ana.fa("timer", azione="avvia")
    assert ana.rifiutato("modalita", modalita="teach_it") == "mossa_non_valida"  # la sessione è in corso
    ana.fa("timer", azione="salta")
    assert ben.rifiutato("modalita", modalita="teach_it") == "permesso_negato"  # nemmeno un teacher

    ana.fa("modalita", modalita="quiz_round", impostazioni={"secondi_domanda": 45})
    stato = ben.ricevuto("stato")["stato"]
    assert stato["modalita"] == "quiz_round"
    assert stato["impostazioni"]["secondi_domanda"] == 45
    assert stato["timer"]["fase"] == "attesa"
    assert stato["gioco"]["totale"] == 0
    # tutto il resto è rimasto com'era
    assert len(stato["persone"]) == 3
    assert scheda(codice, ben)["ruolo"] == "teacher"
    assert list(disegno_di(codice)) == ["a1"]
    assert ana.rifiutato("timer", azione="avvia") == "mancano_domande"
    ana.fa("gioco", azione="prepara", domande=[{"testo": "2+2?", "scelte": ["4", "5"], "giusta": 0}])
    ana.fa("timer", azione="avvia")
    assert stato_di(codice)["timer"]["fase"] == "domanda"


def test_ogni_modalita_parte_dopo_ogni_altra(monkeypatch):
    """Nella stessa stanza, una dopo l'altra: non deve restare niente della modalità di prima."""
    monkeypatch.setattr(stanze, "MESSAGGI_AL_SECONDO", 10_000)  # sono quasi 2000 messaggi: a 40 al secondo, 45 secondi
    codice, ana, ben, cleo = in_tre()
    nomi = stanze.MODALITA.split("|")
    carte = [{"fronte": "uno", "retro": "one"}, {"fronte": "due", "retro": "two"}]
    for prima in nomi:
        for dopo in nomi:
            for nome in [prima, dopo]:
                ana.fa("modalita", modalita=nome)
                if nome == "libera":
                    continue  # non ha niente da far partire
                if nome in ["quiz_round", "team_battle", "flashcard_review"]:
                    ana.fa("gioco", azione="prepara", carte=carte)
                ana.fa("timer", azione="avvia")
                assert stato_di(codice)["timer"]["fase"] not in ["attesa", "fine"]
                while stato_di(codice)["timer"]["fase"] != "fine":
                    ana.fa("timer", azione="salta")


def test_modalita_libera():
    codice, ana, ben, cleo = in_tre("libera")
    for azione in ["avvia", "pausa", "salta"]:
        assert ana.rifiutato("timer", azione=azione) == "mossa_non_valida"
    assert ana.rifiutato("gioco", azione="prepara", domande=[]) == "mossa_non_valida"
    assert ana.rifiutato("gioco", azione="gira") == "mossa_non_valida"
    passano(3600)
    assert stato_di(codice)["timer"]["fase"] == "attesa"
    assert stato_di(codice)["gioco"] == {}

    # lavagna e chat ci sono, e si può passare a studiare e tornare indietro
    ana.fa("tratto", **tratto("a1", [[0.1, 0.1]]))
    ana.fa("chat", testo="hi")
    assert ben.ricevuto("chat")["testo"] == "hi"
    ana.fa("modalita", modalita="sprint")
    ana.fa("timer", azione="avvia")
    assert ana.rifiutato("modalita", modalita="libera") == "mossa_non_valida"  # prima si finisce la sessione
    ana.fa("timer", azione="salta")
    ana.fa("modalita", modalita="libera")
    assert stato_di(codice)["timer"]["fase"] == "attesa"
    assert list(disegno_di(codice)) == ["a1"]


async def finiscono_i_lavori() -> None:
    """Aspetta quello che il server ha lasciato fare al database mentre andava avanti."""
    await asyncio.gather(*stanze.compiti_in_corso)


def test_si_conta_ogni_mezzo_minuto_in_ogni_modalita(monkeypatch):
    chiamate = []

    def finta(codice_stanza: str, id_presenti: list[str], id_aula: str) -> None:
        chiamate.append(id_presenti)

    monkeypatch.setattr(progressi, "segna_studio", finta)
    codice, ana, ben, cleo = in_tre("libera")
    passano(30)
    passano(10)  # non è ancora ora
    with pytest.raises(WebSocketDisconnect):
        cleo.fa("esci")
    passano(20)
    ben.cade()
    passano(30)  # chi resta solo nell'aula di tre non sta studiando insieme
    client.portal.call(finiscono_i_lavori)
    assert chiamate == [[ana.id, ben.id, cleo.id], [ana.id, ben.id]]

    ben.entra(codice)
    ana.fa("modalita", modalita="sprint")
    passano(30)
    client.portal.call(finiscono_i_lavori)
    assert chiamate[2:] == [[ana.id, ben.id]]

    # nella propria aula invece conta anche da soli
    dora = Amico("Dora")
    dora.entra(dora.crea("sprint"))
    passano(30)
    client.portal.call(finiscono_i_lavori)
    assert [dora.id] in chiamate[3:]


def streak_dopo_mezzo_minuto(ana: Amico, ben: Amico) -> list[int]:
    """Quella del gruppo di Ana e quella tra Ana e Ben."""
    passano(30)
    client.portal.call(finiscono_i_lavori)
    gruppo = client.get("/api/gruppi", headers=ana.intestazione).json()[0]
    for amico in client.get("/api/amici", headers=ana.intestazione).json():
        if amico["id"] == ben.id:
            return [gruppo["streak"], amico["streak_insieme"]]
    raise AssertionError("Ben non è tra gli amici di Ana")


def test_vale_da_dieci_minuti_senza_aspettare_che_si_esca():
    """Con il vero progressi.py: streak di coppia, streak del gruppo e bonus."""
    id_gruppo, ana, ben, cleo = gruppo_di_tre()
    codice = studia_insieme(ana, id_gruppo)
    sessioni = {}
    # il server perdona mezzo minuto: chi resta dieci minuti li ha di sicuro al controllo prima di uscire
    for amico, secondi in [(ana, 570), (ben, 500), (cleo, 60)]:
        amico.entra(codice)
        sessioni[amico.id] = apre_sessione(amico, codice, secondi, "libera")

    assert streak_dopo_mezzo_minuto(ana, ben) == [0, 0]
    ha_gia_studiato(ben, sessioni[ben.id], 570)
    assert streak_dopo_mezzo_minuto(ana, ben) == [1, 1]
    assert streak_dopo_mezzo_minuto(ana, ben) == [1, 1]  # rifatto: non conta doppio

    bonus = []
    for amico in [ana, ben, cleo]:
        indirizzo = f"/api/sessioni/{sessioni[amico.id]}/fine"
        riepilogo = client.post(indirizzo, json={}, headers=amico.intestazione).json()
        bonus.append(riepilogo["dettaglio_monete"]["gruppo"])
    assert bonus == [3, 3, 0]


def oggetti_in_scena(codice: str) -> list[str]:
    client.portal.call(finiscono_i_lavori)
    return stato_di(codice)["stanza_mese"]["oggetti"]


def studiano_abbastanza(codice: str, *amici: Amico) -> None:
    for amico in amici:
        apre_sessione(amico, codice, 570, "libera")
    passano(30)
    client.portal.call(finiscono_i_lavori)


def test_la_stanza_passa_all_aula_di_chi_c_e():
    """Da sola, in due, in tre: ogni volta un'altra aula con i suoi oggetti, ma sempre la stessa chiamata."""
    ana = Amico("Ana")
    ben = Amico("Ben")
    cleo = Amico("Cleo")
    diventano_amici(ana, ben)
    diventano_amici(ben, cleo)
    codice = ana.crea("libera")
    ana.entra(codice)
    ana.fa("tratto", **tratto("a1", [[0.1, 0.1]]))
    assert stato_di(codice)["id_aula"] is None
    studiano_abbastanza(codice, ana)
    di_ana = oggetti_in_scena(codice)
    assert len(di_ana) == 1  # arriva mentre si studia, anche da soli
    assert le_mie_aule(ana)[0]["stanza_mese"]["oggetto_di_oggi"] == di_ana[0]

    ben.entra(codice)
    in_due = stato_di(codice)["id_aula"]
    assert in_due == aula_con(ben, ana)
    assert oggetti_in_scena(codice) == []
    assert ben.ricevuto("stato")["stato"]["id_aula"] == in_due
    studiano_abbastanza(codice, ana, ben)
    della_coppia = oggetti_in_scena(codice)
    assert len(della_coppia) == 1
    assert client.get("/api/amici", headers=ana.intestazione).json()[0]["stanza_mese"]["oggetti"] == della_coppia

    # Cleo la aggiunge Ben: con Ana non è nemmeno amica
    assert chiama(codice, ben, cleo) == "ok"
    cleo.entra(codice)
    in_tre_id = stato_di(codice)["id_aula"]
    assert in_tre_id not in [None, in_due]
    assert oggetti_in_scena(codice) == []
    for amico in [ana, ben, cleo]:
        aula = le_mie_aule(amico)[0]
        assert [aula["id"], aula["codice_stanza"], len(aula["dentro"])] == [in_tre_id, codice, 3]
    assert list(disegno_di(codice)) == ["a1"]  # la lavagna è ancora quella

    # chi esce, cade o rientra non cambia l'aula, e nelle altre se ne può aprire una nuova
    with pytest.raises(WebSocketDisconnect):
        cleo.fa("esci")
    ben.cade()
    assert stato_di(codice)["id_aula"] == in_tre_id
    ben.entra(codice)
    cleo.entra(codice)
    assert stato_di(codice)["id_aula"] == in_tre_id
    assert ben.crea("libera", id_aula=in_due) != codice
    assert ana.crea("libera", id_aula=in_tre_id) == codice

    # dopo un riavvio la stanza è ancora nella sua aula
    passano(1)
    stanze.stanze_aperte.clear()
    assert client.get(f"/api/stanze/{codice}", headers=ana.intestazione).json()["id_aula"] == in_tre_id


# --- quali aule mostra Study Rooms ---


def visibili(amico: Amico) -> list[str | None]:
    """Gli id delle aule che la pagina mostra. None è la propria, da soli."""
    viste = []
    for aula in le_mie_aule(amico):
        if not aula["nascosta"]:
            viste.append(aula["id"])
    return viste


def aula_di_passaggio(*amici: Amico) -> str:
    """Si trovano insieme per poco e poi vanno via: la giornata lì non è valsa. Restituisce l'id dell'aula."""
    codice = amici[0].crea("libera")
    for amico in amici:
        amico.entra(codice)
    id_aula = stato_di(codice)["id_aula"]
    se_ne_vanno(*amici)
    return id_aula


def test_dopo_una_sessione_in_sei_non_restano_le_aule_di_passaggio():
    amici = []
    for nome in ["Ana", "Ben", "Cleo", "Dario", "Eva", "Fabio"]:
        amici.append(Amico(nome))
    codice = amici[0].crea("libera")
    for amico in amici:
        amico.entra(codice)
    in_sei = stato_di(codice)["id_aula"]

    # per il server ognuno ha la propria e una per ogni persona arrivata con lui o dopo. La pagina ne mostra due
    quante = []
    for amico in amici:
        quante.append(len(le_mie_aule(amico)))
        assert visibili(amico) == [in_sei, None]
    assert quante == [6, 6, 5, 4, 3, 2]

    # sono stati lì poco: chiusa la stanza resta solo la propria, ma niente è stato cancellato
    se_ne_vanno(*amici)
    for amico in amici:
        assert visibili(amico) == [None]
    assert len(le_mie_aule(amici[0])) == 6

    # si ritrovano, e stavolta la giornata vale: è l'aula di prima, e resta in vista
    codice = amici[0].crea("libera")
    for amico in amici:
        amico.entra(codice)
    assert stato_di(codice)["id_aula"] == in_sei
    studiano_abbastanza(codice, *amici)
    se_ne_vanno(*amici)
    for amico in amici:
        assert visibili(amico) == [None, in_sei]


def test_coppie_e_gruppi_si_vedono_sempre():
    id_gruppo, ana, ben, cleo = gruppo_di_tre()
    # mai usate: la propria, le due amiche, il gruppo
    assert len(visibili(ana)) == 4
    assert aula_del_gruppo(ana, id_gruppo) in visibili(ana)

    # Ben e Cleo si sono trovati con un codice, senza essere amici: la loro compare quando lo diventano
    in_due = aula_di_passaggio(ben, cleo)
    assert in_due not in visibili(ben)
    diventano_amici(ben, cleo)
    assert in_due in visibili(ben)
    assert in_due in visibili(cleo)


def test_l_aula_aperta_a_mano_si_vede_sempre():
    ana = Amico("Ana")
    ben = Amico("Ben")
    cleo = Amico("Cleo")
    diventano_amici(ana, ben)
    diventano_amici(ana, cleo)
    in_tre_id = aula_di_passaggio(ana, ben, cleo)
    assert in_tre_id not in visibili(ana)

    # sceglierla dalla pagina la fa ricomparire, e usarla per poco non la nasconde di nuovo
    assert aula_con(ana, ben, cleo) == in_tre_id
    assert aula_di_passaggio(ana, ben, cleo) == in_tre_id
    for amico in [ana, ben, cleo]:
        assert in_tre_id in visibili(amico)


def test_l_aula_con_qualcuno_dentro_si_vede_sempre():
    codice, ana, ben, cleo = in_tre()
    in_tre_id = stato_di(codice)["id_aula"]
    # Cleo è caduta: la ritrova finché la stanza è aperta, anche da vuota, perché c'è ancora la lavagna
    cleo.cade()
    assert visibili(cleo) == [in_tre_id, None]
    ana.cade()
    ben.cade()
    passano(stanze.SECONDI_STANZA_VUOTA - 10)
    assert in_tre_id in visibili(cleo)
    passano(11)
    assert visibili(cleo) == [None]


@pytest.mark.parametrize("cosa", ["documenti", "mazzi", "mappe"])
def test_l_aula_con_gli_appunti_di_qualcuno_si_vede_sempre(cosa):
    ana = Amico("Ana")
    ben = Amico("Ben")
    cleo = Amico("Cleo")
    in_tre_id = aula_di_passaggio(ana, ben, cleo)
    dati = {"titolo": "Cells", "nome": "Cells", "id_aula": in_tre_id}
    messo = client.post(f"/api/{cosa}", json=dati, headers=ben.intestazione)
    assert messo.status_code == 200, messo.text
    # la vedono tutti: quegli appunti sono anche loro
    assert visibili(ana) == [None, in_tre_id]
    client.delete(f"/api/{cosa}/{messo.json()['id']}", headers=ben.intestazione)
    assert visibili(ana) == [None]


def test_nell_aula_di_due_chi_arriva_dopo_trova_la_stessa_stanza():
    ana = Amico("Ana")
    ben = Amico("Ben")
    diventano_amici(ana, ben)
    in_due = aula_con(ana, ben)
    codice = ana.crea("libera", id_aula=in_due)
    ana.entra(codice)
    assert ben.crea("sprint", id_aula=in_due) == codice
    ben.entra(codice)
    assert [stato_di(codice)["id_aula"], stato_di(codice)["modalita"]] == [in_due, "libera"]
    # tolta l'amicizia l'aula non c'è più, ma chi sta parlando non viene buttato fuori
    client.delete(f"/api/amici/{ben.id}", headers=ana.intestazione)
    studiano_abbastanza(codice, ana, ben)
    ana.fa("chat", testo="hi")
    assert ben.ricevuto("chat")["testo"] == "hi"
    dati = {"nome": "Bio study", "modalita": "libera", "id_aula": in_due}
    risposta = client.post("/api/stanze", json=dati, headers=ana.intestazione)
    assert risposta.json()["detail"]["codice"] == "aula_sconosciuta"


def test_entrano_in_quattro_nello_stesso_istante():
    ana = Amico("Ana")
    codice = ana.crea("libera")
    ana.entra(codice)
    altri = []
    for nome in ["Ben", "Cleo", "Dario", "Eva"]:
        altri.append(Amico(nome))
    with ThreadPoolExecutor() as fili:
        for benvenuto in fili.map(Amico.entra, altri, [codice] * 4):
            assert benvenuto["tipo"] == "benvenuto"
    persone = set()
    for persona in le_mie_aule(ana)[0]["persone"]:
        persone.add(persona["id"])
    assert len(persone) == 5
    assert le_mie_aule(ana)[0]["id"] == stato_di(codice)["id_aula"]
    with Database() as db:
        assert len(db.leggi_tutti("SELECT * FROM stanze_aule WHERE codice = ?", (codice,))) == 1


def test_nella_stanza_del_gruppo_ci_sono_gli_oggetti_del_gruppo():
    id_gruppo, ana, ben, cleo = gruppo_di_tre()
    codice = studia_insieme(ana, id_gruppo)
    ana.entra(codice)
    assert oggetti_in_scena(codice) == []
    ben.entra(codice)
    studiano_abbastanza(codice, ana, ben)
    del_gruppo = client.get("/api/gruppi", headers=ana.intestazione).json()[0]["stanza_mese"]["oggetti"]
    assert len(del_gruppo) == 1
    assert oggetti_in_scena(codice) == del_gruppo


def test_un_amico_vede_dove_studio_solo_se_ci_puo_entrare():
    id_gruppo, ana, ben, cleo = gruppo_di_tre()
    dario = Amico("Dario")
    diventano_amici(ana, dario)
    codice = studia_insieme(ana, id_gruppo)
    ana.entra(codice)
    apre_sessione(ana, codice, 60, "libera")
    visti = []
    for amico in [ben, dario]:
        presenza = client.get("/api/amici", headers=amico.intestazione).json()[0]["presenza"]
        assert presenza["stato"] == "studying"
        visti.append(presenza["codice_stanza"])
    assert visti == [codice, ""]


def test_senza_database_la_scena_resta_senza_oggetti(monkeypatch):
    def rotta(id_aula: str) -> dict:
        raise ConnectionError("database spento")

    monkeypatch.setattr(stanze, "leggi_oggetti", rotta)
    codice, ana, ben, cleo = in_tre("libera")
    client.portal.call(finiscono_i_lavori)
    assert stato_di(codice)["stanza_mese"] is None
    ana.fa("chat", testo="hi")
    assert ben.ricevuto("chat")["testo"] == "hi"


def test_la_modalita_libera_conta_come_studio():
    codice, ana, ben, cleo = in_tre("libera")
    # senza "minuti_previsti": la stanza vuota non ha una durata
    dati = {"modalita": "libera", "codice_stanza": codice}
    sessione = client.post("/api/sessioni", json=dati, headers=ana.intestazione)
    assert sessione.status_code == 200
    battito = client.post(f"/api/sessioni/{sessione.json()['id_sessione']}/battito", headers=ana.intestazione)
    assert battito.status_code == 200


def test_il_bonus_di_gruppo_vale_anche_dopo_il_cambio(monkeypatch):
    chiamate = []

    def finta(codice_stanza: str, id_presenti: list[str], id_aula: str) -> None:
        chiamate.append(id_presenti)

    monkeypatch.setattr(progressi, "segna_studio", finta)
    codice, ana, ben, cleo = in_tre()
    for nome in ["flow", "sprint"]:
        ana.fa("modalita", modalita=nome)
        ana.fa("timer", azione="avvia")
        ana.fa("timer", azione="salta")
        messaggio = ben.canale.receive_json()
        while messaggio["tipo"] != "sessione_finita":
            messaggio = ben.canale.receive_json()
    assert len(chiamate) == 2  # una volta per ogni sessione


# --- "Still here?" ---


def leggi_conto(id_sessione: str) -> list[int]:
    client.portal.call(finiscono_i_lavori)
    with Database() as db:
        sessione = db.leggi_uno("SELECT secondi, monete FROM sessioni WHERE id = ?", (id_sessione,))
    return [sessione["secondi"], sessione["monete"]]


def test_still_here_da_soli_e_senza_voce():
    """Il giro intero con il vero progressi.py: domanda, risposta, silenzio, ritorno."""
    ana = Amico("Ana")
    codice = ana.crea("libera")
    ana.entra(codice)
    id_sessione = apre_sessione(ana, codice, 2400, "libera")
    passano(stanze.SECONDI_TRA_DOMANDE - 10)
    ana.fa("ci_sono")  # nessuno gliel'ha ancora chiesto: i 45 minuti non ripartono
    ana.leggi()
    passano(10)
    assert ana.ricevuto("stato") is not None
    assert scheda(codice, ana)["rispondi_entro"] is not None
    assert not scheda(codice, ana)["assente"]
    ana.fa("ci_sono")
    assert scheda(codice, ana)["rispondi_entro"] is None

    # risponde: quello che ha fatto fin qui è suo. Intanto può essere passato un secondo vero, o due
    contato = leggi_conto(id_sessione)
    assert 2400 <= contato[0] <= 2402
    assert contato[1] == 30
    with Database() as db:
        db.esegui("UPDATE sessioni SET secondi = 5400, monete = 80 WHERE id = ?", (id_sessione,))
    passano(stanze.SECONDI_TRA_DOMANDE)
    passano(stanze.SECONDI_PER_RISPONDERE)
    assert scheda(codice, ana)["assente"]
    assert scheda(codice, ana)["rispondi_entro"] is None
    assert leggi_conto(id_sessione) == contato

    # finché non torna non le si chiede altro, e ricaricare la pagina non basta
    ana.cade()
    benvenuto = ana.entra(codice)
    assert benvenuto["stato"]["persone"][0]["assente"]
    passano(stanze.SECONDI_TRA_DOMANDE)
    assert scheda(codice, ana)["rispondi_entro"] is None
    assert progressi.assenti == {(codice, ana.id)}
    ana.fa("ci_sono")
    assert not scheda(codice, ana)["assente"]
    assert progressi.assenti == set()


def test_still_here_chi_arriva_dopo_e_chi_esce():
    codice, ana, ben, cleo = in_tre()
    with pytest.raises(WebSocketDisconnect):
        cleo.fa("esci")
    passano(60)
    cleo.entra(codice)
    passano(stanze.SECONDI_TRA_DOMANDE - 60)
    assert scheda(codice, ana)["rispondi_entro"] is not None
    assert scheda(codice, cleo)["rispondi_entro"] is None
    passano(stanze.SECONDI_PER_RISPONDERE)
    assert len(progressi.assenti) == 2
    with pytest.raises(WebSocketDisconnect):
        ana.fa("esci")
    aspetta_compiti()
    assert progressi.assenti == {(codice, ben.id)}

    # un riavvio del server non lo fa tornare presente
    client.portal.call(stanze.salva, stanze.stanze_aperte[codice])
    progressi.assenti.clear()
    assert stanze.leggi_stanza(codice)["persone"][ben.id]["presenza"]["assente"]
    assert progressi.assenti == {(codice, ben.id)}


# --- chi lascia la stanza chiude anche la sessione di studio ---


def ultimo_battito_fa(id_sessione: str, secondi: int) -> None:
    momento = progressi.ora() - timedelta(seconds=secondi)
    with Database() as db:
        db.esegui(
            "UPDATE sessioni SET inizio = ?, ultimo_battito = ? WHERE id = ?",
            (momento.isoformat(timespec="seconds"), momento.isoformat(timespec="seconds"), id_sessione),
        )


def stato_sessione(id_sessione: str) -> list:
    """[stato, secondi della sessione, secondi della giornata, monete della persona]"""
    aspetta_compiti()
    with Database() as db:
        riga = db.leggi_uno(
            """SELECT sessioni.stato, sessioni.secondi, utenti.monete, giorni.secondi AS giornata FROM sessioni
               JOIN utenti ON utenti.id = sessioni.id_utente
               JOIN giorni ON giorni.id_utente = sessioni.id_utente WHERE sessioni.id = ?""",
            (id_sessione,),
        )
    return [riga["stato"], riga["secondi"], riga["giornata"], riga["monete"]]


def test_chi_esce_chiude_la_sessione_anche_se_il_sito_non_lo_dice():
    codice, ana, ben, cleo = in_tre()
    di_ben = apre_sessione(ben, codice, 600)
    di_cleo = apre_sessione(cleo, codice, 600)
    ultimo_battito_fa(di_ben, 20)
    with pytest.raises(WebSocketDisconnect):
        ben.fa("esci")
    stato, secondi, giornata, monete = stato_sessione(di_ben)
    assert stato == "finita"
    assert 620 <= secondi <= 622  # contati fino all'uscita, non solo fino all'ultimo battito
    assert giornata == secondi
    assert monete == MONETE_BENVENUTO + 30
    assert stato_sessione(di_cleo)[0] == "aperta"

    # il sito può dirlo anche lui, prima o dopo: stesso riepilogo e nessuna moneta in più
    riepilogo = client.post(f"/api/sessioni/{di_ben}/fine", headers=ben.intestazione).json()
    assert riepilogo["minuti"] == 10
    assert stato_sessione(di_ben) == ["finita", secondi, secondi, MONETE_BENVENUTO + 30]


def test_chi_non_torna_chiude_la_sessione_senza_minuti_in_piu():
    codice, ana, ben, cleo = in_tre()
    di_ben = apre_sessione(ben, codice, 600)
    ben.cade()
    passano(stanze.SECONDI_PER_RIENTRARE - 10)
    assert stato_sessione(di_ben)[0] == "aperta"
    ultimo_battito_fa(di_ben, stanze.SECONDI_PER_RIENTRARE)
    passano(10)
    assert stato_sessione(di_ben) == ["finita", 600, 600, MONETE_BENVENUTO + 30]


def test_chi_non_c_e_esce_senza_minuti_in_piu():
    codice, ana, ben, cleo = in_tre()
    di_ben = apre_sessione(ben, codice, 600)
    progressi.assenti.add((codice, ben.id))
    ultimo_battito_fa(di_ben, 100)
    with pytest.raises(WebSocketDisconnect):
        ben.fa("esci")
    assert stato_sessione(di_ben) == ["finita", 600, 600, MONETE_BENVENUTO + 30]
    assert progressi.assenti == set()


def test_uscire_non_chiude_la_sessione_di_un_altra_stanza():
    codice, ana, ben, cleo = in_tre()
    altrove = apre_sessione(ben, "ALTRA-1", 600)
    with pytest.raises(WebSocketDisconnect):
        ben.fa("esci")
    assert stato_sessione(altrove)[0] == "aperta"


def test_due_schede_si_passano_la_sessione_senza_perdere_tempo():
    ana = Amico("Ana")
    prima = apre_sessione(ana, "UNA-1", 600)
    ultimo_battito_fa(prima, 25)
    seconda = apre_sessione(ana, "DUE-2", 0)
    stato, secondi, _, _ = stato_sessione(prima)
    assert stato == "finita"
    assert 625 <= secondi <= 627
    assert stato_sessione(seconda)[0] == "aperta"


# --- chiamata ---


@pytest.fixture
def con_livekit(monkeypatch):
    """Chiavi finte: bastano per creare i token, che nessuno spedisce davvero."""
    monkeypatch.setattr(stanze, "LIVEKIT_URL", "wss://prova.example.com")
    monkeypatch.setattr(stanze, "LIVEKIT_API_KEY", "chiave")
    monkeypatch.setattr(stanze, "LIVEKIT_API_SECRET", "segreto-finto-lungo-almeno-32-caratteri")
    # la coda si lega al server della prova in cui è usata: ognuna deve avere la sua
    monkeypatch.setattr(stanze, "coda_chiamata", asyncio.Queue())
    monkeypatch.setattr(stanze, "chiamate_aperte", set())


class LiveKitFinto:
    """Tiene l'elenco di chi è in chiamata e segna quello che il nostro server gli chiede."""

    def __init__(self):
        self.room = self
        self.codice = None  # l'unica stanza con una chiamata
        self.in_chiamata = {}  # id utente -> sorgenti permesse
        self.revoche = {}  # id utente -> secondo: LiveKit rifiuta i token dati prima di allora
        self.richieste = []
        self.cercate = []  # stanze di cui il nostro server ha chiesto chi c'è
        self.guasto = None

    def __call__(self, *chiavi):
        return self  # prende il posto di `api.LiveKitAPI(indirizzo, chiave, segreto)`

    async def __aenter__(self):
        return self

    async def __aexit__(self, *errore):
        return None

    async def list_rooms(self, richiesta):
        elenco = api.ListRoomsResponse()
        if self.codice is not None:
            elenco.rooms.append(api.Room(name=self.codice))
        return elenco

    async def list_participants(self, richiesta):
        self.cercate.append(richiesta.room)
        if self.guasto is not None:
            raise self.guasto
        if richiesta.room != self.codice:
            raise api.ServerError("not_found", "requested room does not exist", status=404)
        elenco = api.ListParticipantsResponse()
        for id_utente, sorgenti in self.in_chiamata.items():
            permesso = api.ParticipantPermission(can_publish_sources=sorgenti)
            elenco.participants.append(api.ParticipantInfo(identity=id_utente, permission=permesso))
        return elenco

    async def update_participant(self, richiesta):
        assert richiesta.permission.can_subscribe and not richiesta.permission.can_publish_data
        self.richieste.append(("permessi", richiesta.identity))
        self.in_chiamata[richiesta.identity] = list(richiesta.permission.can_publish_sources)

    async def remove_participant(self, richiesta):
        self.richieste.append(("togli", richiesta.identity))
        self.revoche[richiesta.identity] = richiesta.revoke_token_ts
        self.in_chiamata.pop(richiesta.identity)
        # come se fosse uscito da solo un attimo prima: per noi non deve essere un errore
        raise api.ServerError("not_found", "participant does not exist", status=404)

    async def delete_room(self, richiesta):
        self.richieste.append(("chiudi", richiesta.room))
        self.codice = None

    def collega(self, livekit: dict) -> None:
        """Come farebbe il sito: entra in chiamata con le sorgenti scritte nel token."""
        dati = apri_token(livekit)
        self.codice = dati["video"]["room"]
        self.in_chiamata[dati["sub"]] = numeri(dati["video"]["canPublishSources"])


def numeri(sorgenti: list[str]) -> list[int]:
    risultato = []
    for sorgente in sorgenti:
        risultato.append(api.TrackSource.Value(sorgente.upper()))
    return risultato


def svuota_coda(finto: LiveKitFinto) -> list:
    """Fa adesso i lavori in attesa e restituisce le richieste partite."""
    finto.richieste = []
    while not stanze.coda_chiamata.empty():
        client.portal.call(stanze.fai_lavoro_chiamata, finto, stanze.coda_chiamata.get_nowait())
    return finto.richieste


def in_tre_in_chiamata():
    finto = LiveKitFinto()
    codice, ana, ben, cleo = in_tre()
    for amico in [ana, ben, cleo]:
        amico.canale.send_json({"tipo": "voce"})
        finto.collega(amico.ricevuto("voce")["livekit"])
        amico.fa("voce_collegata")
    assert svuota_coda(finto) == []  # i token erano già giusti
    return finto, codice, ana, ben, cleo


def apri_token(livekit: dict) -> dict:
    """Il contenuto del token, controllando anche la firma."""
    return jwt.decode(livekit["token"], stanze.LIVEKIT_API_SECRET, algorithms=["HS256"])


SOLO_VOCE = ["microphone", "camera"]
ANCHE_SCHERMO = ["microphone", "camera", "screen_share", "screen_share_audio"]


def test_senza_chiavi_la_stanza_funziona_muta():
    codice, ana, ben, cleo = in_tre()
    ben.canale.send_json({"tipo": "voce"})
    assert ben.ricevuto("voce") == {"tipo": "voce", "livekit": None}
    ana.fa("rispondi_permesso", id_utente=ben.id, cosa="schermo", concesso=True)
    assert scheda(codice, ben)["permessi"] == ["schermo"]


def test_il_token_dice_chi_sei_e_cosa_puoi_trasmettere(con_livekit):
    ana = Amico("Ana")
    ben = Amico("Ben")
    codice = ana.crea()
    livekit = ana.entra(codice)["livekit"]
    assert livekit["indirizzo"] == "wss://prova.example.com"
    assert apri_token(livekit)["video"]["canPublishSources"] == ANCHE_SCHERMO

    dati = apri_token(ben.entra(codice)["livekit"])
    assert dati["sub"] == ben.id
    assert dati["name"] == "Ben"
    assert dati["exp"] - dati["nbf"] == 120
    # l'elenco intero: un diritto in più, per esempio da amministratore, farebbe fallire la prova
    assert dati["video"] == {
        "roomJoin": True,
        "room": codice,
        "canPublish": True,
        "canSubscribe": True,
        "canPublishData": False,
        "canPublishSources": SOLO_VOCE,
    }

    ana.fa("rispondi_permesso", id_utente=ben.id, cosa="schermo", concesso=True)
    ben.canale.send_json({"tipo": "voce"})
    assert apri_token(ben.ricevuto("voce")["livekit"])["video"]["canPublishSources"] == ANCHE_SCHERMO


def test_permesso_dato_e_tolto_durante_la_chiamata(con_livekit):
    finto, codice, ana, ben, cleo = in_tre_in_chiamata()
    ana.fa("rispondi_permesso", id_utente=ben.id, cosa="schermo", concesso=True)
    assert svuota_coda(finto) == [("permessi", ben.id)]
    assert finto.in_chiamata[ben.id] == numeri(ANCHE_SCHERMO)

    ana.fa("mano", alzata=True)  # non cambia cosa si può trasmettere: LiveKit non va disturbato
    assert stanze.coda_chiamata.empty()

    ana.fa("ruolo", id_utente=ben.id, ruolo="student")
    assert svuota_coda(finto) == [("permessi", ben.id)]
    assert finto.in_chiamata[ben.id] == numeri(SOLO_VOCE)


def test_vale_il_permesso_al_momento_dell_invio(con_livekit):
    finto, codice, ana, ben, cleo = in_tre_in_chiamata()
    # dato e subito tolto, con i due lavori ancora in coda: lo schermo non deve aprirsi nemmeno per un attimo
    ana.fa("rispondi_permesso", id_utente=ben.id, cosa="schermo", concesso=True)
    ana.fa("togli_permesso", id_utente=ben.id, cosa="schermo")
    assert stanze.coda_chiamata.qsize() == 2
    assert svuota_coda(finto) == []
    assert finto.in_chiamata[ben.id] == numeri(SOLO_VOCE)


def test_permesso_tolto_tra_il_token_e_il_collegamento(con_livekit):
    finto, codice, ana, ben, cleo = in_tre_in_chiamata()
    ana.fa("ruolo", id_utente=ben.id, ruolo="teacher")
    ben.canale.send_json({"tipo": "voce"})
    livekit = ben.ricevuto("voce")["livekit"]
    ana.fa("ruolo", id_utente=ben.id, ruolo="student")
    svuota_coda(finto)
    finto.collega(livekit)
    ben.fa("voce_collegata")
    assert svuota_coda(finto) == [("permessi", ben.id)]
    assert finto.in_chiamata[ben.id] == numeri(SOLO_VOCE)


def test_chi_esce_o_viene_allontanato_lascia_la_chiamata(con_livekit):
    finto, codice, ana, ben, cleo = in_tre_in_chiamata()
    permessi_di_ben = finto.in_chiamata[ben.id]
    ana.fa("allontana", id_utente=ben.id)
    assert svuota_coda(finto) == [("togli", ben.id)]
    # si ricollega con un token rimasto valido: lo scopre il controllo periodico
    finto.in_chiamata[ben.id] = permessi_di_ben
    stanze.ricontrolla_chiamate()
    assert svuota_coda(finto) == [("togli", ben.id)]

    cleo.cade()
    passano(5)
    assert svuota_coda(finto) == []  # può essere solo un attimo senza rete
    passano(stanze.SECONDI_PER_RIENTRARE)
    assert svuota_coda(finto) == [("togli", cleo.id)]

    ana.cade()
    passano(stanze.SECONDI_PER_RIENTRARE)
    assert svuota_coda(finto) == [("togli", ana.id)]
    passano(stanze.SECONDI_STANZA_VUOTA)
    assert svuota_coda(finto) == [("chiudi", codice)]


def test_quali_token_valgono_ancora_per_chi_esce(con_livekit):
    finto, codice, ana, ben, cleo = in_tre_in_chiamata()
    # allontanato: neanche il token preso in quello stesso secondo deve farlo rientrare
    ben.canale.send_json({"tipo": "voce"})
    ultimo = apri_token(ben.ricevuto("voce")["livekit"])
    ana.fa("allontana", id_utente=ben.id)
    svuota_coda(finto)
    assert ultimo["nbf"] < finto.revoche[ben.id]

    # uscito da solo: se torna subito, il suo token nuovo deve valere
    cleo.canale.send_json({"tipo": "esci"})
    with pytest.raises(WebSocketDisconnect):
        while True:
            cleo.canale.receive_json()
    assert svuota_coda(finto) == [("togli", cleo.id)]
    cleo.entra(codice)
    cleo.canale.send_json({"tipo": "voce"})
    nuovo = apri_token(cleo.ricevuto("voce")["livekit"])
    assert nuovo["nbf"] >= finto.revoche[cleo.id]


def test_dopo_un_riavvio_i_permessi_si_riallineano(con_livekit):
    finto, codice, ana, ben, cleo = in_tre_in_chiamata()
    passano(1)
    stanze.stanze_aperte.clear()
    stanze.chiamate_aperte.clear()
    finto.in_chiamata[ben.id] = numeri(ANCHE_SCHERMO)
    ana.entra(codice)
    stanze.ricontrolla_chiamate()
    assert svuota_coda(finto) == [("permessi", ben.id)]


def test_livekit_non_viene_disturbato_per_le_stanze_senza_chiamata(con_livekit):
    finto, codice, ana, ben, cleo = in_tre_in_chiamata()
    silenziosa, altro_host, altro_student, altra = in_tre()
    finto.cercate = []
    altro_host.fa("rispondi_permesso", id_utente=altro_student.id, cosa="schermo", concesso=True)
    stanze.ricontrolla_chiamate()
    assert svuota_coda(finto) == []
    assert finto.cercate == [codice]

    # un sito manomesso si collega senza dirlo: la chiamata si trova lo stesso
    stanze.chiamate_aperte.clear()
    finto.in_chiamata[cleo.id] = numeri(ANCHE_SCHERMO)
    stanze.ricontrolla_chiamate()
    assert svuota_coda(finto) == [("permessi", cleo.id)]


def ricontrolla(finto: LiveKitFinto) -> list:
    stanze.ricontrolla_chiamate()
    return svuota_coda(finto)


def test_still_here_in_chiamata(con_livekit):
    finto, codice, ana, ben, cleo = in_tre_in_chiamata()
    assert scheda(codice, ben)["in_chiamata"]
    passano(stanze.SECONDI_TRA_DOMANDE)
    ana.fa("ci_sono")
    cleo.fa("ci_sono")
    passano(stanze.SECONDI_PER_RISPONDERE - 10)
    assert ricontrolla(finto) == []
    passano(10)
    # esce subito dalla chiamata, ma resta nella stanza
    assert svuota_coda(finto) == [("togli", ben.id)]
    assert scheda(codice, ben)["collegato"]
    assert not scheda(codice, ben)["in_chiamata"]
    assert scheda(codice, ben)["assente"]
    assert scheda(codice, ana)["in_chiamata"]

    # rientrare in chiamata vale come risposta, e per altri 45 minuti nessuno gli chiede niente
    ben.canale.send_json({"tipo": "voce"})
    accesso = ben.ricevuto("voce")["livekit"]
    assert apri_token(accesso)["nbf"] >= finto.revoche[ben.id]
    finto.collega(accesso)
    ben.fa("voce_collegata")
    assert svuota_coda(finto) == []
    assert not scheda(codice, ben)["assente"]
    passano(stanze.SECONDI_TRA_DOMANDE - 10)
    assert scheda(codice, ben)["rispondi_entro"] is None
    assert scheda(codice, ana)["rispondi_entro"] is not None  # a lei invece tocca di nuovo


def test_still_here_se_nessuno_risponde_la_chiamata_finisce(con_livekit):
    finto, codice, ana, ben, cleo = in_tre_in_chiamata()
    del finto.in_chiamata[ben.id]  # riattacca, ma resta nella stanza
    assert ricontrolla(finto) == []
    assert not scheda(codice, ben)["in_chiamata"]
    passano(stanze.SECONDI_TRA_DOMANDE)
    assert scheda(codice, ben)["rispondi_entro"] is not None  # anche a chi non è in chiamata
    passano(stanze.SECONDI_PER_RISPONDERE)
    assert ricontrolla(finto) == [("togli", ana.id), ("togli", cleo.id)]
    finto.codice = None  # LiveKit chiude da solo le stanze rimaste senza nessuno
    ricontrolla(finto)
    assert stanze.chiamate_aperte == set()
    assert len(stato_di(codice)["persone"]) == 3


def test_una_chiamata_finita_si_dimentica(con_livekit):
    finto, codice, ana, ben, cleo = in_tre_in_chiamata()
    finto.codice = None  # sono usciti tutti dalla chiamata, ma restano nella stanza
    stanze.ricontrolla_chiamate()
    svuota_coda(finto)
    finto.cercate = []
    stanze.ricontrolla_chiamate()
    ana.fa("ruolo", id_utente=ben.id, ruolo="teacher")
    svuota_coda(finto)
    assert finto.cercate == []


def test_livekit_guasto_non_ferma_la_stanza(con_livekit, monkeypatch):
    finto, codice, ana, ben, cleo = in_tre_in_chiamata()
    monkeypatch.setattr(stanze.api, "LiveKitAPI", finto)
    finto.guasto = OSError("LiveKit spento")
    compito = client.portal.start_task_soon(stanze.segui_coda_chiamata)
    ana.fa("ruolo", id_utente=ben.id, ruolo="teacher")
    assert scheda(codice, ben)["ruolo"] == "teacher"
    aspetta_coda_vuota()

    # quando torna, il controllo periodico manda quello che si era perso
    finto.guasto = None
    client.portal.call(stanze.ricontrolla_chiamate)
    aspetta_coda_vuota()
    assert finto.in_chiamata[ben.id] == numeri(ANCHE_SCHERMO)
    compito.cancel()


def aspetta_coda_vuota() -> None:
    for _ in range(100):
        time.sleep(0.02)
        if stanze.coda_chiamata.empty():
            time.sleep(0.05)  # l'ultimo lavoro è uscito dalla coda ma può essere ancora in corso
            return
    raise AssertionError("la coda non si svuota")


# --- lavagna ---

PNG = "data:image/png;base64,iVBORw0KGgo="


def tratto(nome: str, punti: list, foglio: int = 1) -> dict:
    """I campi di un tratto di penna normale."""
    return {
        "foglio": foglio,
        "id": nome,
        "strumento": "penna",
        "colore": "#112233",
        "spessore": 0.005,
        "punti": punti,
    }


def disegno_di(codice: str, numero: int = 1) -> dict:
    """id del tratto -> i suoi punti, come li ha il server."""
    punti = {}
    for nome, salvato in stanze.stanze_aperte[codice]["fogli"][numero - 1]["tratti"].items():
        punti[nome] = salvato["punti"]
    return punti


def test_tratto_continuato_arriva_a_pezzi():
    codice, ana, ben, cleo = in_tre()
    ana.fa("tratto", **tratto("a1", [[0.1, 0.2], [0.123456, 0.2, 0.5]]))
    ana.fa("tratto", **tratto("a1", [[0.3, 0.4]]))
    arrivati = ben.leggi()
    assert arrivati[0]["punti"] == [[0.1, 0.2], [0.1235, 0.2, 0.5]]
    assert arrivati[1]["punti"] == [[0.3, 0.4]]
    assert arrivati[1]["da"] == ana.id
    assert len(arrivati) == 2  # nessuno `stato`: i tratti non lo fanno partire
    assert ana.ricevuto("tratto") is None
    assert len(cleo.leggi()) == 2
    assert len(disegno_di(codice)["a1"]) == 3


def test_senza_permesso_non_si_scrive():
    codice, ana, ben, cleo = in_tre()
    assert ben.rifiutato("tratto", **tratto("b1", [[0.1, 0.1]])) == "permesso_negato"
    assert ben.rifiutato("foglio", foglio=2) == "permesso_negato"
    assert ben.rifiutato("pulisci", foglio=1) == "permesso_negato"
    assert disegno_di(codice) == {}

    # revoca a metà di un tratto: resta quello che c'era, il resto è rifiutato
    ana.fa("rispondi_permesso", id_utente=ben.id, cosa="lavagna", concesso=True)
    ben.fa("tratto", **tratto("b1", [[0.1, 0.1]]))
    ana.fa("togli_permesso", id_utente=ben.id, cosa="lavagna")
    ben.leggi()
    assert ben.rifiutato("tratto", **tratto("b1", [[0.2, 0.2]])) == "permesso_negato"
    assert ben.rifiutato("cancella_tratto", foglio=1, id="b1") == "permesso_negato"
    assert disegno_di(codice) == {"b1": [[0.1, 0.1]]}


def test_cancellare_e_pulire():
    codice, ana, ben, cleo = in_tre()
    ana.fa("rispondi_permesso", id_utente=ben.id, cosa="lavagna", concesso=True)
    ana.fa("tratto", **tratto("a1", [[0.1, 0.1]]))
    ben.fa("tratto", **tratto("b1", [[0.1, 0.1]]))
    ben.fa("tratto", **tratto("b2", [[0.1, 0.1]]))
    assert ben.rifiutato("tratto", **tratto("a1", [[0.2, 0.2]])) == "mossa_non_valida"
    assert ben.rifiutato("cancella_tratto", foglio=1, id="a1") == "permesso_negato"
    assert ben.rifiutato("pulisci", foglio=1) == "permesso_negato"

    ben.fa("cancella_tratto", foglio=1, id="b2")
    ana.fa("cancella_tratto", foglio=1, id="b1")  # l'host cancella anche quelli degli altri
    ana.fa("cancella_tratto", foglio=1, id="b1")  # già cancellato: nessun errore
    assert cleo.ricevuto("cancella_tratto") == {"tipo": "cancella_tratto", "da": ana.id, "foglio": 1, "id": "b1"}
    assert list(disegno_di(codice)) == ["a1"]

    ana.fa("foglio", foglio=1, sfondo=PNG)
    ana.fa("pulisci", foglio=1)
    assert cleo.ricevuto("pulisci") == {"tipo": "pulisci", "da": ana.id, "foglio": 1}
    assert disegno_di(codice) == {}
    assert stanze.stanze_aperte[codice]["fogli"][0]["sfondo"] == PNG
    assert stanze.stanze_aperte[codice]["punti_lavagna"] == 0


def test_fogli_e_sfondo(monkeypatch):
    monkeypatch.setitem(stanze.PAUSE, "foglio", 0)
    codice, ana, ben, cleo = in_tre()
    ana.fa("tratto", **tratto("a1", [[0.1, 0.1]]))
    ana.fa("foglio", foglio=2, sfondo=PNG)
    assert ben.ricevuto("foglio") == {"tipo": "foglio", "foglio": 2, "sfondo": PNG, "tratti": []}
    assert [stato_di(codice)["foglio"], stato_di(codice)["fogli"]] == [2, 2]
    assert ana.rifiutato("foglio", foglio=4) == "mossa_non_valida"

    # un tratto su un foglio che nessuno guarda si tiene, ma non si manda
    ana.fa("tratto", **tratto("a1", [[0.2, 0.2]]))
    assert ben.ricevuto("tratto") is None
    assert ana.rifiutato("tratto", **tratto("a9", [[0.2, 0.2]], foglio=7)) == "mossa_non_valida"

    ana.fa("foglio", foglio=1)
    arrivato = cleo.ricevuto("foglio")
    assert arrivato["sfondo"] is None
    assert arrivato["tratti"][0]["punti"] == [[0.1, 0.1], [0.2, 0.2]]

    ana.fa("foglio", foglio=2)  # senza `sfondo` resta com'è
    assert cleo.ricevuto("foglio")["sfondo"] == PNG
    ana.fa("foglio", foglio=2, sfondo=None)
    assert cleo.ricevuto("foglio")["sfondo"] is None

    svg = "data:image/svg+xml;base64,PHN2Zz4="
    assert ana.rifiutato("foglio", foglio=1, sfondo=svg) == "immagine_non_valida"
    assert ana.rifiutato("foglio", foglio=1, sfondo=PNG + "<script>") == "immagine_non_valida"
    ana.canale.send_json({"tipo": "foglio", "foglio": 1, "sfondo": "a" * (stanze.MASSIMO_SFONDO + 1)})
    assert ana.canale.receive_json()["codice"] == "messaggio_sbagliato"
    assert stato_di(codice)["foglio"] == 2


def test_chi_rientra_ritrova_la_lavagna():
    codice, ana, ben, cleo = in_tre()
    ana.fa("foglio", foglio=1, sfondo=PNG)
    cleo.cade()
    ana.fa("tratto", **tratto("a1", [[0.1, 0.1]]))
    ana.fa("tratto", **tratto("a1", [[0.2, 0.2]]))
    cleo.entra(codice)
    foglio = cleo.ricevuto("foglio")
    assert foglio["sfondo"] == PNG
    assert foglio["tratti"][0]["da"] == ana.id
    assert foglio["tratti"][0]["punti"] == [[0.1, 0.1], [0.2, 0.2]]


def test_una_pagina_per_tutti_da_la_penna_a_tutti():
    """Chi mette una pagina sulla lavagna con `tutti` la apre a chi c'è e a chi arriva dopo."""
    codice, ana, ben, cleo = in_tre()
    cleo.fa("chiedi_permesso", cosa="lavagna")
    cleo.fa("chiedi_permesso", cosa="schermo")
    ana.fa("foglio", foglio=2, sfondo=PNG, tutti=True)
    assert scheda(codice, ben)["permessi"] == ["lavagna"]
    assert scheda(codice, cleo)["permessi"] == ["lavagna"]
    assert stato_di(codice)["richieste"] == [{"id_utente": cleo.id, "cosa": "schermo"}]
    ben.fa("tratto", **tratto("b1", [[0.1, 0.1]], foglio=2))
    assert cleo.ricevuto("tratto")["da"] == ben.id

    dora = Amico("Dora")
    dora.entra(codice)
    dora.fa("tratto", **tratto("d1", [[0.2, 0.2]], foglio=2))
    assert list(disegno_di(codice, 2)) == ["b1", "d1"]
    assert dora.rifiutato("foglio", foglio=3) == "permesso_negato"  # scrivere sì, voltare pagina no

    # chi torna student ha la penna come gli altri
    ana.fa("ruolo", id_utente=ben.id, ruolo="teacher")
    ana.fa("ruolo", id_utente=ben.id, ruolo="student")
    assert scheda(codice, ben)["permessi"] == ["lavagna"]


def test_senza_tutti_la_penna_resta_a_chi_ce_l_ha():
    codice, ana, ben, cleo = in_tre()
    ana.fa("foglio", foglio=2, sfondo=PNG)
    assert scheda(codice, ben)["permessi"] == []
    dora = Amico("Dora")
    dora.entra(codice)
    assert scheda(codice, dora)["permessi"] == []


def test_la_pagina_di_un_pdf_la_mette_chiunque(monkeypatch):
    """Solo su un foglio nuovo: voltare pagina e toccare quelli che ci sono resta a chi guida."""
    monkeypatch.setitem(stanze.PAUSE, "foglio", 0)
    codice, ana, ben, cleo = in_tre()
    ben.fa("foglio", foglio=2, sfondo=PNG, tutti=True)
    assert stato_di(codice)["foglio"] == 2
    assert cleo.ricevuto("foglio")["sfondo"] == PNG
    assert scheda(codice, ben)["permessi"] == ["lavagna"]
    assert scheda(codice, cleo)["permessi"] == ["lavagna"]

    # due nello stesso istante: il secondo numero è già preso, ma nessuna pagina copre l'altra
    cleo.fa("foglio", foglio=2, sfondo=PNG, tutti=True)
    ana.fa("foglio", foglio=2, sfondo=PNG, tutti=True)
    assert stato_di(codice)["fogli"] == stato_di(codice)["foglio"] == 4

    assert ben.rifiutato("foglio", foglio=1) == "permesso_negato"
    assert ben.rifiutato("foglio", foglio=2, sfondo=PNG) == "permesso_negato"
    assert ben.rifiutato("foglio", foglio=2, sfondo=None) == "permesso_negato"
    assert ben.rifiutato("foglio", foglio=5) == "permesso_negato"
    assert ben.rifiutato("foglio", foglio=5, tutti=True) == "permesso_negato"
    assert ben.rifiutato("foglio", foglio=5, sfondo=PNG) == "permesso_negato"
    monkeypatch.setattr(stanze, "MASSIMO_FOGLI", 4)
    assert ben.rifiutato("foglio", foglio=5, sfondo=PNG, tutti=True) == "lavagna_piena"
    assert stato_di(codice)["fogli"] == 4


def test_la_lavagna_a_tutti_in_teach_it(monkeypatch):
    monkeypatch.setitem(stanze.PAUSE, "foglio", 0)
    codice, ana, ben, cleo = in_tre("teach_it")
    ana.fa("timer", azione="avvia")
    ana.fa("timer", azione="salta")
    ana.fa("timer", azione="salta")
    assert gioco_di(codice)["chi"] == ben.id
    ben.fa("foglio", foglio=2, sfondo=PNG, tutti=True)
    assert scheda(codice, cleo)["permessi"] == ["lavagna"]
    ana.fa("timer", azione="salta")
    ana.fa("timer", azione="salta")
    assert gioco_di(codice)["chi"] == cleo.id
    assert scheda(codice, ben)["permessi"] == ["lavagna"]  # ha finito di spiegare, ma scrive come gli altri


def test_la_penna_tolta_non_torna_con_la_pagina_dopo(monkeypatch):
    monkeypatch.setitem(stanze.PAUSE, "foglio", 0)
    codice, ana, ben, cleo = in_tre()
    ana.fa("foglio", foglio=2, sfondo=PNG, tutti=True)
    ana.fa("togli_permesso", id_utente=ben.id, cosa="lavagna")
    ana.fa("foglio", foglio=3, sfondo=PNG, tutti=True)
    assert scheda(codice, ben)["permessi"] == []
    assert ben.rifiutato("tratto", **tratto("b1", [[0.1, 0.1]], foglio=3)) == "permesso_negato"
    ben.cade()
    passano(5)
    ben.entra(codice)  # nemmeno cadendo e rientrando
    assert scheda(codice, ben)["permessi"] == []
    assert scheda(codice, cleo)["permessi"] == ["lavagna"]


def test_chi_e_senza_penna_non_mette_pagine(monkeypatch):
    monkeypatch.setitem(stanze.PAUSE, "foglio", 0)
    codice, ana, ben, cleo = in_tre()
    ana.fa("rispondi_permesso", id_utente=ben.id, cosa="lavagna", concesso=True)
    ana.fa("togli_permesso", id_utente=ben.id, cosa="lavagna")  # prima che la lavagna sia di tutti
    assert ben.rifiutato("foglio", foglio=2, sfondo=PNG, tutti=True) == "permesso_negato"
    cleo.fa("foglio", foglio=2, sfondo=PNG, tutti=True)
    assert scheda(codice, ben)["permessi"] == []
    assert ben.rifiutato("foglio", foglio=3, sfondo=PNG, tutti=True) == "permesso_negato"

    ben.fa("chiedi_permesso", cosa="lavagna")
    ana.fa("rispondi_permesso", id_utente=ben.id, cosa="lavagna", concesso=True)
    ben.fa("foglio", foglio=3, sfondo=PNG, tutti=True)
    ana.fa("togli_permesso", id_utente=ben.id, cosa="lavagna")
    assert ben.rifiutato("foglio", foglio=4, sfondo=PNG, tutti=True) == "permesso_negato"
    ana.fa("ruolo", id_utente=ben.id, ruolo="teacher")  # il ruolo decide da capo
    ben.fa("foglio", foglio=4, sfondo=PNG, tutti=True)


def test_la_lavagna_aperta_a_tutti_dopo_un_riavvio():
    codice, ana, ben, cleo = in_tre()
    ana.fa("foglio", foglio=2, sfondo=PNG, tutti=True)
    passano(1)  # il salvataggio periodico
    stanze.stanze_aperte.clear()
    dora = Amico("Dora")
    dora.entra(codice)
    assert scheda(codice, dora)["permessi"] == ["lavagna"]


def test_una_stanza_salvata_prima_della_penna_a_tutti():
    """Le stanze aperte mentre si pubblica restano aperte, con la penna solo a chi ce l'ha."""
    codice, ana, ben, cleo = in_tre()
    client.portal.call(stanze.salva, stanze.stanze_aperte[codice])
    stanze.stanze_aperte.clear()
    with Database() as db:
        stato = json.loads(db.leggi_uno("SELECT stato FROM stanze WHERE codice = ?", (codice,))["stato"])
        del stato["lavagna_a_tutti"]
        for persona in stato["persone"].values():
            del persona["penna_tolta"]
        db.esegui("UPDATE stanze SET stato = ? WHERE codice = ?", (json.dumps(stato), codice))
    assert ana.entra(codice)["tipo"] == "benvenuto"
    ben.entra(codice)
    assert scheda(codice, ben)["permessi"] == []
    ana.fa("foglio", foglio=2, sfondo=PNG, tutti=True)
    assert scheda(codice, ben)["permessi"] == ["lavagna"]


def test_limiti_della_lavagna(monkeypatch):
    monkeypatch.setitem(stanze.PAUSE, "foglio", 0)
    codice, ana, ben, cleo = in_tre()
    cinquecento = [[0.5, 0.5]] * 500
    for _ in range(6):
        ana.fa("tratto", **tratto("lungo", cinquecento))
    assert ana.rifiutato("tratto", **tratto("lungo", [[0.5, 0.5]])) == "lavagna_piena"

    monkeypatch.setattr(stanze, "MASSIMO_PUNTI_STANZA", 3001)
    ana.fa("tratto", **tratto("corto", [[0.5, 0.5]]))
    assert ana.rifiutato("tratto", **tratto("altro", [[0.5, 0.5]])) == "lavagna_piena"
    ana.fa("cancella_tratto", foglio=1, id="lungo")  # cancellando torna il posto
    monkeypatch.setattr(stanze, "MASSIMO_TRATTI_FOGLIO", 2)
    ana.fa("tratto", **tratto("altro", [[0.5, 0.5]]))
    assert ana.rifiutato("tratto", **tratto("terzo", [[0.5, 0.5]])) == "lavagna_piena"
    ana.fa("tratto", **tratto("altro", [[0.6, 0.6]]))  # continuare un tratto già iniziato si può ancora
    assert len(disegno_di(codice)["altro"]) == 2

    monkeypatch.setattr(stanze, "MASSIMO_FOGLI", 2)
    ana.fa("foglio", foglio=2)
    assert ana.rifiutato("foglio", foglio=3) == "lavagna_piena"


def test_tratti_sbagliati():
    codice, ana, ben, cleo = in_tre()
    sbagliati = [
        {"punti": [[1.1, 0.5]]},
        {"punti": [[-0.1, 0.5]]},
        {"punti": [[float("nan"), 0.5]]},
        {"punti": [[0.5, float("inf")]]},
        {"punti": [[0.5]]},
        {"punti": [[0.5, 0.5, 0.5, 0.5]]},
        {"punti": []},
        {"punti": [[0.5, 0.5]] * 501},
        {"punti": "ciao"},
        {"spessore": 0},
        {"spessore": 0.2},
        {"spessore": float("nan")},
        {"colore": "red"},
        {"strumento": "bomba"},
        {"id": "a b"},
        {"id": "a" * 41},
        {"foglio": None},
    ]
    for campi in sbagliati:
        messaggio = {"tipo": "tratto", **tratto("a1", [[0.5, 0.5]])}
        messaggio.update(campi)
        ana.canale.send_json(messaggio)
        assert ana.canale.receive_json()["codice"] == "messaggio_sbagliato", campi
    assert ana.rifiutato("tratto", **tratto("a1", [[0.5, 0.5]] * 9000)) == "troppo_grande"
    assert disegno_di(codice) == {}


def test_scrivere_sullo_schermo_di_un_altro():
    codice, ana, ben, cleo = in_tre()
    assert ana.rifiutato("tratto", **tratto("a1", [[0.1, 0.1]], foglio=0)) == "permesso_negato"  # nessuno condivide
    ana.fa("rispondi_permesso", id_utente=ben.id, cosa="schermo", concesso=True)
    ben.fa("mostra", cosa="schermo")
    ben.fa("tratto", **tratto("b1", [[0.1, 0.1]], foglio=0))
    # decide Ben: nemmeno l'host scrive sul suo schermo senza chiedere
    assert ana.rifiutato("tratto", **tratto("a1", [[0.1, 0.1]], foglio=0)) == "permesso_negato"
    ben.fa("rispondi_permesso", id_utente=cleo.id, cosa="scrivi_su_schermo", concesso=True)
    ana.leggi()
    cleo.fa("tratto", **tratto("c1", [[0.2, 0.2]], foglio=0))
    assert ana.ricevuto("tratto")["id"] == "c1"
    assert cleo.rifiutato("tratto", **tratto("c2", [[0.2, 0.2]], foglio=1)) == "permesso_negato"
    assert cleo.rifiutato("cancella_tratto", foglio=0, id="b1") == "permesso_negato"
    assert ana.rifiutato("pulisci", foglio=0) == "permesso_negato"

    # chi rientra riceve la lavagna e poi quello che c'è sopra lo schermo
    cleo.cade()
    cleo.entra(codice)
    sopra_lo_schermo = cleo.ricevuto("foglio")
    assert sopra_lo_schermo["foglio"] == 0
    assert len(sopra_lo_schermo["tratti"]) == 2
    ben.fa("cancella_tratto", foglio=0, id="c1")
    assert cleo.ricevuto("cancella_tratto")["id"] == "c1"

    # finita la condivisione non resta né il disegno né il permesso
    ben.fa("mostra", cosa="niente")
    stanza = stanze.stanze_aperte[codice]
    assert stanza["foglio_schermo"]["tratti"] == {}
    assert stanza["punti_lavagna"] == 0
    assert scheda(codice, cleo)["permessi"] == []
    assert disegno_di(codice) == {}


# --- resistenza ---


def test_tre_disegnano_insieme_e_vedono_la_stessa_cosa():
    codice, ana, ben, cleo = in_tre()
    amici = [ana, ben, cleo]
    for amico in [ben, cleo]:
        ana.fa("rispondi_permesso", id_utente=amico.id, cosa="lavagna", concesso=True)
    for amico in amici:
        amico.leggi()

    # nessuno aspetta gli altri, come quando si disegna davvero
    for passo in range(30):
        for amico in amici:
            messaggio = tratto("t-" + amico.id, [[passo / 100, 0.5]])
            amico.canale.send_json({"tipo": "tratto", **messaggio})
    for amico in amici:
        amico.leggi()  # da qui in poi il server ha letto tutti i messaggi di tutti
    disegno = disegno_di(codice)

    atteso = []
    for passo in range(30):
        atteso.append([passo / 100, 0.5])
    for amico in amici:
        assert disegno["t-" + amico.id] == atteso

    # chi entra adesso riceve lo stesso disegno in un colpo solo
    cleo.cade()
    cleo.entra(codice)
    ricevuto = {}
    for salvato in cleo.ricevuto("foglio")["tratti"]:
        ricevuto[salvato["id"]] = salvato["punti"]
    assert ricevuto == disegno


def test_raffica_non_perde_messaggi_e_non_ferma_gli_altri():
    codice, ana, ben, cleo = in_tre()
    for _ in range(stanze.MESSAGGI_AL_SECONDO * 2):
        ben.canale.send_json({"tipo": "tratto", **tratto("b1", [[0.5, 0.5]])})  # non ha il permesso
    inizio = time.monotonic()
    ana.fa("tratto", **tratto("a1", [[0.1, 0.1]]))
    assert time.monotonic() - inizio < 0.5
    rifiuti = 0
    for messaggio in ben.leggi():
        if messaggio["tipo"] == "errore":
            rifiuti = rifiuti + 1
    assert rifiuti == stanze.MESSAGGI_AL_SECONDO * 2
    assert disegno_di(codice) == {"a1": [[0.1, 0.1]]}


# --- lavagna nel database ---


def test_riavvio_con_la_lavagna(monkeypatch):
    monkeypatch.setitem(stanze.PAUSE, "foglio", 0)
    codice, ana, ben, cleo = in_tre()
    ana.fa("foglio", foglio=2, sfondo=PNG)  # il foglio 1 resta vuoto
    ana.fa("foglio", foglio=3)
    ana.fa("tratto", **tratto("a3", [[0.1, 0.1], [0.2, 0.2, 0.7]], foglio=3))
    ana.fa("foglio", foglio=2)
    ana.fa("tratto", **tratto("a2", [[0.3, 0.3]], foglio=2))
    passano(1)  # il salvataggio periodico
    stanze.stanze_aperte.clear()  # come se il processo fosse morto di colpo

    ben.entra(codice)
    foglio = ben.ricevuto("foglio")
    assert [foglio["foglio"], foglio["sfondo"]] == [2, PNG]
    assert foglio["tratti"][0]["punti"] == [[0.3, 0.3]]
    assert foglio["tratti"][0]["da"] == ana.id
    assert disegno_di(codice, 1) == {}
    assert disegno_di(codice, 3) == {"a3": [[0.1, 0.1], [0.2, 0.2, 0.7]]}
    assert stato_di(codice)["fogli"] == 3
    assert stanze.stanze_aperte[codice]["punti_lavagna"] == 3

    # dopo la ripresa si continua: cancellare e pulire arrivano anche nel database
    ana.entra(codice)
    ana.fa("cancella_tratto", foglio=2, id="a2")
    ana.fa("foglio", foglio=2, sfondo=None)
    passano(1)
    stanze.stanze_aperte.clear()
    cleo.entra(codice)
    foglio = cleo.ricevuto("foglio")
    assert [foglio["sfondo"], foglio["tratti"]] == [None, []]


def test_si_salvano_solo_i_fogli_cambiati(monkeypatch):
    codice, ana, ben, cleo = in_tre()
    ana.fa("foglio", foglio=2, sfondo=PNG)
    passano(1)
    scritti = []

    def database_rotto(codice_stanza: str, id_creatore: str, stato: str, fogli: list[dict]) -> None:
        scritti.append(fogli)
        raise OSError("database spento")

    scrivi_davvero = stanze.scrivi_stanza
    monkeypatch.setattr(stanze, "scrivi_stanza", database_rotto)
    ana.fa("tratto", **tratto("a1", [[0.1, 0.1]], foglio=2))
    passano(1)
    assert len(scritti[0]) == 1
    assert [scritti[0][0]["numero"], scritti[0][0]["sfondo_cambiato"]] == [2, False]

    # quello che il database non ha preso si riprova al giro dopo
    monkeypatch.setattr(stanze, "scrivi_stanza", scrivi_davvero)
    passano(1)
    stanze.stanze_aperte.clear()
    ben.entra(codice)
    foglio = ben.ricevuto("foglio")
    assert foglio["sfondo"] == PNG
    assert foglio["tratti"][0]["punti"] == [[0.1, 0.1]]


def test_ogni_salvataggio_ha_i_tratti_di_adesso():
    codice, ana, ben, cleo = in_tre()
    ana.fa("tratto", **tratto("a1", [[0.1, 0.1]]))
    ana.fa("tratto", **tratto("a2", [[0.2, 0.2]]))
    ana.fa("tratto", **tratto("a3", [[0.3, 0.3]]))
    passano(1)
    # dopo il primo salvataggio uno continua, uno si cancella e uno resta uguale
    ana.fa("tratto", **tratto("a1", [[0.4, 0.4]]))
    ana.fa("cancella_tratto", foglio=1, id="a2")
    passano(1)
    stanze.stanze_aperte.clear()
    ben.entra(codice)
    assert disegno_di(codice) == {"a1": [[0.1, 0.1], [0.4, 0.4]], "a3": [[0.3, 0.3]]}


def test_stanza_chiusa_cancella_i_fogli():
    codice, ana, ben, cleo = in_tre()
    ana.fa("tratto", **tratto("a1", [[0.1, 0.1]]))
    passano(1)
    for amico in [ana, ben, cleo]:
        amico.cade()
    passano(stanze.SECONDI_STANZA_VUOTA + 1)
    with Database() as db:
        assert db.leggi_tutti("SELECT foglio FROM stanze_fogli WHERE codice = ?", (codice,)) == []

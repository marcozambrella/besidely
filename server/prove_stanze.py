"""Prove delle stanze: ingresso, ruoli, permessi, cadute, lavagna, modalità e chiamata.

Per lanciarle: uv run pytest prove_stanze.py
"""

import asyncio
import os
import tempfile

# ogni giro di prove parte da un database vuoto, mai da quello vero, e senza voce
os.environ["DATABASE_URL"] = ""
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

# nelle prove l'orologio e i salvataggi li facciamo scattare noi, vedi `passano`
stanze.PASSO_OROLOGIO = 3600
stanze.SECONDI_TRA_SALVATAGGI = 3600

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
        self.token = risposta["token"]
        self.intestazione = {"Authorization": "Bearer " + self.token}
        self.ricevuti = []  # i messaggi arrivati con l'ultimo `leggi`

    def crea(self, modalita_scelta: str = "sprint", impostazioni: dict | None = None) -> str:
        dati = {"nome": "Bio study", "modalita": modalita_scelta}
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
        assert ben.canale.receive_json()["codice"] in ["immagine_non_valida", "troppo_veloce"]
        time.sleep(stanze.PAUSE["mostra"])
    assert scheda(codice, ben)["mostra"] is None


def test_uno_schermo_alla_volta_e_solo_col_permesso():
    codice, ana, ben, cleo = in_tre()
    assert ben.rifiutato("mostra", cosa="schermo") == "permesso_negato"
    ana.fa("rispondi_permesso", id_utente=ben.id, cosa="schermo", concesso=True)
    time.sleep(stanze.PAUSE["mostra"])
    ben.fa("mostra", cosa="schermo")
    assert ana.rifiutato("mostra", cosa="schermo") == "schermo_occupato"

    # sullo schermo di Ben decide solo Ben, nemmeno l'host
    cleo.fa("chiedi_permesso", cosa="scrivi_su_schermo")
    risposta = {"id_utente": cleo.id, "cosa": "scrivi_su_schermo", "concesso": True}
    assert ana.rifiutato("rispondi_permesso", **risposta) == "permesso_negato"
    ben.fa("rispondi_permesso", **risposta)
    assert scheda(codice, cleo)["permessi"] == ["scrivi_su_schermo"]

    # tolto il permesso, la condivisione finisce e con lei quello di scriverci sopra
    ana.fa("togli_permesso", id_utente=ben.id, cosa="schermo")
    assert scheda(codice, ben)["mostra"] is None
    assert scheda(codice, cleo)["permessi"] == []


# --- fine della sessione ---


def test_fine_della_sessione_condivisa(monkeypatch):
    chiamate = []

    def finta(codice_stanza: str, id_presenti: list[str]) -> None:
        chiamate.append((codice_stanza, id_presenti))

    monkeypatch.setattr(progressi, "sessione_condivisa_finita", finta, raising=False)
    codice, ana, ben, cleo = in_tre()
    cleo.cade()  # chi non c'è alla fine non conta
    stanze.stanze_aperte[codice]["timer"]["fase"] = "fine"
    ana.fa("mano", alzata=True)
    ana.fa("mano", alzata=False)
    finita = ben.canale.receive_json()
    while finita["tipo"] != "sessione_finita":
        finita = ben.canale.receive_json()
    assert finita["presenti"] == [ana.id, ben.id]
    assert chiamate == [(codice, [ana.id, ben.id])]  # una volta sola


# --- messaggi rotti o enormi ---


def test_messaggi_rotti_non_fanno_cadere_nessuno():
    codice, ana, ben, cleo = in_tre()
    rotti = ["", "ciao", "[]", "3", "null", '{"tipo": 5}', '{"tipo": "chat"}', '{"tipo": "mano", "alzata": []}']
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


# --- chiamata ---


@pytest.fixture
def con_livekit(monkeypatch):
    """Chiavi finte: bastano per creare i token, che nessuno spedisce davvero."""
    monkeypatch.setattr(stanze, "LIVEKIT_URL", "wss://prova.example.com")
    monkeypatch.setattr(stanze, "LIVEKIT_API_KEY", "chiave")
    monkeypatch.setattr(stanze, "LIVEKIT_API_SECRET", "segreto-finto-lungo-almeno-32-caratteri")
    # la coda si lega al server della prova in cui è usata: ognuna deve avere la sua
    monkeypatch.setattr(stanze, "coda_chiamata", asyncio.Queue())


class LiveKitFinto:
    """Tiene l'elenco di chi è in chiamata e segna quello che il nostro server gli chiede."""

    def __init__(self):
        self.room = self
        self.in_chiamata = {}  # id utente -> sorgenti permesse
        self.richieste = []
        self.guasto = None

    def __call__(self, *chiavi):
        return self  # prende il posto di `api.LiveKitAPI(indirizzo, chiave, segreto)`

    async def __aenter__(self):
        return self

    async def __aexit__(self, *errore):
        return None

    async def list_participants(self, richiesta):
        if self.guasto is not None:
            raise self.guasto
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
        self.in_chiamata.pop(richiesta.identity)
        # come se fosse uscito da solo un attimo prima: per noi non deve essere un errore
        raise api.ServerError("not_found", "participant does not exist", status=404)

    async def delete_room(self, richiesta):
        self.richieste.append(("chiudi", richiesta.room))

    def collega(self, livekit: dict) -> None:
        """Come farebbe il sito: entra in chiamata con le sorgenti scritte nel token."""
        dati = apri_token(livekit)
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
        client.portal.call(stanze.allinea_chiamata, finto, stanze.coda_chiamata.get_nowait())
    return finto.richieste


def in_tre_in_chiamata():
    finto = LiveKitFinto()
    codice, ana, ben, cleo = in_tre()
    for amico in [ana, ben, cleo]:
        amico.canale.send_json({"tipo": "voce"})
        finto.collega(amico.ricevuto("voce")["livekit"])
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


def test_dopo_un_riavvio_i_permessi_si_riallineano(con_livekit):
    finto, codice, ana, ben, cleo = in_tre_in_chiamata()
    passano(1)
    stanze.stanze_aperte.clear()
    finto.in_chiamata[ben.id] = numeri(ANCHE_SCHERMO)
    ana.entra(codice)
    assert svuota_coda(finto) == [("permessi", ben.id)]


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

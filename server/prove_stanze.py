"""Prove delle stanze: ingresso, ruoli, permessi, cadute, lavagna, modalità e chiamata.

Per lanciarle: uv run pytest prove_stanze.py
"""

import os
import tempfile

# ogni giro di prove parte da un database vuoto, mai da quello vero, e senza voce
os.environ["DATABASE_URL"] = ""
os.environ["FILE_DATABASE"] = tempfile.mkdtemp() + "/prove.db"
os.environ["LIVEKIT_URL"] = ""

import asyncio  # noqa: E402
import time  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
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


def test_chi_ha_la_rete_lenta_risulta_caduto():
    codice, ana, ben, cleo = in_tre()
    posta_piena = asyncio.Queue(maxsize=1)
    posta_piena.put_nowait("un messaggio mai consegnato")
    stanze.stanze_aperte[codice]["posta"][ben.id] = posta_piena
    ana.fa("chat", testo="hi!")  # la chat non fa partire uno `stato`: deve partire per la caduta
    assert cleo.ricevuto("stato")["stato"]["persone"][1]["collegato"] is False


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

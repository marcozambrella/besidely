"""Timer e modalità di studio: Sprint, Pomodoro, Flow, Quiz Round, Teach It, Flashcard Review, Team Battle, Exam Sim.

Qui ci sono solo le regole: funzioni che leggono e cambiano il dizionario della stanza, senza rete e senza database.
Chi le chiama è stanze.py, che poi avvisa tutti. Per questo qui non si importa mai stanze.py.

C'è anche `libera`, la stanza vuota: si sta insieme con voce, lavagna e chat, e il timer resta sempre in `attesa`.

Una sessione passa da una fase all'altra (`fase_dopo`), e ci sono due modi di decidere la prossima:
- Sprint, Pomodoro, Flow, Teach It ed Exam Sim scrivono all'inizio una scaletta e poi la seguono;
- Quiz Round, Team Battle e Flashcard Review la decidono al momento, perché dipende da chi risponde.
Tutto ciò che sta in `stanza["timer"]` e `stanza["gioco"]` si salva in JSON: dopo un riavvio si riprende da lì.
"""

import random
import time
from datetime import datetime, timezone
from typing import Annotated

from pydantic import BaseModel, Field

MODALITA = "sprint|pomodoro|flow|quiz_round|teach_it|flashcard_review|team_battle|exam_sim|libera"
MODALITA_QUIZ = ["quiz_round", "team_battle"]

# numeri del gioco: si cambiano solo qui
MINUTI_SPRINT = 15
MINUTI_POMODORO = 25
SECONDI_RISPOSTA = 10  # per leggere la risposta giusta prima della domanda dopo
PUNTI_DI_TURNO = 10  # Quiz Round: a chi tocca
PUNTI_IN_SILENZIO = 3  # Quiz Round: agli altri
PUNTI_SQUADRA = 10  # Team Battle: se rispondono giusto tutti
SCELTE_DA_CARTE = 4
SECONDI_CARTA = 60  # Flashcard Review: per ogni lato della carta
MASSIMO_DOMANDE = 50  # e carte

# fase -> titolo da mostrare. Nelle simulazioni d'esame il titolo è quello della sezione
TITOLI = {
    "attesa": "Ready to start",
    "focus": "Focus",
    "riposo": "Break",
    "spiega": "Explain",
    "domande": "Questions",
    "domanda": "Question",
    "risposta": "Answer",
    "fronte": "Front",
    "retro": "Back",
    "esame": "Exam",
    "fine": "Done",
}

# --- esami: tempi veri, in minuti ---

# Fonti, lette a dicembre 2026:
# - SAT: satsuite.collegeboard.org, Accommodations Guide (autunno 2026)
# - ACT: act.org, Section Test Timings (luglio 2026)
# - AP: apcentral.collegeboard.org, pagina di ogni esame

RIPOSO = "Break"
SCELTA_MULTIPLA = "Section I: Multiple Choice"
PARTE_A = "Section I, Part A: Multiple Choice"
PARTE_B = "Section I, Part B: Short Answer"
APERTE = "Section II: Free Response"
SAGGI = "Section II: Document-Based Question and Long Essay"

ESAMI = {
    "sat": {
        "nome": "Digital SAT",
        "sezioni": [
            ("Reading and Writing, Module 1", 32),
            ("Reading and Writing, Module 2", 32),
            (RIPOSO, 10),
            ("Math, Module 1", 35),
            ("Math, Module 2", 35),
        ],
    },
    "act": {
        "nome": "ACT",
        "sezioni": [("English", 35), ("Math", 50), (RIPOSO, 15), ("Reading", 40)],
    },
    "act_science": {
        "nome": "ACT with Science",
        "sezioni": [("English", 35), ("Math", 50), (RIPOSO, 15), ("Reading", 40), ("Science", 40)],
    },
    "ap_calculus_ab": {
        "nome": "AP Calculus AB",
        "sezioni": [
            ("Section I, Part A: No Calculator", 62),
            ("Section I, Part B: Calculator", 38),
            (RIPOSO, 10),
            ("Section II, Part A: Calculator", 30),
            ("Section II, Part B: No Calculator", 60),
        ],
    },
    "ap_statistics": {
        "nome": "AP Statistics",
        "sezioni": [(SCELTA_MULTIPLA, 90), (RIPOSO, 10), (APERTE, 90)],
    },
    "ap_biology": {
        "nome": "AP Biology",
        "sezioni": [(SCELTA_MULTIPLA, 90), (RIPOSO, 10), (APERTE, 90)],
    },
    "ap_chemistry": {
        "nome": "AP Chemistry",
        "sezioni": [(SCELTA_MULTIPLA, 90), (RIPOSO, 10), (APERTE, 105)],
    },
    "ap_physics_1": {
        "nome": "AP Physics 1",
        "sezioni": [(SCELTA_MULTIPLA, 85), (RIPOSO, 10), (APERTE, 95)],
    },
    "ap_computer_science_a": {
        "nome": "AP Computer Science A",
        "sezioni": [(SCELTA_MULTIPLA, 90), (RIPOSO, 10), (APERTE, 90)],
    },
    "ap_us_history": {
        "nome": "AP U.S. History",
        "sezioni": [(PARTE_A, 55), (PARTE_B, 40), (RIPOSO, 10), (SAGGI, 100)],
    },
    "ap_world_history": {
        "nome": "AP World History: Modern",
        "sezioni": [(PARTE_A, 55), (PARTE_B, 40), (RIPOSO, 10), (SAGGI, 100)],
    },
    "ap_us_government": {
        "nome": "AP U.S. Government",
        "sezioni": [(SCELTA_MULTIPLA, 80), (RIPOSO, 10), (APERTE, 100)],
    },
    "ap_human_geography": {
        "nome": "AP Human Geography",
        "sezioni": [(SCELTA_MULTIPLA, 60), (RIPOSO, 10), (APERTE, 75)],
    },
    "ap_psychology": {
        "nome": "AP Psychology",
        "sezioni": [(SCELTA_MULTIPLA, 90), (RIPOSO, 10), (APERTE, 70)],
    },
    "ap_english_language": {
        "nome": "AP English Language",
        "sezioni": [(SCELTA_MULTIPLA, 60), (RIPOSO, 10), (APERTE, 135)],
    },
}

# Il SAT con più tempo ha minuti arrotondati e riposi in più: non basta moltiplicare
SAT_CON_TEMPO_EXTRA = {
    "1.5": [
        ("Reading and Writing, Module 1", 48),
        (RIPOSO, 5),
        ("Reading and Writing, Module 2", 48),
        (RIPOSO, 10),
        ("Math, Module 1", 53),
        (RIPOSO, 5),
        ("Math, Module 2", 53),
    ],
    "2": [
        ("Reading and Writing, Module 1", 64),
        (RIPOSO, 5),
        ("Reading and Writing, Module 2", 64),
        (RIPOSO, 20),
        ("Math, Module 1", 70),
        (RIPOSO, 5),
        ("Math, Module 2", 70),
    ],
}


# --- cose che servono anche a stanze.py ---


class Rifiuto(Exception):
    """Il server dice di no: il codice è per il sito, la frase in inglese per la persona."""

    def __init__(self, codice: str, messaggio: str):
        super().__init__(messaggio)
        self.codice = codice
        self.messaggio = messaggio


def ora_adesso() -> float:
    """Secondi dal 1970. È una funzione a parte così le prove possono spostare l'orologio in avanti."""
    return time.time()


def collegati(stanza: dict) -> list[str]:
    """Gli id di chi è collegato in questo momento, in ordine di arrivo nella stanza."""
    presenti = []
    for id_utente in stanza["persone"]:
        if id_utente in stanza["posta"]:
            presenti.append(id_utente)
    return presenti


# --- impostazioni ---


class Impostazioni(BaseModel):
    """Le scelte fatte creando la stanza. Quelle che non servono alla modalità scelta vengono ignorate."""

    minuti: int | None = Field(default=None, ge=1, le=180)  # None: quelli normali della modalità
    minuti_riposo: int = Field(default=5, ge=1, le=60)
    giri: int = Field(default=4, ge=1, le=12)
    secondi_domanda: int = Field(default=30, ge=15, le=180)
    minuti_spiega: int = Field(default=5, ge=1, le=30)
    minuti_domande: int = Field(default=3, ge=1, le=30)
    esame: str = Field(default="sat", pattern="^(" + "|".join(ESAMI) + ")$")
    tempo_extra: str = Field(default="1", pattern=r"^(1|1\.5|2)$")
    pause_libere: bool = False  # Exam Sim: chi ha diritto alle "breaks as needed" può fermare il tempo


# --- timer: uno solo per tutte le modalità ---

# La sessione è una fila di fasi. Di ogni fase il timer sa quando è iniziata e quando finisce, in secondi dal 1970.
# Anche una domanda del quiz è una fase: così pausa, salto e scadenza sono scritti una volta sola.


def nuovo_timer() -> dict:
    return {
        "fase": "attesa",
        "titolo": TITOLI["attesa"],
        "giro": 0,
        "giri": 0,
        "iniziata": None,
        "finisce": None,  # None: senza limite di tempo
        "pausa_da": None,
        "scaletta": [],  # le tappe che mancano, vedi `nuova_tappa`
        "chi": None,  # Teach It: a chi appartiene la fase in corso
    }


def comincia_fase(stanza: dict, fase: str, secondi: float | None, quando: float) -> None:
    timer = stanza["timer"]
    timer["fase"] = fase
    timer["titolo"] = TITOLI[fase]
    timer["iniziata"] = quando
    timer["finisce"] = None
    if secondi is not None:
        timer["finisce"] = quando + secondi
    timer["pausa_da"] = None


def comanda_timer(stanza: dict, azione: str) -> None:
    if stanza["modalita"] == "libera":
        raise Rifiuto("mossa_non_valida", "This room has no timer. Pick a study mode to start one.")
    if azione == "avvia":
        avvia(stanza)
    elif azione == "pausa":
        metti_in_pausa(stanza)
    else:
        salta(stanza)


def avvia(stanza: dict) -> None:
    """Comincia, ricomincia dopo la fine oppure riprende dalla pausa. Se sta già andando non fa niente."""
    timer = stanza["timer"]
    if timer["pausa_da"] is not None:
        # gli orari si spostano in avanti di quanto siamo rimasti fermi
        fermo = ora_adesso() - timer["pausa_da"]
        timer["iniziata"] = timer["iniziata"] + fermo
        if timer["finisce"] is not None:
            timer["finisce"] = timer["finisce"] + fermo
        timer["pausa_da"] = None
    elif timer["fase"] in ["attesa", "fine"]:
        prepara_inizio(stanza)
        fase_dopo(stanza, ora_adesso())


def pretendi_in_corso(stanza: dict) -> None:
    if stanza["timer"]["fase"] in ["attesa", "fine"]:
        raise Rifiuto("mossa_non_valida", "Start the session first.")


def metti_in_pausa(stanza: dict) -> None:
    pretendi_in_corso(stanza)
    if stanza["modalita"] == "exam_sim" and not stanza["impostazioni"]["pause_libere"]:
        raise Rifiuto("mossa_non_valida", "Like on test day, the clock can't be paused.")
    if stanza["timer"]["pausa_da"] is None:
        stanza["timer"]["pausa_da"] = ora_adesso()


def salta(stanza: dict) -> None:
    pretendi_in_corso(stanza)
    fase_dopo(stanza, ora_adesso())


def controlla_tempo(stanza: dict) -> bool:
    """Chiamata una volta al secondo: passa alla fase dopo se il tempo è scaduto. True se è cambiato qualcosa."""
    cambiata = completa_squadre(stanza)
    timer = stanza["timer"]
    if timer["pausa_da"] is not None:
        return cambiata
    # Di solito fa un giro solo. Se il server è stato spento, recupera tutte le fasi passate intanto.
    # Ogni fase comincia quando finiva quella prima, così i ritardi non si sommano.
    while timer["finisce"] is not None and timer["finisce"] <= ora_adesso():
        fase_dopo(stanza, timer["finisce"])
        cambiata = True
    if fase_completa(stanza):
        fase_dopo(stanza, ora_adesso())
        cambiata = True
    return cambiata


def fase_completa(stanza: dict) -> bool:
    """True se è inutile aspettare la fine del tempo: hanno risposto tutti, o chi spiegava è uscito."""
    fase = stanza["timer"]["fase"]
    if chi_spiega(stanza) is not None:
        return chi_spiega(stanza) not in stanza["persone"]
    if fase == "domanda":
        fatto = stanza["gioco"]["risposte"]
    elif fase == "fronte":
        fatto = stanza["gioco"]["girate"]
    elif fase == "retro":
        fatto = stanza["gioco"]["voti"]
    else:
        return False
    presenti = collegati(stanza)
    for id_utente in presenti:
        if id_utente not in fatto:
            return False
    return len(presenti) > 0


def timer_pubblico(stanza: dict) -> dict:
    timer = stanza["timer"]
    return {
        "fase": timer["fase"],
        "titolo": timer["titolo"],
        "giro": timer["giro"],
        "giri": timer["giri"],
        "iniziata": orario_iso(timer["iniziata"]),
        "finisce": orario_iso(timer["finisce"]),
        "in_pausa": timer["pausa_da"] is not None,
        "in_pausa_da": orario_iso(timer["pausa_da"]),
    }


def orario_iso(secondi: float | None) -> str | None:
    if secondi is None:
        return None
    return datetime.fromtimestamp(secondi, timezone.utc).isoformat(timespec="milliseconds")


# --- da una fase all'altra ---


def prepara_inizio(stanza: dict) -> None:
    """Rimette tutto a zero per una sessione nuova. Subito dopo `fase_dopo` fa partire la prima fase."""
    if stanza["modalita"] in MODALITA_QUIZ:
        azzera_partita(stanza)
        return
    if stanza["modalita"] == "flashcard_review":
        azzera_ripasso(stanza)
        return
    timer = stanza["timer"]
    timer["scaletta"] = scrivi_scaletta(stanza)
    timer["giri"] = timer["scaletta"][-1]["giro"]  # il giro dell'ultima tappa


def fase_dopo(stanza: dict, quando: float) -> None:
    """`quando` è l'orario in cui comincia la fase nuova."""
    if stanza["modalita"] in MODALITA_QUIZ:
        quiz_dopo(stanza, quando)
    elif stanza["modalita"] == "flashcard_review":
        carta_dopo(stanza, quando)
    else:
        tappa_dopo(stanza, quando)


# --- modalità con la scaletta: si sa già dall'inizio quali fasi ci saranno ---


def nuova_tappa(fase: str, minuti: float | None, giro: int, chi: str | None = None) -> dict:
    secondi = None
    if minuti is not None:
        secondi = minuti * 60
    return {"fase": fase, "titolo": TITOLI[fase], "secondi": secondi, "giro": giro, "chi": chi}


def scrivi_scaletta(stanza: dict) -> list[dict]:
    if stanza["modalita"] == "pomodoro":
        return scaletta_pomodoro(stanza)
    if stanza["modalita"] == "teach_it":
        return scaletta_teach_it(stanza)
    if stanza["modalita"] == "exam_sim":
        return scaletta_esame(stanza)
    if stanza["modalita"] == "flow":
        return [nuova_tappa("focus", None, 1)]  # senza limite: finisce con `salta`
    return [nuova_tappa("focus", minuti_di_studio(stanza, MINUTI_SPRINT), 1)]


def minuti_di_studio(stanza: dict, normali: int) -> int:
    minuti = stanza["impostazioni"]["minuti"]
    if minuti is None:
        return normali
    return minuti


def scaletta_pomodoro(stanza: dict) -> list[dict]:
    impostazioni = stanza["impostazioni"]
    scaletta = []
    for giro in range(1, impostazioni["giri"] + 1):
        scaletta.append(nuova_tappa("focus", minuti_di_studio(stanza, MINUTI_POMODORO), giro))
        if giro < impostazioni["giri"]:
            # dopo l'ultimo giro si è finito: niente riposo
            scaletta.append(nuova_tappa("riposo", impostazioni["minuti_riposo"], giro))
    return scaletta


def scaletta_teach_it(stanza: dict) -> list[dict]:
    """Un turno a testa: spiega, poi risponde alle domande. Da soli le domande servono a controllare gli appunti."""
    impostazioni = stanza["impostazioni"]
    scaletta = []
    giro = 0
    for id_utente in collegati(stanza):
        giro = giro + 1
        scaletta.append(nuova_tappa("spiega", impostazioni["minuti_spiega"], giro, id_utente))
        scaletta.append(nuova_tappa("domande", impostazioni["minuti_domande"], giro, id_utente))
    return scaletta


def scaletta_esame(stanza: dict) -> list[dict]:
    impostazioni = stanza["impostazioni"]
    scaletta = []
    giro = 0
    for titolo, minuti in sezioni_esame(impostazioni["esame"], impostazioni["tempo_extra"]):
        if titolo == RIPOSO:
            scaletta.append(nuova_tappa("riposo", minuti, giro))
        else:
            giro = giro + 1
            tappa = nuova_tappa("esame", minuti, giro)
            tappa["titolo"] = titolo
            scaletta.append(tappa)
    return scaletta


def sezioni_esame(id_esame: str, tempo_extra: str) -> list[tuple]:
    if id_esame == "sat" and tempo_extra in SAT_CON_TEMPO_EXTRA:
        return SAT_CON_TEMPO_EXTRA[tempo_extra]
    sezioni = []
    for titolo, minuti in ESAMI[id_esame]["sezioni"]:
        if titolo != RIPOSO:
            minuti = minuti * float(tempo_extra)  # il tempo in più vale per le sezioni, non per il riposo
        sezioni.append((titolo, minuti))
    return sezioni


def elenco_esami() -> list[dict]:
    """Gli esami da scegliere creando la stanza, a tempo normale."""
    elenco = []
    for id_esame, esame in ESAMI.items():
        sezioni = []
        for titolo, minuti in esame["sezioni"]:
            sezioni.append({"titolo": titolo, "minuti": minuti, "riposo": titolo == RIPOSO})
        elenco.append({"id": id_esame, "nome": esame["nome"], "sezioni": sezioni})
    return elenco


def silenzio(stanza: dict) -> bool:
    """Durante una sezione d'esame non si scrive in chat. Nei riposi sì."""
    return stanza["timer"]["fase"] == "esame"


def tappa_dopo(stanza: dict, quando: float) -> None:
    timer = stanza["timer"]
    while timer["scaletta"]:
        tappa = timer["scaletta"].pop(0)
        # chi è uscito dalla stanza perde il suo turno; chi è solo caduto può ancora rientrare
        if tappa["chi"] is None or tappa["chi"] in stanza["persone"]:
            comincia_fase(stanza, tappa["fase"], tappa["secondi"], quando)
            timer["titolo"] = tappa["titolo"]
            timer["giro"] = tappa["giro"]
            if timer["chi"] != tappa["chi"]:
                stanza["turno"] = None  # la parola data durante la spiegazione di prima non vale più
            timer["chi"] = tappa["chi"]
            return
    comincia_fase(stanza, "fine", None, quando)


# --- Quiz Round e Team Battle ---


class Domanda(BaseModel):
    testo: str = Field(min_length=1, max_length=500)
    scelte: list[Annotated[str, Field(min_length=1, max_length=500)]] = Field(min_length=2, max_length=6)
    giusta: int = Field(ge=0)  # posizione in `scelte`, a partire da 0
    spiegazione: str | None = Field(default=None, max_length=1000)


class Carta(BaseModel):
    id: str | None = Field(default=None, max_length=40)
    fronte: str = Field(min_length=1, max_length=500)
    retro: str = Field(min_length=1, max_length=2000)


class MossaPrepara(BaseModel):
    """O domande già pronte, o un mazzo di carte."""

    domande: list[Domanda] = Field(default=[], max_length=MASSIMO_DOMANDE)
    carte: list[Carta] = Field(default=[], max_length=MASSIMO_DOMANDE)


class MossaRispondi(BaseModel):
    numero: int  # della domanda: così una risposta in ritardo non vale per quella dopo
    scelta: int = Field(ge=0)


class MossaSquadra(BaseModel):
    id_utente: str
    squadra: str = Field(pattern="^(A|B)$")


def nuovo_gioco(tipo: str) -> dict:
    if tipo in MODALITA_QUIZ:
        return {
            "domande": [],
            "numero": 0,  # della domanda in corso, a partire da 1
            "risposte": {},  # id utente -> scelta
            "turno": None,
            "ultimi_turni": {},  # id utente -> numero dell'ultima domanda in cui toccava a lui
            "punti": {},
            "giuste": {},  # id utente -> quante risposte giuste
            "squadre": {},  # id utente -> "A" o "B"
            "punti_squadre": {"A": 0, "B": 0},
        }
    if tipo == "flashcard_review":
        return {
            "carte": [],
            "fila": [],  # le carte da vedere: quelle con un voto "again" ci finiscono due volte
            "numero": 0,  # della carta in corso nella fila, a partire da 1
            "girate": [],  # chi vuole vedere il retro
            "voti": {},  # id utente -> voto
        }
    if tipo == "teach_it":
        return {"argomenti": {}}  # id utente -> di che cosa parlerà
    return {}


def prepara(stanza: dict, id_utente: str, mossa: MossaPrepara) -> None:
    if stanza["timer"]["fase"] not in ["attesa", "fine"]:
        raise Rifiuto("mossa_non_valida", "Finish this game before changing the cards.")
    if stanza["modalita"] == "flashcard_review":
        prepara_mazzo(stanza, mossa)
    else:
        prepara_domande(stanza, mossa)
    stanza["timer"] = nuovo_timer()


def prepara_domande(stanza: dict, mossa: MossaPrepara) -> None:
    domande = []
    for domanda in mossa.domande:
        if domanda.giusta >= len(domanda.scelte):
            raise Rifiuto("mossa_non_valida", "One question has no right answer.")
        domande.append(domanda.model_dump())
    if mossa.carte:
        domande = domande_da_carte(mossa.carte)
    if not domande:
        raise Rifiuto("mancano_domande", "Add some questions first.")
    gioco = nuovo_gioco(stanza["modalita"])
    gioco["domande"] = domande
    gioco["squadre"] = stanza["gioco"]["squadre"]
    stanza["gioco"] = gioco


def domande_da_carte(carte: list[Carta]) -> list[dict]:
    """Il retro giusto più quelli di altre carte, mescolati. Così un mazzo diventa un quiz anche senza AI."""
    domande = []
    for carta in carte:
        scelte = [carta.retro]
        gia_viste = [carta.retro.strip().lower()]
        for altra in random.sample(carte, len(carte)):
            retro = altra.retro.strip().lower()
            if len(scelte) < SCELTE_DA_CARTE and retro not in gia_viste:
                scelte.append(altra.retro)
                gia_viste.append(retro)
        if len(scelte) < 2:
            raise Rifiuto("mancano_domande", "Add at least two cards with different answers.")
        random.shuffle(scelte)
        giusta = scelte.index(carta.retro)
        domande.append({"testo": carta.fronte, "scelte": scelte, "giusta": giusta, "spiegazione": None})
    return domande


def azzera_partita(stanza: dict) -> None:
    """Stesse domande e stesse squadre, punti da zero."""
    vecchio = stanza["gioco"]
    if not vecchio["domande"]:
        raise Rifiuto("mancano_domande", "Add some questions first.")
    gioco = nuovo_gioco(stanza["modalita"])
    gioco["domande"] = vecchio["domande"]
    gioco["squadre"] = vecchio["squadre"]
    stanza["gioco"] = gioco
    completa_squadre(stanza)


def domanda_attuale(gioco: dict) -> dict:
    return gioco["domande"][gioco["numero"] - 1]


def quiz_dopo(stanza: dict, quando: float) -> None:
    """Domanda, risposta giusta, domanda dopo, e così via fino alla fine."""
    gioco = stanza["gioco"]
    timer = stanza["timer"]
    if timer["fase"] == "domanda":
        assegna_punti(stanza)
        comincia_fase(stanza, "risposta", SECONDI_RISPOSTA, quando)
    elif gioco["numero"] == len(gioco["domande"]):
        comincia_fase(stanza, "fine", None, quando)
    else:
        gioco["numero"] = gioco["numero"] + 1
        gioco["risposte"] = {}
        if stanza["modalita"] == "quiz_round":
            gioco["turno"] = scegli_turno(stanza)
        timer["giro"] = gioco["numero"]
        timer["giri"] = len(gioco["domande"])
        comincia_fase(stanza, "domanda", stanza["impostazioni"]["secondi_domanda"], quando)


def scegli_turno(stanza: dict) -> str | None:
    """Tocca a chi aspetta da più domande; a pari merito a chi è in stanza da prima.

    Contare i turni fatti non andrebbe bene: chi arriva a metà partita ne avrebbe zero e toccherebbe sempre a lui.
    """
    ultimi = stanza["gioco"]["ultimi_turni"]
    scelto = None
    for id_utente in collegati(stanza):
        if scelto is None or ultimi.get(id_utente, 0) < ultimi.get(scelto, 0):
            scelto = id_utente
    if scelto is not None:
        ultimi[scelto] = stanza["gioco"]["numero"]
    return scelto


def rispondi(stanza: dict, id_utente: str, mossa: MossaRispondi) -> None:
    gioco = stanza["gioco"]
    if stanza["timer"]["fase"] != "domanda" or mossa.numero != gioco["numero"]:
        raise Rifiuto("domanda_chiusa", "This question is closed.")
    pretendi_senza_pausa(stanza)
    if id_utente in gioco["risposte"]:
        raise Rifiuto("gia_risposto", "You already answered this question.")
    if mossa.scelta >= len(domanda_attuale(gioco)["scelte"]):
        raise Rifiuto("mossa_non_valida", "This answer is not in the list.")
    gioco["risposte"][id_utente] = mossa.scelta


def pretendi_senza_pausa(stanza: dict) -> None:
    if stanza["timer"]["pausa_da"] is not None:
        raise Rifiuto("in_pausa", "The game is paused.")


def assegna_punti(stanza: dict) -> None:
    gioco = stanza["gioco"]
    giusta = domanda_attuale(gioco)["giusta"]
    for id_utente, scelta in gioco["risposte"].items():
        if scelta == giusta:
            gioco["giuste"][id_utente] = gioco["giuste"].get(id_utente, 0) + 1
            if stanza["modalita"] == "quiz_round":
                punti = PUNTI_IN_SILENZIO
                if id_utente == gioco["turno"]:
                    punti = PUNTI_DI_TURNO
                gioco["punti"][id_utente] = gioco["punti"].get(id_utente, 0) + punti
    if stanza["modalita"] == "team_battle":
        assegna_punti_squadre(stanza)


def assegna_punti_squadre(stanza: dict) -> None:
    """Conta la quota di risposte giuste, non il numero: così due contro tre è alla pari."""
    quota_a = quota_giuste(stanza, "A")
    quota_b = quota_giuste(stanza, "B")
    if quota_a is None and quota_b is None:
        return
    # una squadra senza nessuno la gioca il mazzo, che segna quando gli altri sbagliano
    if quota_a is None:
        quota_a = 1 - quota_b
    if quota_b is None:
        quota_b = 1 - quota_a
    punti = stanza["gioco"]["punti_squadre"]
    punti["A"] = punti["A"] + PUNTI_SQUADRA * quota_a
    punti["B"] = punti["B"] + PUNTI_SQUADRA * quota_b


def quota_giuste(stanza: dict, squadra: str) -> float | None:
    """Da 0 (tutti sbagliato) a 1 (tutti giusto), None se nella squadra non c'è nessuno."""
    gioco = stanza["gioco"]
    giusta = domanda_attuale(gioco)["giusta"]
    quanti = 0
    quanti_giusto = 0
    for id_utente, sua_squadra in gioco["squadre"].items():
        ha_risposto = id_utente in gioco["risposte"]
        # chi è caduto prima di rispondere non fa perdere punti ai compagni
        if sua_squadra == squadra and (ha_risposto or id_utente in collegati(stanza)):
            quanti = quanti + 1
            if ha_risposto and gioco["risposte"][id_utente] == giusta:
                quanti_giusto = quanti_giusto + 1
    if quanti == 0:
        return None
    return quanti_giusto / quanti


def completa_squadre(stanza: dict) -> bool:
    """Mette nella squadra più piccola chi non ne ha ancora una. True se ha aggiunto qualcuno."""
    if stanza["modalita"] != "team_battle":
        return False
    squadre = stanza["gioco"]["squadre"]
    aggiunto = False
    for id_utente in collegati(stanza):
        if id_utente not in squadre:
            if quanti_in_squadra(stanza, "A") <= quanti_in_squadra(stanza, "B"):
                squadre[id_utente] = "A"
            else:
                squadre[id_utente] = "B"
            aggiunto = True
    return aggiunto


def quanti_in_squadra(stanza: dict, squadra: str) -> int:
    quanti = 0
    for id_utente, sua_squadra in stanza["gioco"]["squadre"].items():
        # chi è uscito resta segnato, così se torna ritrova la sua squadra, ma non occupa un posto
        if sua_squadra == squadra and id_utente in stanza["persone"]:
            quanti = quanti + 1
    return quanti


def cambia_squadra(stanza: dict, id_utente: str, mossa: MossaSquadra) -> None:
    if stanza["timer"]["fase"] not in ["attesa", "fine"]:
        raise Rifiuto("mossa_non_valida", "Teams are locked until the game ends.")
    if mossa.id_utente not in stanza["persone"]:
        raise Rifiuto("persona_assente", "This person is no longer in the room.")
    stanza["gioco"]["squadre"][mossa.id_utente] = mossa.squadra


def quiz_pubblico(stanza: dict) -> dict:
    """La risposta giusta e le scelte degli altri escono solo nella fase `risposta`."""
    gioco = stanza["gioco"]
    fase = stanza["timer"]["fase"]
    domanda = None
    turno = None
    esito = None
    if fase in ["domanda", "risposta"]:
        attuale = domanda_attuale(gioco)
        domanda = {"testo": attuale["testo"], "scelte": attuale["scelte"]}
        turno = gioco["turno"]
        if fase == "risposta":
            esito = {
                "giusta": attuale["giusta"],
                "spiegazione": attuale["spiegazione"],
                "scelte": gioco["risposte"],
            }
    punti_squadre = {}
    for squadra, punti in gioco["punti_squadre"].items():
        punti_squadre[squadra] = round(punti, 1)
    return {
        "numero": gioco["numero"],
        "totale": len(gioco["domande"]),
        "domanda": domanda,
        "turno": turno,
        "hanno_risposto": list(gioco["risposte"]),
        "punti": gioco["punti"],
        "giuste": gioco["giuste"],
        "squadre": gioco["squadre"],
        "punti_squadre": punti_squadre,
        "esito": esito,
    }


# --- Flashcard Review ---


class MossaVuota(BaseModel):
    """Per le mosse che hanno solo l'azione."""


class MossaVoto(BaseModel):
    voto: str = Field(pattern="^(again|hard|good|easy)$")


def prepara_mazzo(stanza: dict, mossa: MossaPrepara) -> None:
    carte = []
    for carta in mossa.carte:
        carte.append(carta.model_dump())
    if not carte:
        raise Rifiuto("mancano_domande", "Add some cards first.")
    stanza["gioco"] = nuovo_gioco("flashcard_review")
    stanza["gioco"]["carte"] = carte


def azzera_ripasso(stanza: dict) -> None:
    carte = stanza["gioco"]["carte"]
    if not carte:
        raise Rifiuto("mancano_domande", "Add some cards first.")
    stanza["gioco"] = nuovo_gioco("flashcard_review")
    stanza["gioco"]["carte"] = carte
    stanza["gioco"]["fila"] = list(carte)


def carta_dopo(stanza: dict, quando: float) -> None:
    """Fronte, retro, carta dopo, e così via fino alla fine della fila."""
    gioco = stanza["gioco"]
    timer = stanza["timer"]
    if timer["fase"] == "fronte":
        comincia_fase(stanza, "retro", SECONDI_CARTA, quando)
        return
    if timer["fase"] == "retro":
        prima_volta = gioco["numero"] <= len(gioco["carte"])
        if prima_volta and "again" in gioco["voti"].values():
            gioco["fila"].append(gioco["fila"][gioco["numero"] - 1])
    if gioco["numero"] == len(gioco["fila"]):
        comincia_fase(stanza, "fine", None, quando)
        return
    gioco["numero"] = gioco["numero"] + 1
    gioco["girate"] = []
    gioco["voti"] = {}
    timer["giro"] = gioco["numero"]
    timer["giri"] = len(gioco["fila"])
    comincia_fase(stanza, "fronte", SECONDI_CARTA, quando)


def gira(stanza: dict, id_utente: str, mossa: MossaVuota) -> None:
    if stanza["timer"]["fase"] != "fronte":
        raise Rifiuto("mossa_non_valida", "There is no card to flip right now.")
    pretendi_senza_pausa(stanza)
    if id_utente not in stanza["gioco"]["girate"]:
        stanza["gioco"]["girate"].append(id_utente)


def vota(stanza: dict, id_utente: str, mossa: MossaVoto) -> None:
    if stanza["timer"]["fase"] != "retro":
        raise Rifiuto("mossa_non_valida", "Flip the card before rating it.")
    pretendi_senza_pausa(stanza)
    stanza["gioco"]["voti"][id_utente] = mossa.voto  # finché mancano gli altri si può cambiare idea


def ripasso_pubblico(stanza: dict) -> dict:
    """Il retro esce solo quando la carta è girata. Dei voti si vede chi ha votato, non che cosa."""
    gioco = stanza["gioco"]
    fase = stanza["timer"]["fase"]
    carta = None
    if fase in ["fronte", "retro"]:
        attuale = gioco["fila"][gioco["numero"] - 1]
        carta = {"id": attuale["id"], "fronte": attuale["fronte"], "retro": None}
        if fase == "retro":
            carta["retro"] = attuale["retro"]
    totale = len(gioco["fila"])
    if fase == "attesa":
        totale = len(gioco["carte"])
    return {
        "numero": gioco["numero"],
        "totale": totale,
        "carta": carta,
        "hanno_girato": gioco["girate"],
        "hanno_votato": list(gioco["voti"]),
    }


# --- Teach It ---


class MossaArgomento(BaseModel):
    testo: str = Field(max_length=120)


def scrivi_argomento(stanza: dict, id_utente: str, mossa: MossaArgomento) -> None:
    stanza["gioco"]["argomenti"][id_utente] = mossa.testo


def chi_spiega(stanza: dict) -> str | None:
    """In Teach It chi sta spiegando può scrivere e condividere come un teacher, anche mentre gli fanno domande."""
    if stanza["timer"]["fase"] in ["spiega", "domande"]:
        return stanza["timer"]["chi"]
    return None


def teach_it_pubblico(stanza: dict) -> dict:
    prossimi = []
    for tappa in stanza["timer"]["scaletta"]:
        if tappa["fase"] == "spiega" and tappa["chi"] in stanza["persone"]:
            prossimi.append(tappa["chi"])
    return {"chi": chi_spiega(stanza), "argomenti": stanza["gioco"]["argomenti"], "prossimi": prossimi}


# --- mosse di gioco che arrivano dal sito ---

# azione -> (modello che la controlla, funzione che la esegue, modalità in cui vale)
AZIONI_GIOCO = {
    "prepara": (MossaPrepara, prepara, MODALITA_QUIZ + ["flashcard_review"]),
    "rispondi": (MossaRispondi, rispondi, MODALITA_QUIZ),
    "squadra": (MossaSquadra, cambia_squadra, ["team_battle"]),
    "gira": (MossaVuota, gira, ["flashcard_review"]),
    "voto": (MossaVoto, vota, ["flashcard_review"]),
    "argomento": (MossaArgomento, scrivi_argomento, ["teach_it"]),
}
AZIONI_DELLA_GUIDA = ["prepara", "squadra"]  # solo host e teacher


# --- quello che vede il sito ---


def gioco_pubblico(stanza: dict) -> dict:
    if stanza["modalita"] in MODALITA_QUIZ:
        return quiz_pubblico(stanza)
    if stanza["modalita"] == "flashcard_review":
        return ripasso_pubblico(stanza)
    if stanza["modalita"] == "teach_it":
        return teach_it_pubblico(stanza)
    return {}

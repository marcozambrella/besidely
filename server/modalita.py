"""Timer e modalità di studio: Sprint, Pomodoro, Flow, Quiz Round, Teach It, Flashcard Review, Team Battle, Exam Sim.

Qui ci sono solo le regole: funzioni che leggono e cambiano il dizionario della stanza, senza rete e senza database.
Chi le chiama è stanze.py, che poi avvisa tutti. Per questo qui non si importa mai stanze.py.
"""

import time
from datetime import datetime, timezone

from pydantic import BaseModel, Field

MODALITA = "sprint|pomodoro|flow|quiz_round|teach_it|flashcard_review|team_battle|exam_sim"

# numeri del gioco: li decide Marco
MINUTI_SPRINT = 15
MINUTI_POMODORO = 25

# fase -> titolo da mostrare. Nelle simulazioni d'esame il titolo è quello della sezione
TITOLI = {
    "attesa": "Ready to start",
    "focus": "Focus",
    "riposo": "Break",
    "fine": "Done",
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
    if stanza["timer"]["pausa_da"] is None:
        stanza["timer"]["pausa_da"] = ora_adesso()


def salta(stanza: dict) -> None:
    pretendi_in_corso(stanza)
    fase_dopo(stanza, ora_adesso())


def controlla_tempo(stanza: dict) -> bool:
    """Chiamata una volta al secondo: passa alla fase dopo se il tempo è scaduto. True se è cambiato qualcosa."""
    timer = stanza["timer"]
    if timer["pausa_da"] is not None:
        return False
    cambiata = False
    # Di solito fa un giro solo. Se il server è stato spento, recupera tutte le fasi passate intanto.
    # Ogni fase comincia quando finiva quella prima, così i ritardi non si sommano.
    while timer["finisce"] is not None and timer["finisce"] <= ora_adesso():
        fase_dopo(stanza, timer["finisce"])
        cambiata = True
    return cambiata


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
    timer = stanza["timer"]
    timer["scaletta"] = scrivi_scaletta(stanza)
    timer["giri"] = 0
    for tappa in timer["scaletta"]:
        timer["giri"] = max(timer["giri"], tappa["giro"])


def fase_dopo(stanza: dict, quando: float) -> None:
    """`quando` è l'orario in cui comincia la fase nuova."""
    tappa_dopo(stanza, quando)


# --- modalità con la scaletta: si sa già dall'inizio quali fasi ci saranno ---


def nuova_tappa(fase: str, minuti: float | None, giro: int) -> dict:
    secondi = None
    if minuti is not None:
        secondi = minuti * 60
    return {"fase": fase, "titolo": TITOLI[fase], "secondi": secondi, "giro": giro}


def scrivi_scaletta(stanza: dict) -> list[dict]:
    if stanza["modalita"] == "pomodoro":
        return scaletta_pomodoro(stanza)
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


def tappa_dopo(stanza: dict, quando: float) -> None:
    timer = stanza["timer"]
    if not timer["scaletta"]:
        comincia_fase(stanza, "fine", None, quando)
        return
    tappa = timer["scaletta"].pop(0)
    comincia_fase(stanza, tappa["fase"], tappa["secondi"], quando)
    timer["titolo"] = tappa["titolo"]
    timer["giro"] = tappa["giro"]


# --- quello che vede il sito ---


def chi_spiega(stanza: dict) -> str | None:
    """In Teach It chi sta spiegando può scrivere e condividere come un teacher."""
    return None


def gioco_pubblico(stanza: dict) -> dict:
    return {}

"""Punto di partenza del server: unisce i moduli e prepara il database.

Per avviarlo: uv run uvicorn app:app --reload
"""

import os

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

import appunti
import aule
import consigliere
import limiti
import negozio
import progressi
import stanze
import utenti
from database import crea_tabelle
from limiti import SU_RENDER, LimiteCorpo

MODULI = [utenti, limiti, progressi, negozio, stanze, appunti, consigliere]
# l'ordine conta: le tabelle si collegano a quelle dei moduli prima. aule.py ha solo tabelle, senza rotte
CON_TABELLE = [utenti, limiti, aule, progressi, negozio, stanze, appunti, consigliere]

app = FastAPI(title="Besidely")

# il sito sta su un altro indirizzo: qui si dice al browser che può parlare col server
INDIRIZZO_SITO = os.environ.get("INDIRIZZO_SITO", "")
if INDIRIZZO_SITO == "":
    if SU_RENDER:
        # senza, il browser rifiuterebbe ogni risposta e dal sito non si capirebbe perché
        raise RuntimeError("Manca INDIRIZZO_SITO: aggiungila alle variabili d'ambiente su Render e riavvia.")
    INDIRIZZO_SITO = "http://localhost:5173"

app.add_middleware(
    CORSMiddleware,
    allow_origins=[INDIRIZZO_SITO],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(LimiteCorpo)

for modulo in MODULI:
    app.include_router(modulo.router)

crea_tabelle(CON_TABELLE)


@app.exception_handler(RequestValidationError)
def dati_sbagliati(richiesta: Request, guasto: RequestValidationError) -> JSONResponse:
    """I dati scritti male danno un errore nella stessa forma di tutti gli altri, con i nomi dei campi da correggere."""
    campi = []
    for problema in guasto.errors():
        # "loc" è il percorso del campo, per esempio ("body", "email")
        campi.append(str(problema["loc"][-1]))
    dettaglio = {
        "codice": "dati_sbagliati",
        "messaggio": "Some of this information isn't valid. Please check it and try again.",
        "campi": campi,
    }
    return JSONResponse({"detail": dettaglio}, status_code=422)


@app.get("/api/salute")
def salute() -> dict:
    """Il sito la chiama per svegliare il server gratuito, che dopo 15 minuti si addormenta."""
    return {"ok": True}

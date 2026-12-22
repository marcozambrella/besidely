"""Punto di partenza del server: unisce i moduli e prepara il database.

Per avviarlo: uv run uvicorn app:app --reload
"""

import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import appunti
import consigliere
import limiti
import negozio
import progressi
import stanze
import utenti
from database import crea_tabelle

# l'ordine conta: le altre tabelle si collegano a quella degli utenti
MODULI = [utenti, limiti, progressi, negozio, stanze, appunti, consigliere]

app = FastAPI(title="Besidely")

# il sito sta su un altro indirizzo: qui si dice al browser che può parlare col server
INDIRIZZO_SITO = os.environ.get("INDIRIZZO_SITO", "http://localhost:5173")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[INDIRIZZO_SITO],
    allow_methods=["*"],
    allow_headers=["*"],
)

for modulo in MODULI:
    app.include_router(modulo.router)

crea_tabelle(MODULI)


@app.get("/api/salute")
def salute() -> dict:
    """Il sito la chiama per svegliare il server gratuito, che dopo 15 minuti si addormenta."""
    return {"ok": True}

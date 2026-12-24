"""Email: l'unico posto del server che ne spedisce. Usa Brevo passando dal web, perché Render gratis chiude la posta.

Senza BREVO_API_KEY e EMAIL_MITTENTE resta spenta. Per cambiare servizio basta riscrivere spedisci e posta_accesa.
"""

import logging
import os

import httpx2

from limiti import ATTESA_SERVIZI, SU_RENDER

# il sito sta su un altro indirizzo: serve ai collegamenti nelle email, e ad app.py per il permesso del browser
INDIRIZZO_SITO = os.environ.get("INDIRIZZO_SITO", "")
if INDIRIZZO_SITO == "":
    if SU_RENDER:
        # senza, il browser rifiuterebbe ogni risposta e dal sito non si capirebbe perché
        raise RuntimeError("Manca INDIRIZZO_SITO: aggiungila alle variabili d'ambiente su Render e riavvia.")
    INDIRIZZO_SITO = "http://localhost:5173"


def posta_accesa() -> bool:
    chiave = os.environ.get("BREVO_API_KEY", "")
    mittente = os.environ.get("EMAIL_MITTENTE", "")
    return chiave != "" and mittente != ""


def spedisci(destinatario: str, oggetto: str, testo: str) -> None:
    """Spedisce un'email di solo testo. Documentazione: https://developers.brevo.com/reference/sendtransacemail

    Se non parte lo scrive nel registro e basta: chi l'ha chiesta ha già avuto la sua risposta.
    Nel registro non va mai l'indirizzo della persona.
    """
    dati = {
        "sender": {"name": "Besidely", "email": os.environ["EMAIL_MITTENTE"]},
        "to": [{"email": destinatario}],
        "subject": oggetto,
        "textContent": testo,
        # Brevo vuole anche questa forma: è lo stesso testo, con gli a capo scritti per il web
        "htmlContent": testo.replace("\n", "<br>"),
    }
    intestazioni = {"api-key": os.environ["BREVO_API_KEY"]}
    try:
        risposta = httpx2.post(
            "https://api.brevo.com/v3/smtp/email", json=dati, headers=intestazioni, timeout=ATTESA_SERVIZI
        )
    except httpx2.HTTPError as guasto:
        logging.warning("Brevo non risponde: %s", type(guasto).__name__)
        return
    if risposta.status_code != 201:
        # 401 vuol dire chiave sbagliata, 400 di solito mittente non confermato oppure email del giorno finite
        logging.warning("Brevo non ha spedito l'email: errore %s", risposta.status_code)

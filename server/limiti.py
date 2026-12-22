"""Limiti: chi può usare cosa e quante volte. Qui sta anche il riconoscimento della rete di chi chiama."""

import hashlib
import hmac
import ipaddress
import logging
import os

from fastapi import APIRouter, HTTPException, Request

import database  # noqa: F401  (legge il file .env: va caricato prima di guardare le variabili qui sotto)

router = APIRouter(prefix="/api")

# Render imposta da solo questa variabile: serve a capire se siamo online o sul computer di sviluppo
SU_RENDER = os.environ.get("RENDER", "") == "true"

TABELLE = []


def errore(stato: int, codice: str, messaggio: str) -> HTTPException:
    """Tutti gli errori dell'app hanno questa forma: un codice per il sito e una frase per la persona."""
    return HTTPException(stato, {"codice": codice, "messaggio": messaggio})


# --- Da quale rete arriva la richiesta ---


def leggi_segreto() -> str:
    """La chiave con cui si nascondono gli indirizzi: senza, nessuno può risalire a chi li usava."""
    segreto = os.environ.get("SEGRETO_INDIRIZZI", "")
    if segreto != "":
        return segreto
    if SU_RENDER:
        # meglio un server fermo che indirizzi nascosti con una chiave che tutti possono leggere nel repo
        raise RuntimeError("Manca SEGRETO_INDIRIZZI: aggiungila alle variabili d'ambiente su Render e riavvia.")
    return "solo-per-sviluppo"


# letta qui, all'avvio: se manca su Render il server non parte
SEGRETO_INDIRIZZI = leggi_segreto()


def indirizzo_vero(richiesta: Request) -> str:
    """L'indirizzo di chi chiama, oppure un testo vuoto se non lo sappiamo con certezza.

    Online davanti a Render c'è Cloudflare, che scrive l'indirizzo vero in CF-Connecting-IP e respinge
    chi prova a mandarla già scritta. X-Forwarded-For invece non va usata: il primo valore lo sceglie chi chiama.
    """
    if SU_RENDER:
        indirizzo = richiesta.headers.get("cf-connecting-ip", "")
        if indirizzo == "":
            # non deve succedere. Non si ripiega su client.host: può venire da X-Forwarded-For
            logging.warning("Richiesta senza CF-Connecting-IP: conta come rete sconosciuta")
        return indirizzo
    # sul computer di sviluppo non c'è Cloudflare: l'intestazione la può scrivere chiunque, quindi si ignora
    return richiesta.client.host


def rete_di_casa(indirizzo: str) -> str:
    """Con IPv6 ogni casa ha miliardi di indirizzi: si tiene solo la prima metà (/64), uguale per tutta la casa."""
    try:
        numero = ipaddress.ip_address(indirizzo)
    except ValueError:
        # chi non ha un indirizzo leggibile finisce in un'unica rete: tutti insieme hanno i limiti di una casa sola
        return "sconosciuta"
    if numero.version == 4:
        return str(numero)
    if numero.ipv4_mapped is not None:
        # un IPv4 scritto in forma IPv6
        return str(numero.ipv4_mapped)
    rete = ipaddress.ip_network((numero, 64), strict=False)
    return str(rete.network_address)


def impronta_rete(richiesta: Request) -> str:
    """Quello che si salva al posto dell'indirizzo: sempre uguale per la stessa rete, ma illeggibile."""
    rete = rete_di_casa(indirizzo_vero(richiesta))
    return hmac.new(SEGRETO_INDIRIZZI.encode(), rete.encode(), hashlib.sha256).hexdigest()

"""Misura quanto è bravo l'assistente a rispondere su un PDF citando la pagina.

Dalla cartella server:
  uv run python valuta.py ricerca                                  ricerca per parole, senza chiave
  uv run python valuta.py ricerca --vettori @cf/baai/bge-m3        ricerca per parole e significato, con la chiave
  uv run python valuta.py domande                                  risposte del modello, con la chiave

Di base usa le 20 domande per la messa a punto. Con --voto usa le 60 del voto finale: si lancia una volta sola,
a lavoro finito. Chi le guarda e poi ritocca il codice ottiene un voto che non vale più niente.
"""

import argparse
import json
import math
from pathlib import Path

from fastapi import HTTPException

import appunti
import utenti
from database import crea_tabelle
from limiti import controlla_interruttore

DOCUMENTI = ["genetica", "fisica", "vulcani"]
# una pagina giusta tra i primi 8 pezzi basta: sono quelli che riceve il modello
QUANTI_PEZZI = [1, 3, 5, 8]
MODELLI_VETTORI = ["@cf/baai/bge-m3", "@cf/google/embeddinggemma-2"]


# ---------- Dati ----------


def leggi_json(percorso: Path) -> list[dict]:
    return json.loads(percorso.read_text(encoding="utf-8"))


def leggi_domande(cartella: Path, voto: bool) -> list[dict]:
    if voto:
        return leggi_json(cartella / "domande_voto.json")
    return leggi_json(cartella / "domande_messa_a_punto.json")


def prepara_documenti(cartella: Path, con_vettori: bool) -> dict:
    """Per ogni documento le pagine e i pezzi, preparati come fa il server quando lo studente carica un PDF."""
    documenti = {}
    for nome in DOCUMENTI:
        pagine = leggi_json(cartella / "testi" / (nome + ".json"))
        for pagina in pagine:
            pagina["testo"] = appunti.pulisci_testo(pagina["testo"])
        pezzi = appunti.dividi_in_pezzi(pagine)
        if con_vettori:
            appunti.aggiungi_vettori(pezzi)
        documenti[nome] = {"pagine": pagine, "pezzi": pezzi}
    return documenti


# ---------- Percentuali ----------


def margine_errore(giuste: int, totale: int) -> tuple[float, float]:
    """Intervallo di Wilson al 95%: tra quali percentuali sta, quasi di sicuro, il valore vero.

    Con poche domande la percentuale può essere alta per fortuna. Rifacendo la prova con altre domande simili,
    19 volte su 20 l'intervallo calcolato così contiene il valore vero. Formula, con p = giuste / totale:

        (p + z²/2n  ±  z · √( p(1-p)/n + z²/4n² )) / (1 + z²/n)
    """
    z = 1.96  # il 95% di una curva a campana sta entro 1,96 deviazioni standard dal centro
    n = totale
    p = giuste / n
    centro = p + z**2 / (2 * n)
    ampiezza = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2))
    divisore = 1 + z**2 / n
    return (centro - ampiezza) / divisore, (centro + ampiezza) / divisore


def frazione(giuste: int, totale: int) -> str:
    """Per esempio "14/16 = 88% (tra 64% e 97%)"."""
    if totale == 0:
        return "nessuna domanda"
    basso, alto = margine_errore(giuste, totale)
    return f"{giuste}/{totale} = {giuste / totale:.0%} (tra {basso:.0%} e {alto:.0%})"


# ---------- Comando "ricerca" ----------


def posto_pagina_giusta(domanda: dict, pezzi: list[dict], con_vettori: bool) -> int | None:
    """Il posto in classifica del primo pezzo preso da una pagina giusta (1 è il primo), None se non c'è."""
    vettore = None
    if con_vettori:
        vettore = appunti.calcola_vettori([domanda["domanda"]], per_domanda=True)[0]
    trovati = appunti.cerca(pezzi, domanda["domanda"], max(QUANTI_PEZZI), vettore)
    for posto, pezzo in enumerate(trovati, start=1):
        if pezzo["pagina"] in domanda["pagine"]:
            return posto
    return None


def stampa_ricerca(titolo: str, posti: list[int | None]) -> None:
    """Quante volte la pagina giusta è tra i primi 1, 3, 5, 8 pezzi."""
    print("\n" + titolo)
    for quanti in QUANTI_PEZZI:
        giuste = 0
        for posto in posti:
            if posto is not None and posto <= quanti:
                giuste += 1
        print(f"  primi {quanti}: {frazione(giuste, len(posti))}")


def valuta_ricerca(domande: list[dict], documenti: dict, con_vettori: bool, voto: bool) -> None:
    tutti = []
    per_documento = {}
    mancate = []
    for nome in DOCUMENTI:
        per_documento[nome] = []
    for domanda in domande:
        if not domanda["ha_risposta"]:
            continue
        posto = posto_pagina_giusta(domanda, documenti[domanda["documento"]]["pezzi"], con_vettori)
        tutti.append(posto)
        per_documento[domanda["documento"]].append(posto)
        if posto is None:
            mancate.append(domanda)

    if not voto:
        for nome in DOCUMENTI:
            stampa_ricerca(nome, per_documento[nome])
    stampa_ricerca("TOTALE", tutti)

    # le domande del voto non si mostrano mai, nemmeno quelle sbagliate
    if not voto:
        print(f"\nMancate nei primi {max(QUANTI_PEZZI)}: {len(mancate)}")
        for domanda in mancate:
            print(f"  {domanda['id']} (pagine {domanda['pagine']}): {domanda['domanda']}")


# ---------- Comando "domande" ----------


def chiedi_tutto(domande: list[dict], documenti: dict, file_risposte: Path) -> list[dict]:
    """Fa ogni domanda al modello. Salva a ogni passo: se il programma si ferma, le risposte già avute restano."""
    risposte = []
    for numero, domanda in enumerate(domande, start=1):
        documento = documenti[domanda["documento"]]
        risposta = {"id": domanda["id"], "risposta": "", "citazioni": [], "trovata": False, "errore": None}
        try:
            risposta.update(appunti.rispondi(documento["pagine"], documento["pezzi"], domanda["domanda"], []))
        except HTTPException as problema:
            risposta["errore"] = problema.detail["codice"]
        risposte.append(risposta)
        file_risposte.write_text(json.dumps(risposte, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"  {numero}/{len(domande)}", end="\r")
    return risposte


def cita_pagina_giusta(domanda: dict, risposta: dict) -> bool:
    for citazione in risposta["citazioni"]:
        if citazione["pagina"] in domanda["pagine"]:
            return True
    return False


def stampa_domande(domande: list[dict], risposte: list[dict]) -> None:
    """I conti che si possono fare senza leggere le risposte."""
    con_risposta = 0
    pagina_giusta = 0
    arrese = 0
    senza_risposta = 0
    riconosciute = 0
    senza_citazione = 0
    errori = 0
    for domanda, risposta in zip(domande, risposte):
        if risposta["errore"] is not None:
            # una chiamata fallita non dice niente sull'assistente: resta fuori dai conti
            errori += 1
            continue
        if risposta["trovata"] and not risposta["citazioni"]:
            senza_citazione += 1
        if domanda["ha_risposta"]:
            con_risposta += 1
            if cita_pagina_giusta(domanda, risposta):
                pagina_giusta += 1
            if not risposta["trovata"]:
                arrese += 1
        else:
            senza_risposta += 1
            if not risposta["trovata"]:
                riconosciute += 1

    print("\nDomande con la risposta nel documento")
    print("  cita una pagina giusta:", frazione(pagina_giusta, con_risposta))
    print("  dice a torto che non c'è:", frazione(arrese, con_risposta))
    print("Domande senza risposta nel documento")
    print("  riconosce che non c'è:", frazione(riconosciute, senza_risposta))
    print("Risposte senza neanche una citazione:", senza_citazione)
    print("Chiamate fallite, fuori dai conti:", errori)


def scrivi_correzione(domande: list[dict], risposte: list[dict], percorso: Path) -> None:
    """Se la risposta è corretta lo decide una persona: questo file le mette accanto quella attesa."""
    righe = ["# Correzione a mano", "", "Voto: 1 corretta, 0,5 incompleta, 0 sbagliata.", ""]
    for domanda, risposta in zip(domande, risposte):
        righe.append(f"## {domanda['id']} ({domanda['tipo']})")
        righe.append(f"- Domanda: {domanda['domanda']}")
        righe.append(f"- Attesa (pagine {domanda['pagine']}): {domanda['risposta_attesa']}")
        righe.append(f"- Data: {risposta['risposta']}")
        for citazione in risposta["citazioni"]:
            righe.append(f"- Pagina {citazione['pagina']}: \"{citazione['frase']}\"")
        if risposta["errore"] is not None:
            righe.append(f"- Errore: {risposta['errore']}")
        righe.append("- Voto: ")
        righe.append("")
    percorso.write_text("\n".join(righe), encoding="utf-8")


def valuta_domande(domande: list[dict], documenti: dict, cartella: Path, voto: bool) -> None:
    risultati = cartella / "risultati"
    risultati.mkdir(exist_ok=True)
    nome = "messa_a_punto"
    if voto:
        nome = "voto"
    risposte = chiedi_tutto(domande, documenti, risultati / f"risposte_{nome}.json")
    stampa_domande(domande, risposte)
    scrivi_correzione(domande, risposte, risultati / f"correzione_{nome}.md")
    print(f"\nRisposte e file per la correzione a mano in {risultati}")


# ---------- Avvio ----------


def main() -> None:
    lettore = argparse.ArgumentParser(description="Misura la ricerca e le risposte dell'assistente.")
    lettore.add_argument("comando", choices=["ricerca", "domande"])
    lettore.add_argument("--voto", action="store_true", help="usa le 60 domande del voto: una volta sola, alla fine")
    lettore.add_argument("--vettori", choices=MODELLI_VETTORI, help="modello che cerca per significato")
    cartella_base = Path(__file__).resolve().parents[2] / "valutazione"
    lettore.add_argument("--dati", type=Path, default=cartella_base, help="cartella con testi e domande")
    scelte = lettore.parse_args()

    if scelte.voto:
        print("ATTENZIONE: queste sono le domande del voto. Si lanciano una volta sola, a lavoro finito.")
        print("Se dopo cambi il codice, il voto non vale più.")

    # le risposte usano sempre i vettori, come nell'app; la ricerca solo se si sceglie un modello
    con_vettori = scelte.comando == "domande" or scelte.vettori is not None
    if scelte.vettori is not None:
        appunti.MODELLO_VETTORI = scelte.vettori
    try:
        if con_vettori:
            controlla_interruttore()
            # ogni chiamata al modello si segna nel database, insieme a quelle dell'app
            crea_tabelle([utenti, appunti])
        documenti = prepara_documenti(scelte.dati, con_vettori)
        domande = leggi_domande(scelte.dati, scelte.voto)
        if scelte.comando == "ricerca":
            valuta_ricerca(domande, documenti, con_vettori, scelte.voto)
        else:
            valuta_domande(domande, documenti, scelte.dati, scelte.voto)
    except HTTPException as problema:
        print("Fermato:", problema.detail["messaggio"])


if __name__ == "__main__":
    main()

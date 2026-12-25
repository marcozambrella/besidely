"""Prepara i file della pagina demo, a partire dal testo su Camus scritto in camus.json.

Dalla cartella server:
  uv run --with reportlab python crea_demo.py pdf     il documento, senza chiave
  uv run python crea_demo.py esempi                   gli esempi fatti dal modello vero, con la chiave

I file finiscono in web/public/esempio. Gli esempi vanno riletti prima del commit. Se qualcosa non va si rilancia
il comando, non si corregge a mano: nel sito sono presentati come risposte dell'AI, e devono esserlo.
"""

import argparse
import json
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

from fastapi import HTTPException

import appunti
import utenti
from database import crea_tabelle
from limiti import controlla_interruttore

FILE_TESTO = Path(__file__).with_name("camus.json")
CARTELLA_DEMO = Path(__file__).resolve().parents[1] / "web" / "public" / "esempio"
DOMANDA = "Why can Sisyphus be happy, according to Camus?"

# Noto Serif ha una licenza libera (SIL Open Font License) che permette di metterlo dentro un PDF
CARATTERI = "/usr/share/fonts/noto/"


def leggi_documento() -> dict:
    return json.loads(FILE_TESTO.read_text(encoding="utf-8"))


# ---------- Comando "pdf" ----------


def crea_pdf(documento: dict, percorso: Path) -> None:
    """Una pagina di carta per ogni pagina del testo, e in fondo le fonti con la licenza."""
    # reportlab serve solo qui: non è tra le librerie del server
    from reportlab.lib.pagesizes import LETTER
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate

    pdfmetrics.registerFont(TTFont("Testo", CARATTERI + "NotoSerif-Regular.ttf"))
    pdfmetrics.registerFont(TTFont("Titolo", CARATTERI + "NotoSerif-Bold.ttf"))
    stile_titolo = ParagraphStyle("titolo", fontName="Titolo", fontSize=26, leading=32, spaceAfter=18)
    stile_testo = ParagraphStyle("testo", fontName="Testo", fontSize=15, leading=22, spaceAfter=14)

    elementi = []
    for pagina in documento["pagine"] + [documento["fonti"]]:
        if elementi:
            elementi.append(PageBreak())
        elementi.append(Paragraph(escape(pagina["titolo"]), stile_titolo))
        for paragrafo in pagina["paragrafi"]:
            elementi.append(Paragraph(escape(paragrafo), stile_testo))

    percorso.parent.mkdir(parents=True, exist_ok=True)
    # invariant toglie data e ora: con lo stesso testo esce lo stesso file, e git non vede cambiamenti
    foglio = SimpleDocTemplate(
        str(percorso),
        pagesize=LETTER,
        leftMargin=60,
        rightMargin=60,
        topMargin=60,
        bottomMargin=60,
        title=documento["titolo"],
        author="Wikipedia contributors, adapted by Besidely",
        subject="CC BY-SA 4.0",
        invariant=1,
    )
    foglio.build(elementi)


# ---------- Comando "esempi" ----------


def pagine_da_studiare(documento: dict) -> list[dict]:
    """Il testo come lo manderebbe il sito dal PDF. Senza le fonti: una flashcard sulla licenza non serve a nessuno."""
    pagine = []
    for pagina in documento["pagine"]:
        testo = "\n\n".join([pagina["titolo"]] + pagina["paragrafi"])
        pagine.append({"numero": pagina["numero"], "testo": testo})
    return pagine


def crea_esempi(documento: dict, percorso: Path) -> None:
    """Usa le stesse funzioni dell'app. Il file si scrive solo se il modello ha fatto tutto: o tutto o niente."""
    pagine = pagine_da_studiare(documento)
    pezzi = appunti.dividi_in_pezzi(pagine)
    appunti.aggiungi_vettori(pezzi)

    risposta = appunti.rispondi(pagine, pezzi, DOMANDA, [])
    if not risposta["trovata"]:
        raise SystemExit("Il modello non ha trovato la risposta con una citazione vera: non salvo niente.")
    esempi = {
        "titolo": documento["titolo"],
        "modello": appunti.MODELLO_TESTI,
        "creato": date.today().isoformat(),
        "domanda": {"domanda": DOMANDA, "risposta": risposta["risposta"], "citazioni": risposta["citazioni"]},
    }
    for tipo in appunti.FORME:
        esempi[tipo] = appunti.genera(pezzi, tipo)

    percorso.parent.mkdir(parents=True, exist_ok=True)
    percorso.write_text(json.dumps(esempi, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# ---------- Avvio ----------


def main() -> None:
    lettore = argparse.ArgumentParser(description="Prepara i file della pagina demo.")
    lettore.add_argument("comando", choices=["pdf", "esempi"])
    scelte = lettore.parse_args()
    documento = leggi_documento()

    if scelte.comando == "pdf":
        percorso = CARTELLA_DEMO / "camus.pdf"
        crea_pdf(documento, percorso)
    else:
        percorso = CARTELLA_DEMO / "esempi.json"
        try:
            controlla_interruttore()
            # le chiamate al modello si contano nel database, insieme a quelle dell'app
            crea_tabelle([utenti, appunti])
            crea_esempi(documento, percorso)
        except HTTPException as problema:
            raise SystemExit("Fermato: " + problema.detail["messaggio"])
    print("Scritto", percorso)


if __name__ == "__main__":
    main()

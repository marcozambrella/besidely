# Besidely: il laghetto della pesca, con il molo, il galleggiante e la bottiglia.
#
# Uso:
#   python crea_lago.py CARTELLA    salva lago.glb (poi va rimpicciolito con comprimi.sh)
#
# Chi pesca sta nell'origine, sopra il molo (alto ALTEZZA_MOLO), e guarda verso -y: lì c'è l'acqua, che la disegna il sito.
# Nodi del file: lago (tutto quello che sta fermo), galleggiante, bottiglia e tappo.

import math
import os
import sys

import bpy    # noqa: F401  va caricato prima di mathutils, che è suo
from mathutils import Matrix

from crea_modelli import (ciambella, crea_oggetto, ellissoide, esporta, foglio, materiale, scatola_morbida, sposta,
                          svuota_scena, tornio, tubo)

ALTEZZA_MOLO = 0.42

COLORI = {
    "erba": "#6FA05F",
    "collina": "#558A62",
    "collina_lontana": "#5B8494",
    "pino": "#2F6B4F",
    "pino_chiaro": "#44855C",
    "tronco": "#7A4E33",
    "legno": "#B97F4E",
    "legno_scuro": "#93603A",
    "corda": "#E8D6AE",
    "pietra": "#8C93A0",
    "canna_palustre": "#7D9A4E",
    "spiga": "#6B4128",
    "ninfea": "#4E9463",
    "petalo": "#F2A5B4",
    "cuore_fiore": "#FFD35C",
    "libro_rosso": "#B8432F",
    "libro_blu": "#2B4F87",
    "libro_verde": "#2F7D5F",
    "pagine": "#FFF3DC",
    "metallo": "#3A3F4B",
    "fiamma": "#FFD98A",
    "rosso": "#D0402C",
    "bianco": "#FFF8E7",
    "vetro": "#BFE3DC",
    "sughero": "#B98A5B",
}

materiali = {}


def colora(forma, nome):
    if nome not in materiali:
        materiali[nome] = materiale(nome, COLORI[nome])
    return forma, materiali[nome]


def porta(forma, x, y, z, grande=1.0, giro=0.0):
    """Sposta una forma, girandola attorno alla verticale e ingrandendola."""
    matrice = Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(giro), 4, "Z") @ Matrix.Scale(grande, 4)
    return sposta(forma, matrice)


def pino(x, y, z, grande, colore):
    tronco = tornio([(0, 0.5), (0.07, 0.5), (0.09, 0), (0, 0)], 8, 1, 2)
    pezzi = [colora(porta(tronco, x, y, z, grande), "tronco")]
    for alto, largo in ((0.32, 0.52), (0.72, 0.42), (1.08, 0.3)):
        profilo = [(0, alto + 0.62), (0.05, alto + 0.6), (largo, alto + 0.06), (largo * 0.9, alto), (0, alto)]
        chioma = tornio(profilo, 12, 1, 2)
        pezzi.append(colora(porta(chioma, x, y, z, grande), colore))
    return pezzi


def molo():
    pezzi = []
    for asse in range(12):
        y = -0.52 + 0.29 * asse
        storta = math.sin(asse * 2.3) * 1.2
        tavola = scatola_morbida((0, 0, 0), (0.98 + 0.03 * math.sin(asse * 5), 0.13, 0.045), 0.35, 2)
        colore = "legno"
        if asse % 3 == 1:
            colore = "legno_scuro"
        pezzi.append(colora(porta(tavola, 0, y, ALTEZZA_MOLO - 0.045, 1, storta), colore))
    for x in (0.86, -0.86):
        for y in (-0.5, 1.1, 2.6):
            alto = ALTEZZA_MOLO + 0.02
            if y < 0:
                alto = ALTEZZA_MOLO + 0.34    # i due pali davanti sporgono
            palo = tornio([(0, alto), (0.09, alto - 0.01), (0.105, alto - 0.05), (0.105, -0.8), (0, -0.8)], 14, 1, 2)
            pezzi.append(colora(porta(palo, x * 1.1, y, 0), "legno_scuro"))
    for giro in range(3):
        pezzi.append(colora(ciambella((0.946, -0.5, ALTEZZA_MOLO + 0.1 + 0.05 * giro), 0.115, 0.115, 0.027, 18, 6), "corda"))
    return pezzi


def lanterna(x, y, z):
    base = tornio([(0, 0.05), (0.09, 0.05), (0.1, 0), (0, 0)], 14, 1, 2)
    luce = tornio([(0, 0.24), (0.07, 0.23), (0.085, 0.14), (0.07, 0.05), (0, 0.05)], 14, 2, 2)
    tetto = tornio([(0, 0.33), (0.03, 0.32), (0.1, 0.24), (0.09, 0.22), (0, 0.22)], 14, 1, 2)
    manico = ciambella((0, 0, 0), 0.05, 0.05, 0.01, 14, 6)
    manico = sposta(manico, Matrix.Rotation(math.radians(90), 4, "X"))
    return [
        colora(porta(base, x, y, z), "metallo"),
        colora(porta(luce, x, y, z), "fiamma"),
        colora(porta(tetto, x, y, z), "metallo"),
        colora(porta(manico, x, y, z + 0.36), "metallo"),
    ]


def libri(x, y):
    pezzi = []
    z = ALTEZZA_MOLO
    for colore, largo, giro in (("libro_blu", 0.2, 12), ("libro_rosso", 0.18, -9), ("libro_verde", 0.15, 24)):
        lungo = largo * 0.72
        copertina = scatola_morbida((0, 0, 0.035), (largo, lungo, 0.035), 0.12, 1)
        pagine = scatola_morbida((0.014, -0.01, 0.035), (largo, lungo, 0.024), 0.08, 1)
        pezzi.append(colora(porta(copertina, x, y, z, 1, giro), colore))
        pezzi.append(colora(porta(pagine, x, y, z, 1, giro), "pagine"))
        z += 0.07
    return pezzi


def riva():
    """La terra dietro al molo: prati, colline e alberi, sempre più lontani e più azzurri."""
    pezzi = []
    prati = [(0, 5.4, 6.8, 2.9, 0.62), (-6.6, 4.4, 4.2, 2.6, 0.7), (6.8, 4.6, 4.4, 2.7, 0.66)]
    for x, y, largo, lungo, alto in prati:
        pezzi.append(colora(ellissoide((x, y, -0.12), (largo, lungo, alto), 36, 14), "erba"))
    colline = [(-5.4, 10, 5.4, 2.7), (3.0, 11, 6.2, 2.3), (10.5, 10, 5.2, 3.1), (-13, 11, 6.0, 3.0)]
    for x, y, largo, alto in colline:
        pezzi.append(colora(ellissoide((x, y, -0.3), (largo, 3.2, alto), 36, 16), "collina"))
    for x, y, largo, alto in ((-9, 19, 9, 5.2), (4, 20, 10, 4.4), (16, 19, 9, 5.6), (-22, 19, 9, 4.6)):
        pezzi.append(colora(ellissoide((x, y, -0.4), (largo, 3.5, alto), 36, 16), "collina_lontana"))
    alberi = [(-2.5, 5.2, 1.15, 0), (-3.5, 6.0, 1.5, 1), (-4.7, 5.0, 1.25, 0), (-5.9, 5.8, 1.6, 1), (2.7, 5.4, 1.3, 1),
              (3.8, 5.0, 1.1, 0), (4.8, 6.0, 1.6, 0), (6.4, 5.2, 1.3, 1), (-7.6, 5.0, 1.35, 0), (8.2, 5.6, 1.6, 0)]
    for x, y, grande, chiaro in alberi:
        colore = "pino"
        if chiaro == 1:
            colore = "pino_chiaro"
        pezzi.extend(pino(x, y, 0.3, grande, colore))
    return pezzi


def sassi():
    pezzi = []
    for x, y, grande in ((-2.3, 1.9, 0.42), (-2.75, 1.5, 0.28), (2.35, 2.2, 0.46), (2.9, 1.8, 0.3), (-3.6, 2.3, 0.5)):
        sasso = ellissoide((x, y, 0.02), (grande, grande * 0.8, grande * 0.62), 14, 9)
        pezzi.append(colora(sasso, "pietra"))
    return pezzi


def canne_palustri():
    pezzi = []
    posti = [(-2.05, 0.7), (-2.2, 0.95), (-2.42, 0.62), (-2.6, 0.9), (2.0, 1.0), (2.22, 0.72), (2.4, 1.05), (2.62, 0.8)]
    for numero, (x, y) in enumerate(posti):
        alto = 0.95 + 0.28 * math.sin(numero * 2.1)
        piega = 0.1 * math.sin(numero * 1.7)
        gambo = tubo([(x, y, -0.3), (x + piega * 0.4, y, alto * 0.5), (x + piega, y, alto)], [0.022, 0.02, 0.014], 6, 2)
        spiga = tubo([(x + piega, y, alto - 0.02), (x + piega * 1.2, y, alto + 0.2)], [0.045, 0.045], 8, 2)
        pezzi.append(colora(gambo, "canna_palustre"))
        pezzi.append(colora(spiga, "spiga"))
    return pezzi


def foglia_di_ninfea(grande):
    """Un disco con uno spicchio che manca, e il bordo appena rialzato."""
    righe = []
    for quota in (0.02, 0.6, 1.0):
        riga = []
        for passo in range(23):
            angolo = math.radians(18 + 324 * passo / 22)
            raggio = grande * quota
            riga.append((raggio * math.cos(angolo), raggio * math.sin(angolo), 0.03 * quota ** 3))
        righe.append(riga)
    return foglio(righe, 0.02)


def ninfee():
    pezzi = []
    foglie = [(-1.75, -1.0, 0.34, 20), (-2.35, -0.55, 0.26, 140), (1.95, -0.85, 0.36, 200), (2.5, -0.35, 0.25, 80),
              (-2.9, -1.3, 0.3, 260)]
    for x, y, grande, giro in foglie:
        pezzi.append(colora(porta(foglia_di_ninfea(grande), x, y, 0.025, 1, giro), "ninfea"))
    for x, y in ((-1.7, -1.02), (2.0, -0.86)):
        for giro in range(7):
            petalo = ellissoide((0, -0.075, 0.02), (0.038, 0.08, 0.022), 10, 6)
            petalo = sposta(petalo, Matrix.Rotation(math.radians(-38), 4, "X"))
            pezzi.append(colora(porta(petalo, x, y, 0.06, 1, giro * 360 / 7), "petalo"))
        pezzi.append(colora(ellissoide((x, y, 0.1), (0.035, 0.035, 0.03), 10, 6), "cuore_fiore"))
    return pezzi


def galleggiante():
    """L'origine sta a pelo d'acqua."""
    sopra = tornio([(0, 0.13), (0.05, 0.118), (0.092, 0.07), (0.105, 0.0), (0, 0.0)], 18, 2, 2)
    sotto = tornio([(0, 0.0), (0.105, 0.0), (0.092, -0.07), (0.05, -0.118), (0, -0.13)], 18, 2, 2)
    punta = tubo([(0, 0, 0.12), (0, 0, 0.24)], [0.014, 0.014], 8, 1)
    return [colora(sopra, "rosso"), colora(sotto, "bianco"), colora(punta, "rosso")]


def bottiglia():
    """Alta poco più di 1, in piedi, con l'origine al centro della pancia."""
    vetro = tornio([(0, 0.68), (0.1, 0.68), (0.115, 0.65), (0.1, 0.6), (0.1, 0.48), (0.16, 0.38), (0.29, 0.26), (0.33, 0.1),
                    (0.33, -0.3), (0.31, -0.4), (0.2, -0.43), (0, -0.42)], 28, 3, 2)
    return [colora(vetro, "vetro")]


def tappo():
    return [colora(tornio([(0, 0.13), (0.085, 0.125), (0.09, 0.1), (0.075, -0.08), (0, -0.08)], 14, 1, 2), "sughero")]


def crea_lago(cartella):
    svuota_scena()
    materiali.clear()
    sul_molo = molo() + lanterna(-0.946, -0.5, ALTEZZA_MOLO + 0.34) + libri(0.62, 0.35)
    crea_oggetto("lago", sul_molo + riva() + sassi() + canne_palustri() + ninfee())
    crea_oggetto("galleggiante", galleggiante())
    intera = crea_oggetto("bottiglia", bottiglia())
    crea_oggetto("tappo", tappo(), genitore=intera).location = (0, 0, 0.68)
    os.makedirs(cartella, exist_ok=True)
    esporta(os.path.join(cartella, "lago.glb"))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Uso: python crea_lago.py CARTELLA")
    else:
        crea_lago(sys.argv[1])

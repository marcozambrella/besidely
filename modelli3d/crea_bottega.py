# Besidely: le cose della bottega. I pacchetti chiusi e aperti, il gatto sul banco e gli ingombri degli scaffali.
#
# Uso:
#   python crea_bottega.py CARTELLA [NOME...]    un'immagine .webp per cosa, con lo sfondo trasparente
#
# I nomi dei pacchetti sono i tipi del server (PACCHETTI in numeri.py). Ogni cosa si disegna in un cubo largo 2, con il
# centro nell'origine, la base a -0.93 e il davanti verso -y.

import math
import os
import sys

import bpy

from crea_modelli import (ciambella, crea_oggetto, ellissoide, prepara_studio, punta_camera, scatola_morbida, scatta,
                          stella, svuota_scena, tornio, tubo)
from crea_oggetti import BLU, CREMA, GIALLO, LEGNO, OTTONE, ROSSO, SCURO, VERDE, colora, gira, materiali, porta

BASE = -0.93

CARTA = "#C99A62"
CARTA_SCURA = "#A97B48"
ASSE = "#D0954F"
ASSE_SCURA = "#A86E35"
PAGLIA = "#F0CF77"
LUCE = "#FFE9A6"
ARANCIO = "#E2873B"
STRISCE = "#B9601F"


def bagliore(x, y, z, raggio):
    """La luce che esce da un pacchetto aperto: non si vede cosa c'è dentro."""
    return colora(ellissoide((x, y, z), (raggio, raggio * 0.75, 0.05)), LUCE, 4.0)


# ------------------------------------------------------------------ il sacchetto di carta

def pieghe_e_bollo():
    """Le grinze della carta, e sul davanti il bollo rosso con la stella."""
    bollo = gira(tornio([(0, 0.02), (0.24, 0.02), (0.25, -0.02), (0, -0.02)], 32), x=90)
    pezzi = [
        colora(porta(bollo, 0, -0.445, -0.18), ROSSO),
        colora(porta(stella(0.15, 0.03), 0, -0.47, -0.18), CREMA),
    ]
    grinze = [
        [(0.3, -0.44, 0.45), (0.42, -0.445, 0.28), (0.36, -0.45, 0.12)],
        [(-0.55, -0.41, -0.38), (-0.38, -0.45, -0.56), (-0.44, -0.45, -0.74)],
        [(0.6, -0.2, 0.4), (0.62, 0.02, -0.1), (0.61, -0.12, -0.7)],
    ]
    for punti in grinze:
        spessori = [0.004] + [0.013] * (len(punti) - 2) + [0.004]
        pezzi.append(colora(tubo(punti, spessori, 8, 4), CARTA_SCURA))
    return pezzi


def piccolo():
    corpo = tornio([(0, 0.6), (0.52, 0.6), (0.56, 0.5), (0.6, -0.5), (0.62, -0.88), (0.5, BASE), (0, BASE)],
                   40, 3, 7, 0.72)
    # la cima arrotolata verso di noi
    piega = scatola_morbida((0, -0.06, 0.6), (0.6, 0.42, 0.1), 0.25)
    rotolo = tubo([(-0.56, -0.4, 0.6), (0, -0.4, 0.6), (0.56, -0.4, 0.6)], [0.13, 0.13, 0.13], 14)
    return [colora(corpo, CARTA), colora(piega, CARTA), colora(rotolo, CARTA_SCURA)] + pieghe_e_bollo()


def piccolo_aperto():
    corpo = tornio([(0, 0.1), (0.5, 0.1), (0.54, 0.6), (0.58, 0.66), (0.6, 0.6), (0.6, -0.5), (0.62, -0.88),
                    (0.5, BASE), (0, BASE)], 40, 3, 7, 0.72)
    return [colora(corpo, CARTA), bagliore(0, 0, 0.42, 0.5)] + pieghe_e_bollo()


# ------------------------------------------------------------------ la cassa di legno

def fianchi_della_cassa():
    pezzi = []
    for x in (-0.82, 0.82):
        for y in (-0.52, 0.52):
            pezzi.append(colora(scatola_morbida((x, y, -0.33), (0.07, 0.07, 0.6), 0.2), ASSE_SCURA))
    for z in (-0.74, -0.33, 0.08):
        for y in (-0.6, 0.6):
            pezzi.append(colora(scatola_morbida((0, y, z), (0.93, 0.035, 0.17), 0.15), ASSE))
        for x in (-0.9, 0.9):
            pezzi.append(colora(scatola_morbida((x, 0, z), (0.035, 0.58, 0.17), 0.15), ASSE))
    # i chiodi, e la stella stampata sul davanti
    for z in (-0.74, -0.33, 0.08):
        for x in (-0.8, 0.8):
            pezzi.append(colora(ellissoide((x, -0.64, z), (0.03, 0.02, 0.03)), SCURO))
    pezzi.append(colora(porta(stella(0.34, 0.03), 0, -0.63, -0.33), VERDE))
    return pezzi


def coperchio_della_cassa():
    pezzi = []
    for x in (-0.69, -0.23, 0.23, 0.69):
        pezzi.append(colora(scatola_morbida((x, 0, 0), (0.215, 0.66, 0.045), 0.15), ASSE))
    for y in (-0.42, 0.42):
        pezzi.append(colora(scatola_morbida((0, y, 0.07), (0.9, 0.09, 0.035), 0.15), ASSE_SCURA))
    return pezzi


def grande():
    pezzi = fianchi_della_cassa()
    for forma, colore in coperchio_della_cassa():
        pezzi.append((porta(forma, 0, 0, 0.33), colore))
    return pezzi


def grande_aperto():
    pezzi = fianchi_della_cassa()
    # il coperchio appoggiato dietro
    for forma, colore in coperchio_della_cassa():
        pezzi.append((porta(gira(forma, x=78), 0.12, 0.86, 0.1), colore))
    pezzi.append(bagliore(0, 0, 0.12, 0.78))
    # la paglia che esce dal bordo
    for numero in range(26):
        giro = numero * 2.4
        x = 0.72 * math.cos(giro)
        y = 0.44 * math.sin(giro)
        punta = (x * 1.3, y * 1.45, 0.36 + 0.1 * math.sin(numero * 5.1))
        pezzi.append(colora(tubo([(x * 0.7, y * 0.7, 0.05), (x, y, 0.28), punta], [0.03, 0.026, 0.01], 6), PAGLIA))
    return pezzi


# ------------------------------------------------------------------ la latta blu

def corpo_della_latta():
    fuori = tornio([(0, 0.02), (0.74, 0.02), (0.76, 0.2), (0.8, 0.2), (0.8, -0.86), (0.76, BASE), (0, BASE)],
                   56, 3, 2)
    pezzi = [colora(fuori, BLU)]
    for z in (0.08, -0.8):
        pezzi.append(colora(ciambella((0, 0, z), 0.8, 0.8, 0.035, 56, 8), OTTONE))
    # una fila di stelle tutto attorno
    for numero in range(9):
        gradi = numero * 40
        una = porta(stella(0.15, 0.03), 0, -0.8, -0.36)
        pezzi.append(colora(gira(una, z=gradi), GIALLO))
    return pezzi


def coperchio_della_latta():
    disco = tornio([(0, 0.13), (0.72, 0.12), (0.83, 0.06), (0.85, -0.12), (0.8, -0.13), (0, -0.05)], 56, 3, 2)
    pezzi = [colora(disco, BLU)]
    pezzi.append(colora(ciambella((0, 0, -0.1), 0.85, 0.85, 0.03, 56, 8), OTTONE))
    pezzi.append(colora(ciambella((0, 0, 0.13), 0.56, 0.56, 0.02, 48, 8), OTTONE))
    pezzi.append(colora(porta(gira(stella(0.36, 0.07), x=-90), 0, 0, 0.13), GIALLO))
    return pezzi


def raro():
    pezzi = corpo_della_latta()
    for forma, colore in coperchio_della_latta():
        pezzi.append((porta(forma, 0, 0, 0.27), colore))
    return pezzi


def raro_aperto():
    pezzi = corpo_della_latta()
    for forma, colore in coperchio_della_latta():
        pezzi.append((porta(gira(gira(forma, x=66), z=-16), 0.2, 0.95, 0.02), colore))
    pezzi.append(bagliore(0, 0, 0.12, 0.7))
    return pezzi


# ------------------------------------------------------------------ il pacco delle missioni

def scatola_regalo(alto):
    pezzi = [colora(scatola_morbida((0, 0, (alto + BASE) / 2), (0.76, 0.66, (alto - BASE) / 2), 0.14), ROSSO)]
    pezzi.append(colora(scatola_morbida((0, 0, (alto + BASE) / 2), (0.13, 0.675, (alto - BASE) / 2 + 0.01), 0.14),
                        CREMA))
    return pezzi


def coperchio_regalo():
    pezzi = [colora(scatola_morbida((0, 0, 0), (0.84, 0.74, 0.15), 0.16), ROSSO)]
    pezzi.append(colora(scatola_morbida((0, 0, 0), (0.14, 0.755, 0.162), 0.16), CREMA))
    pezzi.append(colora(scatola_morbida((0, 0, 0), (0.855, 0.14, 0.162), 0.16), CREMA))
    for lato in (-1, 1):
        anello = [(0, 0, 0.15), (lato * 0.3, 0, 0.42), (lato * 0.52, 0, 0.36), (lato * 0.42, 0, 0.18), (0, 0, 0.16)]
        pezzi.append(colora(tubo(anello, [0.05, 0.075, 0.08, 0.07, 0.05], 12, 4), CREMA))
    pezzi.append(colora(ellissoide((0, 0, 0.21), (0.12, 0.11, 0.1)), CREMA))
    return pezzi


def missione():
    pezzi = scatola_regalo(0.2)
    for forma, colore in coperchio_regalo():
        pezzi.append((porta(forma, 0, 0, 0.28), colore))
    return pezzi


def missione_aperto():
    pezzi = scatola_regalo(0.1)
    pezzi.append(bagliore(0, 0, 0.13, 0.62))
    for forma, colore in coperchio_regalo():
        pezzi.append((porta(gira(gira(forma, y=-24), x=12), -0.3, 0.45, 0.4), colore))
    return pezzi


# ------------------------------------------------------------------ il vassoio della scelta: tre campane, se ne alza una

def scelta():
    vassoio = scatola_morbida((0, 0, -0.84), (0.98, 0.5, 0.09), 0.3)
    pezzi = [colora(vassoio, LEGNO)]
    posti = [(-0.6, -0.04, VERDE), (0, -0.1, ROSSO), (0.6, -0.04, BLU)]
    for x, y, colore in posti:
        campana = tornio([(0, 0.0), (0.16, -0.03), (0.29, -0.18), (0.33, -0.45), (0.34, -0.7), (0.3, -0.75),
                          (0, -0.75)], 40, 3, 2)
        pezzi.append(colora(porta(campana, x, y, 0), colore))
        pezzi.append(colora(ciambella((x, y, -0.7), 0.335, 0.335, 0.03, 40, 8), OTTONE))
        pezzi.append(colora(ellissoide((x, y, 0.05), (0.075, 0.075, 0.075)), OTTONE))
    return pezzi


# ------------------------------------------------------------------ il gatto della bottega, che dorme

def gatto():
    pezzi = [
        colora(ellissoide((0.16, 0.05, -0.6), (0.72, 0.5, 0.36), 32, 20), ARANCIO),
        colora(ellissoide((-0.48, -0.26, -0.56), (0.37, 0.33, 0.31), 32, 20), ARANCIO),
        colora(ellissoide((-0.52, -0.5, -0.66), (0.16, 0.11, 0.1), 20, 14), CREMA),
        colora(ellissoide((-0.52, -0.6, -0.6), (0.035, 0.025, 0.025)), "#D9756B"),
    ]
    for lato in (-1, 1):
        x = -0.48 + lato * 0.2
        orecchio = tornio([(0, 0.24), (0.03, 0.2), (0.12, 0), (0, -0.02)], 18, 3, 2, 0.6)
        pezzi.append(colora(porta(gira(orecchio, y=lato * 14), x, -0.24, -0.34), ARANCIO))
        # gli occhi chiusi: due archetti
        x = x * 0.9
        occhio = [(x - 0.08, -0.545, -0.5), (x - 0.02, -0.575, -0.535), (x + 0.05, -0.55, -0.5)]
        pezzi.append(colora(tubo(occhio, [0.014, 0.016, 0.014], 8, 4), SCURO))
    # le strisce sulla schiena e sulla fronte
    for x in (0.0, 0.26, 0.52):
        arco = []
        for gradi in (35, 65, 90, 115, 145):
            quota = math.radians(gradi)
            largo = math.sqrt(1 - ((x - 0.16) / 0.74) ** 2)
            arco.append((x, 0.05 - 0.5 * largo * math.cos(quota), -0.6 + 0.365 * largo * math.sin(quota)))
        pezzi.append(colora(tubo(arco, [0.012, 0.04, 0.05, 0.04, 0.012], 8, 3), STRISCE))
    for x in (-0.58, -0.48, -0.38):
        riga = [(x, -0.44, -0.33), (x, -0.36, -0.275), (x, -0.27, -0.25)]
        pezzi.append(colora(tubo(riga, [0.012, 0.024, 0.012], 8, 3), STRISCE))
    # la coda gira attorno e finisce sotto il muso, le zampe spuntano appena
    coda = [(0.8, 0.1, -0.8), (0.86, -0.3, -0.84), (0.5, -0.55, -0.84), (0.1, -0.6, -0.84), (-0.2, -0.58, -0.83)]
    pezzi.append(colora(tubo(coda, [0.1, 0.1, 0.1, 0.095, 0.08], 14, 4), ARANCIO))
    pezzi.append(colora(ellissoide((-0.24, -0.58, -0.83), (0.11, 0.09, 0.085)), CREMA))
    return pezzi


# ------------------------------------------------------------------ gli ingombri degli scaffali: non si comprano

def matite():
    vaso = tornio([(0, -0.3), (0.36, -0.3), (0.4, 0.02), (0.44, 0.02), (0.4, -0.85), (0.34, BASE), (0, BASE)],
                  40, 3, 2)
    pezzi = [colora(vaso, VERDE), colora(ciambella((0, 0, 0.02), 0.42, 0.42, 0.03, 40, 8), CREMA)]
    tinte = [GIALLO, ROSSO, BLU, CREMA, GIALLO, ROSSO]
    for numero in range(len(tinte)):
        giro = numero * 1.05
        x = 0.24 * math.cos(giro)
        y = 0.24 * math.sin(giro)
        cima = 0.62 + 0.18 * math.sin(numero * 2.3)
        pezzi.append(colora(tubo([(x * 0.6, y * 0.6, -0.4), (x * 1.6, y * 1.6, cima)], [0.055, 0.055], 6, 1),
                            tinte[numero]))
        pezzi.append(colora(ellissoide((x * 1.63, y * 1.63, cima + 0.07), (0.035, 0.035, 0.07)), SCURO))
    return pezzi


def lattine():
    pezzi = []
    posti = [(-0.42, BASE, ROSSO), (0.42, BASE, GIALLO), (0, BASE + 0.82, VERDE)]
    for x, sotto, colore in posti:
        corpo = tornio([(0, 0.8), (0.34, 0.8), (0.37, 0.77), (0.37, 0.03), (0.34, 0), (0, 0)], 40, 3, 2)
        etichetta = tornio([(0, 0.64), (0.385, 0.64), (0.385, 0.16), (0, 0.16)], 40, 1, 2)
        pezzi.append(colora(porta(corpo, x, 0, sotto), "#D8DCDD"))
        pezzi.append(colora(porta(etichetta, x, 0, sotto), colore))
        pezzi.append(colora(porta(stella(0.16, 0.03), x, -0.385, sotto + 0.4), CREMA))
    return pezzi


def scatole():
    pezzi = []
    pila = [(0, 0.82, 0.24, VERDE, 0), (0.06, 0.66, 0.2, GIALLO, 9), (-0.04, 0.5, 0.17, ROSSO, -12)]
    sotto = BASE
    for x, largo, alto, colore, giro in pila:
        scatola = scatola_morbida((0, 0, alto), (largo, largo * 0.72, alto), 0.12)
        coperchio = scatola_morbida((0, 0, alto * 1.75), (largo * 1.05, largo * 0.77, alto * 0.28), 0.12)
        cartellino = scatola_morbida((0, -largo * 0.73, alto * 0.75), (largo * 0.32, 0.02, alto * 0.34), 0.12)
        for forma, tinta in ((scatola, colore), (coperchio, CREMA), (cartellino, CREMA)):
            pezzi.append(colora(porta(gira(forma, z=giro), x, 0, sotto), tinta))
        sotto = sotto + alto * 2.03
    return pezzi


def cactus():
    vaso = tornio([(0, -0.42), (0.4, -0.42), (0.46, -0.36), (0.44, -0.5), (0.34, BASE), (0, BASE)], 40, 3, 2)
    pezzi = [colora(vaso, "#C0673F")]
    pezzi.append(colora(ellissoide((0, 0, -0.42), (0.38, 0.38, 0.04)), "#5A4030"))
    pezzi.append(colora(tubo([(0, 0, -0.45), (0, 0, 0.1), (0, 0, 0.55)], [0.26, 0.28, 0.2], 18, 4), VERDE))
    for lato, su in ((-1, -0.05), (1, 0.12)):
        braccio = [(lato * 0.2, 0, su), (lato * 0.5, 0, su + 0.02), (lato * 0.54, 0, su + 0.34)]
        pezzi.append(colora(tubo(braccio, [0.12, 0.13, 0.11], 14, 4), VERDE))
    pezzi.append(colora(ellissoide((0.02, -0.04, 0.78), (0.15, 0.15, 0.1)), "#F08FA0"))
    return pezzi


# nome: (come si fa, punti per lato, da dove si guarda)
DAVANTI = (0.0, -7.6, 1.9)
DALL_ALTO = (0.9, -7.0, 3.6)

COSE = {
    "piccolo": (piccolo, 480, DALL_ALTO),
    "piccolo_aperto": (piccolo_aperto, 480, DALL_ALTO),
    "grande": (grande, 480, DALL_ALTO),
    "grande_aperto": (grande_aperto, 480, DALL_ALTO),
    "raro": (raro, 480, DALL_ALTO),
    "raro_aperto": (raro_aperto, 480, DALL_ALTO),
    "missione": (missione, 480, DALL_ALTO),
    "missione_aperto": (missione_aperto, 480, DALL_ALTO),
    "scelta": (scelta, 480, DAVANTI),
    "gatto": (gatto, 400, DAVANTI),
    "matite": (matite, 224, DAVANTI),
    "lattine": (lattine, 224, DAVANTI),
    "scatole": (scatole, 224, DAVANTI),
    "cactus": (cactus, 224, DAVANTI),
}


def fotografa(cartella, nomi):
    os.makedirs(cartella, exist_ok=True)
    for nome in nomi:
        disegna, lato, da = COSE[nome]
        svuota_scena()
        materiali.clear()
        crea_oggetto(nome, disegna())
        prepara_studio(larghezza=lato, altezza=lato, campioni=48, trasparente=True)
        punta_camera(da, (0, 0, -0.05), 108)
        immagine = bpy.context.scene.render.image_settings
        immagine.file_format = "WEBP"
        immagine.color_mode = "RGBA"
        immagine.quality = 82
        scatta(os.path.join(cartella, nome + ".webp"))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python crea_bottega.py CARTELLA [NOME...]")
    elif len(sys.argv) == 2:
        fotografa(sys.argv[1], list(COSE))
    else:
        fotografa(sys.argv[1], sys.argv[2:])

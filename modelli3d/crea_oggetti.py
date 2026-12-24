# Besidely: i 12 oggetti che si guadagnano studiando, uno alla volta, nella stanza di ogni streak.
#
# Uso:
#   python crea_oggetti.py CARTELLA    salva un'immagine .webp per oggetto, con lo sfondo trasparente
#
# I nomi sono quelli del server (OGGETTI_STANZA in progressi.py). Ogni oggetto sta in un cubo largo 2,
# con il centro nell'origine e il davanti verso -y, come i modelli di crea_modelli.py.

import math
import os
import sys

import bpy
from mathutils import Matrix

from crea_modelli import (ciambella, crea_oggetto, ellissoide, materiale, prepara_studio, punta_camera,
                          scatola_morbida, scatta, sposta, svuota_scena, tornio, tubo)

LATO = 224    # punti per lato: nelle schede si vedono grandi un terzo

ROSSO = "#C9573F"
GIALLO = "#FDC84B"
VERDE = "#2F7D5F"
BLU = "#2B5F98"
CREMA = "#FFF3DC"
LEGNO = "#A8683C"
SCURO = "#3A2E2C"
OTTONE = "#D9A441"

materiali = {}    # uno per colore: si svuota a ogni oggetto


def colora(forma, colore, luce=0.0):
    """Una forma con il suo colore, da mettere nella lista dei pezzi."""
    if colore not in materiali:
        materiali[colore] = materiale(colore, colore, luce)
    return forma, materiali[colore]


def gira(forma, x=0, y=0, z=0):
    """Gira una forma attorno all'origine. Angoli in gradi."""
    matrice = Matrix.Rotation(math.radians(z), 4, "Z")
    matrice = matrice @ Matrix.Rotation(math.radians(y), 4, "Y")
    matrice = matrice @ Matrix.Rotation(math.radians(x), 4, "X")
    return sposta(forma, matrice)


def porta(forma, x, y, z):
    """Sposta una forma."""
    return sposta(forma, Matrix.Translation((x, y, z)))


def disco(raggio, spessore, z=0.0):
    """Un disco piatto con il bordo un po' tondo, appoggiato a "z"."""
    profilo = [(0, spessore), (raggio * 0.94, spessore), (raggio, spessore * 0.5), (raggio * 0.94, 0), (0, 0)]
    return porta(tornio(profilo, spicchi=40, passi=1, quadrato=2), 0, 0, z)


def verso_di_noi(forma):
    """Quello che guarda in alto ora guarda chi osserva: per quadranti e fogli appesi."""
    return gira(forma, x=90)


def tappeto():
    distesi = [colora(scatola_morbida((0, 0, 0), (0.86, 0.62, 0.05), tondo=0.12), ROSSO)]
    strisce = [(-0.66, 0.07, CREMA), (-0.46, 0.08, BLU), (0.46, 0.08, BLU), (0.66, 0.07, CREMA)]
    for x, larga, colore in strisce:
        distesi.append(colora(scatola_morbida((x, 0, 0.03), (larga, 0.62, 0.04), tondo=0.1), colore))
    for y in (-0.36, 0, 0.36):
        rombo = gira(scatola_morbida((0, 0, 0.03), (0.13, 0.13, 0.04), tondo=0.1), z=45)
        distesi.append(colora(porta(rombo, 0, y, 0), GIALLO))
    for lato in (-1, 1):
        for numero in range(9):
            y = -0.56 + 0.14 * numero
            frangia = tubo([(0.86 * lato, y, 0), (1.02 * lato, y, 0)], [0.035, 0.03], spicchi=8)
            distesi.append(colora(frangia, CREMA))
    pezzi = []
    for forma, colore in distesi:
        pezzi.append((gira(gira(forma, z=-12), x=40), colore))    # verso chi guarda: disteso non si vedrebbe
    return pezzi


def lampada():
    base = tornio([(0, -0.8), (0.36, -0.82), (0.42, -0.9), (0.4, -0.98), (0, -0.98)], quadrato=2)
    paralume = tornio([(0, 0.92), (0.34, 0.92), (0.4, 0.86), (0.72, 0.02), (0.68, -0.02), (0, 0.0)],
                      spicchi=36, quadrato=2)
    return [
        colora(base, LEGNO),
        colora(tubo([(0, 0, -0.85), (0, 0, 0.1)], [0.07, 0.07]), OTTONE),
        colora(ellissoide((0, 0, -0.42), (0.2, 0.2, 0.22)), VERDE),
        colora(paralume, GIALLO, luce=0.35),
        colora(ciambella((0, 0, 0.03), 0.7, 0.7, 0.035), CREMA),
        colora(ciambella((0, 0, 0.9), 0.36, 0.36, 0.03), CREMA),
    ]


def pianta():
    vaso = tornio([(0, -0.2), (0.44, -0.2), (0.5, -0.24), (0.36, -0.92), (0.3, -0.98), (0, -0.98)], quadrato=2)
    pezzi = [
        colora(vaso, ROSSO),
        colora(ciambella((0, 0, -0.24), 0.46, 0.46, 0.08), ROSSO),
        colora(disco(0.42, 0.05, z=-0.24), SCURO),
    ]
    foglie = [(0, 0, 0.62), (-52, 20, 0.52), (52, -20, 0.52), (-26, -35, 0.6), (28, 40, 0.6), (-78, -10, 0.4),
              (78, 10, 0.4)]
    for lato, avanti, lunga in foglie:
        foglia = ellissoide((0, 0, lunga * 0.85), (0.2, 0.07, lunga * 0.75), 14, 10)
        pezzi.append(colora(porta(gira(foglia, x=avanti, y=lato), 0, 0, -0.22), VERDE))
    return pezzi


def poster():
    foglio = scatola_morbida((0, 0, 0), (0.7, 0.05, 0.95), tondo=0.05)
    cielo = scatola_morbida((0, -0.05, 0.08), (0.58, 0.02, 0.74), tondo=0.05)
    pezzi = [
        colora(foglio, CREMA),
        colora(cielo, BLU),
        colora(ellissoide((0.2, -0.07, 0.42), (0.17, 0.03, 0.17)), GIALLO),
    ]
    # tre montagne, dalla più lontana: triangoli morbidi con la base nascosta nel bordo di sotto
    montagne = [(-0.24, 0.12, VERDE), (0.26, -0.02, ROSSO), (-0.08, -0.2, GIALLO)]
    for numero in range(len(montagne)):
        x, punta, colore = montagne[numero]
        largo = 0.3
        davanti = -0.08 - numero * 0.015
        vertici = [(x - largo, davanti, -0.64), (x + largo, davanti, -0.64), (x, davanti, punta),
                   (x - largo, -0.05, -0.64), (x + largo, -0.05, -0.64), (x, -0.05, punta)]
        facce = [(0, 1, 2), (3, 5, 4), (0, 2, 5, 3), (1, 4, 5, 2), (0, 3, 4, 1)]
        pezzi.append(colora((vertici, facce), colore))
    pezzi.append(colora(ellissoide((0, -0.08, 0.87), (0.06, 0.05, 0.06)), ROSSO))    # la puntina
    girati = []
    for forma, colore in pezzi:
        girati.append((gira(forma, y=-5), colore))
    return girati


def libreria():
    pezzi = [
        colora(scatola_morbida((0, 0.2, 0), (0.8, 0.05, 0.95), tondo=0.1), "#7E4A2B"),
        colora(scatola_morbida((-0.78, 0, 0), (0.07, 0.27, 0.98), tondo=0.15), LEGNO),
        colora(scatola_morbida((0.78, 0, 0), (0.07, 0.27, 0.98), tondo=0.15), LEGNO),
    ]
    for z in (0.92, 0.0, -0.9):
        pezzi.append(colora(scatola_morbida((0, 0, z), (0.8, 0.27, 0.07), tondo=0.15), LEGNO))
    libri = [(0.09, 0.62, ROSSO), (0.07, 0.7, CREMA), (0.1, 0.55, BLU), (0.08, 0.66, GIALLO), (0.09, 0.58, VERDE)]
    for ripiano, primo in ((0.07, -0.62), (-0.83, -0.2)):
        x = primo
        for largo, alto, colore in libri:
            centro = (x + largo, -0.02, ripiano + alto / 2)
            pezzi.append(colora(scatola_morbida(centro, (largo, 0.2, alto / 2), tondo=0.12), colore))
            x += largo * 2 + 0.01
    pezzi.append(colora(ellissoide((-0.46, -0.02, -0.68), (0.16, 0.16, 0.16)), GIALLO))
    return pezzi


def pouf():
    pezzi = [
        colora(tornio([(0, 0.4), (0.5, 0.38), (0.9, 0.12), (0.95, -0.2), (0.8, -0.55), (0, -0.6)],
                      spicchi=36, quadrato=2), BLU),
        colora(ellissoide((0, 0, 0.4), (0.12, 0.12, 0.06)), GIALLO),
    ]
    for numero in range(10):
        giro = 36 * numero
        cucitura = tubo([(0.1, 0, 0.4), (0.5, 0, 0.385), (0.91, 0, 0.12), (0.96, 0, -0.2), (0.82, 0, -0.52)],
                        [0.02] * 5, spicchi=8)
        pezzi.append(colora(gira(cucitura, z=giro), CREMA))
    return pezzi


def orologio():
    pezzi = [
        colora(verso_di_noi(porta(disco(0.74, 0.4), 0, 0, -0.2)), ROSSO),
        colora(verso_di_noi(disco(0.6, 0.04, z=0.2)), CREMA),
        colora(tubo([(0, -0.27, 0), (0, -0.27, 0.42)], [0.045, 0.035]), SCURO),
        colora(tubo([(0, -0.27, 0), (0.28, -0.27, 0.12)], [0.045, 0.035]), SCURO),
        colora(ellissoide((0, -0.27, 0), (0.07, 0.05, 0.07)), GIALLO),
        colora(tubo([(-0.12, 0, 0.98), (0.12, 0, 0.98)], [0.05, 0.05]), OTTONE),
        colora(tubo([(0, 0, 0.7), (0, 0, 0.98)], [0.04, 0.04]), OTTONE),
    ]
    for numero in range(12):
        tacca = ellissoide((0, -0.25, 0.49), (0.028, 0.02, 0.05), 8, 6)
        pezzi.append(colora(gira(tacca, y=30 * numero), SCURO))
    for lato in (-1, 1):
        campana = tornio([(0, 0.2), (0.22, 0.12), (0.29, -0.06), (0, -0.06)], quadrato=2)
        pezzi.append(colora(porta(gira(campana, y=38 * lato), 0.5 * lato, 0, 0.72), GIALLO))
        piede = tubo([(0.38 * lato, 0, -0.62), (0.56 * lato, 0, -0.94)], [0.08, 0.07])
        pezzi.append(colora(piede, OTTONE))
    return pezzi


def lucine():
    pezzi = []
    colori = [GIALLO, ROSSO, "#5FB58C", GIALLO, "#5B9BD8"]
    for alto, verso in ((0.72, 1), (-0.02, -1)):
        filo = []
        for passo in range(9):
            x = -0.96 + 0.24 * passo
            calo = 0.42 * (1 - (x / 0.96) ** 2)
            filo.append((x, 0, alto - calo))
        pezzi.append(colora(tubo(filo, [0.025] * 9, spicchi=8), SCURO))
        for numero in range(5):
            x, _, z = filo[numero * 2]
            colore = colori[(numero * verso) % 5]
            pezzi.append(colora(tubo([(x, 0, z), (x, 0, z - 0.1)], [0.05, 0.05], spicchi=10), SCURO))
            pezzi.append(colora(ellissoide((x, 0, z - 0.25), (0.115, 0.115, 0.16)), colore, luce=0.5))
    return pezzi


def mappamondo():
    centro = (0, 0, 0.22)
    pezzi = [colora(ellissoide(centro, (0.6, 0.6, 0.6), 32, 20), "#4C93CC")]
    # le terre: macchie appoggiate sulla palla, di fronte a chi guarda
    terre = [(-28, 28, 0.27, 0.2), (-12, -18, 0.15, 0.25), (34, 12, 0.2, 0.3), (44, 42, 0.24, 0.14), (10, 58, 0.2, 0.1)]
    for giro, alto, largo, lungo in terre:
        macchia = ellissoide((0, -0.575, 0), (largo, 0.045, lungo), 16, 10)
        pezzi.append(colora(porta(gira(macchia, x=-alto, z=giro), *centro), "#5FB58C"))
    arco = []
    for gradi in range(-100, 101, 25):
        angolo = math.radians(gradi)
        arco.append((0.74 * math.cos(angolo), 0, 0.74 * math.sin(angolo)))
    sostegno = gira(tubo(arco, [0.045] * len(arco), spicchi=10), y=-18)
    pezzi.append(colora(porta(sostegno, *centro), OTTONE))
    pezzi.append(colora(tubo([(0, 0, -0.52), (0, 0, -0.86)], [0.06, 0.07]), OTTONE))
    piede = tornio([(0, -0.8), (0.3, -0.82), (0.46, -0.94), (0.42, -0.99), (0, -0.99)], quadrato=2)
    pezzi.append(colora(piede, LEGNO))
    return pezzi


def coperta():
    pezzi = []
    strati = [(-0.5, 0.92, VERDE), (-0.18, 0.88, CREMA), (0.14, 0.84, VERDE)]
    for z, largo, colore in strati:
        pezzi.append(colora(scatola_morbida((0, 0, z), (largo, 0.56, 0.17), tondo=0.45), colore))
    # il lembo che ricade davanti, con due righe
    pezzi.append(colora(scatola_morbida((0.22, -0.5, -0.12), (0.36, 0.09, 0.42), tondo=0.3), GIALLO))
    pezzi.append(colora(scatola_morbida((0.22, -0.02, 0.32), (0.36, 0.55, 0.05), tondo=0.3), GIALLO))
    for z in (-0.38, -0.26):
        pezzi.append(colora(scatola_morbida((0.22, -0.57, z), (0.355, 0.04, 0.03), tondo=0.2), ROSSO))
    for numero in range(6):
        x = -0.06 + 0.112 * numero
        pezzi.append(colora(tubo([(x, -0.52, -0.5), (x, -0.54, -0.66)], [0.035, 0.03], spicchi=8), CREMA))
    return pezzi


def giradischi():
    pezzi = [
        colora(scatola_morbida((0, 0, -0.16), (0.98, 0.74, 0.2), tondo=0.2), LEGNO),
        colora(scatola_morbida((0, 0, 0.04), (0.92, 0.68, 0.05), tondo=0.15), CREMA),
        colora(porta(disco(0.6, 0.06), -0.24, 0, 0.09), SCURO),
        colora(porta(ciambella((0, 0, 0), 0.42, 0.42, 0.012, 32, 6), -0.24, 0, 0.15), "#6B5A56"),
        colora(porta(disco(0.21, 0.03), -0.24, 0, 0.14), ROSSO),
        colora(ellissoide((-0.24, 0, 0.18), (0.04, 0.04, 0.05), 10, 8), OTTONE),
        colora(porta(disco(0.14, 0.12), 0.68, 0.42, 0.09), OTTONE),
        colora(tubo([(0.68, 0.42, 0.24), (0.62, -0.1, 0.27), (0.24, -0.3, 0.22)], [0.045, 0.04, 0.04]), OTTONE),
        colora(scatola_morbida((0.2, -0.32, 0.2), (0.1, 0.06, 0.05), tondo=0.3), ROSSO),
        colora(porta(disco(0.08, 0.08), 0.68, -0.42, 0.09), GIALLO),
        colora(porta(disco(0.08, 0.08), 0.46, -0.5, 0.09), GIALLO),
    ]
    inclinati = []
    for forma, colore in pezzi:
        inclinati.append((gira(forma, x=24), colore))    # verso chi guarda, altrimenti il disco non si vede
    return inclinati


def acquario():
    boccia = [(0, 0.34), (0.7, 0.34), (0.84, 0.02), (0.78, -0.42), (0.46, -0.78), (0, -0.8)]
    vetro = [(0, 0.66), (0.5, 0.66), (0.6, 0.56), (0.74, 0.34), (0.7, 0.28), (0, 0.28)]
    pezzi = [
        colora(tornio(boccia, 36, quadrato=2), "#6FB9E0"),
        colora(tornio(vetro, 36, quadrato=2), "#D8EEF6"),
        colora(ciambella((0, 0, 0.64), 0.52, 0.52, 0.055, 36), CREMA),
        colora(porta(disco(0.52, 0.12), 0, 0, -0.92), LEGNO),
    ]
    # pesci, alghe e bolle sporgono appena dalla boccia: dietro un vetro vero, così piccoli, non si vedrebbero
    for x, y, z, grande, verso in ((0.1, -0.8, 0.02, 1.0, 1), (-0.26, -0.72, -0.38, 0.62, -1)):
        corpo = ellissoide((0, 0, 0), (0.25 * grande, 0.09, 0.18 * grande))
        coda = ellissoide((-0.29 * grande * verso, 0.03, 0), (0.11 * grande, 0.05, 0.17 * grande), 12, 8)
        occhio = ellissoide((0.12 * grande * verso, -0.08, 0.05 * grande), (0.035, 0.025, 0.04), 8, 6)
        for forma, colore in ((corpo, "#F08A3C"), (coda, "#F08A3C"), (occhio, SCURO)):
            pezzi.append(colora(porta(forma, x, y, z), colore))
    for x, alto in ((0.4, 0.42), (0.54, 0.3)):
        alga = [(x, -0.5, -0.56), (x + 0.05, -0.62, -0.56 + alto / 2), (x - 0.02, -0.66, -0.56 + alto)]
        pezzi.append(colora(tubo(alga, [0.06, 0.06, 0.03], spicchi=8), VERDE))
    for x, z in ((0.44, 0.1), (0.5, 0.22)):
        pezzi.append(colora(ellissoide((x, -0.62, z), (0.045, 0.04, 0.045), 10, 8), CREMA))
    materiali["#D8EEF6"].node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = 0.5
    return pezzi


OGGETTI = {
    "tappeto": tappeto,
    "lampada": lampada,
    "pianta": pianta,
    "poster": poster,
    "libreria": libreria,
    "pouf": pouf,
    "orologio": orologio,
    "lucine": lucine,
    "mappamondo": mappamondo,
    "coperta": coperta,
    "giradischi": giradischi,
    "acquario": acquario,
}


def fotografa(cartella):
    os.makedirs(cartella, exist_ok=True)
    for nome in OGGETTI:
        svuota_scena()
        materiali.clear()
        crea_oggetto(nome, OGGETTI[nome]())
        prepara_studio(larghezza=LATO, altezza=LATO, campioni=64, trasparente=True)
        punta_camera((1.5, -7.2, 2.6), (0, 0, 0), 116)
        immagine = bpy.context.scene.render.image_settings
        immagine.file_format = "WEBP"
        immagine.color_mode = "RGBA"
        immagine.quality = 82
        scatta(os.path.join(cartella, nome + ".webp"))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Uso: python crea_oggetti.py CARTELLA")
    else:
        fotografa(sys.argv[1])

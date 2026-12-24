# Besidely: gli oggetti che arrivano studiando, uno al giorno, nella stanza di ogni gruppo di persone.
#
# Uso:
#   python crea_oggetti.py --immagini CARTELLA    un'immagine .webp per oggetto, con lo sfondo trasparente
#   python crea_oggetti.py --glb CARTELLA         un modello oggetto_<nome>.glb per i luoghi, da rimpicciolire
#                                                 con comprimi.sh
#
# I nomi e i tipi sono quelli di web/src/oggetti_stanza.json. Ogni oggetto si disegna in un cubo largo 2, con il centro
# nell'origine e il davanti verso -y, come i modelli di crea_modelli.py. Quanto è grande in una stanza: NEI_LUOGHI.

import math
import os
import sys

import bpy
from mathutils import Matrix

from crea_modelli import (ciambella, crea_oggetto, ellissoide, esporta, materiale, prepara_studio, punta_camera,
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
ROSA = "#EE8FA3"
AZZURRO = "#6FB9E0"
MENTA = "#8FD0B5"
VIOLA = "#7C63A8"
ARANCIO = "#F08A3C"
GRIGIO = "#9A9CA5"
NOCE = "#7E4A2B"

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


def lastra(contorno, spessore):
    """Una sagoma piatta che guarda chi osserva. "contorno" = [(x, z)...] in giro; il dietro sta a y = 0."""
    quanti = len(contorno)
    vertici = []
    for y in (-spessore, 0):
        for x, z in contorno:
            vertici.append((x, y, z))
    facce = [tuple(range(quanti)), tuple(range(quanti * 2 - 1, quanti - 1, -1))]
    # i fianchi hanno punti loro: se li dividessero con il davanti, lo spigolo sembrerebbe tondo
    for punto in range(quanti):
        dopo = (punto + 1) % quanti
        primo = len(vertici)
        for x, z in (contorno[punto], contorno[dopo]):
            vertici.append((x, -spessore, z))
            vertici.append((x, 0, z))
        facce.append((primo, primo + 1, primo + 3, primo + 2))
    return vertici, facce


def cerchio(raggio, quanti=24, x=0.0, z=0.0, da=0, a=360):
    """I punti di un cerchio, o di una sua parte, per "lastra". Angoli in gradi, da destra in senso antiorario."""
    punti = []
    passi = quanti
    if a - da < 360:
        passi = quanti - 1    # un arco comprende anche l'ultimo punto
    for numero in range(quanti):
        angolo = math.radians(da + (a - da) * numero / passi)
        punti.append((x + raggio * math.cos(angolo), z + raggio * math.sin(angolo)))
    return punti


def mattone(centro, misure, tondo=0.12):
    """Una scatola morbida con pochi triangoli, per i pezzi piccoli."""
    return scatola_morbida(centro, misure, tondo, passi=1)


# ---------- Tappeti ----------

def tappeto():
    pezzi = [colora(scatola_morbida((0, 0, 0), (0.86, 0.62, 0.05), tondo=0.12), ROSSO)]
    strisce = [(-0.66, 0.07, CREMA), (-0.46, 0.08, BLU), (0.46, 0.08, BLU), (0.66, 0.07, CREMA)]
    for x, larga, colore in strisce:
        pezzi.append(colora(scatola_morbida((x, 0, 0.03), (larga, 0.62, 0.04), tondo=0.1), colore))
    for y in (-0.36, 0, 0.36):
        rombo = gira(scatola_morbida((0, 0, 0.03), (0.13, 0.13, 0.04), tondo=0.1), z=45)
        pezzi.append(colora(porta(rombo, 0, y, 0), GIALLO))
    for lato in (-1, 1):
        for numero in range(9):
            y = -0.56 + 0.14 * numero
            frangia = tubo([(0.86 * lato, y, 0), (1.02 * lato, y, 0)], [0.035, 0.03], spicchi=8)
            pezzi.append(colora(frangia, CREMA))
    return pezzi


def tappeto_fiore():
    pezzi = [colora(disco(0.5, 0.1), MENTA)]
    for numero in range(11):
        petalo = ellissoide((0.47, 0, 0.02), (0.24, 0.135, 0.07), 14, 8)
        pezzi.append(colora(gira(petalo, z=360 / 11 * numero), CREMA))
    pezzi.append(colora(ellissoide((0, 0, 0.06), (0.25, 0.25, 0.09), 24, 8), GIALLO))
    return pezzi


def tappeto_rana():
    pezzi = [
        colora(ellissoide((0, -0.08, 0), (0.72, 0.46, 0.06), 28, 8), VERDE),
        colora(ellissoide((0, -0.14, 0.03), (0.5, 0.3, 0.06), 28, 8), MENTA),
        colora(ellissoide((0, 0.36, 0.02), (0.46, 0.26, 0.07), 28, 8), VERDE),
        colora(tubo([(-0.2, 0.3, 0.08), (0, 0.24, 0.085), (0.2, 0.3, 0.08)], [0.022] * 3, 8), SCURO),
    ]
    for lato in (-1, 1):
        pezzi.append(colora(ellissoide((0.78 * lato, 0.2, 0), (0.2, 0.13, 0.06), 14, 8), VERDE))
        pezzi.append(colora(ellissoide((0.74 * lato, -0.48, 0), (0.26, 0.15, 0.06), 14, 8), VERDE))
        pezzi.append(colora(ellissoide((0.26 * lato, 0.55, 0.05), (0.13, 0.13, 0.08), 16, 8), CREMA))
        pezzi.append(colora(ellissoide((0.26 * lato, 0.54, 0.11), (0.06, 0.07, 0.04), 12, 6), SCURO))
        pezzi.append(colora(ellissoide((0.36 * lato, 0.36, 0.08), (0.07, 0.045, 0.02), 10, 6), ROSA))
    return pezzi


def tappeto_puzzle():
    pezzi = []
    colori = [AZZURRO, GIALLO, ROSA, ROSA, MENTA, ARANCIO]
    for numero in range(6):
        x = -0.6 + 0.6 * (numero % 3)
        y = 0.3 - 0.6 * (numero // 3)
        pezzi.append(colora(scatola_morbida((x, y, 0), (0.296, 0.296, 0.06), 0.06, passi=2), colori[numero]))
        # i dentini che entrano nel pezzo vicino: sono un velo più alti, così si vede il loro colore
        if numero % 3 < 2:
            pezzi.append(colora(porta(disco(0.09, 0.03), x + 0.33, y, 0.05), colori[numero]))
        if numero < 3:
            pezzi.append(colora(porta(disco(0.09, 0.03), x, y - 0.33, 0.05), colori[numero]))
    return pezzi


# ---------- Per terra ----------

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
            pezzi.append(colora(mattone(centro, (largo, 0.2, alto / 2)), colore))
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


def cactus():
    vaso = tornio([(0, -0.6), (0.36, -0.6), (0.4, -0.64), (0.3, -0.96), (0.26, -1), (0, -1)], quadrato=2)
    pezzi = [
        colora(vaso, ARANCIO),
        colora(ciambella((0, 0, -0.64), 0.37, 0.37, 0.06), CREMA),
        colora(disco(0.33, 0.04, z=-0.62), SCURO),
        colora(tubo([(0, 0, -0.6), (0, 0, 0), (0, 0, 0.72)], [0.17, 0.2, 0.17], 16), VERDE),
        colora(tubo([(0.1, 0, -0.1), (0.38, 0, -0.06), (0.42, 0, 0.36)], [0.09, 0.11, 0.09]), VERDE),
        colora(tubo([(-0.1, 0, 0.14), (-0.36, 0, 0.18), (-0.4, 0, 0.5)], [0.08, 0.1, 0.08]), VERDE),
    ]
    for x, z in ((0, 0.92), (0.42, 0.48), (-0.4, 0.61)):
        for numero in range(5):
            petalo = porta(gira(ellissoide((0.07, 0, 0), (0.07, 0.045, 0.03), 8, 6), z=72 * numero), x, 0, z)
            pezzi.append(colora(petalo, ROSA))
        pezzi.append(colora(ellissoide((x, 0, z + 0.03), (0.04, 0.04, 0.03), 8, 6), GIALLO))
    for numero in range(12):
        spina = tubo([(0.19, 0, 0), (0.25, 0, 0.01)], [0.012, 0.006], 5, 1)
        pezzi.append(colora(porta(gira(spina, z=-150 + 24 * numero), 0, 0, -0.35 + 0.19 * (numero * 3 % 5)), CREMA))
    return pezzi


def telescopio():
    pezzi = []
    for numero in range(3):
        piede = tubo([(0.04, 0, 0.12), (0.46, 0, -0.98)], [0.045, 0.035], 8)
        pezzi.append(colora(gira(piede, z=-90 + 120 * numero), LEGNO))
    pezzi.append(colora(porta(disco(0.12, 0.12), 0, 0, 0.1), OTTONE))
    pezzi.append(colora(tubo([(0, 0, 0.18), (0, 0, 0.36)], [0.05, 0.05], 10), OTTONE))
    # il cannocchiale guarda in alto a destra, verso chi osserva
    canna = [
        (tubo([(-0.5, 0, 0), (0.1, 0, 0)], [0.1, 0.12], 16), BLU),
        (tubo([(0.1, 0, 0), (0.56, 0, 0)], [0.15, 0.16], 16), BLU),
        (tubo([(-0.68, 0, 0), (-0.5, 0, 0)], [0.05, 0.06], 12), SCURO),
    ]
    for x, raggio in ((-0.46, 0.115), (0.08, 0.15), (0.56, 0.175)):
        canna.append((gira(ciambella((0, 0, 0), raggio, raggio, 0.03, 24, 8), y=90), OTTONE))
        canna[-1] = (porta(canna[-1][0], x, 0, 0), OTTONE)
    canna.append((porta(gira(ellissoide((0, 0, 0), (0.14, 0.14, 0.03), 18, 6), y=90), 0.68, 0, 0), AZZURRO))
    for forma, colore in canna:
        pezzi.append(colora(porta(gira(forma, y=-34, z=-22), 0, 0, 0.44), colore))
    return pezzi


def chitarra():
    # la cassa sono due tondi uniti da una vita stretta
    cassa = []
    for gradi in range(0, 360, 12):
        angolo = math.radians(gradi)
        largo = 0.36 + 0.085 * math.cos(2 * angolo + math.pi) - 0.05 * math.sin(angolo)
        cassa.append((largo * math.cos(angolo) * 1.1, -0.42 + 0.47 * math.sin(angolo)))
    pezzi = [
        (lastra(cassa, 0.2), LEGNO),
        (porta(lastra(cassa, 0.02), 0, -0.2, 0), "#E0A15A"),
        (porta(lastra(cerchio(0.12, 20, 0, -0.27), 0.012), 0, -0.22, 0), SCURO),
        (mattone((0, -0.2, 0.36), (0.055, 0.04, 0.46)), NOCE),
        (mattone((0, -0.19, 0.88), (0.09, 0.035, 0.11)), SCURO),
        (mattone((0, -0.24, -0.62), (0.16, 0.025, 0.03)), SCURO),
    ]
    for x in (-0.03, 0, 0.03):
        pezzi.append((tubo([(x, -0.255, -0.62), (x, -0.25, 0.8)], [0.006, 0.006], 5, 1), CREMA))
    for lato in (-1, 1):
        for z in (0.82, 0.93):
            pezzi.append((ellissoide((0.115 * lato, -0.19, z), (0.035, 0.025, 0.025), 8, 6), OTTONE))
    girati = []
    for forma, colore in pezzi:
        girati.append(colora(porta(gira(forma, x=-9), 0, 0.02, 0), colore))
    # il reggichitarra
    for lato in (-1, 1):
        girati.append(colora(tubo([(0.2 * lato, 0.3, -0.98), (0.2 * lato, -0.3, -0.92)], [0.03, 0.03], 8), SCURO))
        girati.append(colora(tubo([(0.2 * lato, 0.26, -0.96), (0, 0.24, 0.1)], [0.03, 0.03], 8), SCURO))
    return girati


def baule():
    pezzi = [
        colora(scatola_morbida((0, 0, -0.62), (0.86, 0.5, 0.36), 0.12), LEGNO),
        colora(mattone((0, -0.02, -0.3), (0.88, 0.52, 0.045)), OTTONE),
        colora(mattone((0, -0.52, -0.42), (0.11, 0.03, 0.13)), OTTONE),
        colora(ellissoide((0, -0.555, -0.42), (0.03, 0.012, 0.045), 8, 6), SCURO),
        colora(ellissoide((0, 0, -0.32), (0.74, 0.4, 0.26), 20, 10), GIALLO),
    ]
    # il coperchio è mezzo cilindro, aperto all'indietro
    arco = cerchio(0.46, 12, da=0, a=180)
    coperchio = porta(gira(lastra(arco, 1.72), z=90), -0.86, 0, 0)
    pezzi.append(colora(porta(gira(coperchio, x=-62), 0, 0.42, 0.02), LEGNO))
    for x in (-0.6, 0.6):
        fascia = porta(gira(lastra(cerchio(0.49, 12, da=0, a=180), 0.14), z=90), x - 0.07, 0, 0)
        pezzi.append(colora(porta(gira(fascia, x=-62), 0, 0.42, 0.02), OTTONE))
        pezzi.append(colora(mattone((x, -0.49, -0.64), (0.07, 0.03, 0.34)), OTTONE))
    monete = [(-0.5, -0.2, -0.16, 30), (-0.2, -0.3, -0.1, -20), (0.16, -0.26, -0.08, 15), (0.48, -0.22, -0.16, -35),
              (-0.32, 0.06, -0.02, 50), (0.3, 0.05, -0.02, -10), (0, -0.05, 0.02, 25)]
    for x, y, z, giro in monete:
        pezzi.append(colora(porta(gira(disco(0.12, 0.04), x=35, y=giro), x, y, z), OTTONE))
    for x, y, z, colore in ((-0.36, -0.34, -0.14, ROSSO), (0.34, -0.36, -0.13, AZZURRO), (0.08, -0.1, 0.02, MENTA)):
        pezzi.append(colora(ellissoide((x, y, z), (0.08, 0.08, 0.08), 6, 4), colore))
    return pezzi


def fenicottero():
    collo = [(-0.3, 0, -0.04), (-0.5, 0, 0.2), (-0.32, 0, 0.44), (-0.22, 0, 0.66), (-0.36, 0, 0.84)]
    pezzi = [
        colora(porta(disco(0.34, 0.07), 0, 0, -1), VERDE),
        colora(ellissoide((0.04, 0, -0.04), (0.46, 0.25, 0.27)), ROSA),
        colora(ellissoide((0.44, 0, 0.06), (0.22, 0.12, 0.12), 14, 8), "#E2708A"),
        colora(tubo(collo, [0.13, 0.095, 0.08, 0.08, 0.09], 12, 4), ROSA),
        colora(ellissoide((-0.4, 0, 0.86), (0.14, 0.11, 0.12)), ROSA),
        colora(tubo([(-0.5, 0, 0.84), (-0.63, 0, 0.8)], [0.06, 0.045], 10), CREMA),
        colora(tubo([(-0.65, 0, 0.79), (-0.7, 0, 0.7)], [0.045, 0.02], 10), SCURO),
        # una gamba dritta e una piegata
        colora(tubo([(0.02, 0, -0.26), (0.02, 0, -0.94)], [0.03, 0.03], 8), "#E2708A"),
        colora(tubo([(0.14, -0.04, -0.26), (0.18, -0.12, -0.52), (0.05, -0.06, -0.6)], [0.03] * 3, 8), "#E2708A"),
    ]
    for lato in (-1, 1):
        pezzi.append(colora(ellissoide((0.12, 0.2 * lato, 0), (0.3, 0.09, 0.17), 14, 8), "#E2708A"))
        pezzi.append(colora(ellissoide((-0.43, 0.1 * lato, 0.89), (0.028, 0.02, 0.032), 8, 6), SCURO))
    girati = []
    for forma, colore in pezzi:
        girati.append((gira(forma, z=24), colore))
    return girati


def gomme():
    base = [(0, -0.34), (0.24, -0.34), (0.26, -0.4), (0.3, -0.86), (0.38, -0.94), (0.38, -1), (0, -1)]
    pezzi = [
        colora(tornio(base, 24, quadrato=3), ROSSO),
        colora(ciambella((0, 0, -0.3), 0.3, 0.3, 0.05, 24, 8), OTTONE),
        colora(ellissoide((0, 0, 0.14), (0.5, 0.5, 0.5), 28, 18), "#D8EEF6"),
        colora(tornio([(0, 0.72), (0.12, 0.7), (0.28, 0.6), (0.3, 0.54), (0, 0.54)], 24, quadrato=2), ROSSO),
        colora(ellissoide((0, 0, 0.75), (0.07, 0.07, 0.06), 12, 8), OTTONE),
        colora(mattone((0, -0.29, -0.58), (0.13, 0.03, 0.13)), OTTONE),
        colora(porta(gira(disco(0.075, 0.05), x=90), 0, -0.31, -0.54), CREMA),
        colora(mattone((0, -0.36, -0.54), (0.09, 0.02, 0.018)), SCURO),
        colora(mattone((0, -0.33, -0.82), (0.1, 0.03, 0.07)), SCURO),
    ]
    # le palline riempiono la metà bassa: si mettono a spirale appena sotto il vetro
    colori = [GIALLO, ROSSO, AZZURRO, VERDE, ROSA, ARANCIO, VIOLA]
    for numero in range(30):
        alto = -0.92 + 1.02 * numero / 30
        largo = math.sqrt(1 - alto * alto)
        giro = numero * 2.4
        x, y, z = 0.41 * largo * math.cos(giro), 0.41 * largo * math.sin(giro), 0.14 + 0.41 * alto
        pezzi.append(colora(ellissoide((x, y, z), (0.085, 0.085, 0.085), 8, 6), colori[numero % 7]))
    materiali["#D8EEF6"].node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = 0.35
    return pezzi


def jukebox():
    cassa = [(-0.55, -0.95), (0.55, -0.95)] + cerchio(0.55, 16, 0, 0.42, 0, 180)
    dentro = [(-0.4, -0.05), (0.4, -0.05)] + cerchio(0.4, 14, 0, 0.42, 0, 180)
    pezzi = [
        colora(porta(lastra(cassa, 0.56), 0, 0.3, 0), "#8E3B2E"),
        colora(porta(lastra(dentro, 0.03), 0, -0.26, 0), SCURO),
        colora(porta(gira(disco(0.27, 0.03), x=90), 0, -0.29, 0.4), "#2B2224"),
        colora(porta(gira(disco(0.1, 0.03), x=90), 0, -0.31, 0.4), GIALLO),
        colora(scatola_morbida((0, 0, -0.96), (0.6, 0.33, 0.05), 0.1, passi=2), SCURO),
        colora(mattone((0, -0.3, -0.14), (0.42, 0.06, 0.05)), CREMA),
        colora(mattone((0, -0.27, -0.56), (0.36, 0.03, 0.28)), SCURO),
    ]
    # gli archi accesi, uno dentro l'altro
    for raggio, colore in ((0.5, ARANCIO), (0.43, MENTA)):
        arco = [(raggio, -0.28, -0.8)]
        for x, z in cerchio(raggio, 9, 0, 0.42, 0, 180):
            arco.append((x, -0.28, z))
        arco.append((-raggio, -0.28, -0.8))
        pezzi.append(colora(tubo(arco, [0.032] * len(arco), 8, 2), colore, luce=0.6))
    for numero in range(5):
        x = -0.28 + 0.14 * numero
        pezzi.append(colora(mattone((x, -0.31, -0.56), (0.022, 0.02, 0.25)), OTTONE))
        tasto = [ROSSO, GIALLO, AZZURRO, GIALLO, ROSSO][numero]
        pezzi.append(colora(mattone((x, -0.36, -0.13), (0.045, 0.025, 0.03)), tasto))
    return pezzi


def gatto():
    pelo = "#E8944A"
    scuro = "#C46E2B"
    pezzi = [
        colora(ciambella((0, 0, -0.62), 0.74, 0.62, 0.2, 32, 12), BLU),
        colora(ellissoide((0, 0, -0.66), (0.72, 0.6, 0.12), 24, 8), CREMA),
        # acciambellato: il corpo gira intorno, la testa ci si appoggia sopra
        colora(ellissoide((0.12, 0.08, -0.42), (0.52, 0.42, 0.28), 24, 14), pelo),
        colora(ellissoide((-0.34, -0.2, -0.3), (0.28, 0.25, 0.22), 20, 12), pelo),
        colora(tubo([(0.58, 0.1, -0.44), (0.5, -0.34, -0.46), (0.1, -0.48, -0.46), (-0.12, -0.46, -0.44)],
                    [0.09, 0.1, 0.09, 0.07], 10, 3), pelo),
        colora(ellissoide((-0.18, -0.46, -0.44), (0.09, 0.08, 0.075), 10, 8), CREMA),
        colora(ellissoide((-0.4, -0.42, -0.36), (0.1, 0.06, 0.07), 12, 8), CREMA),
        colora(ellissoide((-0.41, -0.475, -0.325), (0.028, 0.02, 0.02), 8, 6), ROSA),
    ]
    for x in (0.02, 0.22, 0.42):
        riga = tubo([(x, -0.27, -0.26), (x + 0.02, 0.02, -0.13), (x, 0.3, -0.24)], [0.035, 0.045, 0.035], 8, 2)
        pezzi.append(colora(riga, scuro))
    for x, giro in ((-0.5, -14), (-0.2, 16)):
        orecchio = gira(tornio([(0, 0.13), (0.03, 0.1), (0.1, -0.06), (0, -0.06)], 10, 1, quadrato=2), y=giro)
        pezzi.append(colora(porta(orecchio, x, -0.18, -0.06), pelo))
    for x in (-0.5, -0.27):
        occhio = tubo([(x - 0.05, -0.43, -0.265), (x, -0.44, -0.285), (x + 0.05, -0.43, -0.265)], [0.012] * 3, 6)
        pezzi.append(colora(occhio, SCURO))
    return pezzi


def cavalletto():
    pezzi = [
        colora(tubo([(-0.42, -0.24, -0.98), (-0.06, 0.02, 0.92)], [0.04, 0.035], 8), LEGNO),
        colora(tubo([(0.42, -0.24, -0.98), (0.06, 0.02, 0.92)], [0.04, 0.035], 8), LEGNO),
        colora(tubo([(0, 0.4, -0.98), (0, 0.04, 0.86)], [0.04, 0.035], 8), LEGNO),
        colora(mattone((0, -0.2, -0.34), (0.46, 0.08, 0.035)), LEGNO),
    ]
    # la tela: un tramonto sul mare, a strisce
    tela = [(mattone((0, 0, 0.14), (0.52, 0.03, 0.44), 0.05), CREMA)]
    strisce = [(0.46, ROSA), (0.29, ARANCIO), (0.12, GIALLO), (-0.05, AZZURRO), (-0.2, BLU)]
    for z, colore in strisce:
        tela.append((mattone((0, -0.035, z), (0.47, 0.012, 0.085), 0.03), colore))
    tela.append((porta(lastra(cerchio(0.15, 14, da=0, a=180), 0.02), 0.08, -0.04, 0.04), ROSSO))
    vela = [(-0.24, -0.04), (-0.08, -0.04), (-0.18, 0.2)]
    tela.append((porta(lastra(vela, 0.02), 0, -0.045, 0), CREMA))
    tela.append((ellissoide((-0.17, -0.05, -0.07), (0.11, 0.02, 0.035), 10, 6), NOCE))
    for forma, colore in tela:
        pezzi.append(colora(porta(gira(forma, x=-8), 0, -0.16, 0), colore))
    return pezzi


def razzo():
    corpo = [(0, 0.98), (0.05, 0.92), (0.24, 0.52), (0.32, 0.06), (0.3, -0.36), (0.2, -0.66), (0, -0.66)]
    pezzi = [
        colora(tornio(corpo, 28, 3, quadrato=2), CREMA),
        colora(tornio([(0, 1), (0.055, 0.94), (0.2, 0.64), (0.245, 0.54), (0, 0.5)], 28, 3, quadrato=2), ROSSO),
        colora(ciambella((0, 0, -0.42), 0.29, 0.29, 0.035, 28, 8), ROSSO),
        colora(tornio([(0, -0.62), (0.15, -0.63), (0.2, -0.78), (0, -0.78)], 20, quadrato=2), GRIGIO),
        colora(gira(porta(ciambella((0, 0, 0), 0.13, 0.13, 0.035, 20, 8), 0, 0.2, 0.3), x=90), OTTONE),
        colora(gira(porta(disco(0.12, 0.05), 0, 0.2, 0.28), x=90), AZZURRO),
    ]
    pinna = [(0.2, -0.2), (0.34, -0.3), (0.5, -0.66), (0.5, -0.98), (0.44, -0.98), (0.36, -0.78), (0.18, -0.62)]
    for giro in (-35, 55, 145, 235):
        pezzi.append(colora(gira(porta(lastra(pinna, 0.07), 0, 0.035, 0), z=giro), ROSSO))
    return pezzi


def palloncini():
    pezzi = [
        colora(scatola_morbida((0, 0, -0.9), (0.15, 0.15, 0.1), 0.15, passi=2), VIOLA),
        colora(mattone((0, 0, -0.9), (0.155, 0.03, 0.105)), GIALLO),
        colora(ellissoide((-0.05, -0.02, -0.79), (0.06, 0.03, 0.035), 10, 6), GIALLO),
        colora(ellissoide((0.05, -0.02, -0.79), (0.06, 0.03, 0.035), 10, 6), GIALLO),
    ]
    palle = [(-0.28, 0.02, 0.3, ROSSO), (0.3, 0.06, 0.36, GIALLO), (0.02, -0.16, 0.16, AZZURRO), (0, 0.12, 0.68, ROSA),
             (-0.26, -0.1, 0.7, MENTA)]
    for x, y, z, colore in palle:
        pezzi.append(colora(ellissoide((x, y, z), (0.22, 0.22, 0.26), 18, 12), colore))
        pezzi.append(colora(ellissoide((x * 0.96, y, z - 0.27), (0.035, 0.035, 0.025), 8, 6), colore))
        filo = [(x * 0.96, y, z - 0.28), (x * 0.5, y * 0.6, -0.3), (0, 0, -0.78)]
        pezzi.append(colora(tubo(filo, [0.008] * 3, 5, 3), SCURO))
    return pezzi


# ---------- Su un tavolo o una mensola ----------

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
    return [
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


def papera():
    pezzi = [
        colora(ellissoide((0.06, 0, -0.42), (0.66, 0.5, 0.42), 28, 16), GIALLO),
        colora(tubo([(0.5, 0, -0.36), (0.74, 0, -0.16)], [0.24, 0.06], 14), GIALLO),
        colora(ellissoide((-0.28, 0, 0.24), (0.41, 0.39, 0.38), 26, 16), GIALLO),
        colora(ellissoide((-0.7, 0, 0.2), (0.18, 0.2, 0.055), 14, 8), ARANCIO),
        colora(ellissoide((-0.66, 0, 0.12), (0.14, 0.15, 0.045), 14, 8), "#D9702A"),
    ]
    for lato in (-1, 1):
        pezzi.append(colora(ellissoide((0.2, 0.42 * lato, -0.34), (0.32, 0.12, 0.22), 14, 10), "#F0B32E"))
        pezzi.append(colora(ellissoide((-0.5, 0.24 * lato, 0.36), (0.06, 0.045, 0.075), 10, 8), SCURO))
        pezzi.append(colora(ellissoide((-0.535, 0.265 * lato, 0.385), (0.02, 0.018, 0.022), 6, 4), CREMA))
    girati = []
    for forma, colore in pezzi:
        girati.append((gira(forma, z=38), colore))
    return girati


def palla_di_neve():
    vetro = "#D8EEF6"
    pezzi = [
        colora(tornio([(0, -0.5), (0.56, -0.52), (0.68, -0.92), (0.66, -1), (0, -1)], 30, quadrato=2), ROSSO),
        colora(ciambella((0, 0, -0.52), 0.56, 0.56, 0.06, 30, 8), OTTONE),
        colora(ellissoide((0, 0, -0.42), (0.55, 0.55, 0.2), 24, 8), "#FFFFFF"),
        colora(tubo([(-0.12, 0, -0.3), (-0.12, 0, -0.1)], [0.05, 0.05], 8), NOCE),
        colora(mattone((0.28, -0.05, -0.16), (0.14, 0.13, 0.13)), ARANCIO),
        colora(mattone((0.28, -0.19, -0.19), (0.04, 0.015, 0.08)), NOCE),
        colora(ellissoide((0, 0, 0.1), (0.72, 0.72, 0.72), 30, 20), vetro),
    ]
    for z, largo in ((-0.12, 0.27), (0.1, 0.22), (0.3, 0.15)):
        ramo = tornio([(0, 0.26), (0.02, 0.24), (largo, 0), (0, 0)], 14, 1, quadrato=2)
        pezzi.append(colora(porta(ramo, -0.12, 0, z), VERDE))
    tetto = porta(lastra([(-0.2, 0), (0.2, 0), (0, 0.2)], 0.32), 0.28, 0.11, -0.05)
    pezzi.append(colora(tetto, "#FFFFFF"))
    fiocchi = [(-0.42, -0.36, 0.2), (0.1, -0.52, 0.32), (0.44, -0.3, 0.34), (-0.2, -0.46, 0.5), (0.24, -0.4, 0.6),
               (-0.5, -0.1, 0.42), (0.02, -0.56, 0.02), (0.55, 0.06, 0.12)]
    for x, y, z in fiocchi:
        pezzi.append(colora(ellissoide((x, y, z), (0.035, 0.035, 0.035), 6, 4), "#FFFFFF"))
    materiali[vetro].node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = 0.3
    return pezzi


def teiera():
    corpo = [(0, 0.34), (0.34, 0.34), (0.62, 0.02), (0.6, -0.4), (0.4, -0.68), (0, -0.7)]
    coperchio = [(0, 0.5), (0.12, 0.48), (0.34, 0.38), (0.38, 0.32), (0, 0.32)]
    pezzi = [
        colora(tornio(corpo, 28, quadrato=2), AZZURRO),
        colora(tornio(coperchio, 24, quadrato=2), CREMA),
        colora(ellissoide((0, 0, 0.56), (0.09, 0.09, 0.09), 12, 8), ROSSO),
        colora(tubo([(-0.5, 0, -0.24), (-0.76, 0, -0.04), (-0.84, 0, 0.28)], [0.16, 0.1, 0.075], 12, 3), AZZURRO),
        colora(tubo([(0.52, 0, 0.12), (0.88, 0, 0.14), (0.9, 0, -0.24), (0.52, 0, -0.38)], [0.06] * 4, 10, 4), CREMA),
        colora(ciambella((0, 0, -0.68), 0.38, 0.38, 0.05, 24, 8), CREMA),
    ]
    # i pallini seguono la pancia
    for alto, quanti, largo in ((-0.06, 9, 0.61), (-0.36, 8, 0.6)):
        for numero in range(quanti):
            giro = 360 / quanti * numero + alto * 60
            pallino = ellissoide((0, -largo, alto), (0.07, 0.025, 0.07), 10, 6)
            pezzi.append(colora(gira(pallino, z=giro), CREMA))
    return pezzi


def cubo():
    colori = [ROSSO, GIALLO, BLU, "#2FA36B", ARANCIO, CREMA]
    pezzi = []
    # l'ultimo strato è a metà di un giro: qualcuno ci sta provando
    for strato in range(3):
        giro = 34
        if strato == 2:
            giro = 58
        z = -0.62 + 0.44 * strato
        pezzi.append(colora(gira(scatola_morbida((0, 0, z), (0.66, 0.66, 0.215), 0.08, passi=2), z=giro), SCURO))
        for faccia in range(4):
            for colonna in range(3):
                x = -0.43 + 0.43 * colonna
                quadrato = [(x - 0.18, z - 0.17), (x + 0.18, z - 0.17), (x + 0.18, z + 0.17), (x - 0.18, z + 0.17)]
                tassello = porta(lastra(quadrato, 0.03), 0, -0.65, 0)
                colore = colori[(faccia * 2 + colonna * 3 + strato * 5 + colonna * strato) % 6]
                pezzi.append(colora(gira(tassello, z=giro + 90 * faccia), colore))
    for numero in range(9):
        x = -0.43 + 0.43 * (numero % 3)
        y = -0.43 + 0.43 * (numero // 3)
        quadrato = [(x - 0.18, y - 0.18), (x + 0.18, y - 0.18), (x + 0.18, y + 0.18), (x - 0.18, y + 0.18)]
        tassello = porta(gira(lastra(quadrato, 0.03), x=-90), 0, 0, 0.46)
        pezzi.append(colora(gira(tassello, z=58), colori[(numero * 5 + numero // 3) % 6]))
    return pezzi


def radio():
    pezzi = [
        colora(scatola_morbida((0, 0, -0.2), (0.98, 0.3, 0.46), 0.16), ROSSO),
        colora(mattone((0, -0.29, 0.06), (0.36, 0.03, 0.12)), CREMA),
        colora(mattone((0, -0.29, -0.34), (0.28, 0.03, 0.18)), SCURO),
        colora(tubo([(-0.7, 0, 0.22), (-0.66, 0, 0.5), (0.66, 0, 0.5), (0.7, 0, 0.22)], [0.05] * 4, 10, 4), SCURO),
        colora(tubo([(0.82, 0.1, 0.2), (0.95, 0.1, 0.92)], [0.018, 0.012], 8), GRIGIO),
        colora(ellissoide((0.955, 0.1, 0.94), (0.035, 0.035, 0.035), 8, 6), GRIGIO),
        colora(mattone((0.1, -0.33, 0.06), (0.012, 0.012, 0.1)), ROSSO),
    ]
    for lato in (-1, 1):
        cassa = porta(gira(disco(0.31, 0.05), x=90), 0.62 * lato, -0.28, -0.24)
        pezzi.append(colora(cassa, SCURO))
        pezzi.append(colora(porta(gira(ciambella((0, 0, 0), 0.27, 0.27, 0.035, 24, 8), x=90), 0.62 * lato, -0.33, -0.24),
                            GIALLO))
        pezzi.append(colora(ellissoide((0.62 * lato, -0.33, -0.24), (0.11, 0.05, 0.11), 14, 8), GRIGIO))
        rocchetto = ciambella((0, 0, 0), 0.055, 0.055, 0.018, 14, 6)
        pezzi.append(colora(porta(gira(rocchetto, x=90), 0.12 * lato, -0.33, -0.34), CREMA))
    for numero in range(4):
        pezzi.append(colora(mattone((-0.3 + 0.2 * numero, 0, 0.28), (0.07, 0.07, 0.04)), GIALLO))
    return pezzi


def fungo():
    cappello = [(0, 0.8), (0.36, 0.72), (0.76, 0.34), (0.86, 0.02), (0.76, -0.08), (0, -0.04)]
    gambo = [(0, 0), (0.2, 0), (0.2, -0.4), (0.3, -0.8), (0.24, -0.9), (0, -0.9)]
    pezzi = [
        colora(tornio(gambo, 20, quadrato=2), CREMA, luce=0.25),
        colora(tornio(cappello, 32, 3, quadrato=2), ROSSO, luce=0.35),
        colora(porta(disco(0.46, 0.08), 0, 0, -0.98), LEGNO),
        colora(ciambella((0, 0, -0.14), 0.23, 0.23, 0.04, 20, 8), CREMA, luce=0.25),
    ]
    macchie = [(0, 52, 0.17), (-42, 26, 0.13), (40, 30, 0.14), (0, 14, 0.1), (100, 40, 0.15), (170, 34, 0.16),
               (-105, 36, 0.15), (68, 8, 0.08), (-72, 6, 0.09)]
    for giro, alto, grande in macchie:
        angolo = math.radians(alto)
        largo = 0.85 * math.cos(angolo) ** 0.8
        macchia = gira(ellissoide((0, 0, 0), (grande, 0.04, grande), 12, 6), x=-alto)
        pezzi.append(colora(gira(porta(macchia, 0, -largo, 0.02 + 0.76 * math.sin(angolo)), z=giro), "#FFFFFF"))
    return pezzi


def robot():
    pezzi = [
        colora(scatola_morbida((0, 0, -0.32), (0.42, 0.3, 0.36), 0.18, passi=2), AZZURRO),
        colora(scatola_morbida((0, 0, 0.4), (0.46, 0.34, 0.3), 0.25, passi=2), AZZURRO),
        colora(tubo([(0, 0, 0), (0, 0, 0.12)], [0.12, 0.12], 12), GRIGIO),
        colora(mattone((0, -0.32, 0.42), (0.34, 0.03, 0.19)), SCURO),
        colora(tubo([(-0.1, -0.36, 0.32), (0, -0.365, 0.295), (0.1, -0.36, 0.32)], [0.016] * 3, 6), MENTA, luce=0.6),
        colora(tubo([(0, 0, 0.68), (0, 0, 0.88)], [0.025, 0.025], 8), GRIGIO),
        colora(ellissoide((0, 0, 0.93), (0.07, 0.07, 0.07), 12, 8), ROSSO, luce=0.5),
        colora(mattone((0, -0.29, -0.26), (0.28, 0.03, 0.17)), CREMA),
        colora(porta(gira(disco(0.1, 0.03), x=90), -0.12, -0.31, -0.26), GIALLO),
        colora(tubo([(-0.12, -0.345, -0.26), (-0.07, -0.345, -0.2)], [0.012, 0.01], 6), SCURO),
    ]
    for numero in range(3):
        tasto = ellissoide((0.13, -0.33, -0.16 - 0.1 * numero), (0.04, 0.025, 0.035), 8, 6)
        pezzi.append(colora(tasto, [ROSSO, VERDE, ARANCIO][numero]))
    for lato in (-1, 1):
        pezzi.append(colora(ellissoide((0.15 * lato, -0.36, 0.46), (0.065, 0.02, 0.08), 12, 8), MENTA, luce=0.6))
        pezzi.append(colora(porta(gira(disco(0.1, 0.08), y=90 * lato), 0.44 * lato, 0, 0.4), ARANCIO))
        pezzi.append(colora(scatola_morbida((0.2 * lato, -0.06, -0.88), (0.17, 0.26, 0.11), 0.3, passi=2), ARANCIO))
        pezzi.append(colora(tubo([(0.2 * lato, 0, -0.66), (0.2 * lato, 0, -0.8)], [0.08, 0.08], 10), GRIGIO))
    # un braccio in su e uno in giù: saluta
    pezzi.append(colora(tubo([(-0.44, 0, -0.14), (-0.68, 0, -0.1), (-0.72, 0, 0.16)], [0.07] * 3, 10, 3), GRIGIO))
    pezzi.append(colora(tubo([(0.44, 0, -0.14), (0.64, 0, -0.24), (0.64, -0.04, -0.46)], [0.07] * 3, 10, 3), GRIGIO))
    pezzi.append(colora(ellissoide((-0.72, 0, 0.26), (0.12, 0.1, 0.12), 12, 8), ARANCIO))
    pezzi.append(colora(ellissoide((0.64, -0.05, -0.56), (0.12, 0.1, 0.12), 12, 8), ARANCIO))
    return pezzi


def bonsai():
    tronco = [(0.05, 0, -0.62), (-0.14, 0, -0.3), (0.12, 0, 0), (-0.02, 0, 0.36)]
    pezzi = [
        colora(scatola_morbida((0, 0, -0.8), (0.66, 0.42, 0.15), 0.2, passi=2), BLU),
        colora(mattone((0, 0, -0.67), (0.7, 0.46, 0.04)), BLU),
        colora(ellissoide((0, 0, -0.66), (0.6, 0.36, 0.09), 20, 8), VERDE),
        colora(tubo(tronco, [0.15, 0.11, 0.09, 0.06], 10, 4), NOCE),
        colora(tubo([(0.06, 0, -0.1), (0.36, 0, 0.06), (0.52, 0, 0.1)], [0.06, 0.05, 0.03], 8, 3), NOCE),
        colora(tubo([(-0.1, 0, -0.3), (-0.4, 0, -0.14), (-0.5, 0, -0.1)], [0.06, 0.05, 0.03], 8, 3), NOCE),
        colora(ellissoide((0.4, -0.24, -0.6), (0.09, 0.07, 0.06), 8, 6), GRIGIO),
        colora(ellissoide((0.26, -0.3, -0.61), (0.06, 0.05, 0.04), 8, 6), CREMA),
    ]
    chiaro = "#4E9C6B"
    chiome = [(0, 0, 0.52, 0.46, VERDE), (-0.14, -0.1, 0.66, 0.28, chiaro), (0.54, 0, 0.18, 0.32, VERDE),
              (0.5, -0.12, 0.26, 0.2, chiaro), (-0.56, 0, -0.02, 0.3, VERDE), (-0.6, -0.1, 0.05, 0.19, chiaro)]
    for x, y, z, largo, colore in chiome:
        pezzi.append(colora(ellissoide((x, y, z), (largo, largo * 0.8, largo * 0.46), 16, 10), colore))
    return pezzi


def clessidra():
    vetro = "#D8EEF6"
    ampolla = [(0, 0.74), (0.4, 0.72), (0.46, 0.44), (0.1, 0.04), (0.1, -0.04), (0.46, -0.44), (0.4, -0.72),
               (0, -0.74)]
    pezzi = [
        colora(porta(disco(0.62, 0.14), 0, 0, 0.76), LEGNO),
        colora(porta(disco(0.62, 0.14), 0, 0, -0.9), LEGNO),
        # la sabbia: un po' sopra, il filo che scende, la montagnola sotto
        colora(tornio([(0, 0.4), (0.4, 0.42), (0.36, 0.3), (0.06, 0.02), (0, 0)], 20, quadrato=2), ARANCIO),
        colora(tubo([(0, 0, 0.02), (0, 0, -0.5)], [0.02, 0.02], 6, 1), ARANCIO),
        colora(tornio([(0, -0.38), (0.08, -0.42), (0.38, -0.62), (0.36, -0.7), (0, -0.7)], 20, quadrato=2), ARANCIO),
        colora(tornio(ampolla, 26, 3, quadrato=2), vetro),
    ]
    for numero in range(4):
        colonna = tubo([(0.53, 0, -0.78), (0.53, 0, 0), (0.53, 0, 0.78)], [0.04, 0.065, 0.04], 10, 3)
        pezzi.append(colora(gira(colonna, z=45 + 90 * numero), OTTONE))
    materiali[vetro].node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = 0.35
    return pezzi


# ---------- Alla parete: sporgono al massimo dieci centimetri ----------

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


def specchio():
    pezzi = []
    for numero in range(18):
        lungo = 0.96
        if numero % 2 == 1:
            lungo = 0.8
        raggio = [(-0.085, 0.5), (0.085, 0.5), (0.02, lungo), (-0.02, lungo)]
        pezzi.append(colora(gira(lastra(raggio, 0.06), y=20 * numero), OTTONE))
    pezzi.append(colora(porta(gira(disco(0.56, 0.12), x=90), 0, 0, 0), OTTONE))
    pezzi.append(colora(porta(gira(ciambella((0, 0, 0), 0.5, 0.5, 0.05, 32, 8), x=90), 0, -0.13, 0), "#F0C968"))
    pezzi.append(colora(porta(lastra(cerchio(0.47, 32), 0.02), 0, -0.115, 0), "#BFDDE8"))
    # due riflessi, così si capisce che è uno specchio
    for x, largo in ((-0.12, 0.05), (0.05, 0.025)):
        riflesso = [(x - largo, -0.3), (x + largo, -0.3), (x + largo, 0.3), (x - largo, 0.3)]
        pezzi.append(colora(gira(porta(lastra(riflesso, 0.01), 0, -0.135, 0), y=38), "#FFFFFF"))
    return pezzi


def gagliardetto():
    stella = []
    for numero in range(10):
        raggio = 0.24
        if numero % 2 == 1:
            raggio = 0.1
        angolo = math.radians(90 + 36 * numero)
        stella.append((-0.42 + raggio * math.cos(angolo), raggio * math.sin(angolo)))
    pezzi = [
        (lastra([(-0.86, 0.5), (0.98, 0), (-0.86, -0.5)], 0.05), VIOLA),
        (porta(lastra([(-0.86, 0.5), (-0.72, 0.46), (-0.72, -0.46), (-0.86, -0.5)], 0.02), 0, -0.05, 0), GIALLO),
        (porta(lastra(stella, 0.03), 0, -0.05, 0), GIALLO),
        (tubo([(-0.9, -0.03, 0.56), (-0.9, -0.03, -0.56)], [0.035, 0.035], 8), LEGNO),
    ]
    for x, alto in ((0.02, 0.2), (0.22, 0.15), (0.42, 0.1)):
        riga = [(x, alto), (x + 0.1, alto), (x + 0.1, -alto), (x, -alto)]
        pezzi.append((porta(lastra(riga, 0.02), 0, -0.05, 0), CREMA))
    for z in (0.32, -0.32):
        pezzi.append((tubo([(-0.9, -0.02, z), (-0.99, -0.02, z)], [0.02, 0.02], 6), CREMA))
    girati = []
    for forma, colore in pezzi:
        girati.append(colora(gira(forma, y=8), colore))
    return girati


def cucu():
    casa = [(-0.4, -0.36), (0.4, -0.36), (0.4, 0.3), (0, 0.72), (-0.4, 0.3)]
    pezzi = [
        colora(lastra(casa, 0.14), LEGNO),
        colora(porta(gira(disco(0.25, 0.04), x=90), 0, -0.13, -0.04), CREMA),
        colora(porta(gira(ciambella((0, 0, 0), 0.25, 0.25, 0.03, 24, 6), x=90), 0, -0.16, -0.04), NOCE),
        colora(tubo([(0, -0.18, -0.04), (0, -0.18, 0.13)], [0.02, 0.012], 6), SCURO),
        colora(tubo([(0, -0.18, -0.04), (0.11, -0.18, -0.08)], [0.02, 0.012], 6), SCURO),
        colora(porta(lastra(cerchio(0.11, 14, 0, 0.36), 0.015), 0, -0.135, 0), SCURO),
        # l'uccellino è uscito
        colora(ellissoide((0, -0.17, 0.34), (0.075, 0.05, 0.075), 12, 8), GIALLO),
        colora(ellissoide((0, -0.215, 0.33), (0.022, 0.02, 0.015), 6, 4), ARANCIO),
        colora(ellissoide((-0.03, -0.21, 0.365), (0.01, 0.01, 0.012), 6, 4), SCURO),
        colora(ellissoide((0.03, -0.21, 0.365), (0.01, 0.01, 0.012), 6, 4), SCURO),
        colora(mattone((0, -0.08, -0.39), (0.46, 0.09, 0.04)), NOCE),
        colora(tubo([(0, -0.05, -0.4), (0.04, -0.05, -0.72)], [0.014, 0.014], 6), OTTONE),
        colora(porta(gira(disco(0.09, 0.03), x=90), 0.045, -0.04, -0.76), OTTONE),
    ]
    for lato in (-1, 1):
        falda = porta(gira(mattone((0, 0, 0), (0.38, 0.1, 0.045)), y=46 * lato), 0.27 * lato, -0.1, 0.52)
        pezzi.append(colora(falda, NOCE))
        pezzi.append(colora(tubo([(0.24 * lato, -0.06, -0.4), (0.24 * lato, -0.06, -0.8)], [0.01, 0.01], 5, 1), OTTONE))
        pezzi.append(colora(ellissoide((0.24 * lato, -0.06, -0.88 + 0.1 * lato), (0.05, 0.05, 0.1), 10, 8), NOCE))
        foglia = porta(gira(ellissoide((0, 0, 0), (0.17, 0.03, 0.07), 10, 6), y=-30 * lato), 0.38 * lato, -0.16, -0.24)
        pezzi.append(colora(foglia, VERDE))
    return pezzi


def quadro():
    """Il ritratto solenne di un gatto."""
    pelo = "#8D8FA0"
    ovale = []
    for x, z in cerchio(1, 32):
        ovale.append((0.6 * x, 0.8 * z))
    cornice = gira(ciambella((0, 0, 0), 0.63, 0.83, 0.1, 36, 8), x=90)
    pezzi = [
        colora(lastra(ovale, 0.05), "#2E5E57"),
        colora(porta(cornice, 0, -0.09, 0), OTTONE),
        colora(ellissoide((0, -0.05, -0.56), (0.42, 0.08, 0.36), 20, 10), "#7A2F3A"),
        colora(ellissoide((0, -0.08, -0.36), (0.13, 0.07, 0.2), 12, 8), CREMA),
        colora(ellissoide((0, -0.07, 0.06), (0.32, 0.1, 0.28), 22, 12), pelo),
        colora(ellissoide((0, -0.14, -0.04), (0.13, 0.05, 0.09), 12, 8), CREMA),
        colora(ellissoide((0, -0.185, 0.0), (0.03, 0.015, 0.022), 8, 6), ROSA),
        colora(ellissoide((0, -0.15, -0.26), (0.04, 0.03, 0.04), 8, 6), GIALLO),
    ]
    for lato in (-1, 1):
        orecchio = [(0.08 * lato, 0.26), (0.3 * lato, 0.16), (0.28 * lato, 0.46)]
        if lato == -1:
            orecchio.reverse()
        pezzi.append(colora(porta(lastra(orecchio, 0.05), 0, -0.04, 0), pelo))
        pezzi.append(colora(ellissoide((0.13 * lato, -0.155, 0.1), (0.055, 0.02, 0.06), 12, 8), GIALLO))
        pezzi.append(colora(ellissoide((0.13 * lato, -0.172, 0.095), (0.018, 0.01, 0.045), 8, 6), SCURO))
        fiocco = [(0, -0.26), (0.18 * lato, -0.17), (0.18 * lato, -0.35)]
        if lato == 1:
            fiocco.reverse()
        pezzi.append(colora(porta(lastra(fiocco, 0.04), 0, -0.1, 0), GIALLO))
        for numero in range(2):
            z = -0.02 - 0.05 * numero
            baffo = tubo([(0.1 * lato, -0.18, z), (0.32 * lato, -0.18, z + 0.03 - 0.05 * numero)], [0.007, 0.004], 5, 1)
            pezzi.append(colora(baffo, CREMA))
    return pezzi


def neon():
    fulmine = [(0.12, 0.62), (-0.36, -0.06), (-0.02, -0.06), (-0.14, -0.62), (0.36, 0.1), (0.02, 0.1), (0.12, 0.62)]
    linea = []
    for numero in range(len(fulmine) - 1):
        # punti in più vicino agli angoli, così il tubo resta dritto in mezzo
        x, z = fulmine[numero]
        dopo_x, dopo_z = fulmine[numero + 1]
        for quota in (0.08, 0.5, 0.92):
            linea.append((x + (dopo_x - x) * quota, -0.13, z + (dopo_z - z) * quota))
    linea.append(linea[0])
    cerchio_acceso = []
    for x, z in cerchio(0.84, 25, da=110, a=430):
        cerchio_acceso.append((x, -0.12, z))
    pezzi = [
        colora(tubo(linea, [0.045] * len(linea), 8, 1), "#FFD23F", luce=1.2),
        colora(tubo(cerchio_acceso, [0.04] * len(cerchio_acceso), 8, 1), "#4FC3F7", luce=1.0),
    ]
    for gradi in (60, 180, 300):
        angolo = math.radians(gradi)
        x, z = 0.84 * math.cos(angolo), 0.84 * math.sin(angolo)
        pezzi.append(colora(tubo([(x, 0, z), (x, -0.1, z)], [0.05, 0.05], 8), SCURO))
    pezzi.append(colora(mattone((0, -0.03, 0), (0.3, 0.03, 0.07)), SCURO))
    cavo = [(-0.42, -0.03, -0.72), (-0.46, -0.03, -0.9), (-0.4, -0.03, -0.98)]
    pezzi.append(colora(tubo(cavo, [0.015] * 3, 6), SCURO))
    return pezzi


def bacheca():
    pezzi = [
        colora(mattone((0, -0.04, 0), (0.9, 0.04, 0.66), 0.03), "#C99A63"),
        colora(mattone((0, -0.06, 0.68), (0.97, 0.06, 0.06)), CREMA),
        colora(mattone((0, -0.06, -0.68), (0.97, 0.06, 0.06)), CREMA),
        colora(mattone((-0.92, -0.06, 0), (0.06, 0.06, 0.7)), CREMA),
        colora(mattone((0.92, -0.06, 0), (0.06, 0.06, 0.7)), CREMA),
    ]
    # (dove, quanto è grande, di quanto è storto, colore)
    foglietti = [
        (-0.56, 0.26, 0.19, 0.19, 8, GIALLO),
        (-0.04, 0.3, 0.24, 0.17, -5, "#FFFFFF"),
        (0.54, 0.24, 0.19, 0.24, 6, ROSA),
        (-0.5, -0.3, 0.24, 0.17, -7, MENTA),
        (0.06, -0.28, 0.18, 0.22, 4, AZZURRO),
        (0.56, -0.34, 0.18, 0.17, -9, GIALLO),
    ]
    puntine = [ROSSO, BLU, VERDE]
    posti = []
    for numero in range(len(foglietti)):
        x, z, largo, alto, giro, colore = foglietti[numero]
        foglio = lastra([(-largo, -alto), (largo, -alto), (largo, alto), (-largo, alto)], 0.02)
        pezzi.append(colora(porta(gira(foglio, y=giro), x, -0.08, z), colore))
        # due righe scritte
        for riga in range(2):
            scritta = mattone((0, -0.025, 0.02 - 0.1 * riga), (largo * 0.7, 0.006, 0.014))
            pezzi.append(colora(porta(gira(scritta, y=giro), x, -0.08, z), GRIGIO))
        posti.append((x, -0.13, z + alto * 0.75))
        pezzi.append(colora(ellissoide(posti[numero], (0.04, 0.035, 0.04), 8, 6), puntine[numero % 3]))
    # il filo rosso di chi ha collegato tutto
    filo = [posti[0], posti[4], posti[2], posti[5]]
    pezzi.append(colora(tubo(filo, [0.01] * 4, 5, 1), ROSSO))
    return pezzi


def bersaglio():
    pezzi = [
        colora(gira(disco(0.96, 0.08), x=90), SCURO),
        colora(porta(lastra(cerchio(0.12, 16), 0.02), 0, -0.1, 0), "#2FA36B"),
        colora(porta(lastra(cerchio(0.055, 12), 0.02), 0, -0.11, 0), ROSSO),
    ]
    for numero in range(20):
        spicchio = cerchio(0.12, 2, da=18 * numero - 9, a=18 * numero + 9)
        fuori = cerchio(0.74, 4, da=18 * numero - 9, a=18 * numero + 9)
        fuori.reverse()
        chiaro, vivo = CREMA, "#2FA36B"
        if numero % 2 == 0:
            chiaro, vivo = "#241C1B", ROSSO
        contorno = spicchio + fuori
        contorno.reverse()
        pezzi.append(colora(porta(lastra(contorno, 0.01), 0, -0.085, 0), chiaro))
        # le due strisce sottili che valgono doppio e triplo
        for raggio in (0.42, 0.74):
            interno = cerchio(raggio - 0.06, 3, da=18 * numero - 9, a=18 * numero + 9)
            esterno = cerchio(raggio, 3, da=18 * numero - 9, a=18 * numero + 9)
            interno.reverse()
            pezzi.append(colora(porta(lastra(esterno + interno, 0.012), 0, -0.09, 0), vivo))
    for x, z, colore in ((0.06, 0.1, AZZURRO), (-0.3, 0.26, GIALLO)):
        pezzi.append(colora(tubo([(x, -0.1, z), (x + 0.02, -0.17, z + 0.02)], [0.02, 0.03], 8), GRIGIO))
        for giro in (0, 90):
            aletta = gira(ellissoide((0, 0, 0), (0.1, 0.03, 0.018), 8, 6), y=giro + 45)
            pezzi.append(colora(porta(aletta, x + 0.025, -0.19, z + 0.025), colore))
    return pezzi


def surf():
    tavola = []
    for numero in range(28):
        angolo = 2 * math.pi * numero / 28
        # più a punta sopra che sotto
        largo = 0.27 * (1 - 0.24 * math.sin(angolo))
        tavola.append((largo * math.cos(angolo), 0.98 * math.sin(angolo)))
    pezzi = [
        colora(ellissoide((0, -0.09, 0), (0.29, 0.065, 0.98), 24, 16), AZZURRO),
        colora(ellissoide((0, -0.1, 0), (0.035, 0.07, 0.95), 10, 14), CREMA),
    ]
    for z, colore in ((0.5, ROSSO), (0.36, GIALLO), (-0.56, GIALLO), (-0.7, ROSSO)):
        largo = 0.29 * math.sqrt(1 - (z / 0.98) ** 2)
        pezzi.append(colora(ellissoide((0, -0.095, z), (largo + 0.004, 0.068, 0.05), 18, 6), colore))
    for numero in range(5):
        petalo = gira(ellissoide((0, -0.165, 0.09), (0.06, 0.015, 0.085), 10, 6), y=72 * numero)
        pezzi.append(colora(petalo, ROSA))
    pezzi.append(colora(ellissoide((0, -0.18, 0), (0.05, 0.02, 0.05), 10, 6), GIALLO))
    for z in (0.62, -0.42):
        for lato in (-1, 1):
            gancio = [(0.3 * lato, 0, z), (0.31 * lato, -0.1, z), (0.24 * lato, -0.17, z)]
            pezzi.append(colora(tubo(gancio, [0.03] * 3, 8), LEGNO))
    return pezzi


def ventaglio():
    pezzi = []
    stecche = 14
    for numero in range(stecche):
        da = 18 + 144 * numero / stecche
        a = 18 + 144 * (numero + 1) / stecche
        contorno = cerchio(1.02, 2, 0, -0.52, da, a)
        dentro = cerchio(0.4, 2, 0, -0.52, da, a)
        dentro.reverse()
        colore = ROSSO
        avanti = 0.03
        if numero % 2 == 1:
            colore = "#A93F2C"
            avanti = 0.07    # una piega sì e una no sporge di più
        pezzi.append(colora(lastra(contorno + dentro, avanti), colore))
        bordo = cerchio(1.02, 2, 0, -0.52, da, a)
        interno = cerchio(0.95, 2, 0, -0.52, da, a)
        interno.reverse()
        pezzi.append(colora(lastra(bordo + interno, avanti + 0.01), OTTONE))
    for numero in range(8):
        angolo = math.radians(20 + 20 * numero)
        x, z = math.cos(angolo), math.sin(angolo)
        stecca = [(0, -0.05, -0.52), (0.42 * x, -0.05, -0.52 + 0.42 * z)]
        pezzi.append(colora(tubo(stecca, [0.022, 0.022], 6, 1), NOCE))
    pezzi.append(colora(ellissoide((0, -0.06, -0.52), (0.06, 0.05, 0.06), 10, 8), OTTONE))
    # tre fiori di ciliegio
    for x, z, grande in ((-0.36, 0.2, 1.0), (0.1, 0.34, 0.8), (0.46, 0.06, 0.65)):
        for numero in range(5):
            petalo = gira(ellissoide((0, 0, 0.09 * grande), (0.06 * grande, 0.02, 0.08 * grande), 8, 6), y=72 * numero)
            pezzi.append(colora(porta(petalo, x, -0.085, z), "#FBD3DA"))
        pezzi.append(colora(ellissoide((x, -0.1, z), (0.035 * grande, 0.02, 0.035 * grande), 8, 6), GIALLO))
    return pezzi


def mappa():
    carta = "#EBD3A0"
    bordo = [(-0.92, -0.6), (-0.4, -0.64), (0.2, -0.58), (0.92, -0.62), (0.86, -0.2), (0.93, 0.2), (0.9, 0.6),
             (0.3, 0.57), (-0.3, 0.63), (-0.9, 0.58), (-0.86, 0.1)]
    pezzi = [
        colora(lastra(bordo, 0.04), carta),
        colora(tubo([(-0.98, -0.05, 0.6), (0.98, -0.05, 0.6)], [0.06, 0.06], 10), "#D9B878"),
        colora(tubo([(-0.98, -0.05, -0.62), (0.98, -0.05, -0.62)], [0.06, 0.06], 10), "#D9B878"),
        colora(ellissoide((-0.38, -0.04, 0.1), (0.4, 0.02, 0.3), 20, 8), MENTA),
        colora(ellissoide((-0.12, -0.04, -0.12), (0.3, 0.02, 0.22), 18, 8), MENTA),
        colora(ellissoide((0.5, -0.04, 0.24), (0.24, 0.02, 0.17), 16, 8), MENTA),
        colora(ellissoide((0.62, -0.04, -0.3), (0.12, 0.02, 0.09), 12, 8), MENTA),
    ]
    for x, z in ((-0.56, 0.16), (-0.42, 0.2)):
        pezzi.append(colora(porta(lastra([(-0.09, 0), (0.09, 0), (0, 0.16)], 0.02), x, -0.055, z), NOCE))
    # la strada tratteggiata fino alla croce
    strada = [(-0.62, 0.0), (-0.48, -0.08), (-0.32, -0.14), (-0.16, -0.16), (0, -0.12), (0.14, -0.02), (0.26, 0.09)]
    for x, z in strada:
        pezzi.append(colora(ellissoide((x, -0.065, z), (0.04, 0.012, 0.022), 8, 6), ROSSO))
    for giro in (45, -45):
        braccio = gira(mattone((0, 0, 0), (0.13, 0.015, 0.03)), y=giro)
        pezzi.append(colora(porta(braccio, 0.48, -0.07, 0.24), ROSSO))
    # la rosa dei venti
    for numero in range(4):
        punta = gira(lastra([(-0.04, 0), (0.04, 0), (0, 0.17)], 0.02), y=90 * numero)
        pezzi.append(colora(porta(punta, 0.2, -0.045, -0.38), BLU))
    onda = []
    for numero in range(5):
        onda.append((-0.72 + 0.1 * numero, -0.05, -0.4 + 0.05 * (numero % 2)))
    pezzi.append(colora(tubo(onda, [0.014] * 5, 6, 3), AZZURRO))
    return pezzi


# ---------- Appesi: un filo da un chiodo all'altro ----------

def filo_teso(alto, calo, quanti=9):
    """I punti di un filo che pende, da sinistra a destra."""
    punti = []
    for passo in range(quanti):
        x = -0.98 + 1.96 * passo / (quanti - 1)
        punti.append((x, -0.03, alto - calo * (1 - (x / 0.98) ** 2)))
    return punti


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


def lanterne():
    filo = filo_teso(0.5, 0.24, 13)
    pezzi = [colora(tubo(filo, [0.014] * 13, 6, 1), SCURO)]
    colori = [ROSSO, ARANCIO, "#F2C14E", ROSA]
    for numero in range(4):
        x, y, z = filo[1 + numero * 3 + numero // 2]
        lungo = 0.16 + 0.12 * (numero % 2)
        centro = z - lungo - 0.17
        pezzi.append(colora(tubo([(x, y, z), (x, y, z - lungo)], [0.008, 0.008], 5, 1), SCURO))
        for giro in range(5):
            # cinque anelli gonfi uno sull'altro fanno la carta a pieghe
            alto = -0.136 + 0.068 * giro
            largo = 0.17 * math.sqrt(1 - (alto / 0.21) ** 2)
            anello = ellissoide((x, y - 0.06, centro + alto), (largo, 0.115 * largo / 0.17, 0.045), 16, 6)
            pezzi.append(colora(anello, colori[numero], luce=0.45))
        for segno in (-1, 1):
            pezzi.append(colora(ellissoide((x, y - 0.06, centro + 0.18 * segno), (0.07, 0.05, 0.02), 12, 6), SCURO))
        nappa = tubo([(x, y - 0.06, centro - 0.19), (x, y - 0.06, centro - 0.3)], [0.012, 0.022], 6)
        pezzi.append(colora(nappa, GIALLO))
    return pezzi


def bandierine():
    filo = filo_teso(0.42, 0.44, 19)
    pezzi = [colora(tubo(filo, [0.014] * 19, 6, 1), CREMA)]
    colori = [ROSSO, GIALLO, AZZURRO, ROSA, VERDE]
    for numero in range(9):
        x, y, z = filo[1 + numero * 2]
        pendenza = math.degrees(math.atan(0.88 * x / 0.96))
        bandiera = lastra([(-0.095, 0), (0, -0.3), (0.095, 0)], 0.025)
        pezzi.append(colora(porta(gira(bandiera, y=-pendenza), x, -0.02, z), colori[numero % 5]))
        if numero % 2 == 0:
            pallino = ellissoide((0, -0.03, -0.1), (0.035, 0.012, 0.035), 8, 6)
        else:
            pallino = mattone((0, -0.03, -0.07), (0.06, 0.008, 0.016))
        pezzi.append(colora(porta(gira(pallino, y=-pendenza), x, -0.02, z), CREMA))
    return pezzi


def pianeti():
    filo = filo_teso(0.5, 0.1, 13)
    pezzi = [colora(tubo(filo, [0.014] * 13, 6, 1), SCURO)]
    # (punto del filo, quanto scende, raggio, colore)
    palle = [(1, 0.5, 0.115, "#F2B63C"), (3, 0.22, 0.055, GRIGIO), (5, 0.58, 0.085, AZZURRO), (7, 0.3, 0.07, ROSSO),
             (9, 0.6, 0.11, "#E3B778"), (11, 0.26, 0.09, VIOLA)]
    for posto, scende, raggio, colore in palle:
        x, y, z = filo[posto]
        centro = (x, -0.12, z - scende)
        pezzi.append(colora(tubo([(x, y, z), (x, -0.12, z - scende + raggio)], [0.007, 0.007], 5, 1), SCURO))
        luce = 0.0
        if posto == 1:
            luce = 0.7    # il sole
        # le stanze lo disegnano un po' schiacciato in altezza: qui è un po' più lungo
        pezzi.append(colora(ellissoide(centro, (raggio, raggio, raggio * 1.25), 18, 12), colore, luce))
        if posto == 5:
            for dx, dz, largo in ((-0.02, 0.03, 0.04), (0.03, -0.04, 0.035)):
                terra = (x + dx, -0.12 - raggio * 0.85, centro[2] + dz)
                pezzi.append(colora(ellissoide(terra, (largo, 0.02, largo), 8, 6), "#5FB58C"))
        if posto == 9:
            anello = ciambella((0, 0, 0), 0.17, 0.115, 0.014, 26, 6)
            pezzi.append(colora(porta(gira(anello, y=20), *centro), OTTONE))
    return pezzi


def aeroplanini():
    filo = filo_teso(0.48, 0.16, 13)
    pezzi = [colora(tubo(filo, [0.012] * 13, 6, 1), SCURO)]
    # un foglio piegato: la pancia al centro e le due ali
    vertici = [(0.24, 0, 0), (-0.2, 0, 0.02), (-0.24, -0.1, 0.07), (-0.24, 0.1, 0.07), (-0.2, 0, -0.1),
               (0.24, 0, -0.01), (-0.2, 0, 0.005), (-0.24, -0.1, 0.055), (-0.24, 0.1, 0.055)]
    facce = [(0, 1, 2), (0, 3, 1), (5, 7, 6), (5, 6, 8), (0, 4, 1), (0, 2, 7, 5), (0, 5, 8, 3), (1, 4, 6), (5, 6, 4)]
    for posto, scende, giro, colore in ((1, 0.34, 18, CREMA), (6, 0.56, -14, ROSA), (10, 0.3, 24, GIALLO)):
        x, y, z = filo[posto]
        aereo = porta(gira((vertici, facce), y=-giro, x=24), x, -0.13, z - scende)
        pezzi.append(colora(aereo, colore))
        pezzi.append(colora(tubo([(x, y, z), (x, -0.13, z - scende)], [0.006, 0.006], 5, 1), SCURO))
    for posto, scende, grande in ((3, 0.2, 1.0), (8, 0.24, 0.8), (11, 0.66, 0.9)):
        x, y, z = filo[posto]
        pezzi.append(colora(tubo([(x, y, z), (x, -0.1, z - scende)], [0.006, 0.006], 5, 1), SCURO))
        for dx, dz, largo in ((0, 0, 0.1), (-0.11, -0.03, 0.075), (0.11, -0.03, 0.08), (0.02, -0.05, 0.12)):
            sbuffo = (x + dx * grande, -0.12, z - scende - 0.06 + dz * grande)
            misure = (largo * grande, 0.08 * grande, largo * 0.85 * grande)
            pezzi.append(colora(ellissoide(sbuffo, misure, 12, 8), "#FFFFFF"))
    return pezzi


def edera():
    filo = filo_teso(0.46, 0.5, 21)
    pezzi = [colora(tubo(filo, [0.018] * 21, 6, 1), "#5B7F3A")]
    verdi = [VERDE, "#4E9C6B", "#7DB46C"]
    for numero in range(40):
        x, y, z = filo[numero // 2]
        lato = 1 - 2 * (numero % 2)
        foglia = ellissoide((0, -0.02, -0.075), (0.05, 0.016, 0.075), 8, 6)
        giro = 55 * lato + 25 * math.sin(numero * 2.1)
        avanti = -0.05 - 0.05 * (numero % 3) / 2
        pezzi.append(colora(porta(gira(foglia, y=giro), x, avanti, z - 0.01), verdi[numero % 3]))
    # tre rametti che scendono
    for posto, lungo in ((3, 0.42), (9, 0.3), (16, 0.5)):
        x, y, z = filo[posto]
        pezzi.append(colora(tubo([(x, y, z), (x + 0.03, -0.06, z - lungo)], [0.014, 0.008], 6), "#5B7F3A"))
        for numero in range(6):
            lato = 1 - 2 * (numero % 2)
            foglia = gira(ellissoide((0, -0.02, -0.07), (0.045, 0.015, 0.07), 8, 6), y=60 * lato)
            pezzi.append(colora(porta(foglia, x, -0.07, z - 0.06 - lungo * numero / 6), verdi[numero % 3]))
    for posto in (5, 12, 18):
        x, y, z = filo[posto]
        for numero in range(5):
            petalo = gira(ellissoide((0, 0, 0.045), (0.03, 0.014, 0.045), 8, 6), y=72 * numero)
            pezzi.append(colora(porta(petalo, x, -0.13, z - 0.04), CREMA))
        pezzi.append(colora(ellissoide((x, -0.145, z - 0.04), (0.02, 0.014, 0.024), 8, 6), GIALLO))
    return pezzi


OGGETTI = {
    "tappeto": tappeto,
    "tappeto_fiore": tappeto_fiore,
    "tappeto_rana": tappeto_rana,
    "tappeto_puzzle": tappeto_puzzle,
    "lampada": lampada,
    "pianta": pianta,
    "libreria": libreria,
    "pouf": pouf,
    "cactus": cactus,
    "telescopio": telescopio,
    "chitarra": chitarra,
    "baule": baule,
    "fenicottero": fenicottero,
    "gomme": gomme,
    "jukebox": jukebox,
    "gatto": gatto,
    "cavalletto": cavalletto,
    "razzo": razzo,
    "palloncini": palloncini,
    "orologio": orologio,
    "mappamondo": mappamondo,
    "coperta": coperta,
    "giradischi": giradischi,
    "acquario": acquario,
    "papera": papera,
    "palla_di_neve": palla_di_neve,
    "teiera": teiera,
    "cubo": cubo,
    "radio": radio,
    "fungo": fungo,
    "robot": robot,
    "bonsai": bonsai,
    "clessidra": clessidra,
    "poster": poster,
    "specchio": specchio,
    "gagliardetto": gagliardetto,
    "cucu": cucu,
    "quadro": quadro,
    "neon": neon,
    "bacheca": bacheca,
    "bersaglio": bersaglio,
    "surf": surf,
    "ventaglio": ventaglio,
    "mappa": mappa,
    "lucine": lucine,
    "lanterne": lanterne,
    "bandierine": bandierine,
    "pianeti": pianeti,
    "aeroplanini": aeroplanini,
    "edera": edera,
}


# nelle immagini si girano verso chi guarda, altrimenti non si vedrebbe cosa sono. Gradi: prima z, poi x
INCLINATI = {
    "tappeto": (-12, 40),
    "tappeto_fiore": (0, 42),
    "tappeto_rana": (0, 42),
    "tappeto_puzzle": (-12, 40),
    "giradischi": (0, 24),
}

# I tipi sono quelli di web/src/oggetti_stanza.json. Tappeti, cose di terra e di piano hanno l'origine al centro della
# base; quelle di parete e quelle appese al centro del dietro.
CON_LA_BASE = ("tappeto", "terra", "piano")

# Quanto spazio c'è in una stanza per ogni tipo, in metri: largo, profondo, alto. Lo decide il palco delle stanze.
SPAZIO = {
    "tappeto": (2.2, 1.4, 0.06),
    "terra": (0.8, 0.6, 1.4),
    "piano": (0.6, 0.45, 0.6),
    "parete": (0.9, 0.1, 0.9),
    "appeso": (2.2, 0.25, 0.9),
}

# Come stanno nei luoghi: quanto è lungo in metri un lato del disegno, quanto è alto, e di che tipo è.
# Un personaggio seduto è alto un metro e trenta.
NEI_LUOGHI = {
    "tappeto": (1.0, 0.35, "tappeto"),    # sottile: ci si cammina sopra
    "tappeto_fiore": (0.99, 0.3, "tappeto"),
    "tappeto_rana": (1.05, 0.3, "tappeto"),
    "tappeto_puzzle": (1.05, 0.35, "tappeto"),
    "lampada": (0.36, 0.36, "terra"),
    "pianta": (0.42, 0.42, "terra"),
    "libreria": (0.46, 0.62, "terra"),
    "pouf": (0.31, 0.36, "terra"),
    "cactus": (0.6, 0.6, "terra"),
    "telescopio": (0.52, 0.6, "terra"),
    "chitarra": (0.56, 0.56, "terra"),
    "baule": (0.4, 0.42, "terra"),
    "fenicottero": (0.52, 0.56, "terra"),
    "gomme": (0.58, 0.6, "terra"),
    "jukebox": (0.62, 0.66, "terra"),
    "gatto": (0.36, 0.36, "terra"),
    "cavalletto": (0.6, 0.64, "terra"),
    "razzo": (0.6, 0.62, "terra"),
    "palloncini": (0.62, 0.68, "terra"),
    "orologio": (0.22, 0.22, "piano"),
    "mappamondo": (0.27, 0.27, "piano"),
    "coperta": (0.3, 0.3, "piano"),
    "giradischi": (0.29, 0.3, "piano"),
    "acquario": (0.26, 0.26, "piano"),
    "papera": (0.24, 0.24, "piano"),
    "palla_di_neve": (0.25, 0.25, "piano"),
    "teiera": (0.26, 0.26, "piano"),
    "cubo": (0.22, 0.22, "piano"),
    "radio": (0.29, 0.29, "piano"),
    "fungo": (0.25, 0.27, "piano"),
    "robot": (0.28, 0.28, "piano"),
    "bonsai": (0.29, 0.29, "piano"),
    "clessidra": (0.27, 0.27, "piano"),
    "poster": (0.42, 0.42, "parete"),
    "specchio": (0.45, 0.45, "parete"),
    "gagliardetto": (0.44, 0.44, "parete"),
    "cucu": (0.42, 0.44, "parete"),
    "quadro": (0.45, 0.45, "parete"),
    "neon": (0.42, 0.42, "parete"),
    "bacheca": (0.45, 0.45, "parete"),
    "bersaglio": (0.4, 0.4, "parete"),
    "surf": (0.45, 0.45, "parete"),
    "ventaglio": (0.44, 0.44, "parete"),
    "mappa": (0.43, 0.45, "parete"),
    "lucine": (1.0, 0.55, "appeso"),
    "lanterne": (1.0, 0.85, "appeso"),
    "bandierine": (1.0, 0.85, "appeso"),
    "pianeti": (1.0, 0.8, "appeso"),
    "aeroplanini": (1.0, 0.8, "appeso"),
    "edera": (1.0, 0.8, "appeso"),
}


def nei_luoghi(nome):
    """Le forme di un oggetto nella misura vera, con l'origine dove si appoggia."""
    lato, altezza, tipo = NEI_LUOGHI[nome]
    pezzi = []
    for forma, colore in OGGETTI[nome]():
        pezzi.append((sposta(forma, Matrix.Diagonal((lato, lato, altezza, 1))), colore))
    base = 100
    dietro = -100
    for forma, _ in pezzi:
        for _, y, z in forma[0]:
            base = min(base, z)
            dietro = max(dietro, y)
    appoggiati = []
    for forma, colore in pezzi:
        if tipo in CON_LA_BASE:
            appoggiati.append((porta(forma, 0, 0, -base), colore))
        else:
            appoggiati.append((porta(forma, 0, -dietro, 0), colore))
    return appoggiati


def in_un_materiale(nome, pezzi):
    """Un oggetto con i colori scritti nei vertici: la scheda grafica disegna un pezzo solo, non uno per colore.

    Restano a parte le luci accese e il vetro, che non sono solo un colore.
    """
    tutti = materiale("a_colori", "#FFFFFF")
    nuovi = []
    tinte = []
    for forma, colore in pezzi:
        nodo = colore.node_tree.nodes["Principled BSDF"].inputs
        tinta = tuple(nodo["Base Color"].default_value)
        if nodo["Emission Strength"].default_value > 0 or nodo["Alpha"].default_value < 1:
            nuovi.append((forma, colore))
            tinta = (1, 1, 1, 1)    # il colore ce l'ha già il suo materiale
        else:
            nuovi.append((forma, tutti))
        for _ in forma[0]:
            tinte.append(tinta)
    oggetto = crea_oggetto(nome, nuovi)
    colori = oggetto.data.color_attributes.new("tinta", "FLOAT_COLOR", "POINT")
    for indice in range(len(tinte)):
        colori.data[indice].color = tinte[indice]
    nodi = tutti.node_tree
    lettore = nodi.nodes.new("ShaderNodeVertexColor")
    lettore.layer_name = "tinta"
    nodi.links.new(lettore.outputs["Color"], nodi.nodes["Principled BSDF"].inputs["Base Color"])


def esporta_oggetti(cartella):
    os.makedirs(cartella, exist_ok=True)
    for nome in OGGETTI:
        svuota_scena()
        materiali.clear()
        in_un_materiale("oggetto_" + nome, nei_luoghi(nome))
        esporta(os.path.join(cartella, "oggetto_" + nome + ".glb"))


def fotografa(cartella):
    os.makedirs(cartella, exist_ok=True)
    for nome in OGGETTI:
        svuota_scena()
        materiali.clear()
        pezzi = []
        for forma, colore in OGGETTI[nome]():
            if nome in INCLINATI:
                giro, avanti = INCLINATI[nome]
                forma = gira(gira(forma, z=giro), x=avanti)
            pezzi.append((forma, colore))
        crea_oggetto(nome, pezzi)
        prepara_studio(larghezza=LATO, altezza=LATO, campioni=64, trasparente=True)
        punta_camera((1.5, -7.2, 2.6), (0, 0, 0), 116)
        immagine = bpy.context.scene.render.image_settings
        immagine.file_format = "WEBP"
        immagine.color_mode = "RGBA"
        immagine.quality = 82
        scatta(os.path.join(cartella, nome + ".webp"))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Uso: python crea_oggetti.py --immagini CARTELLA oppure --glb CARTELLA")
    elif sys.argv[1] == "--immagini":
        fotografa(sys.argv[2])
    elif sys.argv[1] == "--glb":
        esporta_oggetti(sys.argv[2])

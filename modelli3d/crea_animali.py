# Besidely: il cane che passeggia a Parigi e il gatto seduto a Piazza di Spagna.
#
# Uso:
#   python crea_animali.py CARTELLA        salva animali.glb, pronto per il sito
#
# Smontati come la gente della folla (crea_folla.py): il corpo, la testa, la coda, una zampa. Ogni pezzo parte dal suo
# snodo, che è l'origine: li rimonta e li muove il sito (Compagnia.tsx). Metri, z in alto, il davanti verso -y.

import os
import subprocess
import sys
import tempfile

import bpy    # noqa: F401 (mathutils c'è solo dopo questo)

from crea_modelli import ellissoide, esporta, svuota_scena, tornio, tubo
from crea_oggetti import colora, gira, in_un_materiale, materiali, porta

FULVO = "#E0893A"
CREMA = "#FFF1DC"
SCURO = "#3A2A26"
ROSSO = "#D8392F"
GRIGIO = "#8E8C9A"
GRIGIO_SCURO = "#696779"
ROSA = "#E79A96"


def orecchio(alto, largo, inclinato, x, y, z, colore):
    forma = tornio([(0, alto), (largo * 0.45, alto * 0.62), (largo, 0), (0, -0.01)], 8, 1, quadrato=2, profondita=0.5)
    return colora(porta(gira(forma, y=inclinato), x, y, z), colore)


# ------------------------------------------------------------------ il cane: basso, lungo e con le orecchie dritte

def cane_corpo():
    collare = tornio([(0, 0.02), (0.096, 0.018), (0.102, 0), (0.096, -0.018), (0, -0.02)], 18, 1, quadrato=2)
    return [
        colora(tubo([(0, 0.2, 0), (0, 0, 0), (0, -0.2, 0.02)], [0.115, 0.12, 0.125], 14, 3), FULVO),
        colora(ellissoide((0, -0.25, -0.02), (0.1, 0.105, 0.115), 16, 10), CREMA),
        colora(ellissoide((0, -0.02, -0.055), (0.095, 0.24, 0.075), 14, 8), CREMA),
        colora(tubo([(0, -0.17, 0.12), (0, -0.25, 0.115)], [0.082, 0.09], 12, 1), FULVO),
        colora(porta(gira(collare, x=90), 0, -0.165, 0.117), ROSSO),
    ]


def cane_testa():
    pezzi = [
        colora(ellissoide((0, -0.04, 0.09), (0.135, 0.125, 0.12), 18, 12), FULVO),
        colora(ellissoide((0, -0.155, 0.055), (0.062, 0.085, 0.052), 14, 9), CREMA),
        colora(ellissoide((0, -0.125, 0.13), (0.03, 0.05, 0.075), 10, 8), CREMA),
        colora(ellissoide((0, -0.238, 0.072), (0.024, 0.016, 0.018), 8, 6), SCURO),
    ]
    for lato in (-1, 1):
        pezzi.append(orecchio(0.15, 0.055, lato * 16, lato * 0.075, -0.01, 0.17, FULVO))
        pezzi.append(orecchio(0.1, 0.034, lato * 16, lato * 0.077, -0.032, 0.18, ROSA))
        pezzi.append(colora(ellissoide((lato * 0.062, -0.147, 0.115), (0.016, 0.01, 0.02), 8, 6), SCURO))
    return pezzi


def cane_coda():
    return [
        colora(tubo([(0, 0, 0), (0, 0.07, 0.06), (0, 0.09, 0.14)], [0.035, 0.05, 0.04], 10, 2), FULVO),
        colora(ellissoide((0, 0.092, 0.165), (0.034, 0.034, 0.04), 10, 7), CREMA),
    ]


def cane_zampa():
    """Le quattro sono uguali. Lo snodo è in alto, dentro il corpo."""
    return [
        colora(tubo([(0, 0, 0), (0, 0, -0.1)], [0.045, 0.038], 9, 1), FULVO),
        colora(tubo([(0, 0, -0.1), (0, -0.006, -0.16)], [0.039, 0.036], 9, 1), CREMA),
        colora(ellissoide((0, -0.018, -0.178), (0.04, 0.055, 0.026), 9, 6), CREMA),
    ]


# ------------------------------------------------------------------ il gatto: seduto composto, guarda la gente

def gatto_corpo():
    """L'origine è per terra, in mezzo."""
    schiena = tornio([(0, 0.4), (0.075, 0.37), (0.11, 0.25), (0.15, 0.1), (0.13, 0.015), (0, 0)], 16, 2, quadrato=2)
    pezzi = [
        colora(gira(schiena, x=-8), GRIGIO),
        colora(ellissoide((0, -0.078, 0.25), (0.07, 0.05, 0.1), 12, 9), CREMA),
    ]
    for lato in (-1, 1):
        pezzi.append(colora(ellissoide((lato * 0.115, 0.01, 0.075), (0.055, 0.12, 0.075), 12, 8), GRIGIO))
        zampa = tubo([(lato * 0.045, -0.085, 0.24), (lato * 0.05, -0.12, 0.03)], [0.04, 0.034], 9, 2)
        pezzi.append(colora(zampa, GRIGIO))
        pezzi.append(colora(ellissoide((lato * 0.05, -0.14, 0.024), (0.04, 0.052, 0.026), 9, 6), CREMA))
    return pezzi


def gatto_testa():
    pezzi = [
        colora(ellissoide((0, -0.02, 0.085), (0.128, 0.112, 0.105), 18, 12), GRIGIO),
        colora(ellissoide((0, -0.112, 0.055), (0.056, 0.035, 0.038), 12, 8), CREMA),
        colora(ellissoide((0, -0.146, 0.07), (0.014, 0.01, 0.01), 8, 5), ROSA),
    ]
    for lato in (-1, 1):
        pezzi.append(orecchio(0.085, 0.05, lato * 18, lato * 0.075, 0, 0.158, GRIGIO))
        pezzi.append(orecchio(0.055, 0.03, lato * 18, lato * 0.076, -0.02, 0.163, ROSA))
        pezzi.append(colora(ellissoide((lato * 0.052, -0.122, 0.1), (0.017, 0.012, 0.022), 8, 6), SCURO))
    for x in (-0.035, 0, 0.035):
        riga = [(x, -0.1, 0.152), (x, -0.065, 0.174), (x, -0.02, 0.183)]
        pezzi.append(colora(tubo(riga, [0.005, 0.01, 0.005], 6, 2), GRIGIO_SCURO))
    return pezzi


def gatto_coda():
    """Parte da dietro e gira di fianco, per terra."""
    coda = [(0, 0, 0), (0.12, 0.02, -0.01), (0.22, -0.07, -0.012), (0.23, -0.19, -0.01)]
    return [
        colora(tubo(coda, [0.034, 0.035, 0.034, 0.028], 9, 4), GRIGIO),
        colora(ellissoide((0.229, -0.205, -0.009), (0.029, 0.034, 0.028), 9, 6), GRIGIO_SCURO),
    ]


PEZZI = {"cane_corpo": cane_corpo, "cane_testa": cane_testa, "cane_coda": cane_coda, "cane_zampa": cane_zampa,
         "gatto_corpo": gatto_corpo, "gatto_testa": gatto_testa, "gatto_coda": gatto_coda}


def crea(cartella):
    svuota_scena()
    materiali.clear()
    for nome in PEZZI:
        in_un_materiale(nome, PEZZI[nome]())
    with tempfile.TemporaryDirectory() as grezzi:
        esporta(os.path.join(grezzi, "animali.glb"))
        # -vpf: le posizioni restano in metri, come per la folla
        comprimi = os.path.join(os.path.dirname(os.path.abspath(__file__)), "comprimi.sh")
        subprocess.run([comprimi, grezzi, cartella, "-vpf", "-vn", "8", "-vc", "8"], check=True)
    print("animali.glb", os.path.getsize(os.path.join(cartella, "animali.glb")), "byte")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Uso: python crea_animali.py CARTELLA")
    else:
        crea(sys.argv[1])

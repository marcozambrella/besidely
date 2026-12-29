# Besidely: il quartiere attorno al palazzo della home. Lo usa crea_palazzo.py: strada, vicini, cielo e grattacieli.
# Il palazzo di mattoni resta il protagonista: i vicini hanno tinte più chiare, e chi è lontano va nell'azzurro.
#
# Metri, z in alto, il davanti (la strada) verso -y.

import math
import random

from crea_luoghi import (FINESTRE, costruisci, lampada_vera, lastra, metti, scatola, stendi_in_altezza,
                         tinta_sfumata, vetro)
from crea_modelli import ciambella, ellissoide, tornio, tubo
from crea_oggetti import colora, gira, porta
from prepara_luogo import SOLO_DI_NOTTE

PIETRA = "#E2C9A2"
FERRO = "#352C3A"
LEGNO = "#8E5A34"
LEGNO_CHIARO = "#C08A50"
VERDE_FOGLIA = ["#5E9450", "#72A65C", "#4C8048"]
LUCE_CALDA = "#FFCF7A"
LAMPIONE = "#FFF2CF"    # il sito accende di notte tutto quello che ha questo colore
BUIO = "#4A5A7E"        # un vetro spento
FIORI = ["#E57F8E", "#F2C14E", "#F3E7D3", "#D9715A", "#B58BC4"]

dadi = random.Random(11)    # sempre gli stessi numeri a caso, a ogni giro


# ------------------------------------------------------------------ aiuti

def tra(x1, x2, y1, y2, z1, z2, colore, luce=0.0):
    """Una scatola a spigoli vivi, data da dove comincia a dove finisce."""
    centro = ((x1 + x2) / 2, (y1 + y2) / 2, (z1 + z2) / 2)
    return lastra(centro, (x2 - x1, y2 - y1, z2 - z1), colore, luce)


def morbida(x1, x2, y1, y2, z1, z2, colore, tondo=0.15):
    """La stessa scatola con gli spigoli tondi."""
    centro = ((x1 + x2) / 2, (y1 + y2) / 2, (z1 + z2) / 2)
    return scatola(centro, (x2 - x1, y2 - y1, z2 - z1), colore, tondo)


def palo(da, a, grosso, colore):
    return colora(tubo([da, a], [grosso, grosso], 8, 1), colore)


def dischetto(raggio, spessore):
    """Come "disco" di crea_oggetti.py, ma con 14 spicchi al posto di 40: qui sono cose piccole o lontane."""
    return tornio([(0, spessore), (raggio, spessore), (raggio, 0), (0, 0)], 14, 1, quadrato=2)


def di_fronte(x1, x2, y, z1, z2, colore, luce=0.0):
    """Solo la faccia davanti: per i vetri lontani, di cui i lati non si vedono."""
    vertici = [(x1, y, z1), (x2, y, z1), (x2, y, z2), (x1, y, z2)]
    return colora((vertici, [(0, 1, 2, 3)]), colore, luce=luce)


def lampada_di_strada(x, y, z, potenza, raggio=0.25):
    lampada_vera(x, y, z, potenza, "#FFC47A", raggio, SOLO_DI_NOTTE)


def cespuglio(x, y, z, raggio, quanti=7, spicchi=9):
    """Una chioma: tante palle vicine. Con meno "spicchi" sono meno tonde: vanno bene lontano."""
    pezzi = [colora(ellissoide((x, y, z), (raggio * 0.8, raggio * 0.8, raggio * 0.72), 10, 7), VERDE_FOGLIA[0])]
    for numero in range(quanti):
        giro = 2 * math.pi * numero / quanti + dadi.uniform(-0.3, 0.3)
        lontano = raggio * 0.62
        centro = (x + lontano * math.cos(giro), y + lontano * math.sin(giro), z + raggio * dadi.uniform(-0.25, 0.45))
        misura = raggio * dadi.uniform(0.42, 0.6)
        palla = ellissoide(centro, (misura, misura, misura * 0.9), spicchi, spicchi - 3)
        pezzi.append(colora(palla, dadi.choice(VERDE_FOGLIA)))
    return pezzi


def albero(x, y, alto, raggio, quante_palle=7, spicchi=9):
    tronco = tubo([(x, y, 0), (x + 0.06, y, alto * 0.4), (x, y, alto * 0.75)], [0.17, 0.12, 0.1], 10)
    return [colora(tronco, "#6A4633")] + cespuglio(x, y, alto, raggio, quante_palle, spicchi)


def vaso_con_pianta(x, y, z, raggio, colore_vaso):
    profilo = [(0, raggio * 1.5), (raggio * 0.95, raggio * 1.5), (raggio, raggio * 1.35), (raggio * 0.7, 0), (0, 0)]
    vaso = tornio(profilo, 18, 1, quadrato=2)
    return [colora(porta(vaso, x, y, z), colore_vaso)] + cespuglio(x, y, z + raggio * 2.2, raggio * 1.25, 5)


def lampione(x, y):
    lampada_di_strada(x, y - 0.1, 3.7, 130, 0.3)
    return [
        colora(tubo([(x, y, 0), (x, y, 1.6), (x, y, 3.5)], [0.1, 0.06, 0.05], 10), FERRO),
        colora(porta(dischetto(0.2, 0.16), x, y, 0), FERRO),
        colora(ellissoide((x, y, 3.78), (0.24, 0.24, 0.27), 13, 8), LAMPIONE, luce=1.0),
        colora(porta(dischetto(0.17, 0.09), x, y, 3.98), FERRO),
    ]


def aiuola(x, y, largo, fondo):
    """Il quadrato di terra ai piedi di un albero, con un cordolo e i fiori."""
    pezzi = [
        lastra((x, y, 0.07), (largo, fondo, 0.14), "#CDBBA6"),
        lastra((x, y, 0.135), (largo - 0.16, fondo - 0.16, 0.07), "#6B4A38"),
    ]
    for _ in range(int(22 * largo * fondo)):
        qui_x = x + dadi.uniform(-0.4, 0.4) * largo
        qui_y = y + dadi.uniform(-0.4, 0.4) * fondo
        colore = dadi.choice(FIORI + VERDE_FOGLIA)
        pezzi.append(colora(ellissoide((qui_x, qui_y, 0.24), (0.11, 0.11, 0.13), 6, 3), colore))
    return pezzi


# ------------------------------------------------------------------ la strada

def strada(gruppo_auto):
    """"gruppo_auto" è l'automobile che il sito fa passare: qui aspetta in fondo alla strada, dove non si vede."""
    asfalto = "#77778A"
    erba = "#8DAE6C"
    # quello che sta lontano è a parte: lì per la luce bastano pochi punti (vedi quanto_fitto)
    pezzi = [
        tra(-26, 26, -22, -6.3, -0.4, -0.18, asfalto),
        tra(-26, 26, -60, -22, -0.4, -0.18, asfalto),
        tra(-17, 26, -6.0, 11, -0.4, -0.02, erba),
        tra(-26, 26, 11, 48, -0.4, -0.02, erba),
        tra(-26, 26, -6.3, -6.0, -0.4, 0.0, "#D9CDC2"),
        tra(-26, -17, -6.0, 11, -0.4, -0.02, erba),
    ]
    for x1, x2 in ((-70, -26), (26, 70)):
        pezzi.append(tra(x1, x2, -60, -6.3, -0.4, -0.18, asfalto))
        pezzi.append(tra(x1, x2, -6.3, 0, -0.4, -0.01, "#C9BCB4"))
        pezzi.append(tra(x1, x2, 0, 48, -0.4, -0.02, erba))
    for numero in range(12):    # la riga in mezzo alla strada
        x = -33 + 6 * numero
        pezzi.append(tra(x, x + 2.6, -13.2, -13.0, -0.185, -0.172, "#F2D27A"))
    for numero in range(6):    # le strisce davanti al portone
        x = -4.7 + 0.95 * numero
        pezzi.append(tra(x, x + 0.5, -11.2, -7.0, -0.185, -0.172, "#F1ECE6"))
        pezzi.append(tra(x, x + 0.5, -18.6, -14.6, -0.185, -0.172, "#F1ECE6"))
    pezzi.append(tra(-26, 26, -21.6, -19.4, -0.185, -0.174, "#6FA08A"))    # la pista delle biciclette
    for numero in range(9):
        x = -25 + 6 * numero
        pezzi.append(tra(x, x + 3, -19.3, -19.1, -0.185, -0.172, "#F1ECE6"))
    for colonna in range(26):    # le lastre del marciapiede
        for riga in range(3):
            x = -26 + 2 * colonna
            y = -6 + 2 * riga
            colore = dadi.choice(["#CFC2B6", "#C8BAAF", "#D6CABD"])
            pezzi.append(tra(x + 0.02, x + 1.98, y + 0.02, y + 1.98, -0.05, 0.0, colore))
    for x, y in ((-9.6, -8.6), (7.4, -9.4)):    # i tombini
        pezzi.append(colora(porta(dischetto(0.42, 0.02), x, y, -0.18), "#5C5A6B"))
    costruisci("strada", pezzi)
    alberi = []
    for x, alto, raggio in ((-17.2, 4.4, 1.75), (-7.2, 3.6, 1.3), (12.6, 3.9, 1.4), (25.4, 4.2, 1.7)):
        alberi += albero(x, -5.15, alto, raggio) + aiuola(x, -5.15, 1.5, 1.1)
    costruisci("alberi", alberi)
    lampioni = []
    for x in (-21.5, -12.9, -5.9, 1.9, 9.2, 23.2):
        lampioni += lampione(x, -5.55)
    costruisci("lampioni", lampioni)
    arredo()
    metti(automobile("#F2B632", True), -14.6, -7.9, -0.18)
    metti(automobile("#5FA8A0", False), 11.0, -7.9, -0.18)
    metti(furgoncino_dei_gelati(), 27.2, -8.1, -0.18)
    metti(automobile("#E27F6E", False), 62, -11.2, -0.18, gruppo=gruppo_auto)


def arredo():
    """Le cose piccole del marciapiede: panchine, idrante, cassetta della posta, cestini, biciclette, il carretto."""
    pezzi = panchina(-10.4, -5.3) + panchina(20.4, -5.3)
    pezzi += [    # l'idrante
        colora(porta(tornio([(0, 0.72), (0.1, 0.69), (0.14, 0.58), (0.12, 0.54), (0.12, 0.08), (0.17, 0.06), (0.17, 0),
                             (0, 0)], 12, 1, quadrato=2), 3.5, -5.5, 0), "#D9483B"),
        colora(porta(gira(dischetto(0.07, 0.4), y=90), 3.3, -5.5, 0.42), "#D9483B"),
    ]
    pezzi += [    # la cassetta della posta
        morbida(-9.05, -8.45, -5.85, -5.35, 0.22, 1.05, "#3E6FA8", tondo=0.1),
        colora(porta(gira(dischetto(0.25, 0.58), y=90), -9.04, -5.6, 1.05), "#3E6FA8"),
        tra(-8.95, -8.55, -5.88, -5.84, 0.86, 0.92, "#F3E7D3"),
    ]
    for x in (-9.0, -8.5):
        pezzi.append(tra(x - 0.04, x + 0.04, -5.75, -5.45, 0, 0.24, FERRO))
    for x in (-11.9, 7.4, 19.0):    # i cestini
        pezzi.append(colora(porta(tornio([(0, 0.7), (0.25, 0.72), (0.2, 0), (0, 0)], 12, 1, quadrato=2), x, -5.5, 0),
                            "#4F7A62"))
    pezzi += bicicletta(2.0, -0.55, "#E2574C") + bicicletta(-7.6, -0.6, "#3E8E8A")
    costruisci("arredo", pezzi)
    costruisci("carretto", carretto_dei_fiori(9.0, -2.3))
    costruisci("edicola", edicola(-20.4, -2.6))


def panchina(x, y):
    pezzi = []
    for numero in range(3):
        fondo = y - 0.18 + 0.17 * numero
        pezzi.append(tra(x - 0.85, x + 0.85, fondo, fondo + 0.14, 0.43, 0.48, LEGNO_CHIARO))
    for alto in (0.6, 0.78):
        pezzi.append(tra(x - 0.85, x + 0.85, y + 0.34, y + 0.38, alto, alto + 0.13, LEGNO_CHIARO))
    for lato in (-0.72, 0.72):
        pezzi.append(tra(x + lato - 0.03, x + lato + 0.03, y - 0.16, y + 0.38, 0, 0.43, FERRO))
        pezzi.append(tra(x + lato - 0.03, x + lato + 0.03, y + 0.36, y + 0.4, 0.4, 0.92, FERRO))
    return pezzi


def bicicletta(x, y, colore):
    """Appoggiata al muro, di profilo."""
    ruota = gira(ciambella((0, 0, 0), 0.31, 0.31, 0.025, 20, 5), x=90)
    pezzi = []
    for lato in (-0.5, 0.5):
        pezzi.append(colora(porta(ruota, x + lato, y, 0.33), FERRO))
    sella = (x - 0.18, y, 0.78)
    pedali = (x - 0.05, y, 0.33)
    manubrio = (x + 0.36, y, 0.8)
    for da, a in ((pedali, sella), (pedali, manubrio), (sella, (x + 0.34, y, 0.72)), ((x - 0.5, y, 0.33), sella),
                  ((x - 0.5, y, 0.33), pedali), ((x + 0.5, y, 0.33), manubrio)):
        pezzi.append(palo(da, a, 0.022, colore))
    pezzi.append(palo((x + 0.36, y - 0.2, 0.84), (x + 0.36, y + 0.2, 0.84), 0.018, FERRO))
    pezzi.append(morbida(x - 0.32, x - 0.06, y - 0.07, y + 0.07, 0.78, 0.85, "#5B3A2A", tondo=0.3))
    pezzi.append(morbida(x + 0.38, x + 0.62, y - 0.13, y + 0.13, 0.62, 0.82, LEGNO_CHIARO, tondo=0.15))
    return pezzi


def carretto_dei_fiori(x, y):
    """Un banco di legno con le ruote, i secchi di fiori e un ombrellone a spicchi."""
    pezzi = [
        tra(x - 0.8, x + 0.8, y - 0.4, y + 0.4, 0.55, 0.65, LEGNO),
        tra(x - 0.8, x + 0.8, y - 0.42, y - 0.38, 0.4, 0.85, "#6FA58A"),
        palo((x, y + 0.1, 0.6), (x, y + 0.1, 2.35), 0.03, LEGNO),
    ]
    for lato in (-0.55, 0.55):
        pezzi.append(colora(porta(gira(dischetto(0.3, 0.06), x=90), x + lato, y - 0.42, 0.3), LEGNO_CHIARO))
    for spicchio in range(10):
        da = 2 * math.pi * spicchio / 10
        a = 2 * math.pi * (spicchio + 1) / 10
        punti = [(x, y + 0.1, 2.6), (x + 1.15 * math.cos(da), y + 0.1 + 1.15 * math.sin(da), 2.15),
                 (x + 1.15 * math.cos(a), y + 0.1 + 1.15 * math.sin(a), 2.15)]
        colore = "#F3E7D3"
        if spicchio % 2 == 0:
            colore = "#E57F8E"
        pezzi.append(colora((punti, [(0, 1, 2)]), colore))
    for numero in range(26):
        fiore_x = x - 0.7 + 1.4 * (numero % 9) / 8 + dadi.uniform(-0.06, 0.06)
        fiore_y = y - 0.25 + 0.25 * (numero // 9)
        alto = 0.85 + 0.12 * (numero // 9) + dadi.uniform(0, 0.12)
        pezzi.append(palo((fiore_x, fiore_y, 0.65), (fiore_x, fiore_y, alto), 0.012, VERDE_FOGLIA[0]))
        pezzi.append(colora(ellissoide((fiore_x, fiore_y, alto), (0.085, 0.085, 0.075), 6, 3), dadi.choice(FIORI)))
    return pezzi


def edicola(x, y):
    """Il chiosco dei giornali, con la tettoia a righe e le riviste in fila."""
    pezzi = [
        tra(x - 1.1, x + 1.1, y, y + 1.3, 0, 2.3, "#3F7480"),
        tra(x - 0.95, x + 0.95, y - 0.02, y + 0.02, 1.1, 2.1, "#F6DDA8"),
        tra(x - 1.15, x + 1.15, y - 0.45, y, 0.85, 0.95, LEGNO_CHIARO),
        tra(x - 1.1, x + 1.1, y - 0.4, y, 0, 0.85, "#356571"),
        tra(x - 1.25, x + 1.25, y - 0.2, y + 1.45, 2.3, 2.45, PIETRA),
    ]
    for numero in range(8):
        colore = "#F3E7D3"
        if numero % 2 == 0:
            colore = "#E2574C"
        da = x - 1.2 + 0.3 * numero
        vertici = [(da, y, 2.3), (da + 0.3, y, 2.3), (da + 0.3, y - 0.75, 2.0), (da, y - 0.75, 2.0)]
        pezzi.append(colora((vertici, [(0, 3, 2, 1)]), colore))
    for riga in range(2):
        for numero in range(7):
            da = x - 0.88 + 0.26 * numero
            alto = 1.18 + 0.44 * riga
            tinta = dadi.choice(["#E2574C", "#FDC84B", "#4C93CC", "#5FB58C", "#9A6BB0", "#F3E7D3"])
            pezzi.append(tra(da, da + 0.2, y - 0.05, y - 0.02, alto, alto + 0.3, tinta))
    lampada_di_strada(x, y - 0.5, 1.9, 30, 0.2)
    return pezzi


def ruote(posti, raggio):
    pezzi = []
    for x in posti:
        pezzi.append(colora(porta(gira(dischetto(raggio, 1.62), x=90), x, 0.81, raggio), "#2E2B38"))
        pezzi.append(colora(porta(gira(dischetto(raggio * 0.5, 1.68), x=90), x, 0.84, raggio), "#E4E0E0"))
    return pezzi


def automobile(colore, da_taxi):
    """Tonda e corta, di profilo, con il centro nell'origine e il muso a destra."""
    pezzi = ruote((-1.05, 1.1), 0.34) + [
        morbida(-1.85, 1.9, -0.8, 0.8, 0.28, 0.95, colore, tondo=0.3),
        morbida(-1.25, 0.85, -0.7, 0.7, 0.8, 1.5, colore, tondo=0.35),
        tra(-1.0, -0.22, -0.715, 0.715, 0.96, 1.34, BUIO),
        tra(-0.12, 0.62, -0.715, 0.715, 0.96, 1.34, BUIO),
        tra(-1.8, 1.85, -0.83, 0.83, 0.36, 0.42, "#EDE6DC"),
        colora(ellissoide((1.86, -0.52, 0.66), (0.08, 0.13, 0.13), 10, 7), LAMPIONE, luce=1.0),
        tra(-0.3, -0.12, -0.83, -0.79, 0.74, 0.78, FERRO),
    ]
    if da_taxi:
        for numero in range(10):    # la striscia a scacchi
            pezzi.append(tra(-1.4 + 0.28 * numero, -1.26 + 0.28 * numero, -0.822, -0.79, 0.58, 0.7, "#3A3340"))
        pezzi.append(morbida(-0.5, 0.1, -0.16, 0.16, 1.48, 1.66, "#FFF6DF", tondo=0.2))
    return pezzi


def furgoncino_dei_gelati():
    pezzi = ruote((-1.3, 1.3), 0.36) + [
        morbida(-2.1, 1.1, -0.85, 0.85, 0.34, 2.1, "#F6E3E4", tondo=0.12),
        morbida(0.9, 2.1, -0.8, 0.8, 0.34, 1.5, "#EFA3B0", tondo=0.25),
        tra(-2.12, 1.12, -0.87, 0.87, 0.7, 0.86, "#EFA3B0"),
        tra(-1.6, 0.3, -0.87, -0.84, 1.1, 1.75, "#FFE9C4"),
        tra(1.1, 1.75, -0.815, 0.815, 0.98, 1.36, BUIO),
        colora(ellissoide((-0.7, 0, 2.68), (0.26, 0.26, 0.27), 14, 9), "#FFF6DF"),
        colora(porta(tornio([(0, 0.42), (0.2, 0.42), (0.03, 0), (0, 0)], 14, 1, quadrato=2), -0.7, 0, 2.06), "#D9A05B"),
    ]
    vertici = [(-1.7, -0.86, 1.82), (0.4, -0.86, 1.82), (0.4, -1.5, 1.6), (-1.7, -1.5, 1.6)]
    pezzi.append(colora((vertici, [(0, 3, 2, 1)]), "#7FC4B8"))
    return pezzi


# ------------------------------------------------------------------ i vicini

def finestra_lontana(x, y, z, largo, alto, cornice):
    """Un vetro, il davanzale e l'architrave. Il vetro è uno dei tre gruppi che la notte si accendono."""
    colore = vetro(dadi, BUIO)
    luce = 0.0
    if colore in FINESTRE:
        luce = 1.0
    return [
        di_fronte(x - largo / 2, x + largo / 2, y - 0.04, z, z + alto, colore, luce),
        tra(x - largo / 2 - 0.1, x + largo / 2 + 0.1, y - 0.14, y, z - 0.12, z, cornice),
        di_fronte(x - largo / 2 - 0.08, x + largo / 2 + 0.08, y - 0.09, z + alto, z + alto + 0.14, cornice),
        di_fronte(x - 0.03, x + 0.03, y - 0.07, z, z + alto, cornice),
    ]


def sul_tetto(x1, x2, y, alto, cosa):
    """Quello che spunta dai tetti di città."""
    centro = (x1 + x2) / 2
    if cosa == "serbatoio":
        x = centro - 1
        pezzi = [colora(porta(dischetto(0.95, 1.7), x, y, alto + 1.2), "#A87650"),
                 colora(porta(tornio([(0, 0.8), (1.1, 0), (0, 0)], 14, 1, quadrato=2), x, y, alto + 2.9), "#6B5A72")]
        for palo_x in (x - 0.65, x + 0.65):
            pezzi.append(tra(palo_x - 0.06, palo_x + 0.06, y - 0.7, y - 0.58, alto, alto + 1.2, FERRO))
        return pezzi
    if cosa == "camini":
        pezzi = []
        for x in (x1 + 1.0, x2 - 1.3):
            pezzi.append(tra(x - 0.4, x + 0.4, y - 0.3, y + 0.3, alto, alto + 1.2, "#B97A62"))
            pezzi.append(tra(x - 0.47, x + 0.47, y - 0.37, y + 0.37, alto + 1.2, alto + 1.32, PIETRA))
            pezzi.append(colora(porta(dischetto(0.13, 0.3), x, y, alto + 1.3), "#D28A6A"))
        return pezzi
    if cosa == "mansarda":
        vertici = [(x1, y, alto), (x2, y, alto), (x2 - 0.7, y + 1.2, alto + 2.2), (x1 + 0.7, y + 1.2, alto + 2.2)]
        pezzi = [colora((vertici, [(0, 1, 2, 3)]), "#6E7F92")]
        for x in (centro - 1.5, centro + 1.5):
            pezzi.append(tra(x - 0.55, x + 0.55, y + 0.05, y + 1.3, alto + 0.3, alto + 1.7, "#EFE4D4"))
            pezzi += finestra_lontana(x, y + 0.05, alto + 0.5, 0.7, 0.95, "#EFE4D4")
        return pezzi
    pezzi = cespuglio(centro - 1.2, y + 0.4, alto + 0.5, 0.7, 5) + cespuglio(centro + 1.4, y + 0.5, alto + 0.45, 0.6, 5)
    pezzi.append(tra(centro - 0.5, centro + 0.6, y, y + 0.6, alto, alto + 0.35, LEGNO))
    return pezzi


def finestre_di_lato(x, piani, cornice):
    """Sul fianco di una casa della strada: dalla home si vede di sbieco, e senza niente è un muro grande e vuoto."""
    pezzi = []
    for piano in range(piani - 1):
        z = 4.25 + 3.1 * piano
        for y in (1.7, 3.6, 5.5):
            colore = vetro(dadi, BUIO)
            luce = 0.0
            if colore in FINESTRE:
                luce = 1.0
            pezzi.append(tra(x - 0.04, x + 0.04, y - 0.47, y + 0.47, z, z + 1.65, colore, luce))
            pezzi.append(tra(x - 0.14, x + 0.14, y - 0.57, y + 0.57, z - 0.12, z, cornice))
            pezzi.append(tra(x - 0.09, x + 0.09, y - 0.55, y + 0.55, z + 1.65, z + 1.79, cornice))
    return pezzi


def casa(x1, x2, y, piani, colore, cornice, cosa, terra):
    """Una casa di città vista da davanti. "cosa" sta sul tetto, "terra" è il pianterreno: porta o negozio."""
    per_piano = 3.1
    alto = 3.6 + per_piano * (piani - 1) + 0.5
    pezzi = [
        tra(x1, x2, y, y + 6, -0.4, alto, colore),
        tra(x1 - 0.18, x2 + 0.18, y - 0.32, y + 0.1, alto - 0.3, alto + 0.06, cornice),
        tra(x1, x2, y - 0.08, y, 3.35, 3.55, cornice),
    ]
    quante = max(2, int((x2 - x1) / 1.95))
    passo = (x2 - x1) / quante
    for piano in range(1, piani):
        z = 3.6 + per_piano * (piano - 1) + 0.65
        for numero in range(quante):
            pezzi += finestra_lontana(x1 + passo * (numero + 0.5), y, z, 0.95, 1.65, cornice)
            if dadi.random() < 0.2:
                pezzi += cassetta_di_fiori(x1 + passo * (numero + 0.5), y, z - 0.3, 0.9)
    centro = (x1 + x2) / 2
    if terra == "porta":
        tinta = dadi.choice(["#3F7480", "#A8483C", "#5C7A4E", "#4A5A86"])
        pezzi.append(tra(centro - 0.75, centro + 0.75, y - 0.1, y, 0, 2.95, cornice))
        pezzi.append(tra(centro - 0.55, centro + 0.55, y - 0.14, y, 0, 2.3, tinta))
        pezzi.append(tra(centro - 0.55, centro + 0.55, y - 0.14, y, 2.36, 2.8, FINESTRE[0], 1.0))
        for numero in range(quante):
            x = x1 + passo * (numero + 0.5)
            if abs(x - centro) > 1.3:
                pezzi += finestra_lontana(x, y, 1.1, 0.95, 1.65, cornice)
    else:    # il negozio: una vetrina, la fascia, la tenda a strisce
        pezzi.append(tra(x1 + 0.4, x2 - 0.4, y - 0.06, y, 0.45, 2.5, FINESTRE[0], 1.0))
        pezzi.append(tra(x1 + 0.3, x2 - 0.3, y - 0.12, y, 0.1, 0.45, terra))
        pezzi.append(tra(x1 + 0.2, x2 - 0.2, y - 0.14, y, 2.75, 3.3, terra))
        strisce = int((x2 - x1 - 0.6) / 0.5)
        larga = (x2 - x1 - 0.6) / strisce
        for numero in range(strisce):
            tinta = "#F6EDDC"
            if numero % 2 == 0:
                tinta = terra
            da = x1 + 0.3 + larga * numero
            vertici = [(da, y, 2.8), (da + larga, y, 2.8), (da + larga, y - 1.1, 2.3), (da, y - 1.1, 2.3)]
            pezzi.append(colora((vertici, [(0, 3, 2, 1)]), tinta))
            pezzi.append(tra(da, da + larga, y - 1.11, y - 1.08, 2.1, 2.3, tinta))
        for x in (x1 + 0.35, centro, x2 - 0.35):
            pezzi.append(tra(x - 0.05, x + 0.05, y - 0.1, y, 0.45, 2.5, terra))
        lampada_di_strada(centro, y - 0.9, 1.9, 60, 0.4)
    return pezzi + sul_tetto(x1, x2, y + 1.6, alto, cosa)


def cassetta_di_fiori(x, y, z, larga):
    """Appesa sotto il davanzale: i fiori non coprono il vetro."""
    pezzi = [tra(x - larga / 2, x + larga / 2, y - 0.42, y - 0.16, z - 0.12, z + 0.1, "#8A5438")]
    quanti = int(larga * 6)
    for numero in range(quanti):
        fiore_x = x - larga / 2 + larga * (numero + 0.5) / quanti
        colore = dadi.choice(FIORI + VERDE_FOGLIA)
        pezzi.append(colora(ellissoide((fiore_x, y - 0.3, z + 0.14), (0.11, 0.11, 0.1), 6, 3), colore))
    return pezzi


def vicini():
    """Le case accanto, sulla stessa strada, e quelle dietro il giardino."""
    accanto = casa(-28.6, -22.3, 0.3, 4, "#E8C27A", "#FBF1DC", "camini", "porta")
    accanto += casa(-35.6, -28.7, 0, 5, "#9FC3BC", "#F4EDE0", "serbatoio", "#D9715A")
    accanto += casa(-43, -35.8, 0.3, 4, "#E3A08C", "#FBEFE0", "verde", "porta")
    accanto += casa(28.2, 34.6, 0.2, 4, "#A9C6DE", "#FBF6EC", "verde", "#4E8B7A")
    accanto += casa(34.8, 41.2, 0, 5, "#EBCBA0", "#FFF6E6", "serbatoio", "porta")
    accanto += casa(41.4, 48, 0.3, 4, "#D98F78", "#FBEFE0", "camini", "#3F7480")
    accanto += finestre_di_lato(-22.3, 4, "#FBF1DC") + finestre_di_lato(28.2, 4, "#FBF6EC")
    costruisci("accanto", accanto)
    dietro = casa(-20.8, -14.6, 14, 4, "#EFD9B4", "#FFFAEE", "mansarda", "porta")
    dietro += casa(-27.2, -21.0, 14.4, 5, "#CFB9BD", "#F8EEEA", "camini", "porta")
    dietro += casa(-33.6, -27.4, 14, 5, "#F0C39C", "#FFF6E6", "verde", "porta")
    dietro += casa(-14.4, -8.8, 14.6, 5, "#A8C2A0", "#F6F2E2", "serbatoio", "porta")
    dietro += casa(9.4, 14.8, 14.4, 5, "#E9B9A2", "#FFF4E8", "camini", "porta")
    dietro += casa(15.0, 21.2, 14, 4, "#B9D0D8", "#FBF8F0", "mansarda", "porta")
    dietro += casa(21.4, 27.0, 14.6, 5, "#F0D79C", "#FFFAEC", "verde", "porta")
    dietro += casa(27.2, 33.6, 14.2, 4, "#CFBDC5", "#FAF0EE", "serbatoio", "porta")
    costruisci("dietro", dietro)
    verde = []
    for x in range(-34, -9, 4):    # gli alberi dei giardini, davanti alle case dietro
        verde += albero(x + dadi.uniform(-1, 1), 12 + dadi.uniform(-0.6, 0.6), dadi.uniform(2.6, 3.8), 1.5, 4, 7)
    for x in (26.8, 30.5, 34.0):
        verde += albero(x + dadi.uniform(-0.6, 0.6), 9.5, dadi.uniform(3.0, 4.0), 1.6, 4, 7)
    costruisci("giardini", verde)


# ------------------------------------------------------------------ il cielo e i grattacieli

def cielo_intorno():
    """Mezzo cilindro grande dietro a tutto. I colori veri glieli dà il sito, secondo l'ora."""
    righe = 9
    vertici = []
    facce = []
    for colonna in range(16):
        for riga in range(righe - 1):
            # ogni riquadro ha i suoi quattro angoli: così resta girato verso l'interno (vedi costruisci)
            inizio = len(vertici)
            for avanti, su in ((0, 0), (1, 0), (1, 1), (0, 1)):
                giro = math.radians(-100 + 200 * (colonna + avanti) / 16)
                alto = -6 + 78 * (riga + su) / (righe - 1)
                vertici.append((95 * math.sin(giro), -30 + 95 * math.cos(giro), alto))
            facce.append((inizio, inizio + 1, inizio + 2, inizio + 3))
    cielo = costruisci("cielo", [((vertici, facce), tinta_sfumata("cielo", ["#E3F1F6", "#5896D6"]))])
    stendi_in_altezza(cielo, 0, 62)


def grattacielo(x, y, largo, alto, colore, vetri):
    """Una torre lontana, a gradini, con le finestre a caso. Di giorno è quasi del colore del cielo."""
    pezzi = [tra(x - largo / 2, x + largo / 2, y, y + 3, -0.4, alto, colore)]
    if dadi.random() < 0.5:
        pezzi.append(tra(x - largo * 0.3, x + largo * 0.3, y + 0.3, y + 3, alto, alto + dadi.uniform(1.5, 3.5), colore))
    elif dadi.random() < 0.5:
        pezzi.append(palo((x, y + 1, alto), (x, y + 1, alto + 4), 0.12, colore))
    for _ in range(vetri):
        vetro_x = x + dadi.uniform(-largo / 2 + 0.7, largo / 2 - 0.7)
        vetro_z = round(dadi.uniform(4, alto - 1.5) / 1.5) * 1.5
        acceso = dadi.choice(FINESTRE)
        pezzi.append(di_fronte(vetro_x - 0.32, vetro_x + 0.32, y - 0.05, vetro_z, vetro_z + 0.8, acceso, 1.0))
    return pezzi


def citta():
    """Tre file di torri, sempre più chiare e azzurre."""
    pezzi = []
    for y, colori, quanti, vetri, basso in ((30, ["#C2B9C2", "#D3C7BE", "#BBC3C8"], 15, 9, 13),
                                            (45, ["#C1C7D3", "#C6C3D0", "#BDC8D3"], 17, 11, 17),
                                            (58, ["#D0D9E4", "#D5D7E3"], 19, 0, 24)):
        for numero in range(quanti):
            x = -62 + 124 * numero / (quanti - 1) + dadi.uniform(-1.2, 1.2)
            alto = basso + dadi.uniform(0, 10)
            pezzi += grattacielo(x, y, dadi.uniform(4.5, 7.5), alto, dadi.choice(colori), vetri)
    costruisci("citta", pezzi)

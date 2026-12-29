# Besidely: costruisce da zero i quattro luoghi all'aperto dove si studia, ognuno con il suo monumento.
#
# Uso:
#   python crea_monumenti.py ID CARTELLA           salva luogo_<ID>.glb, pronto per il sito
#   python crea_monumenti.py ID CARTELLA bozza     lo stesso, con la luce più grossolana
#
# Metri, z in alto, il davanti verso -y (dove sta il pubblico), come in crea_luoghi.py.
# La piazzola dove ci si siede è uguale in tutti e quattro (vedi piazzola), cambiano i colori; dietro c'è il monumento,
# in scala ridotta: è lontano, e da vicino non ci va nessuno.

import math
import random

import bpy
from mathutils import Vector

from crea_luoghi import (costruisci, lampada_vera, lastra, lavagna, metti, mondo, pouf, prepara_finestre, salva,
                         scatola, stendi_in_altezza, tavolino, tinta_sfumata, vetro)
from crea_modelli import aggiungi_alla_scena, ciambella, colore_lineare, ellissoide, tornio, tubo
from crea_oggetti import colora, disco, gira, porta
from prepara_luogo import SOLO_DI_NOTTE

# Nelle stanze si guarda dall'alto e non si vede l'orizzonte. Qui la camera è più bassa: sopra le teste ci sono il
# monumento e il cielo.
CAMERA = (0, -7.9, 2.75)
CENTRO = (0, 0, 1.75)
SOLE = (-4.5, -7, 8.5)

# i gruppi (vedi separa_gruppi in prepara_luogo.py). Le piante stanno in un nodo loro: il sito le fa ondeggiare
VENTO = 1
# le pietre per terra sono sollevate di un dito sopra il terreno: se facessero ombra, le fughe verrebbero nere
SENZA_OMBRA = 2

dadi = random.Random(21)    # sempre gli stessi numeri a caso, a ogni giro


# ------------------------------------------------------------------ aiuti

def tra(x1, x2, y1, y2, z1, z2, colore, luce=0.0):
    """Una scatola a spigoli vivi, data da dove comincia a dove finisce."""
    centro = ((x1 + x2) / 2, (y1 + y2) / 2, (z1 + z2) / 2)
    return lastra(centro, (x2 - x1, y2 - y1, z2 - z1), colore, luce)


def asta(inizio, fine, grossa, colore):
    """Un listello quadrato da un punto a un altro."""
    da = Vector(inizio)
    a = Vector(fine)
    lunga = (a - da).length
    forma = lastra((0, 0, lunga / 2), (grossa, grossa, lunga), colore)[0]
    verso = (a - da).to_track_quat("Z", "Y").to_matrix().to_4x4()
    vertici = []
    for vertice in forma[0]:
        vertici.append(tuple(verso @ Vector(vertice) + da))
    return colora((vertici, forma[1]), colore)


def quadro(angoli, colore, luce=0.0):
    """Una faccia sola. Gli angoli vanno in senso antiorario per chi la guarda."""
    return colora((list(angoli), [tuple(range(len(angoli)))]), colore, luce)


def sposta_tutti(pezzi, x, y, z=0.0, giro=0.0):
    """Gli stessi pezzi, girati e portati in un altro punto."""
    portati = []
    for forma, colore in pezzi:
        portati.append((porta(gira(forma, z=giro), x, y, z), colore))
    return portati


def arcata(largo, alto, vuoto, alto_vuoto, fondo, colore, colore_buio=None):
    """Un pezzo di muro con un'apertura ad arco, il davanti a y = 0. Senza colore_buio attraverso si vede il cielo."""
    mezzo = largo / 2
    raggio = vuoto / 2
    imposta = alto_vuoto - raggio    # dove comincia la curva
    curva = []
    for passo in range(9):
        giro = math.pi * (1 - passo / 8)
        curva.append((raggio * math.cos(giro), imposta + raggio * math.sin(giro)))
    pezzi = []
    for x1, x2 in ((-mezzo, -raggio), (raggio, mezzo)):
        pezzi.append(quadro([(x1, 0, 0), (x2, 0, 0), (x2, 0, alto), (x1, 0, alto)], colore))
    for passo in range(8):
        xa, za = curva[passo]
        xb, zb = curva[passo + 1]
        pezzi.append(quadro([(xa, 0, za), (xb, 0, zb), (xb, 0, alto), (xa, 0, alto)], colore))
        pezzi.append(quadro([(xa, 0, za), (xa, fondo, za), (xb, fondo, zb), (xb, 0, zb)], colore))
    sinistra = [(-raggio, 0, 0), (-raggio, fondo, 0), (-raggio, fondo, imposta), (-raggio, 0, imposta)]
    destra = [(raggio, fondo, 0), (raggio, 0, 0), (raggio, 0, imposta), (raggio, fondo, imposta)]
    pezzi.append(quadro(sinistra, colore))
    pezzi.append(quadro(destra, colore))
    if colore_buio is not None:
        dietro = [(-raggio, fondo, 0), (raggio, fondo, 0), (raggio, fondo, alto_vuoto), (-raggio, fondo, alto_vuoto)]
        pezzi.append(quadro(dietro, colore_buio))
    return pezzi


def colonna(raggio, alto, colore, scanalature=12):
    """Un fusto scanalato, con base e capitello quadrati. Sta tra 0 e "alto"."""
    quanti = scanalature * 2
    basso = raggio * 0.35
    vertici = []
    for z, stretto in ((basso, 1.0), (alto - basso, 0.86)):
        for numero in range(quanti):
            giro = 2 * math.pi * numero / quanti
            largo = raggio * stretto * (1 - 0.1 * (numero % 2))
            vertici.append((largo * math.cos(giro), largo * math.sin(giro), z))
    facce = []
    for numero in range(quanti):
        dopo = (numero + 1) % quanti
        facce.append((numero, dopo, quanti + dopo, quanti + numero))
    lato = raggio * 2.5
    return [
        colora((vertici, facce), colore),
        lastra((0, 0, basso / 2), (lato, lato, basso), colore),
        lastra((0, 0, alto - basso / 2), (lato, lato, basso), colore),
    ]


def lampada_di_notte(x, y, z, potenza):
    lampada_vera(x, y, z, potenza, "#FFC27A", 0.15, SOLO_DI_NOTTE)


def al_vento(nome, pezzi):
    """Piante, bandiere: tutto quello che si muove un po'. Deve partire da terra, perché ondeggia di più in alto."""
    costruisci(nome, pezzi)["gruppo"] = VENTO


# ------------------------------------------------------------------ cielo, prato, piante

def cielo(colori, alto=30):
    """Mezzo cilindro grande dietro a tutto, sfumato dall'orizzonte in su."""
    vertici = []
    facce = []
    for colonna_numero in range(16):
        for riga in range(8):
            # ogni riquadro ha i suoi quattro angoli: così resta girato verso l'interno (vedi costruisci)
            inizio = len(vertici)
            for avanti, su in ((0, 0), (1, 0), (1, 1), (0, 1)):
                giro = math.radians(-100 + 200 * (colonna_numero + avanti) / 16)
                vertici.append((85 * math.sin(giro), -10 + 85 * math.cos(giro), -4 + 74 * (riga + su) / 8))
            facce.append((inizio, inizio + 1, inizio + 2, inizio + 3))
    volta = costruisci("cielo", [((vertici, facce), tinta_sfumata("cielo", colori))])
    stendi_in_altezza(volta, 0, alto)


def terreno(colore, colore_lontano):
    """Vicino a riquadri di due metri, lontano pezzi grandi: per la luce dipinta contano poco (vedi quanto_fitto)."""
    pezzi = []
    for colonna_numero in range(10):
        for riga in range(14):
            x = -10 + 2 * colonna_numero
            y = -20 + 2 * riga
            pezzi.append(quadro([(x, y, 0), (x + 2, y, 0), (x + 2, y + 2, 0), (x, y + 2, 0)], colore))
    for x1, x2, y1, y2 in ((-85, -10, -20, 8), (10, 85, -20, 8), (-85, 85, 8, 85)):
        pezzi.append(quadro([(x1, y1, 0), (x2, y1, 0), (x2, y2, 0), (x1, y2, 0)], colore_lontano))
    costruisci("terreno", pezzi)


def ciuffo(x, y, alto, colori):
    """Fili d'erba: triangoli stretti, girati verso chi guarda."""
    pezzi = []
    for numero in range(7):
        storto = (numero - 3) * 0.055
        piede = x + (numero - 3) * 0.022
        cima = (piede + storto + dadi.uniform(-0.02, 0.02), y - 0.05, alto * dadi.uniform(0.6, 1))
        pezzi.append(quadro([(piede - 0.016, y, 0), (piede + 0.016, y, 0), cima], dadi.choice(colori)))
    return pezzi


def fiore(x, y, alto, colore):
    pezzi = [quadro([(x - 0.006, y, 0), (x + 0.006, y, 0), (x + 0.006, y, alto), (x - 0.006, y, alto)], "#5F8F45")]
    for numero in range(5):
        giro = 2 * math.pi * numero / 5
        centro = (x + 0.035 * math.cos(giro), y + 0.035 * math.sin(giro), alto)
        pezzi.append(colora(ellissoide(centro, (0.03, 0.03, 0.012), 6, 3), colore))
    pezzi.append(colora(ellissoide((x, y, alto + 0.01), (0.018, 0.018, 0.014), 6, 4), "#F5C84B"))
    return pezzi


def fiorellino(x, y, alto, colore):
    """Un fiore visto da lontano: lo stelo e una pallina. Pochi triangoli, così ce ne stanno tanti."""
    stelo = quadro([(x - 0.008, y, 0), (x + 0.008, y, 0), (x + 0.008, y, alto), (x - 0.008, y, alto)], "#5F8F45")
    testa = ellissoide((x, y, alto), (0.048, 0.048, 0.04), 6, 3)
    return [stelo, colora(testa, colore)]


def macchia(x, y, raggio, quanti, colori_erba, colori_fiori):
    """I fiori non crescono sparsi: stanno a macchie, fitti in mezzo, con l'erba più alta attorno."""
    pezzi = []
    for numero in range(quanti):
        giro = dadi.uniform(0, 2 * math.pi)
        lontano = raggio * dadi.uniform(0, 1)
        qui_x = x + lontano * math.cos(giro)
        qui_y = y + lontano * math.sin(giro) * 0.6
        if numero % 3 == 0:
            pezzi += ciuffo(qui_x, qui_y, dadi.uniform(0.18, 0.34), colori_erba)
        else:
            pezzi += fiorellino(qui_x, qui_y, dadi.uniform(0.14, 0.32), dadi.choice(colori_fiori))
    return pezzi


def cespuglio(x, y, raggio, colori, colori_fiori):
    """Tre cupole verdi appoggiate a terra, con i fiori sopra."""
    pezzi = []
    for lato, davanti, grande in ((0, 0, 1.0), (-0.62, -0.1, 0.72), (0.6, -0.16, 0.66)):
        cupola = raggio * grande
        cx = x + lato * raggio
        cy = y + davanti * raggio
        forma = ellissoide((cx, cy, cupola * 0.55), (cupola * 0.8, cupola * 0.75, cupola * 0.6), 11, 6)
        pezzi.append(colora(forma, dadi.choice(colori)))
        for _ in range(7):
            giro = dadi.uniform(math.pi, 2 * math.pi)    # solo dalla parte che si vede
            su = dadi.uniform(0.15, 1.2)
            fuori = math.cos(su)
            centro = (cx + cupola * 0.8 * fuori * math.cos(giro), cy + cupola * 0.75 * fuori * math.sin(giro),
                      cupola * (0.55 + 0.6 * math.sin(su)))
            grosso = dadi.uniform(0.055, 0.09)
            pezzi.append(colora(ellissoide(centro, (grosso, grosso, grosso * 0.8), 6, 3), dadi.choice(colori_fiori)))
    return pezzi


def lavanda(x, y, alto):
    """Un cespo di spighe viola, aperte a ventaglio."""
    pezzi = []
    for numero in range(9):
        storto = (numero - 4) * 0.05
        piede = (x + storto * 0.4, y + dadi.uniform(-0.05, 0.05), 0)
        cima = (x + storto * 1.6, y + dadi.uniform(-0.08, 0.08), alto * dadi.uniform(0.75, 1))
        gambo = [piede, (piede[0] + 0.014, piede[1], 0), (cima[0] + 0.014, cima[1], cima[2]), cima]
        pezzi.append(quadro(gambo, "#6F8F52"))
        spiga = ellissoide(cima, (0.028, 0.028, 0.09), 5, 2)
        pezzi.append(colora(spiga, dadi.choice(["#8E6FC0", "#7C5FB4", "#A183CE"])))
    return pezzi


def macchia_di_prato(x, y, raggio_x, raggio_y, colore, alto=0.012):
    """Un'isola d'erba tonda sopra la terra."""
    punti = []
    for numero in range(28):
        giro = 2 * math.pi * numero / 28
        largo = 1 + 0.05 * math.sin(3 * giro) + 0.04 * math.sin(5 * giro + 1)
        punti.append((x + raggio_x * largo * math.cos(giro), y + raggio_y * largo * math.sin(giro), alto))
    return quadro(punti, colore)


def erba_e_fiori(quanti_ciuffi, quanti_fiori, colori_erba, colori_fiori):
    """Sparsi attorno alla piazzola: mai dove si cammina o ci si siede."""
    pezzi = []
    messi = 0
    while messi < quanti_ciuffi + quanti_fiori:
        x = dadi.uniform(-7, 7)
        y = dadi.uniform(-4.2, 6)
        if abs(x) < 3.1 and y > -2.7:
            continue
        if y > -0.9 and abs(x) < 5.3 and y < 2.6:
            continue
        if messi < quanti_ciuffi:
            pezzi += ciuffo(x, y, dadi.uniform(0.16, 0.3), colori_erba)
        else:
            pezzi += fiore(x, y, dadi.uniform(0.14, 0.24), dadi.choice(colori_fiori))
        messi += 1
    al_vento("erba", pezzi)


def pino(x, y, alto, largo):
    """Il pino a ombrello di Roma."""
    tronco = "#8A5638"
    verde = ["#4F7F45", "#44733D", "#5B8B4C"]
    pezzi = [colora(tubo([(x, y, 0), (x + 0.1, y, alto * 0.5), (x, y, alto * 0.86)], [0.24, 0.17, 0.13], 10), tronco)]
    for lato_x, lato_y in ((-0.5, 0), (0.52, 0.1), (0.05, -0.5), (0.1, 0.5)):
        ramo = [(x, y, alto * 0.62), (x + lato_x * largo * 0.55, y + lato_y * largo * 0.55, alto * 0.9)]
        pezzi.append(colora(tubo(ramo, [0.09, 0.06], 8, 1), tronco))
    chioma = [(0, 0, 0.62), (-0.48, 0, 0.48), (0.5, 0.05, 0.46), (0.05, -0.42, 0.5), (-0.05, 0.45, 0.45)]
    for numero in range(len(chioma)):
        lato_x, lato_y, raggio = chioma[numero]
        centro = (x + lato_x * largo, y + lato_y * largo, alto * 0.95 + 0.08 * numero)
        raggi = (raggio * largo, raggio * largo, largo * 0.2)
        pezzi.append(colora(ellissoide(centro, raggi, 18, 8), verde[numero % 3]))
    return pezzi


def cipresso(x, y, alto, raggio):
    profilo = [(0, alto), (raggio * 0.4, alto * 0.82), (raggio * 0.9, alto * 0.45), (raggio, alto * 0.25),
               (raggio * 0.6, alto * 0.06), (0, alto * 0.04)]
    chioma = porta(tornio(profilo, 16, 2, quadrato=2), x, y, 0)
    return [colora(chioma, dadi.choice(["#3F7048", "#4A7B4C"])), asta((x, y, 0), (x, y, alto * 0.1), 0.2, "#8A5638")]


# ------------------------------------------------------------------ la piazzola, uguale per tutti

def coperta(largo, fondo, colore, chiaro):
    """La coperta da picnic a righe, con il centro nell'origine."""
    pezzi = []
    righe = 13
    for numero in range(righe):
        x1 = -largo / 2 + largo * numero / righe
        tinta = colore
        if numero % 2 == 1:
            tinta = chiaro
        # alta tre centimetri: più bassa, le pietre della piazza le spuntavano attraverso
        pezzi.append(tra(x1, x1 + largo / righe, -fondo / 2, fondo / 2, 0, 0.032, tinta))
    return pezzi


def panca(largo, colore, colore_cuscino):
    """L'origine è in mezzo alla seduta. Ci si siede a 0,43."""
    pezzi = [
        scatola((0, 0, 0.345), (largo, 0.46, 0.07), colore, tondo=0.15),
        scatola((-largo * 0.26, 0, 0.405), (largo * 0.42, 0.42, 0.07), colore_cuscino, tondo=0.4, passi=2),
        scatola((largo * 0.26, 0, 0.405), (largo * 0.42, 0.42, 0.07), colore_cuscino, tondo=0.4, passi=2),
    ]
    for x in (-largo / 2 + 0.18, largo / 2 - 0.18):
        pezzi.append(scatola((x, 0, 0.16), (0.09, 0.38, 0.32), colore, tondo=0.1))
    return pezzi


def sgabello(raggio, colore, colore_cuscino):
    """Ci si siede a 0,4."""
    return [
        colora(disco(raggio, 0.06, 0.29), colore),
        colora(ellissoide((0, 0, 0.36), (raggio * 0.94, raggio * 0.94, 0.05), 24, 8), colore_cuscino),
        colora(tubo([(-raggio * 0.6, -0.12, 0.3), (-raggio * 0.75, -0.18, 0.02)], [0.03, 0.022], 8, 1), colore),
        colora(tubo([(raggio * 0.6, -0.12, 0.3), (raggio * 0.75, -0.18, 0.02)], [0.03, 0.022], 8, 1), colore),
        colora(tubo([(0, raggio * 0.6, 0.3), (0, raggio * 0.8, 0.02)], [0.03, 0.022], 8, 1), colore),
    ]


def cassa(largo, fondo, alto, colore, colore_scuro):
    """Una cassetta di legno rovesciata: sopra ci stanno due oggetti guadagnati."""
    pezzi = [tra(-largo / 2 + 0.03, largo / 2 - 0.03, -fondo / 2 + 0.03, fondo / 2, 0, alto - 0.03, colore_scuro)]
    pezzi.append(scatola((0, 0, alto - 0.03), (largo, fondo, 0.06), colore, tondo=0.1))
    for z in (0.09, 0.24, 0.39):
        if z < alto - 0.08:
            davanti = -fondo / 2 + 0.005
            pezzi.append(tra(-largo / 2, largo / 2, davanti, davanti + 0.03, z - 0.055, z + 0.055, colore))
    return pezzi


def quinta(largo, alto, colore):
    """Due pali con una traversa. In cima si appendono lucine e festoni. L'origine è in mezzo, per terra."""
    pezzi = []
    for lato in (-1, 1):
        x = lato * largo / 2
        pezzi.append(scatola((x, 0, alto / 2), (0.1, 0.1, alto), colore, tondo=0.1))
        pezzi.append(scatola((x, 0, 0.04), (0.16, 0.6, 0.08), colore, tondo=0.2))
    pezzi.append(scatola((0, 0, alto - 0.1), (largo + 0.4, 0.08, 0.1), colore, tondo=0.1))
    return pezzi


def graticcio(largo, basso, alto, colore):
    """Listelli incrociati, dove si appendono gli oggetti da parete."""
    pezzi = []
    for numero in range(9):
        x = -largo / 2 + largo * numero / 8
        pezzi.append(tra(x - 0.018, x + 0.018, 0, 0.02, basso, alto, colore))
    for numero in range(7):
        z = basso + (alto - basso) * numero / 6
        pezzi.append(tra(-largo / 2, largo / 2, -0.02, 0, z - 0.018, z + 0.018, colore))
    return pezzi


def piazzola(legno, colore_coperta, colori):
    """Posti, coperta, tavolino, lavagna e graticcio. "colori" sono quelli di panca, sgabelli e cuscini.

    Restituisce le misure per prepara_luogo.py: mancano solo le luci.
    """
    scuro = "#7A4A2C"
    metti(coperta(4.7, 2.7, colore_coperta, "#FBEFDC"), 0, -0.85, 0.002)
    metti(panca(2.1, legno, colori[0]), 0, 0.63)
    metti(sgabello(0.33, legno, colori[1]), -1.55, -0.43, giro=24)
    metti(sgabello(0.33, legno, colori[2]), 1.6, -0.38, giro=-24)
    metti(pouf(0.44, 0.22, colori[3], "#FBEFDC"), -2.2, -1.5)
    metti(pouf(0.44, 0.22, colori[4], "#FBEFDC"), 2.25, -1.5)
    metti(tavolino(1.25, 0.55, 0.34, legno), 0, -0.75, 0.02)

    # a sinistra il graticcio, a destra la lavagna: in mezzo resta il monumento. Il graticcio è più basso degli occhi
    # di chi guarda (2,75): sopra si vede il resto del panorama
    metti(quinta(2.75, 2.85, legno), -3.4, 2.15)
    metti(graticcio(2.65, 0.4, 2.15, legno), -3.4, 2.13)
    metti(quinta(2.3, 3.5, legno), 2.55, 2.15)
    metti(lavagna(1.84, 1.38, legno, "#FFFFFF"), 2.55, 2.1, 2.2)
    metti(cassa(1.3, 0.46, 0.5, legno, scuro), -3.2, 1.62)
    metti(cassa(1.3, 0.46, 0.5, legno, scuro), 2.55, 1.62)
    # una lanterna su ogni palo: la sera la luce sui visi viene da qui
    lanterne = []
    for x, z in ((-4.78, 2.1), (-2.02, 2.1), (1.4, 2.72), (3.7, 2.72)):
        lanterne += luce_del_lampione(x, 1.96, z, 0.11, scuro)
        lampada_di_notte(x, 1.75, z + 0.1, 45)
    costruisci("lanterne", lanterne)
    return {
        "posti": [(-0.55, 0.6, 0.43, 8), (0.55, 0.6, 0.43, -8), (-1.55, -0.45, 0.4, 24), (1.6, -0.4, 0.4, -24),
                  (-2.2, -1.5, 0.21, 36), (2.25, -1.5, 0.21, -36)],
        "in_piedi": (4.05, 1.75, 0, -30),
        "lavagna": (2.55, 2.055, 2.2, 0, 1.84, 1.38),
        "schermo": (-3.4, 1.95, 2.2, 0, 2.3, 1.3),
        "punti": {
            "tappeto": [(0, -0.85, 0.038, 0)],
            # niente davanti a chi spiega. Con qualcuno alla lavagna Luogo3D.tsx salta le soste davanti
            "terra": [(-3.4, -0.35, 0, 20), (2.75, 0.5, 0, -15), (-1.5, 1.8, 0, 0), (0.95, 1.8, 0, 0),
                      (-4.35, 0.95, 0, 25), (0, 2.1, 0, 0)],
            "piano": [(0.3, -0.75, 0.36, 0), (-3.5, 1.62, 0.5, 0), (2.25, 1.62, 0.5, 0), (-2.9, 1.62, 0.5, 0),
                      (-0.3, -0.75, 0.36, 0), (2.85, 1.62, 0.5, 0)],
            "parete": [(-3.4, 2.1, 1.7, 0), (-4.28, 2.1, 1.7, 0), (-2.52, 2.1, 1.7, 0), (-3.85, 2.1, 0.85, 0),
                       (-2.95, 2.1, 0.85, 0)],
            "appeso": [(-3.4, 2.1, 2.7, 0), (2.55, 2.1, 3.36, 0)],
        },
        "ingresso": (-5.8, 0.4, 0, 80),
        "soste": [(-3.8, 0.7, 0, 70), (3.8, 0.3, 0, -75), (-3.3, -0.9, 0, 95), (3.4, -0.8, 0, -95)],
        "ingombri": [(0, 0.63, 0, 2.1, 0.5), (-1.55, -0.43, 24, 0.66, 0.66), (1.6, -0.38, -24, 0.66, 0.66),
                     (-2.2, -1.5, 0, 0.88, 0.88), (2.25, -1.5, 0, 0.88, 0.88), (0, -0.75, 0, 1.25, 0.55),
                     (-3.4, 2.15, 0, 2.9, 0.2), (2.55, 2.15, 0, 2.4, 0.2), (-3.2, 1.62, 0, 1.3, 0.46),
                     (2.55, 1.62, 0, 1.3, 0.46)],
        "camera": CAMERA, "centro": CENTRO, "sole": SOLE, "togli": [], "senza_ombra": (SENZA_OMBRA, SENZA_OMBRA),
        "gruppi": [("vento", (0, 0, 0), None)], "sfumati": VENTO,
    }


def luce_del_giorno(colore, forza, colore_cielo, forza_cielo):
    """Il sole vero, dalla stessa parte di quello del sito: le ombre dei mobili e delle persone vanno insieme."""
    dati = bpy.data.lights.new("sole", "SUN")
    dati.energy = forza
    dati.angle = math.radians(5)
    dati.color = colore_lineare(colore)[:3]
    lampada = aggiungi_alla_scena("sole_vero", dati, (0, 0, 0), None)
    lampada.rotation_euler = (Vector(SOLE) - Vector(CENTRO)).to_track_quat("Z", "Y").to_euler()
    mondo(colore_cielo, forza_cielo)


def quanto_fitto(centro):
    """Attorno a chi studia la luce è dettagliata; davanti e lontano bastano pochi punti.

    Non troppo pochi: una faccia più stretta di un punto prende il colore del pezzo che ha accanto, anche nero.
    """
    if abs(centro.x) < 5.5 and -3 < centro.y < 3:
        return 1
    if centro.y < 9 and abs(centro.x) < 12:
        return 0.35
    if centro.y < 40 or centro.z > 0.5:    # in fondo solo il terreno può averne meno: nuvole e palazzi no
        return 0.16
    return 0.06


# ------------------------------------------------------------------ Roma: il Colosseo

TRAVERTINO = "#EBD3A8"
TRAVERTINO_SCURO = "#D8BA8A"
COTTO = "#C4714C"
COTTO_SCURO = "#A85A3C"
BUIO = "#6B4630"


def sull_ovale(gradi, raggio_x, raggio_y, centro):
    """Un punto dell'ovale (0 = verso chi guarda, positivo verso destra) e da che parte guarda il muro lì."""
    giro = math.radians(gradi)
    x = centro[0] + raggio_x * math.sin(giro)
    y = centro[1] - raggio_y * math.cos(giro)
    verso = math.degrees(math.atan2(math.sin(giro) / raggio_x, math.cos(giro) / raggio_y))
    return x, y, verso


def campata(largo, piani, attico, colore):
    """Un arco per piano, le mezze colonne e le cornici. "attico" aggiunge l'ultimo piano, chiuso."""
    alto = 2.0
    pezzi = []
    for piano in range(piani):
        z = alto * piano
        buio = BUIO
        if piano == 2:
            buio = None    # all'ultimo piano di archi si vede il cielo
        for forma, tinta in arcata(largo + 0.02, alto, largo * 0.56, alto * 0.74, 0.7, colore, buio):
            pezzi.append((porta(forma, 0, 0, z), tinta))
        fusto = tornio([(0, alto - 0.2), (0.11, alto - 0.2), (0.11, 0.1), (0, 0.1)], 8, 1, quadrato=2)
        pezzi.append(colora(porta(fusto, -largo / 2, 0, z), TRAVERTINO))
        pezzi.append(tra(-largo / 2 - 0.16, -largo / 2 + 0.16, -0.17, 0, z + alto - 0.32, z + alto - 0.2, TRAVERTINO))
        pezzi.append(tra(-largo / 2 - 0.16, -largo / 2 + 0.16, -0.17, 0, z, z + 0.12, TRAVERTINO))
        pezzi.append(tra(-largo / 2 - 0.03, largo / 2 + 0.03, -0.24, 0.1, z + alto - 0.2, z + alto - 0.02, TRAVERTINO))
    if attico:
        z = alto * piani
        pezzi.append(tra(-largo / 2 - 0.02, largo / 2 + 0.02, 0, 0.5, z, z + 2.3, colore))
        pezzi.append(tra(-largo / 2 - 0.09, -largo / 2 + 0.09, -0.08, 0, z, z + 2.1, TRAVERTINO))
        pezzi.append(tra(-0.17, 0.17, -0.012, 0, z + 0.75, z + 1.2, BUIO))
        for _ in range(5):    # qualche pietra di un altro tono
            x = dadi.uniform(-largo / 2 + 0.25, largo / 2 - 0.25)
            su = z + 0.15 + 0.22 * dadi.randrange(8)
            if abs(x) > 0.36 or su < z + 0.5 or su > z + 1.25:
                pezzi.append(tra(x - 0.16, x + 0.16, -0.012, 0, su, su + 0.19, TRAVERTINO_SCURO))
        for numero in range(3):    # le mensole sotto il bordo
            x = -largo / 2 + largo * (numero + 0.5) / 3
            pezzi.append(tra(x - 0.07, x + 0.07, -0.16, 0, z + 1.6, z + 1.78, TRAVERTINO))
        pezzi.append(tra(-largo / 2 - 0.04, largo / 2 + 0.04, -0.26, 0.5, z + 2.12, z + 2.34, TRAVERTINO))
    return pezzi


def anfiteatro(centro):
    raggio_x = 11.0
    raggio_y = 9.0
    passo = 9
    pezzi = []
    for numero in range(-11, 12):
        gradi = numero * passo - 6
        x, y, verso = sull_ovale(gradi, raggio_x, raggio_y, centro)
        xa, ya, _ = sull_ovale(gradi - passo / 2, raggio_x, raggio_y, centro)
        xb, yb, _ = sull_ovale(gradi + passo / 2, raggio_x, raggio_y, centro)
        largo = math.hypot(xb - xa, yb - ya)
        # metà è ancora alta quattro piani, dall'altra parte il muro di fuori è caduto e restano due piani
        if numero <= -1:
            colore = TRAVERTINO
            if numero >= -2:
                colore = COTTO
            bay = campata(largo, 3, True, colore)
        else:
            colore = COTTO
            if numero % 3 == 0:
                colore = TRAVERTINO
            bay = campata(largo, 2, False, colore)
        pezzi += sposta_tutti(bay, x, y, 0, verso)
    costruisci("anfiteatro", pezzi)

    # il muro di dentro, di mattoni, che spunta dove quello di fuori non c'è più
    dentro = []
    for numero in range(0, 12):
        gradi = numero * passo - 1
        x, y, verso = sull_ovale(gradi, 9.4, 7.4, centro)
        muro = [
            tra(-0.85, 0.85, 0, 0.5, 3.4, 6.1, COTTO_SCURO),
            tra(-0.88, 0.88, -0.1, 0.5, 6.1, 6.28, COTTO),
            tra(-0.14, 0.14, -0.012, 0, 4.95, 5.35, BUIO),
            tra(0.8, 0.88, -0.09, 0, 3.4, 6.1, COTTO),
        ]
        dentro += sposta_tutti(muro, x, y, 0, verso)
    costruisci("muro_di_dentro", dentro)

    # lo sperone di mattoni che regge la parte alta, tagliato in diagonale
    x, y, verso = sull_ovale(-10.5, raggio_x, raggio_y, centro)
    sagoma = [(0, 4.0), (3.0, 4.0), (1.75, 6.3), (1.45, 6.3), (0.35, 8.2), (0, 8.2)]
    davanti = []
    for sx, sz in sagoma:
        davanti.append((sx, -0.02, sz))
    sperone = [quadro(davanti, COTTO)]
    for numero in range(len(sagoma)):
        xa, za = sagoma[numero]
        xb, zb = sagoma[(numero + 1) % len(sagoma)]
        sperone.append(quadro([(xa, -0.02, za), (xa, 0.6, za), (xb, 0.6, zb), (xb, -0.02, zb)], COTTO))
    for numero in range(1, 13):    # i corsi di mattoni
        z = 4.0 + 0.32 * numero
        if z < 6.3:
            fine = 3.0 - 1.25 * (z - 4.0) / 2.3
        else:
            fine = 1.45 - 1.1 * (z - 6.3) / 1.9
        sperone.append(tra(0.02, fine - 0.03, -0.035, -0.02, z, z + 0.035, COTTO_SCURO))
    metti(sperone, x, y, 0, verso)

    # la cancellata tutto intorno
    ferro = "#6A4A3E"
    inferriata = []
    for numero in range(66):
        gradi = -99 + 3 * numero
        x, y, verso = sull_ovale(gradi, raggio_x + 1.6, raggio_y + 1.6, centro)
        inferriata += sposta_tutti([tra(-0.02, 0.02, -0.02, 0.02, 0, 0.85, ferro)], x, y, 0, verso)
        for z in (0.2, 0.7):
            traversa = [tra(-0.36, 0.36, -0.012, 0.012, z, z + 0.04, ferro)]
            inferriata += sposta_tutti(traversa, x, y, 0, verso)
    costruisci("cancellata", inferriata)


def lampade_del_colosseo(centro):
    """Una dentro ogni arco dei primi due piani, tra il davanti e il fondo scuro: la sera si accende da dentro."""
    for numero in range(-9, 10):
        x, y, _ = sull_ovale(numero * 9 - 6, 10.65, 8.65, centro)
        for z in (1.0, 3.0):
            lampada_di_notte(x, y, z, 22)


def arco_di_costantino():
    """Tre archi, quattro colonne e l'attico. Il davanti guarda -y, l'origine è in mezzo, per terra."""
    pezzi = []
    for x, largo, vuoto, alto_vuoto in ((-2.35, 1.9, 1.05, 2.2), (0, 2.8, 1.8, 3.4), (2.35, 1.9, 1.05, 2.2)):
        for forma, tinta in arcata(largo, 4.2, vuoto, alto_vuoto, 1.5, TRAVERTINO):
            pezzi.append((porta(forma, x, 0, 0), tinta))
    for x in (-3.15, -1.42, 1.42, 3.15):
        pezzi += sposta_tutti(colonna(0.17, 3.7, COTTO, 8), x, -0.32)
        pezzi.append(tra(x - 0.24, x + 0.24, -0.56, 0, 3.7, 4.2, TRAVERTINO))
        pezzi.append(tra(x - 0.19, x + 0.19, -0.5, 0, 4.42, 5.9, TRAVERTINO_SCURO))
    for x in (-2.7, -2.0, 2.0, 2.7):    # i tondi sopra gli archi piccoli
        pezzi.append(colora(porta(gira(disco(0.27, 0.05), x=90), x, -0.01, 3.0), TRAVERTINO_SCURO))
    pezzi.append(tra(-3.5, 3.5, -0.2, 1.7, 4.2, 4.42, TRAVERTINO))
    pezzi.append(tra(-3.35, 3.35, 0, 1.5, 4.42, 6.0, TRAVERTINO))
    pezzi.append(tra(-3.55, 3.55, -0.55, 1.75, 6.0, 6.2, TRAVERTINO))
    pezzi.append(tra(-1.1, 1.1, -0.04, 0, 4.65, 5.8, "#F5E4C2"))
    for numero in range(4):    # l'iscrizione
        pezzi.append(tra(-0.9, 0.9, -0.05, -0.04, 4.8 + 0.24 * numero, 4.86 + 0.24 * numero, TRAVERTINO_SCURO))
    return pezzi


def casa_romana(x, y, largo, alto, colore):
    pezzi = [
        tra(x - largo / 2, x + largo / 2, y, y + 4, 0, alto, colore),
        scatola((x, y + 2, alto + 0.12), (largo + 0.6, 4.6, 0.3), "#C4573A", tondo=0.2),
    ]
    file = max(1, round(alto / 1.5))
    colonne = max(2, round(largo / 1.5))
    for riga in range(file):
        for numero in range(colonne):
            mezzo = x - largo / 2 + largo * (numero + 0.5) / colonne
            z = alto * (riga + 0.35) / file
            pezzi.append(tra(mezzo - 0.2, mezzo + 0.2, y - 0.03, y, z, z + 0.7, vetro(dadi, BUIO)))
            for lato in (-1, 1):
                anta = mezzo + lato * 0.3
                pezzi.append(tra(anta - 0.09, anta + 0.09, y - 0.05, y, z, z + 0.7, "#5E8A5C"))
    return pezzi


def rovine():
    """Colonne spezzate, rocchi per terra e blocchi, a sinistra e a destra della piazzola."""
    pietra = "#F1DEBB"
    pezzi = sposta_tutti(colonna(0.36, 2.5, pietra, 11), -6.0, 5.6)
    pezzi += sposta_tutti(colonna(0.34, 1.7, pietra, 11), -7.1, 5.0)
    pezzi += sposta_tutti(colonna(0.34, 1.3, pietra, 11), 6.9, 6.2)
    for x, y, lungo, raggio, giro in ((-4.9, 4.2, 1.5, 0.36, 12), (6.0, 4.6, 1.3, 0.33, -20)):
        mezzo = lungo / 2
        rocchio = tornio([(0, mezzo), (raggio, mezzo), (raggio, -mezzo), (0, -mezzo)], 22, 1, quadrato=2)
        pezzi.append(colora(porta(gira(gira(rocchio, y=90), z=giro), x, y, raggio), pietra))
    for x, y, largo in ((-8.3, 6.8, 0.9), (-2.4, 7.5, 0.8), (8.4, 5.2, 1.0), (3.4, 9.5, 0.9)):
        pezzi.append(scatola((x, y, 0.22), (largo, 0.6, 0.44), pietra, tondo=0.12))
    costruisci("rovine", pezzi)
    edera = []
    for x, y, z, raggio in ((-6.2, 5.35, 2.5, 0.3), (-7.0, 4.75, 1.72, 0.34), (6.75, 5.95, 1.32, 0.33),
                            (-5.4, 4.0, 0.6, 0.26), (6.5, 4.35, 0.6, 0.25)):
        edera += chioma(x, y, z, raggio, ["#5F8F45", "#6F9E4C", "#4F7F45"])
    al_vento("edera", edera)


def giardino_del_colosseo():
    """Le macchie di fiori sul prato, due giardini ai lati della strada, le siepi di lavanda, i lampioni."""
    erba = ["#7E9C46", "#8FA94F", "#6F8E3E", "#9DB45A"]
    papaveri = ["#E0503A", "#EB6A48", "#E0503A", "#FFF3DC"]
    campo = ["#F4C542", "#FFF3DC", "#F2A7B8", "#E0503A"]
    verdi = ["#5B8B4C", "#4F7F45", "#6A9A52"]
    oleandro = ["#EE8FA8", "#F7C4CF", "#E46F8E"]

    isole = []
    for x, y, raggio_x, raggio_y in ((-9.6, 9.3, 4.6, 3.3), (8.3, 9.9, 5.2, 3.6), (-12.5, 17.0, 4.2, 2.4),
                                     (10.6, 18.0, 4.6, 2.2), (-14, 24.5, 4.6, 2.2), (-25, 22, 8, 5), (24, 16, 7, 5)):
        isole.append(macchia_di_prato(x, y, raggio_x, raggio_y, "#A3B566"))
    costruisci("isole", isole)["gruppo"] = SENZA_OMBRA

    piante = []
    # vicino: davanti e ai lati della coperta, e dietro la panca
    for x, y, raggio, quanti in ((-4.4, -3.1, 0.8, 23), (4.5, -3.1, 0.8, 23), (-1.5, -3.75, 0.9, 15),
                                 (1.7, -3.8, 0.9, 15), (-5.9, -1.3, 0.8, 20), (6.0, -1.2, 0.8, 20),
                                 (-6.9, 1.0, 0.9, 20), (7.0, 1.2, 0.9, 20), (-1.0, 3.7, 1.1, 27), (0.9, 4.1, 0.8, 18),
                                 (-5.6, 3.2, 0.7, 16), (4.9, 3.5, 0.9, 23), (6.3, 3.3, 0.6, 14), (3.2, 4.3, 0.7, 14),
                                 (-2.6, -2.6, 0.35, 11), (2.6, -2.6, 0.35, 11), (-3.2, 3.6, 0.7, 16)):
        piante += macchia(x, y, raggio, quanti, erba, papaveri)
    # ancora più avanti: li vede solo il telefono, che guarda da più lontano
    for x, y, raggio, quanti in ((-1.9, -4.9, 0.7, 18), (0.2, -5.3, 0.8, 18), (2.0, -4.9, 0.7, 18),
                                 (-1.0, -6.2, 0.7, 15), (1.1, -6.3, 0.7, 15)):
        piante += macchia(x, y, raggio, quanti, erba, papaveri)
    # in mezzo: i due giardini
    for x, y, raggio, quanti in ((-8.6, 7.6, 1.1, 30), (-11.4, 9.0, 1.2, 27), (-6.4, 9.2, 0.9, 23), (6.2, 7.9, 1.1, 24),
                                 (8.9, 9.6, 1.2, 31), (11.6, 9.4, 1.1, 27), (5.0, 10.4, 0.9, 16),
                                 (-12.6, 16.0, 1.2, 24),
                                 (10.6, 17.2, 1.2, 24), (-8.4, 5.6, 0.7, 16), (8.6, 6.7, 0.8, 18)):
        piante += macchia(x, y, raggio, quanti, erba, campo)
    for x, y, raggio in ((-6.5, 8.0, 0.62), (-10.8, 7.7, 0.8), (-12.9, 9.7, 0.95), (4.4, 7.7, 0.6), (7.4, 7.9, 0.72),
                         (10.6, 8.0, 0.85), (13.0, 10.2, 0.95), (-9.9, 15.4, 0.75), (-14.6, 15.8, 0.95),
                         (8.2, 17.0, 0.7), (12.9, 19.0, 0.9), (-11.2, 23.6, 0.9), (-16.0, 23.4, 1.0),
                         (-5.7, 3.0, 0.42), (5.6, 3.1, 0.42)):
        piante += cespuglio(x, y, raggio, verdi, oleandro)
    for numero in range(17):    # lungo la strada, che va in obliquo
        y = 5.5 + 0.54 * numero
        piante += lavanda(-4.05 - 0.18 * (y - 4.9), y, dadi.uniform(0.42, 0.54))
        piante += lavanda(2.25 - 0.18 * (y - 4.9), y, dadi.uniform(0.42, 0.54))
    ulivo = ["#8FA37A", "#9DB088", "#7F946C"]
    piante += albero(-12.4, 11.0, 2.0, 0.95, ulivo) + albero(11.9, 12.3, 2.1, 1.0, ulivo)
    piante += pino(-17.0, 20.5, 7.4, 3.3)
    al_vento("giardino", piante)

    lampioni = []
    for x, y, alto in ((-5.0, 8.7, 2.3), (-5.65, 12.3, 2.2), (1.85, 8.7, 2.3), (1.2, 12.3, 2.2), (-9.0, 16.4, 2.0),
                       (7.4, 14.6, 2.1), (-6.6, 21.2, 1.9), (3.4, 21.0, 1.9), (-13.4, 14.2, 2.0), (12.8, 15.0, 2.0)):
        lampioni += lampione(x, y, alto, 1, "#3B3A40")
        lampada_di_notte(x, y - 0.3, alto + 0.1, 60)
    costruisci("lampioni", lampioni)


def colosseo():
    """Roma al tramonto: il Colosseo, l'Arco di Costantino, pini e cipressi."""
    prato = "#98B56E"
    cielo(["#F7DCA6", "#F6CFA0", "#F2B79A", "#E79F98", "#C98AA0", "#A57BA6"])
    terreno(prato, "#D8AE7C")
    # la strada di pietra che porta al Colosseo, e la terra battuta attorno al prato
    prepara_finestre(BUIO)
    strada = [quadro([(-3.7, 4.9, 0.014), (1.9, 4.9, 0.014), (0.1, 14.8, 0.014), (-5.5, 14.8, 0.014)], "#8F7B72")]
    for riga in range(16):
        for colonna_numero in range(9):
            x = -3.4 + 0.62 * colonna_numero - 0.12 * riga
            y = 5.2 + 0.62 * riga
            tinta = dadi.choice(["#A88F86", "#B59C90", "#9C847E", "#BFA799"])
            pietra = [(x - 0.29, y - 0.29, 0.02), (x + 0.29, y - 0.29, 0.02), (x + 0.29, y + 0.29, 0.02),
                      (x - 0.29, y + 0.29, 0.02)]
            strada.append(quadro(pietra, tinta))
    metti(strada, 0, 0, gruppo=SENZA_OMBRA)
    bordo = [colora(porta(ciambella((0, 0, 0), 9.2, 5.6, 0.12, 48, 6, alto=0.5), 0, -0.4, 0.0), "#F0D7AE")]
    costruisci("bordo", bordo)
    anfiteatro((-0.5, 32))
    metti(arco_di_costantino(), 15, 28, giro=-22)
    rovine()
    alberi = pino(-11.8, 14, 6.6, 3.2) + pino(-9.6, 10.5, 5.6, 2.6)
    alberi += pino(12.2, 16.5, 6.2, 2.9) + pino(19, 22, 7.6, 3.4)
    alberi += cipresso(-7.6, 11, 4.9, 0.75) + cipresso(-12.6, 18, 6.0, 0.9) + cipresso(10.6, 20, 5.2, 0.8)
    alberi += cipresso(9.4, 21.5, 4.6, 0.75)
    al_vento("alberi", alberi)
    case = casa_romana(-21, 33, 7, 6.5, "#E08E5A") + casa_romana(-16.5, 38, 5, 5.4, "#D97F56")
    case += casa_romana(14, 42, 6, 4.6, "#E39A62") + casa_romana(24, 38, 8, 5.8, "#D97F56")
    costruisci("case", case)
    colli = []
    for x, largo, alto in ((-34, 22, 6.5), (2, 26, 5), (30, 24, 7)):
        colli.append(colora(ellissoide((x, 66, 0), (largo, 6, alto), 28, 12), "#E3A98C"))
    costruisci("colli", colli)
    erba_e_fiori(120, 40, ["#7E9C46", "#8FA94F", "#6F8E3E"], ["#E0503A", "#EB6A48"])
    giardino_del_colosseo()
    lampade_del_colosseo((-0.5, 32))
    lampada_di_notte(13.5, 25.5, 0.6, 160)    # sull'arco, dal basso
    lampada_di_notte(16.5, 25.8, 0.6, 160)

    misure = piazzola("#A9683A", "#C45848", ["#E8A92F", "#4A6EA0", "#5E8C6A", "#D9715A", "#4A6EA0"])
    luce_del_giorno("#FFDDB6", 2.9, "#EFD3CC", 0.52)
    misure["luci"] = {"sfondo": "#F2B79A", "cielo": "#FFE9D2", "terra": "#C9A070", "forza_cielo": 2.2,
                      "colore": "#FFDEB8", "forza": 2.6}
    return misure


# ------------------------------------------------------------------ cose che servono a più di un luogo

def chioma(x, y, z, raggio, colori, palle=6):
    """Tante palle vicine: l'albero o il cespuglio."""
    pezzi = [colora(ellissoide((x, y, z), (raggio * 0.8, raggio * 0.8, raggio * 0.72), 11, 7), colori[0])]
    for numero in range(palle):
        giro = 2 * math.pi * numero / palle + dadi.uniform(-0.3, 0.3)
        lontano = raggio * 0.62
        centro = (x + lontano * math.cos(giro), y + lontano * math.sin(giro), z + raggio * dadi.uniform(-0.2, 0.4))
        misura = raggio * dadi.uniform(0.45, 0.6)
        pezzi.append(colora(ellissoide(centro, (misura, misura, misura * 0.85), 9, 6), dadi.choice(colori)))
    return pezzi


def albero(x, y, alto, raggio, colori, palle=6):
    """Quelli lontani si fanno con meno palle."""
    tronco = tubo([(x, y, 0), (x + 0.06, y, alto * 0.4), (x, y, alto * 0.8)], [0.15, 0.11, 0.09], 8, 1)
    return [colora(tronco, "#7D5237")] + chioma(x, y, alto, raggio, colori, palle)


def luce_del_lampione(x, y, z, raggio, colore):
    """Il vetro acceso di un lampione, con il cappuccio."""
    return [
        colora(porta(tornio([(0, 0.32), (raggio, 0.32), (raggio * 0.6, 0), (0, 0)], 6, 1, quadrato=2), x, y, z),
               "#FFF2CF", luce=0.8),
        colora(porta(tornio([(0, 0.5), (raggio * 1.2, 0.32), (0, 0.32)], 6, 1, quadrato=2), x, y, z), colore),
    ]


def lampione(x, y, alto, luci, colore="#24443E"):
    """Con una luce sola o con tre, come a Parigi."""
    pezzi = [
        colora(tubo([(x, y, 0), (x, y, alto * 0.4), (x, y, alto)], [0.09, 0.05, 0.04], 6, 1), colore),
        colora(porta(disco(0.17, 0.2), x, y, 0), colore),
    ]
    pezzi += luce_del_lampione(x, y, alto, 0.15, colore)
    if luci == 3:
        for lato in (-1, 1):
            braccio = [(x, y, alto - 0.55), (x + lato * 0.3, y, alto - 0.62), (x + lato * 0.45, y, alto - 0.42)]
            pezzi.append(colora(tubo(braccio, [0.03, 0.03, 0.03], 6), colore))
            pezzi += luce_del_lampione(x + lato * 0.45, y, alto - 0.42, 0.14, colore)
    return pezzi


def aiuola(x1, x2, y1, y2, colori):
    """La siepe bassa e squadrata, piena di fiori."""
    pezzi = [scatola(((x1 + x2) / 2, (y1 + y2) / 2, 0.15), (x2 - x1, y2 - y1, 0.3), "#4F8A45", tondo=0.12)]
    quanti = round((x2 - x1) * (y2 - y1) * 8)
    for _ in range(quanti):
        centro = (dadi.uniform(x1 + 0.12, x2 - 0.12), dadi.uniform(y1 + 0.1, y2 - 0.1), 0.32)
        pezzi.append(colora(ellissoide(centro, (0.09, 0.09, 0.07), 6, 3), dadi.choice(colori)))
    return pezzi


# ------------------------------------------------------------------ Parigi: la Torre Eiffel

FERRO = "#B06A38"
FERRO_SCURO = "#93542B"


def torre_eiffel():
    """L'origine è in mezzo alla base. Alta 8,8: è a trenta metri, e in cima deve restare dentro l'inquadratura."""
    # quota, mezza larghezza di fuori, larghezza di ogni gamba
    quote = [(0, 1.8, 0.75), (0.55, 1.47, 0.66), (1.1, 1.2, 0.56), (1.6, 1.0, 0.48),
             (2.1, 0.84, 0.4), (2.6, 0.7, 0.34), (3.1, 0.58, 0.3)]
    pezzi = []
    for numero in range(len(quote) - 1):
        z1, fuori1, gamba1 = quote[numero]
        z2, fuori2, gamba2 = quote[numero + 1]
        for lato_x in (-1, 1):
            for lato_y in (-1, 1):
                sotto = []
                sopra = []
                for dx, dy in ((0, 0), (1, 0), (1, 1), (0, 1)):
                    sotto.append((lato_x * (fuori1 - dx * gamba1), lato_y * (fuori1 - dy * gamba1), z1))
                    sopra.append((lato_x * (fuori2 - dx * gamba2), lato_y * (fuori2 - dy * gamba2), z2))
                for angolo in range(4):
                    dopo = (angolo + 1) % 4
                    pezzi.append(asta(sotto[angolo], sopra[angolo], 0.085, FERRO))
                    pezzi.append(asta(sotto[angolo], sopra[dopo], 0.045, FERRO_SCURO))
                    pezzi.append(asta(sotto[dopo], sopra[angolo], 0.045, FERRO_SCURO))
                    pezzi.append(asta(sopra[angolo], sopra[dopo], 0.05, FERRO))
    # sopra il secondo piano le quattro gambe diventano una sola
    alti = [3.1, 3.6, 4.1, 4.6, 5.1, 5.6, 6.1, 6.6, 7.1, 7.5]
    for numero in range(len(alti) - 1):
        z1 = alti[numero]
        z2 = alti[numero + 1]
        largo1 = 0.12 + 0.36 * ((7.5 - z1) / 4.4) ** 1.5
        largo2 = 0.12 + 0.36 * ((7.5 - z2) / 4.4) ** 1.5
        giro = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
        for angolo in range(4):
            xa, ya = giro[angolo]
            xb, yb = giro[(angolo + 1) % 4]
            pezzi.append(asta((xa * largo1, ya * largo1, z1), (xa * largo2, ya * largo2, z2), 0.085, FERRO))
            pezzi.append(asta((xa * largo1, ya * largo1, z1), (xb * largo2, yb * largo2, z2), 0.04, FERRO_SCURO))
            pezzi.append(asta((xb * largo1, yb * largo1, z1), (xa * largo2, ya * largo2, z2), 0.04, FERRO_SCURO))
            pezzi.append(asta((xa * largo2, ya * largo2, z2), (xb * largo2, yb * largo2, z2), 0.045, FERRO))
    # i tre piani, la punta e i quattro archi
    for z, largo in ((1.6, 1.16), (3.1, 0.72), (7.5, 0.26)):
        pezzi.append(tra(-largo, largo, -largo, largo, z - 0.06, z + 0.08, FERRO))
        pezzi.append(tra(-largo * 0.9, largo * 0.9, -largo * 0.9, largo * 0.9, z + 0.08, z + 0.2, "#E0A05E"))
        pezzi.append(tra(-largo, largo, -largo, largo, z + 0.2, z + 0.25, FERRO))
    pezzi.append(tra(-0.15, 0.15, -0.15, 0.15, 7.75, 8.05, FERRO))
    pezzi.append(colora(ellissoide((0, 0, 8.05), (0.17, 0.17, 0.14), 10, 6), FERRO))
    pezzi.append(asta((0, 0, 8.1), (0, 0, 8.8), 0.05, FERRO))
    for lato in range(4):
        arco = []
        for passo in range(10):
            primo = math.pi * passo / 10
            secondo = math.pi * (passo + 1) / 10
            for raggio, grossa in ((1.02, 0.09), (0.86, 0.05)):
                da = (raggio * math.cos(primo), -1.35, 0.25 + 1.08 * raggio * math.sin(primo))
                a = (raggio * math.cos(secondo), -1.35, 0.25 + 1.08 * raggio * math.sin(secondo))
                arco.append(asta(da, a, grossa, FERRO))
            raggi = (math.cos(primo), math.sin(primo))
            interno = (0.86 * raggi[0], -1.35, 0.25 + 0.93 * raggi[1])
            esterno = (1.02 * raggi[0], -1.35, 0.25 + 1.1 * raggi[1])
            arco.append(asta(interno, esterno, 0.04, FERRO_SCURO))
        pezzi += sposta_tutti(arco, 0, 0, 0, 90 * lato)
    for lato_x in (-1, 1):
        for lato_y in (-1, 1):
            pezzi.append(scatola((lato_x * 1.43, lato_y * 1.43, 0.06), (0.95, 0.95, 0.16), "#E7CDA6", tondo=0.1))
    return pezzi


def cavallino(colore):
    """Un cavallo della giostra: corpo, collo, testa, zampe e la sella. Guarda verso +x."""
    pezzi = [
        colora(ellissoide((0, 0, 0), (0.17, 0.08, 0.09), 10, 6), colore),
        colora(tubo([(0.12, 0, 0.03), (0.2, 0, 0.18)], [0.06, 0.045], 8, 1), colore),
        colora(ellissoide((0.25, 0, 0.2), (0.08, 0.04, 0.045), 8, 6), colore),
        colora(ellissoide((0, 0, 0.075), (0.07, 0.085, 0.03), 8, 5), "#D8452F"),
        colora(tubo([(-0.16, 0, 0.03), (-0.24, 0, -0.06)], [0.03, 0.02], 6, 1), "#F5C84B"),
    ]
    for x, avanti in ((-0.11, -0.05), (0.11, 0.06)):
        for y in (-0.04, 0.04):
            pezzi.append(asta((x, y, -0.05), (x + avanti, y, -0.2), 0.035, colore))
    return pezzi


def giostra():
    """La giostra dei cavalli, a strisce bianche e rosse. L'origine è in mezzo, per terra."""
    raggio = 1.35
    oro = "#EDB84A"
    pezzi = [
        colora(disco(raggio, 0.14), "#D8452F"),
        colora(porta(disco(raggio * 0.94, 0.03), 0, 0, 0.14), "#F3D9A4"),
        colora(porta(disco(0.27, 1.5), 0, 0, 0.14), oro),
        colora(ellissoide((0, 0, 2.58), (0.1, 0.1, 0.13), 10, 7), oro),
    ]
    spicchi = 16
    for numero in range(spicchi):
        inizio = 2 * math.pi * numero / spicchi
        fine = 2 * math.pi * (numero + 1) / spicchi
        tinta = "#D8452F"
        if numero % 2 == 1:
            tinta = "#FFF0DC"
        a = (raggio * 1.08 * math.cos(inizio), raggio * 1.08 * math.sin(inizio))
        b = (raggio * 1.08 * math.cos(fine), raggio * 1.08 * math.sin(fine))
        pezzi.append(quadro([(a[0], a[1], 1.78), (b[0], b[1], 1.78), (0, 0, 2.5)], tinta))
        # la balza che pende dal bordo
        pezzi.append(quadro([(a[0], a[1], 1.58), (b[0], b[1], 1.58), (b[0], b[1], 1.78), (a[0], a[1], 1.78)], tinta))
        pezzi.append(colora(ellissoide((a[0], a[1], 1.58), (0.05, 0.05, 0.05), 6, 4), "#FFE9A8", luce=0.8))
    colori = ["#FFF3E2", "#8DB5D9", "#F2B8A0", "#FFF3E2", "#F5C84B", "#B7D3A8", "#FFF3E2", "#E59A8C"]
    for numero in range(8):
        gradi = 45 * numero + 12
        giro = math.radians(gradi)
        x = raggio * 0.72 * math.cos(giro)
        y = raggio * 0.72 * math.sin(giro)
        su = 0.62 + 0.12 * (numero % 3)
        pezzi.append(asta((x, y, 0.15), (x, y, 1.8), 0.03, oro))
        pezzi += sposta_tutti(cavallino(colori[numero]), x, y, su, gradi - 90)
    return pezzi


def palazzo_parigino(x, y, largo, piani):
    """Pietra chiara, finestre alte, tetto grigio con gli abbaini e i comignoli rossi."""
    pietra = "#F1DBB4"
    alto = 1.05 * piani
    x1 = x - largo / 2
    x2 = x + largo / 2
    pezzi = [
        tra(x1, x2, y, y + 3, 0, alto, pietra),
        tra(x1 - 0.1, x2 + 0.1, y - 0.12, y + 3.1, alto, alto + 0.12, "#E2C695"),
        tra(x1 - 0.04, x2 + 0.04, y - 0.08, y, 1.0, 1.08, "#E2C695"),
    ]
    tetto = alto + 0.12
    grigio = "#6F7D8E"
    sopra = tetto + 0.95
    su_sinistra = (x1 + 0.3, y + 0.45, sopra)
    su_destra = (x2 - 0.3, y + 0.45, sopra)
    pezzi.append(quadro([(x1, y, tetto), (x2, y, tetto), su_destra, su_sinistra], grigio))
    pezzi.append(quadro([(x1, y + 3, tetto), (x1, y, tetto), su_sinistra, (x1 + 0.3, y + 3, sopra)], grigio))
    pezzi.append(quadro([(x2, y, tetto), (x2, y + 3, tetto), (x2 - 0.3, y + 3, sopra), su_destra], grigio))
    pezzi.append(tra(x1 + 0.2, x2 - 0.2, y + 0.4, y + 3, sopra, sopra + 0.08, "#59667A"))
    colonne = round(largo / 0.8)
    for numero in range(colonne):
        centro = x1 + largo * (numero + 0.5) / colonne
        for piano in range(1, piani):
            z = 1.05 * piano
            pezzi.append(tra(centro - 0.17, centro + 0.17, y - 0.02, y, z + 0.18, z + 0.88, vetro(dadi, "#5B5A66")))
            pezzi.append(tra(centro - 0.24, centro + 0.24, y - 0.09, y, z + 0.14, z + 0.3, "#4B4A55"))
            pezzi.append(tra(centro - 0.22, centro + 0.22, y - 0.05, y, z + 0.88, z + 0.95, "#FFF0D2"))
        pezzi.append(tra(centro - 0.17, centro + 0.17, y + 0.02, y + 0.5, tetto + 0.12, tetto + 0.68, pietra))
        pezzi.append(tra(centro - 0.1, centro + 0.1, y, y + 0.02, tetto + 0.2, tetto + 0.58, "#5B5A66"))
        # a terra i negozi, con le tende
        tenda = ["#C4452F", "#2F6B52", "#C4452F", "#E8A92F"][numero % 4]
        pezzi.append(tra(centro - 0.3, centro + 0.3, y - 0.02, y, 0.05, 0.7, "#6B5148"))
        pezzi.append(quadro([(centro - 0.36, y - 0.4, 0.62), (centro + 0.36, y - 0.4, 0.62), (centro + 0.36, y, 0.9),
                             (centro - 0.36, y, 0.9)], tenda))
    for lato in (x1 + 0.7, x2 - 0.7):
        pezzi.append(tra(lato - 0.3, lato + 0.3, y + 1, y + 1.4, sopra, sopra + 0.45, "#C66A4B"))
        for posto in (-0.18, 0, 0.18):
            vaso = lato + posto
            pezzi.append(tra(vaso - 0.05, vaso + 0.05, y + 1.1, y + 1.3, sopra + 0.45, sopra + 0.65, "#D97F56"))
    return pezzi


def colonna_dei_manifesti():
    """Verde, con la cupola e i manifesti colorati tutto intorno."""
    verde = "#2C6650"
    cupola = tornio([(0, 0.62), (0.2, 0.52), (0.42, 0.22), (0.46, 0), (0, 0)], 20, 2, quadrato=2)
    pezzi = [
        colora(disco(0.52, 0.3), verde),
        colora(porta(disco(0.42, 1.9), 0, 0, 0.3), "#F3E3C4"),
        colora(porta(disco(0.56, 0.16), 0, 0, 2.2), verde),
        colora(porta(cupola, 0, 0, 2.36), verde),
        colora(ellissoide((0, 0, 3.03), (0.07, 0.07, 0.12), 8, 6), verde),
    ]
    colori = ["#2F5FB0", "#D8452F", "#EDB84A", "#3E8E6A", "#D9715A", "#2F5FB0", "#EDB84A"]
    for numero in range(7):
        manifesto = [
            tra(-0.15, 0.15, -0.445, -0.4, 0.62, 1.95, colori[numero]),
            colora(porta(gira(disco(0.1, 0.02), x=90), 0, -0.445, 1.5), "#FFF3DC"),
            tra(-0.1, 0.1, -0.455, -0.44, 0.85, 0.93, "#FFF3DC"),
            tra(-0.1, 0.1, -0.455, -0.44, 1.02, 1.1, "#FFF3DC"),
        ]
        pezzi += sposta_tutti(manifesto, 0, 0, 0, 360 * numero / 7)
    return pezzi


def panchina(colore="#2C6650"):
    """La panchina del parco, vista di fronte. L'origine è in mezzo, per terra."""
    pezzi = []
    for numero in range(4):
        pezzi.append(tra(-0.7, 0.7, -0.24 + 0.11 * numero, -0.15 + 0.11 * numero, 0.4, 0.44, colore))
    for numero in range(3):
        pezzi.append(tra(-0.7, 0.7, 0.2, 0.24, 0.52 + 0.13 * numero, 0.61 + 0.13 * numero, colore))
    for lato in (-0.58, 0.58):
        pezzi.append(tra(lato - 0.03, lato + 0.03, -0.2, 0.24, 0, 0.4, "#24443E"))
        pezzi.append(tra(lato - 0.03, lato + 0.03, 0.24, 0.29, 0, 0.88, "#24443E"))
    return pezzi


def fiori_davanti(erba, fiori):
    """Le macchie di fiori attorno alla coperta. Le ultime cinque le vede solo il telefono."""
    piante = []
    for x, y, raggio, quanti in ((-4.4, -3.1, 0.8, 26), (4.5, -3.1, 0.8, 26), (-1.4, -3.8, 0.9, 20),
                                 (1.7, -3.8, 0.9, 20), (-6.0, -1.0, 0.9, 26), (6.1, -1.0, 0.9, 26),
                                 (-1.9, -5.1, 0.7, 16), (1.6, -5.2, 0.8, 18), (-0.4, -6.8, 1.0, 18),
                                 (1.9, -7.6, 0.8, 12), (-2.0, -7.8, 0.8, 12)):
        piante += macchia(x, y, raggio, quanti, erba, fiori)
    return piante


def viale_di_parigi():
    """Il viale che porta alla torre: due file di lampioni che si stringono verso il fondo, siepi e fiori in mezzo."""
    fiori = ["#E0503A", "#FFF3E2", "#F2A0A8", "#F5C84B"]
    lampioni = []
    siepi = []
    for numero in range(5):
        y = 8.7 + 3.0 * numero
        for x in (0.3 - 1.95, 0.3 + 1.95):
            lampioni += lampione(x, y, 3.2, 3)
            lampada_di_notte(x, y - 0.3, 3.2, 70)
            if numero < 4:
                siepi += aiuola(x - 0.18, x + 0.18, y + 0.5, y + 2.5, fiori)
    for x, y in ((-7.4, 9.4), (7.0, 6.2), (-10.6, 21.5), (10.8, 21.5)):
        lampioni += lampione(x, y, 3.6, 3)
        lampada_di_notte(x, y - 0.3, 3.6, 70)
    costruisci("lampioni", lampioni)
    for x1, x2 in ((-12.6, -8.6), (-7.6, -4.6), (-3.6, -2.2), (3.0, 4.4), (5.0, 9.0), (10.0, 14.0)):
        siepi += aiuola(x1, x2, 7.4, 8.0, fiori)
    costruisci("aiuole", siepi)


def giardino_di_parigi():
    """Le file di alberi, i cespugli di rose e le macchie di tulipani sul prato."""
    verdi = ["#6FA64B", "#5F9843", "#7DB356", "#8ABB5C"]
    alberi = []
    for riga in range(6):
        y = 11.5 + 3.4 * riga
        palle = 6 - riga // 2
        alberi += albero(-8.2 + 0.25 * riga, y, 3.3, 1.5, verdi, palle)
        alberi += albero(8.0 - 0.1 * riga, y, 3.3, 1.5, verdi, palle)
        if riga % 2 == 0:
            for x in (-16.5, -12.0, 12.0, 16.5):
                alberi += albero(x, y + 1.5, 3.6, 1.7, verdi, 4)
    al_vento("alberi", alberi)

    isole = []
    for x, y, raggio_x, raggio_y in ((-7.0, 4.4, 2.6, 1.6), (7.6, 3.6, 3.0, 1.7), (-5.2, 12.8, 2.2, 1.5),
                                     (5.4, 13.6, 1.9, 2.2), (-13, 14, 4.0, 2.2), (13, 13.5, 4.2, 2.2)):
        isole.append(macchia_di_prato(x, y, raggio_x, raggio_y, "#A6C46F"))
    costruisci("isole", isole)["gruppo"] = SENZA_OMBRA

    erba = ["#7AA34A", "#6C9640", "#88AE55"]
    tulipani = ["#E0503A", "#F2A0A8", "#F5C84B", "#FFFDF5"]
    margherite = ["#FFFDF5", "#FFF3E2", "#F2A0A8"]
    rose = ["#F2A0A8", "#FFF3E2", "#E46F8E"]
    piante = fiori_davanti(erba, margherite)
    for x, y, raggio, quanti in ((-1.2, 3.8, 1.0, 24), (1.0, 4.2, 0.8, 17), (-7.0, 3.6, 1.1, 32), (7.2, 3.2, 1.1, 32),
                                 (-8.6, 5.6, 0.9, 18), (4.9, 4.6, 0.9, 20), (9.4, 4.8, 1.0, 18),
                                 (-4.5, 12.2, 0.9, 14), (5.4, 13.0, 1.0, 14), (-12.4, 12.6, 1.3, 14),
                                 (12.6, 11.8, 1.3, 14)):
        piante += macchia(x, y, raggio, quanti, erba, tulipani)
    for x, y, raggio in ((-5.7, 3.1, 0.45), (5.7, 3.1, 0.45), (-9.4, 7.2, 0.7), (9.6, 6.4, 0.7), (-6.4, 11.3, 0.6),
                         (4.4, 11.6, 0.55), (-10.4, 12.0, 0.8), (10.2, 12.2, 0.8), (-14.6, 11.6, 0.95),
                         (14.8, 11.4, 0.95)):
        piante += cespuglio(x, y, raggio, verdi, rose)
    al_vento("giardino", piante)


def parigi():
    """Parigi al tramonto rosa: il viale dei lampioni, la torre, la giostra e i palazzi con i tetti grigi."""
    ghiaia = "#EBCFA6"
    cielo(["#F9E2B8", "#F8D3AE", "#F4BFA9", "#E8ABB0", "#CDA0C2", "#A996CF"])
    terreno("#93B866", "#A8C077")
    prepara_finestre("#5B5A66")
    vialetti = []
    # non si sovrappongono: due piani alla stessa altezza vengono neri
    for x1, x2, y1, y2 in ((-40, 40, 8.6, 10.8), (-1.2, 1.8, 10.8, 21), (-14, 14, 21, 32), (-1.2, 1.8, 32, 40),
                           (-40, 40, 40, 44)):
        vialetti.append(tra(x1, x2, y1, y2, 0, 0.02, ghiaia))
    vialetti.append(colora(porta(disco(2.2, 0.03), -4.3, 15.5, 0), ghiaia))
    costruisci("vialetti", vialetti)
    metti(torre_eiffel(), 0.3, 25)
    for z, potenza in ((0.4, 420), (2.2, 300), (4.6, 200), (6.8, 140)):    # la notte la torre è tutta d'oro
        lampada_di_notte(0.3, 22.8, z, potenza)
    metti(giostra(), -4.3, 15.5)
    lampada_di_notte(-4.3, 14.2, 1.2, 80)
    metti(colonna_dei_manifesti(), -5.7, 5.6)
    viale_di_parigi()
    giardino_di_parigi()
    metti(panchina(), 3.6, 9.4, giro=-10)
    metti(panchina(), -6.2, 9.6, giro=15)
    metti(ombrellone(6.3, 11.6), 0, 0)
    metti(ombrellone(-6.7, 12.9), 0, 0)
    palazzi = palazzo_parigino(-21, 44, 9.6, 5) + palazzo_parigino(-10.4, 46, 8, 5) + palazzo_parigino(9.4, 46, 7.2, 5)
    palazzi += palazzo_parigino(18.4, 44, 8.8, 6) + palazzo_parigino(29, 42, 9.6, 5) + palazzo_parigino(-32, 42, 9.6, 6)
    costruisci("palazzi", palazzi)
    colli = [colora(ellissoide((-9, 70, 0), (24, 5, 6), 24, 10), "#C5C99A"),
             colora(ellissoide((20, 72, 0), (28, 5, 7), 24, 10), "#BBC494")]
    costruisci("colli", colli)
    erba_e_fiori(64, 34, ["#7AA34A", "#6C9640", "#88AE55"], ["#FFFDF5", "#FFF3E2"])

    misure = piazzola("#AF6F40", "#3F63B8", ["#E8A92F", "#D9715A", "#3E7F66", "#D9715A", "#E8A92F"])
    luce_del_giorno("#FFDDB4", 2.8, "#EFD3CB", 0.48)
    misure["luci"] = {"sfondo": "#F2C0AC", "cielo": "#FFEDE0", "terra": "#B9BE80", "forza_cielo": 2.2,
                      "colore": "#FFE2BE", "forza": 2.6}
    return misure


# ------------------------------------------------------------------ Roma: Piazza di Spagna

AVORIO = "#F3E2C0"
AVORIO_SCURO = "#E2CBA0"


def balaustrata(largo):
    """Colonnine tra due fasce di pietra. L'origine è in mezzo, in basso. Alta 0,55."""
    pezzi = [
        tra(-largo / 2, largo / 2, -0.09, 0.09, 0, 0.08, AVORIO),
        tra(-largo / 2, largo / 2, -0.11, 0.11, 0.45, 0.55, AVORIO),
    ]
    quante = round(largo / 0.24)
    colonnina = tornio([(0, 0.45), (0.035, 0.45), (0.075, 0.2), (0.04, 0.08), (0, 0.08)], 8, 1, quadrato=2)
    for numero in range(quante):
        pezzi.append(colora(porta(colonnina, -largo / 2 + largo * (numero + 0.5) / quante, 0, 0), AVORIO))
    for lato in (-1, 1):
        x = lato * (largo / 2 - 0.02)
        pezzi.append(tra(x - 0.12, x + 0.12, -0.13, 0.13, 0, 0.62, AVORIO))
    return pezzi


def azalea(x, y, z, grande, colori):
    """Un vaso di coccio pieno di fiori."""
    vaso = tornio([(0, 0.2), (0.15, 0.2), (0.1, 0), (0, 0)], 10, 1, quadrato=2)
    pezzi = [colora(porta(vaso, x, y, z), "#C4623F")]
    colore = dadi.choice(colori)
    for numero in range(6):
        giro = 2 * math.pi * numero / 6 + dadi.uniform(-0.3, 0.3)
        lontano = 0.17 * grande
        if numero == 0:
            lontano = 0
        su = z + 0.3 + dadi.uniform(-0.04, 0.09)
        centro = (x + lontano * math.cos(giro), y + lontano * math.sin(giro), su)
        misura = 0.13 * grande * dadi.uniform(0.85, 1.15)
        pezzi.append(colora(ellissoide(centro, (misura, misura, misura * 0.75), 7, 4), colore))
    return pezzi


def scalini(x1, x2, y1, y2, z1, z2, quanti):
    pezzi = []
    for numero in range(quanti):
        inizio = y1 + (y2 - y1) * numero / quanti
        su = z1 + (z2 - z1) * (numero + 1) / quanti
        pezzi.append(tra(x1, x2, inizio, y2, su - (z2 - z1) / quanti, su, AVORIO))
        # il bordo un po' sporgente: dà la riga d'ombra a ogni gradino
        pezzi.append(tra(x1, x2, inizio - 0.035, inizio, su - 0.045, su, "#FBEFD6"))
    return pezzi


def scalinata():
    """Una rampa larga, poi due strette attorno alla terrazza. In cima si arriva a 3,9."""
    pezzi = scalini(-3.6, 3.6, 9, 12, 0, 1.5, 10)
    pezzi.append(tra(-4.4, 4.4, 12, 17, 0, 1.5, AVORIO))
    for lato in (-1, 1):
        x1 = min(lato * 1.9, lato * 4.2)
        x2 = max(lato * 1.9, lato * 4.2)
        pezzi += scalini(x1, x2, 13, 17, 1.5, 3.9, 16)
        # i muretti ai lati: bassi davanti, alti in cima
        for x, y1, y2, z in ((3.85, 8.8, 10.4, 0.95), (3.85, 10.4, 12.2, 1.75), (4.45, 12.2, 14.6, 2.7),
                             (4.45, 14.6, 17, 4.1)):
            pezzi.append(tra(lato * x - 0.25, lato * x + 0.25, y1, y2, 0, z, AVORIO_SCURO))
            pezzi.append(tra(lato * x - 0.3, lato * x + 0.3, y1 - 0.05, y2, z, z + 0.1, AVORIO))
    # la terrazza in mezzo
    pezzi.append(tra(-1.9, 1.9, 13, 17, 1.5, 3.2, AVORIO))
    pezzi.append(tra(-2.0, 2.0, 12.92, 13.05, 3.1, 3.24, "#FBEFD6"))
    for x in (-1.35, -0.45, 0.45, 1.35):
        pezzi.append(tra(x - 0.36, x + 0.36, 12.97, 13, 1.8, 2.9, AVORIO_SCURO))
    pezzi += sposta_tutti(balaustrata(3.9), 0, 13.1, 3.24)
    pezzi += sposta_tutti(balaustrata(3.9), 0, 17.0, 3.9)
    # il piano di sopra, dove stanno la chiesa e l'obelisco
    pezzi.append(tra(-16, 16, 17, 34, 0, 3.9, "#E5B878"))
    for lato in (-1, 1):
        pezzi += sposta_tutti(balaustrata(4.6), lato * 7.1, 17.1, 3.9)
    costruisci("scalinata", pezzi)

    colori = ["#E86FA5", "#D8428A", "#FFF6F2", "#F29ABF", "#C93A86"]
    fiori = []
    for lato in (-1, 1):
        for numero in range(5):
            y = 9.25 + 0.6 * numero
            z = 0.15 + 0.3 * numero
            fiori += azalea(lato * 3.35, y, z, 1.5, colori)
            fiori += azalea(lato * 2.6, y, z, 1.4, colori)
        for numero in range(8):
            y = 13.2 + 0.5 * numero
            z = 1.65 + 0.3 * numero
            fiori += azalea(lato * 2.2, y, z, 1.4, colori)
            fiori += azalea(lato * 3.95, y, z, 1.5, colori)
        fiori += azalea(lato * 1.6, 12.4, 1.5, 1.5, colori)
    costruisci("azalee", fiori)


def chiesa():
    """Trinità dei Monti: la facciata, i due campanili con la cupola azzurra. L'origine è in mezzo, in basso."""
    buio = "#7B5A48"
    pezzi = [
        tra(-2.3, 2.3, 0, 4, 0, 2.1, AVORIO),
        tra(-2.45, 2.45, -0.14, 4.1, 2.1, 2.25, "#FBEFD6"),
        tra(-2.4, 2.4, -0.08, 0, 1.0, 1.1, "#FBEFD6"),
        tra(-0.32, 0.32, -0.02, 0, 0, 0.85, buio),
        tra(-0.45, 0.45, -0.08, 0, 0.85, 0.95, "#FBEFD6"),
    ]
    mezza_luna = [(-0.42, -0.02, 1.3)]
    for passo in range(9):
        giro = math.pi * passo / 8
        mezza_luna.append((0.42 * math.cos(giro), -0.02, 1.3 + 0.42 * math.sin(giro)))
    pezzi.append(quadro(mezza_luna[1:], buio))
    for x in (-2.15, -1.05, -0.65, 0.65, 1.05, 2.15):
        pezzi.append(tra(x - 0.09, x + 0.09, -0.07, 0, 0, 2.1, "#FBEFD6"))
    pezzi += sposta_tutti(balaustrata(2.0), 0, 0.1, 2.25)
    cupola = tornio([(0, 0.42), (0.22, 0.34), (0.4, 0.12), (0.43, 0), (0, 0)], 16, 2, quadrato=2)
    for lato in (-1, 1):
        x = lato * 1.6
        pezzi.append(tra(x - 0.55, x + 0.55, 0, 1.1, 2.25, 3.35, AVORIO))
        pezzi.append(tra(x - 0.17, x + 0.17, -0.02, 0, 2.55, 3.1, buio))
        pezzi.append(tra(x - 0.63, x + 0.63, -0.08, 1.18, 3.35, 3.45, "#FBEFD6"))
        for spigolo in (-0.48, 0.48):
            pezzi.append(tra(x + spigolo - 0.08, x + spigolo + 0.08, -0.05, 0, 2.25, 3.35, "#FBEFD6"))
        pezzi.append(colora(porta(cupola, x, 0.55, 3.45), "#7FA3BE"))
        pezzi.append(asta((x, 0.55, 3.85), (x, 0.55, 4.2), 0.035, "#8A6A3A"))
        pezzi.append(asta((x - 0.09, 0.55, 4.08), (x + 0.09, 0.55, 4.08), 0.035, "#8A6A3A"))
        # l'orologio
        pezzi.append(colora(porta(gira(disco(0.26, 0.03), x=90), x, -0.01, 1.6), "#FFFDF5"))
        pezzi.append(tra(x - 0.012, x + 0.012, -0.055, -0.04, 1.6, 1.78, buio))
        pezzi.append(tra(x, x + 0.13, -0.055, -0.04, 1.588, 1.612, buio))
    return pezzi


def obelisco_egizio():
    """Quello di granito rosa davanti alla chiesa, con la croce in cima."""
    fusto = tornio([(0, 2.75), (0.13, 2.5), (0.22, 0.75), (0, 0.75)], 4, 1, quadrato=2)
    pezzi = [
        tra(-0.42, 0.42, -0.42, 0.42, 0, 0.32, AVORIO),
        tra(-0.32, 0.32, -0.32, 0.32, 0.32, 0.75, "#FBEFD6"),
        colora(gira(fusto, z=45), "#D88873"),
        asta((0, 0, 2.7), (0, 0, 3.05), 0.035, "#8A6A3A"),
        asta((-0.08, 0, 2.94), (0.08, 0, 2.94), 0.035, "#8A6A3A"),
    ]
    return pezzi


def palma(x, y, z, alto):
    fusto = tubo([(x, y, z), (x + 0.08, y, z + alto * 0.5), (x, y, z + alto)], [0.17, 0.12, 0.11], 8, 2)
    pezzi = [colora(fusto, "#A8744A")]
    for numero in range(11):
        giro = 2 * math.pi * numero / 11
        cos = math.cos(giro)
        sin = math.sin(giro)
        # ogni foglia sale e poi ricade, larga in mezzo e stretta in punta
        linea = [(0.05, 0.02, 0.06), (0.55, 0.22, 0.16), (1.05, 0.08, 0.14), (1.4, -0.32, 0.02)]
        for tratto in range(3):
            r1, su1, largo1 = linea[tratto]
            r2, su2, largo2 = linea[tratto + 1]
            angoli = []
            for raggio, su, largo in ((r1, su1, -largo1), (r2, su2, -largo2), (r2, su2, largo2), (r1, su1, largo1)):
                angoli.append((x + raggio * cos - largo * sin, y + raggio * sin + largo * cos, z + alto + su))
            verde = dadi.choice(["#4E9A4B", "#5BA653", "#458E45"])
            pezzi.append(quadro(angoli, verde))
            pezzi.append(quadro(angoli[::-1], verde))
    return pezzi


def palazzo_romano(x1, x2, y, alto, colore):
    """Facciata colorata, persiane verdi, fiori ai davanzali, tegole e botteghe a terra."""
    pezzi = [
        tra(x1, x2, y, y + 5, 0, alto, colore),
        tra(x1 - 0.25, x2 + 0.25, y - 0.28, y + 5.2, alto, alto + 0.14, AVORIO),
        tra(x1 - 0.05, x2 + 0.05, y - 0.07, y, alto * 0.28, alto * 0.28 + 0.1, AVORIO),
    ]
    file = 3
    colonne = round((x2 - x1) / 1.45)
    passo = (x2 - x1 - 0.6) / colonne
    for riga in range(file):
        z = alto * 0.34 + riga * alto * 0.215
        for numero in range(colonne):
            x = x1 + 0.3 + passo * (numero + 0.5)
            pezzi.append(tra(x - 0.27, x + 0.27, y - 0.05, y, z - 0.05, z + 0.85, AVORIO))
            pezzi.append(tra(x - 0.2, x + 0.2, y - 0.06, y - 0.05, z, z + 0.78, vetro(dadi, "#7F95AC")))
            pezzi.append(tra(x - 0.015, x + 0.015, y - 0.075, y - 0.06, z, z + 0.78, AVORIO))
            pezzi.append(tra(x - 0.2, x + 0.2, y - 0.075, y - 0.06, z + 0.42, z + 0.45, AVORIO))
            pezzi.append(tra(x - 0.32, x + 0.32, y - 0.12, y, z + 0.85, z + 0.92, "#FBEFD6"))
            for lato in (-1, 1):
                anta = x + lato * 0.4
                pezzi.append(tra(anta - 0.12, anta + 0.12, y - 0.07, y, z - 0.02, z + 0.82, "#4C8A5A"))
                for stecca in range(4):
                    su = z + 0.07 + 0.19 * stecca
                    pezzi.append(tra(anta - 0.09, anta + 0.09, y - 0.085, y - 0.07, su, su + 0.05, "#5E9C6A"))
            if (riga + numero) % 2 == 0:
                pezzi.append(tra(x - 0.28, x + 0.28, y - 0.22, y - 0.05, z - 0.14, z, "#C4623F"))
                for fiore_numero in range(6):
                    centro = (x - 0.23 + 0.092 * fiore_numero, y - 0.14, z + 0.03)
                    tinta = dadi.choice(["#E0407A", "#E0503A", "#F29ABF"])
                    pezzi.append(colora(ellissoide(centro, (0.055, 0.055, 0.05), 7, 4), tinta))
    # gli spigoli di pietra
    for numero in range(int(alto / 0.36)):
        lungo = 0.3 + 0.14 * (numero % 2)
        for spigolo, verso in ((x1, 1), (x2, -1)):
            da = min(spigolo - verso * 0.05, spigolo + verso * lungo)
            a = max(spigolo - verso * 0.05, spigolo + verso * lungo)
            pezzi.append(tra(da, a, y - 0.06, y + 0.4, 0.36 * numero + 0.02, 0.36 * numero + 0.34, AVORIO))
    # le tegole: file di coppi che scendono verso chi guarda
    quante = round((x2 - x1 + 0.6) / 0.26)
    for numero in range(quante):
        x = x1 - 0.3 + (x2 - x1 + 0.6) * (numero + 0.5) / quante
        coppo = tubo([(x, y - 0.38, alto + 0.2), (x, y + 2.4, alto + 1.0)], [0.13, 0.13], 8, 1)
        pezzi.append(colora(coppo, dadi.choice(["#D2603C", "#C95536", "#DB6E48"])))
    # a terra le botteghe, con la tenda a strisce
    for numero in range(colonne):
        x = x1 + 0.3 + passo * (numero + 0.5)
        pezzi.append(tra(x - 0.42, x + 0.42, y - 0.02, y, 0, 1.05, "#7B5A48"))
        for striscia in range(6):
            da = x - 0.5 + striscia / 6
            tinta = "#D8452F"
            if striscia % 2 == 1:
                tinta = "#FFF0DC"
            a = da + 1 / 6
            pezzi.append(quadro([(da, y - 0.5, 0.95), (a, y - 0.5, 0.95), (a, y, 1.3), (da, y, 1.3)], tinta))
    return pezzi


def barcaccia():
    """La fontana a forma di barca. L'origine è in mezzo, per terra; lunga verso x."""
    acqua = "#9FE0EA"
    pezzi = [
        colora(porta(ciambella((0, 0, 0), 1.5, 0.95, 0.1, 40, 8), 0, 0, 0.1), AVORIO),
    ]
    specchio = []
    for numero in range(32):
        giro = 2 * math.pi * numero / 32
        specchio.append((1.46 * math.cos(giro), 0.91 * math.sin(giro), 0.1))
    pezzi.append(quadro(specchio, acqua))
    # lo scafo: per ogni sezione, il bordo, il fondo e l'altro bordo
    sezioni = []
    for numero in range(13):
        lungo = -1 + numero / 6
        mezzo = 0.44 * (1 - abs(lungo) ** 2.6) + 0.02
        bordo = 0.44 + 0.3 * abs(lungo) ** 3
        x = 1.12 * lungo
        fuori = [(x, -mezzo, bordo), (x * 0.86, -mezzo * 0.6, 0.12), (x * 0.86, mezzo * 0.6, 0.12), (x, mezzo, bordo)]
        dentro = [(x * 0.94, mezzo * 0.86, bordo), (x * 0.94, -mezzo * 0.86, bordo)]
        sezioni.append(fuori + dentro)
    for numero in range(12):
        prima = sezioni[numero]
        dopo = sezioni[numero + 1]
        for angolo in range(5):
            altro = angolo + 1
            colore = AVORIO
            if angolo == 4:
                colore = acqua    # dentro la barca c'è l'acqua, quasi al bordo
            pezzi.append(quadro([prima[angolo], prima[altro], dopo[altro], dopo[angolo]], colore))
        pezzi.append(quadro([prima[5], prima[0], dopo[0], dopo[5]], AVORIO))
    vasca = tornio([(0, 0.95), (0.36, 0.95), (0.3, 0.86), (0.08, 0.78), (0.09, 0.4), (0, 0.4)], 18, 1, quadrato=2)
    pezzi.append(colora(vasca, AVORIO))
    pezzi.append(colora(porta(disco(0.32, 0.02), 0, 0, 0.945), acqua))
    zampillo = tornio([(0, 1.42), (0.03, 1.3), (0.07, 0.96), (0, 0.96)], 8, 1, quadrato=2)
    pezzi.append(colora(zampillo, "#DDF6FA"))
    for lato in (-1, 1):
        getto = [(lato * 1.05, 0, 0.62), (lato * 1.25, 0, 0.6), (lato * 1.36, 0, 0.12)]
        pezzi.append(colora(tubo(getto, [0.03, 0.035, 0.045], 7), "#DDF6FA"))
    return pezzi


def vaso_fiorito(x, y, colori):
    """Un vaso di coccio con un oleandro."""
    vaso = tornio([(0.13, 0), (0.19, 0.3), (0.22, 0.34), (0, 0.34)], 12, 1, quadrato=2)
    pezzi = [colora(porta(vaso, x, y, 0), "#C4623F")]
    pezzi.append(colora(ellissoide((x, y, 0.56), (0.28, 0.28, 0.3), 10, 7), dadi.choice(["#5B8B4C", "#4F7F45"])))
    for _ in range(14):
        giro = dadi.uniform(math.pi, 2 * math.pi)    # solo dalla parte che si vede
        su = dadi.uniform(-0.3, 1.3)
        centro = (x + 0.28 * math.cos(su) * math.cos(giro), y + 0.28 * math.cos(su) * math.sin(giro),
                  0.56 + 0.3 * math.sin(su))
        pezzi.append(colora(ellissoide(centro, (0.055, 0.055, 0.045), 6, 3), dadi.choice(colori)))
    return pezzi


def carretto_dei_fiori():
    """Il banco del fioraio: due ruote, la tenda a strisce e i secchi pieni. L'origine è in mezzo, in basso."""
    legno = "#3F7A62"
    pezzi = [
        scatola((0, 0, 0.55), (1.7, 0.7, 0.3), legno, tondo=0.1),
        colora(porta(gira(disco(0.3, 0.07), x=90), -0.5, -0.36, 0.3), "#7D5237"),
        colora(porta(gira(disco(0.3, 0.07), x=90), 0.5, -0.36, 0.3), "#7D5237"),
    ]
    for x in (-0.8, 0.8):
        pezzi.append(asta((x, 0.3, 0.6), (x, 0.3, 1.95), 0.05, "#7D5237"))
        pezzi.append(asta((x, -0.3, 0.6), (x, -0.3, 1.7), 0.05, "#7D5237"))
    for numero in range(8):
        tinta = "#D9715A"
        if numero % 2 == 1:
            tinta = "#FFF3E2"
        x1 = -0.96 + 0.24 * numero
        tenda = [(x1, -0.55, 1.62), (x1 + 0.24, -0.55, 1.62), (x1 + 0.24, 0.4, 2.02), (x1, 0.4, 2.02)]
        pezzi.append(quadro(tenda, tinta))
        pezzi.append(quadro([(x1, -0.55, 1.5), (x1 + 0.24, -0.55, 1.5), tenda[1], tenda[0]], tinta))
    for numero, tinta in enumerate(["#E0503A", "#F5C84B", "#F29ABF", "#FFFDF5", "#A183CE", "#E46F8E"]):
        x = -0.65 + 0.26 * numero
        pezzi.append(tra(x - 0.1, x + 0.1, -0.28, -0.08, 0.7, 0.9, "#8FA3AE"))
        for _ in range(7):
            centro = (x + dadi.uniform(-0.1, 0.1), -0.18 + dadi.uniform(-0.1, 0.1), dadi.uniform(0.95, 1.1))
            pezzi.append(colora(ellissoide(centro, (0.06, 0.06, 0.05), 6, 3), tinta))
    return pezzi


def ombrellone(x, y):
    """Il tavolino di un bar, con l'ombrellone a spicchi."""
    pezzi = [asta((x, y, 0), (x, y, 2.35), 0.06, "#7D5237"), colora(porta(disco(0.42, 0.05), x, y, 0.72), "#FFF3E2")]
    for numero in range(12):
        inizio = 2 * math.pi * numero / 12
        fine = 2 * math.pi * (numero + 1) / 12
        tinta = "#EDB84A"
        if numero % 2 == 1:
            tinta = "#FFF3E2"
        a = (x + 1.15 * math.cos(inizio), y + 1.15 * math.sin(inizio))
        b = (x + 1.15 * math.cos(fine), y + 1.15 * math.sin(fine))
        pezzi.append(quadro([(a[0], a[1], 1.95), (b[0], b[1], 1.95), (x, y, 2.4)], tinta))
        pezzi.append(quadro([(b[0], b[1], 1.95), (a[0], a[1], 1.95), (x, y, 2.4)], tinta))
        pezzi.append(quadro([(a[0], a[1], 1.8), (b[0], b[1], 1.8), (b[0], b[1], 1.95), (a[0], a[1], 1.95)], tinta))
    return pezzi


def selciato(x1, x2, y1, y2, largo, fondo, colori):
    """Pietre a file sfalsate, con le fughe più scure (il colore del terreno sotto)."""
    pezzi = []
    riga = 0
    y = y1
    while y < y2:
        x = x1 - largo * 0.5 * (riga % 2)
        while x < x2:
            su = 0.012
            angoli = [(x + 0.015, y + 0.015, su), (x + largo - 0.015, y + 0.015, su),
                      (x + largo - 0.015, y + fondo - 0.015, su), (x + 0.015, y + fondo - 0.015, su)]
            pezzi.append(quadro(angoli, dadi.choice(colori)))
            x += largo
        y += fondo
        riga += 1
    return pezzi


def spagna():
    """Piazza di Spagna in una mattina di sole: la scalinata con le azalee, la chiesa e la fontana a barca."""
    cielo(["#FBEBD6", "#EDE6E4", "#CFE0F0", "#A9CDEE", "#8DBBE8"])
    terreno("#D2B688", "#DDBD8C")
    prepara_finestre("#7F95AC")
    pietre = selciato(-10, 10, -7, 9, 0.62, 0.4, ["#EAD0A2", "#E3C695", "#F0D9AF", "#DFC08C"])
    # più avanti le vede solo il telefono, che è stretto
    pietre += selciato(-5, 5, -13, -7, 0.62, 0.4, ["#EAD0A2", "#E3C695", "#F0D9AF", "#DFC08C"])
    metti(pietre, 0, 0, gruppo=SENZA_OMBRA)
    scalinata()
    metti(chiesa(), 0, 22.5, 3.9)
    metti(obelisco_egizio(), 0, 18.8, 3.9)
    costruisci("palme", palma(-5.4, 18.6, 3.9, 2.5) + palma(5.2, 18.6, 3.9, 2.6) + palma(7.2, 20.5, 3.9, 2.3))
    palazzi = palazzo_romano(5.1, 12.4, 8.6, 5.5, "#E8825F") + palazzo_romano(-12.6, -5.3, 8.6, 5.5, "#EFA55C")
    # più in fuori li vedono solo gli schermi larghi: bastano due case semplici
    palazzi += casa_romana(-17.0, 8.2, 8.4, 6.4, "#E2B25E") + casa_romana(16.8, 8.2, 8.4, 6.4, "#EDB169")
    costruisci("palazzi", palazzi)
    dietro = []
    for x1, x2, colore in ((-15, -3.4, "#E59A5F"), (3.4, 15, "#EDB169")):
        dietro.append(tra(x1, x2, 26, 30, 3.9, 6.3, colore))
        dietro.append(scatola(((x1 + x2) / 2, 28, 6.42), (x2 - x1 + 0.6, 4.8, 0.34), "#D2603C", tondo=0.2, passi=1))
        for numero in range(9):
            x = x1 + (x2 - x1) * (numero + 0.5) / 9
            dietro.append(tra(x - 0.22, x + 0.22, 25.97, 26, 4.8, 5.6, vetro(dadi, "#7B5A48")))
    costruisci("case", dietro)
    metti(barcaccia(), -1.75, 6.3)
    for x, y in ((-6.0, 5.4), (-8.6, 4.6), (9.6, 5.6)):
        metti(ombrellone(x, y), 0, 0)
    metti(carretto_dei_fiori(), 6.3, 5.6, giro=-12)
    oleandro = ["#EE8FA8", "#F7C4CF", "#E46F8E", "#FFF6F2"]
    vasi = []
    for x, y in ((-5.0, 7.0), (-7.4, 7.9), (-9.0, 7.9), (-10.6, 7.9), (5.0, 7.4), (7.4, 7.9), (9.0, 7.9), (10.6, 7.9),
                 (-4.5, 3.4), (4.5, 3.4), (-7.6, 1.4), (7.8, 1.6)):
        vasi += vaso_fiorito(x, y, oleandro)
    al_vento("vasi", vasi)
    lampioni = []
    for x, y in ((-4.5, 8.2), (4.5, 8.2), (-7.4, 3.0), (7.9, 3.4)):
        lampioni += lampione(x, y, 3.0, 3)
        lampada_di_notte(x, y - 0.3, 3.0, 70)
    costruisci("lampioni", lampioni)
    # la notte: la scalinata, la chiesa, l'obelisco
    for x, y, z, potenza in ((-2.6, 11.5, 3.4, 90), (2.6, 11.5, 3.4, 90), (-1.9, 21, 4.6, 130), (1.9, 21, 4.6, 130),
                             (0, 17.8, 4.4, 50), (-9, 7.2, 1.6, 70), (9, 7.2, 1.6, 70), (0, 5.4, 1.2, 40)):
        lampada_di_notte(x, y, z, potenza)

    misure = piazzola("#A9683A", "#2F8060", ["#E8A92F", "#D9715A", "#4A6EA0", "#D9715A", "#4A6EA0"])
    luce_del_giorno("#FFEBCB", 2.8, "#D3E0EC", 0.5)
    misure["luci"] = {"sfondo": "#CFE0F0", "cielo": "#F4F8FF", "terra": "#D8BE92", "forza_cielo": 2.2,
                      "colore": "#FFF0D8", "forza": 2.6}
    return misure


# ------------------------------------------------------------------ Washington: la vasca e l'obelisco

MARMO = "#F4ECDC"
MARMO_SCURO = "#DDD2BC"


def colonna_grande(raggio, alto):
    """Come quelle del Lincoln Memorial: larga, scanalata, con il cuscino tondo sotto il blocco quadrato."""
    pezzi = colonna(raggio, alto - 0.28, MARMO, 18)[:1]
    cuscino = tornio([(0, 0.16), (raggio * 1.3, 0.16), (raggio * 0.86, 0), (0, 0)], 28, 1, quadrato=2)
    pezzi.append(colora(porta(cuscino, 0, 0, alto - 0.4), MARMO))
    lato = raggio * 1.35
    pezzi.append(tra(-lato, lato, -lato, lato, alto - 0.24, alto, MARMO))
    pezzi.append(colora(disco(raggio * 1.08, raggio * 0.36), MARMO))
    return pezzi


def portico():
    """La cornice: due colonne ai lati, altre due più in fuori, e la trave sopra."""
    pezzi = []
    for x in (-9.0, -5.25, 5.25, 9.0):
        pezzi += sposta_tutti(colonna_grande(0.56, 4.35), x, 3.45)
    pezzi.append(tra(-11, 11, 2.75, 4.15, 4.35, 4.8, MARMO))
    pezzi.append(tra(-11.1, 11.1, 2.65, 4.2, 4.8, 5.3, MARMO_SCURO))
    pezzi.append(tra(-11.3, 11.3, 2.5, 4.3, 5.3, 5.5, MARMO))
    for numero in range(22):
        x = -10.5 + numero
        pezzi.append(tra(x - 0.24, x + 0.24, 2.7, 2.75, 4.72, 4.8, MARMO_SCURO))
    costruisci("portico", pezzi)


def scrivi_colore(colore):
    return "#%02X%02X%02X" % (int(colore.x), int(colore.y), int(colore.z))


def vasca():
    """L'acqua lunga e dritta che arriva fino all'obelisco. Il riflesso è dipinto: una striscia appena più chiara
    dell'acqua, che si allarga quanto l'obelisco visto da dove guarda il pubblico."""
    pezzi = [tra(-2.35, 2.35, 5.6, 28.4, 0, 0.1, MARMO)]
    vicina = Vector((0x6F, 0xA8, 0xDC))
    lontana = Vector((0xD2, 0xE4, 0xF4))
    strisce = 28    # tante e strette: con otto l'acqua sembrava una scalinata
    for numero in range(strisce):
        quota = numero / (strisce - 1)
        acqua = scrivi_colore(vicina.lerp(lontana, quota))
        riflesso = scrivi_colore(vicina.lerp(lontana, 0.3 + 0.7 * quota))
        y1 = 5.9 + 22.2 * numero / strisce
        y2 = 5.9 + 22.2 * (numero + 1) / strisce
        pezzi.append(quadro([(-2, y1, 0.11), (2, y1, 0.11), (2, y2, 0.11), (-2, y2, 0.11)], acqua))
        vicino = 0.36 * (y1 - CAMERA[1]) / (32 - CAMERA[1])
        lontano = 0.36 * (y2 - CAMERA[1]) / (32 - CAMERA[1])
        striscia = [(-vicino, y1, 0.13), (vicino, y1, 0.13), (lontano, y2, 0.13), (-lontano, y2, 0.13)]
        pezzi.append(quadro(striscia, riflesso))
    costruisci("vasca", pezzi)


def obelisco():
    """Il Washington Monument: alto 7,7 perché a quaranta metri la punta resti sotto la trave del portico."""
    fusto = tornio([(0, 7.7), (0.3, 7.25), (0.42, 0), (0, 0)], 4, 1, quadrato=2)
    pezzi = [colora(gira(fusto, z=45), MARMO)]
    for z in range(1, 8):    # i corsi di pietra, appena segnati
        largo = 0.3 + 0.12 * (7.25 - z) / 7.25
        lato = largo * math.sqrt(0.5) + 0.004
        pezzi.append(tra(-lato, lato, -lato, lato, z, z + 0.03, MARMO_SCURO))
    pezzi.append(tra(-0.7, 0.7, -0.7, 0.7, 0, 0.14, MARMO_SCURO))
    return pezzi


def bandiera(x, y, alto):
    """Quella a stelle e strisce, ferma nel vento."""
    pezzi = [asta((x, y, 0), (x, y, alto), 0.05, "#C9CCD2"),
             colora(ellissoide((x, y, alto + 0.04), (0.06, 0.06, 0.06), 8, 5), "#EDB84A")]
    for numero in range(7):
        tinta = "#D8452F"
        if numero % 2 == 1:
            tinta = "#FFFDF5"
        z = alto - 0.1 - 0.09 * numero
        pezzi.append(tra(x + 0.03, x + 1.0, y - 0.015, y + 0.015, z - 0.09, z, tinta))
    pezzi.append(tra(x + 0.03, x + 0.45, y - 0.03, y - 0.015, alto - 0.46, alto - 0.1, "#33539E"))
    for riga in range(3):
        for colonna_numero in range(4):
            stella_x = x + 0.1 + 0.095 * colonna_numero
            z = alto - 0.16 - 0.115 * riga
            pezzi.append(tra(stella_x - 0.018, stella_x + 0.018, y - 0.036, y - 0.03, z - 0.018, z + 0.018, "#FFFDF5"))
    return pezzi


def campidoglio():
    """La cupola bianca in fondo al viale, con le due ali. L'origine è in mezzo, per terra."""
    ombra = "#B9BDC4"
    pezzi = [
        tra(-5.2, 5.2, 0, 4, 0, 2.6, MARMO),
        tra(-5.35, 5.35, -0.15, 4.1, 2.6, 2.8, MARMO_SCURO),
        tra(-1.8, 1.8, -0.8, 0, 0, 2.7, MARMO),
        quadro([(-2.0, -0.82, 2.7), (2.0, -0.82, 2.7), (0, -0.82, 3.5)], MARMO),
        colora(porta(disco(1.75, 0.5), 0, 1.8, 2.8), MARMO),
        colora(porta(disco(1.3, 1.25), 0, 1.8, 3.3), ombra),
        colora(porta(disco(1.6, 0.16), 0, 1.8, 4.5), MARMO),
        colora(porta(tornio([(0, 1.75), (0.35, 1.7), (1.0, 1.15), (1.32, 0.4), (1.36, 0), (0, 0)], 24, 2, quadrato=2),
                     0, 1.8, 4.66), MARMO),
        colora(porta(disco(0.32, 0.5), 0, 1.8, 6.35), MARMO),
        colora(porta(tornio([(0, 0.5), (0.1, 0.4), (0.34, 0), (0, 0)], 14, 1, quadrato=2), 0, 1.8, 6.85), MARMO),
    ]
    for numero in range(16):
        giro = 2 * math.pi * numero / 16
        x = 1.52 * math.cos(giro)
        y = 1.8 + 1.52 * math.sin(giro)
        pezzi.append(tra(x - 0.09, x + 0.09, y - 0.09, y + 0.09, 3.3, 4.5, MARMO))
        # le costole della cupola
        costola = []
        for raggio, su in ((1.37, 4.7), (1.33, 5.06), (1.02, 5.82), (0.4, 6.36)):
            costola.append((raggio * math.cos(giro), 1.8 + raggio * math.sin(giro), su))
        pezzi.append(colora(tubo(costola, [0.05, 0.05, 0.045, 0.03], 5, 1), MARMO_SCURO))
    for x in (-4.6, -3.9, -3.2, -2.5, 2.5, 3.2, 3.9, 4.6):
        for z in (0.5, 1.6):
            pezzi.append(tra(x - 0.14, x + 0.14, -0.02, 0, z, z + 0.65, ombra))
    for numero in range(6):
        pezzi.append(colora(porta(disco(0.12, 2.4), -1.5 + 0.6 * numero, -0.95, 0.2), MARMO))
    return pezzi


def museo(x1, x2, y, alto):
    """I palazzi bianchi lungo il viale: un portico di pilastri con l'ombra dietro."""
    pezzi = [
        tra(x1 + 0.1, x2 - 0.1, y, y + 4.8, 0, alto - 0.1, "#C9CDD0"),
        tra(x1 - 0.2, x2 + 0.2, y - 0.6, y + 5.1, alto, alto + 0.3, MARMO),
        tra(x1 - 0.2, x2 + 0.2, y - 0.6, y + 5.1, 0, 0.6, MARMO),
        tra(x1, x2, y - 0.4, y + 5, alto - 0.6, alto, MARMO),
    ]
    quanti = round((x2 - x1) / 0.85)
    for numero in range(quanti + 1):
        x = x1 + (x2 - x1) * numero / quanti
        pezzi.append(tra(x - 0.17, x + 0.17, y - 0.4, y, 0.6, alto - 0.6, MARMO))
        if numero < quanti:    # tra un pilastro e l'altro una finestra alta
            pezzi.append(tra(x + 0.27, x + 0.58, y - 0.02, y, 1.0, alto - 1.0, vetro(dadi, "#A9B6C2")))
    return pezzi


def tempietto():
    """Il tempietto tondo nel parco: sei colonne e il tetto a cono."""
    tetto = tornio([(0, 0.55), (0.9, 0), (0, 0)], 24, 1, quadrato=2)
    pezzi = [
        colora(disco(0.95, 0.16), MARMO_SCURO),
        colora(porta(disco(0.84, 0.2), 0, 0, 1.76), MARMO),
        colora(porta(tetto, 0, 0, 1.96), MARMO),
    ]
    for numero in range(6):
        giro = 2 * math.pi * numero / 6 + 0.5
        pezzi += sposta_tutti(colonna(0.1, 1.6, MARMO, 6), 0.66 * math.cos(giro), 0.66 * math.sin(giro), 0.16)
    return pezzi


def giardino_di_washington():
    """Il prato attorno alla vasca: alberi, ciliegi in fiore, tulipani, cespugli e lampioni lungo i vialetti."""
    verdi = ["#5E9E48", "#529140", "#6CAB52", "#77B45A"]
    ciliegio = ["#F4B6C8", "#F7CBD6", "#EFA3BA", "#FBE0E6"]
    alberi = []
    for riga in range(7):
        y = 10.5 + 3.1 * riga
        palle = 6 - riga // 2
        for lato in (-1, 1):
            alberi += albero(lato * 5.3, y, 2.1, 1.2, verdi, palle)
            if riga % 2 == 0:
                alberi += albero(lato * 8.4, y + 1.2, 2.3, 1.4, ciliegio, palle)
                alberi += albero(lato * 13.5, y + 2.4, 3.0, 1.8, verdi, 4)
    for x, y in ((-10.8, 9.4), (11.0, 9.8), (-12.0, 15.5), (12.2, 16.5), (-17.5, 13.0), (17.8, 13.5)):
        alberi += albero(x, y, 2.4, 1.5, ciliegio)
    al_vento("alberi", alberi)

    isole = []
    for x, y, raggio_x, raggio_y in ((-7.4, 0.2, 2.6, 1.5), (7.6, 0.2, 2.6, 1.5), (-7.8, 6.9, 2.6, 1.1),
                                     (8.0, 6.9, 2.6, 1.1), (-8.0, 13.6, 2.0, 2.2), (8.2, 13.6, 2.0, 2.2),
                                     (-13, 12, 3.0, 1.8), (13.5, 12.5, 3.0, 1.8)):
        isole.append(macchia_di_prato(x, y, raggio_x, raggio_y, "#A9CB72"))
    costruisci("isole", isole)["gruppo"] = SENZA_OMBRA

    erba = ["#6FA64B", "#7FB356", "#5F9843"]
    tulipani = ["#E0503A", "#F5C84B", "#F2A0A8", "#FFFDF5"]
    azalee = ["#F2A0A8", "#FFFDF5", "#E46F8E"]
    piante = fiori_davanti(erba, ["#FFFDF5", "#F5C84B", "#FFFDF5", "#F2A0A8"])
    # ai lati della coperta, dove guarda chi è al computer
    for x, y, raggio, quanti in ((-3.9, -1.7, 0.6, 22), (3.9, -1.9, 0.6, 22), (-4.7, -0.4, 0.6, 18),
                                 (4.9, -0.6, 0.6, 18), (-3.1, -2.7, 0.45, 14), (3.2, -2.8, 0.45, 14)):
        piante += macchia(x, y, raggio, quanti, erba, ["#FFFDF5", "#F5C84B", "#F2A0A8", "#E0503A"])
    for lato in (-1, 1):
        for x, y, raggio, quanti in ((7.2, 0.9, 1.0, 30), (5.4, 1.4, 0.6, 18), (9.4, 1.6, 0.9, 20),
                                     (4.6, 6.0, 0.6, 24), (7.2, 6.2, 0.9, 38), (9.6, 6.4, 0.9, 30),
                                     (7.6, 9.6, 0.9, 26), (6.8, 12.4, 0.8, 16), (10.2, 11.6, 1.1, 20),
                                     (12.6, 8.2, 1.1, 26), (4.6, 14.6, 0.5, 14)):
            piante += macchia(lato * x, y, raggio, quanti, erba, tulipani)
        for x, y, raggio in ((5.9, 1.9, 0.42), (8.4, 1.8, 0.5), (3.3, 5.9, 0.42), (8.5, 5.9, 0.55), (11.6, 6.6, 0.75),
                             (4.75, 12.0, 0.42), (4.75, 18.2, 0.42), (6.9, 15.2, 0.6), (10.6, 13.8, 0.7),
                             (14.6, 8.0, 0.9)):
            piante += cespuglio(lato * x, y, raggio, verdi, azalee)
    al_vento("giardino", piante)

    vasi = []
    for x, y in ((-6.2, 3.2), (6.2, 3.2), (-8.0, 3.2), (8.0, 3.2)):
        vasi += vaso_fiorito(x, y, tulipani)
    al_vento("vasi", vasi)

    lampioni = []
    for lato in (-1, 1):
        for x, y in ((2.75, 9), (2.75, 14), (2.75, 19), (2.75, 24), (7.0, 10.8), (11.4, 14.2)):
            lampioni += lampione(lato * x, y, 2.1, 1)
            lampada_di_notte(lato * x, y - 0.3, 2.2, 50)
    costruisci("lampioni", lampioni)


def washington():
    """Washington con il cielo azzurro: dal portico si vedono la vasca, l'obelisco e il Campidoglio."""
    cielo(["#F2F0EA", "#E2EAF2", "#BFD9F2", "#98C2EC", "#7FB0E6"])
    terreno("#8DB860", "#9CC06C")
    prepara_finestre("#A9B6C2")
    # il marmo sta solo sotto il portico, tra due cordoli: davanti e dietro è tutto prato
    pavimento = [tra(-14, 14, 2.5, 4.6, 0, 0.004, MARMO_SCURO), tra(-14, 14, 4.6, 5.0, 0, 0.05, MARMO),
                 tra(-14, 14, 2.4, 2.6, 0, 0.05, MARMO)]
    costruisci("pavimento", pavimento)
    lastre = selciato(-14, 14, 2.6, 4.5, 1.7, 0.95, ["#F4ECDC", "#EFE5D1", "#F8F1E3", "#EADFC9"])
    metti(lastre, 0, 0, gruppo=SENZA_OMBRA)
    portico()
    vasca()
    metti(obelisco(), 0, 32, giro=0)
    vialetti = []
    for lato in (-1, 1):
        x1 = min(lato * 3.1, lato * 4.0)
        x2 = max(lato * 3.1, lato * 4.0)
        vialetti.append(tra(x1, x2, 5, 30, 0, 0.02, "#E6D6B4"))
    vialetti.append(colora(porta(disco(4.2, 0.03), 0, 32, 0), "#E6D6B4"))
    costruisci("vialetti", vialetti)
    erba_e_fiori(70, 20, ["#6FA64B", "#7FB356", "#5F9843"], ["#FFFDF5", "#F5C84B"])
    bandiere = []
    for numero in range(8):
        giro = math.radians(200 + 20 * numero)
        bandiere += bandiera(3.4 * math.cos(giro) - 0.4, 32 + 3.4 * math.sin(giro), 2.7)
    costruisci("bandiere", bandiere)
    metti(campidoglio(), -4.6, 52)
    musei = museo(-24, -13, 47, 5.0) + museo(-11.5, -9.9, 50, 3.4) + museo(6.5, 13.4, 50, 4.6)
    musei += museo(15, 24, 46, 5.2) + museo(1.6, 5.4, 53, 3.0)
    costruisci("musei", musei)
    metti(tempietto(), -5.9, 7.6)
    metti(tempietto(), 6.0, 7.6)
    metti(panchina("#3E7A5A"), -4.4, 9.2, giro=50)
    metti(panchina("#3E7A5A"), 4.4, 9.2, giro=-50)
    giardino_di_washington()
    # la notte: l'obelisco e il Campidoglio illuminati dal basso, le colonne del portico
    for x, y, z, potenza in ((-1.5, 29.5, 0.6, 160), (1.5, 29.5, 0.6, 160), (-4.6, 49, 2.0, 420), (-18, 45, 1.5, 260),
                             (10, 47, 1.5, 220), (19, 44, 1.5, 260), (-7.1, 4.8, 0.6, 60), (7.1, 4.8, 0.6, 60)):
        lampada_di_notte(x, y, z, potenza)

    misure = piazzola("#A9683A", "#3F63B8", ["#E8A92F", "#D9715A", "#3E7F66", "#D9715A", "#E8A92F"])
    misure["soste"][2] = (-3.5, -0.6, 0, 95)    # più in fuori: chi siede davanti non ne copre la testa
    luce_del_giorno("#FFF1DA", 2.7, "#CFDFF0", 0.5)
    misure["luci"] = {"sfondo": "#D5E3F1", "cielo": "#F2F8FF", "terra": "#D9D2BE", "forza_cielo": 2.2,
                      "colore": "#FFF4E2", "forza": 2.6}
    return misure


CREA = {
    "colosseo": colosseo,
    "parigi": parigi,
    "spagna": spagna,
    "washington": washington,
}


if __name__ == "__main__":
    salva(CREA, quanto_fitto)

# Besidely: costruisce da zero i luoghi 3D dove si studia.
#
# Uso:
#   python crea_luoghi.py ID CARTELLA           salva luogo_<ID>.glb, pronto per il sito
#   python crea_luoghi.py ID CARTELLA bozza     lo stesso in un minuto, con la luce più grossolana
#
# Metri, z in alto, il davanti verso -y (dove sta il pubblico), x negativo a sinistra di chi guarda.
# I giri sono in gradi: 0 guarda verso -y, positivo gira verso +x.
# Ogni mobile è una funzione che restituisce i suoi pezzi, disegnati con il centro della base nell'origine.

import math
import random
import sys

import bpy
import numpy as np
from mathutils import Vector

import crea_modelli
import prepara_luogo
from crea_modelli import (aggiungi_alla_scena, aggiungi_luce, ciambella, colore_lineare, curva_morbida, ellissoide,
                          materiale, scatola_morbida, svuota_scena, tornio, tubo)
from crea_oggetti import colora, disco, gira, materiali, porta
from prepara_luogo import SOLO_DI_NOTTE

# Le misure del palco, uguali per tutti i luoghi: le ha provate `stanze` con le persone vere
FONDO = 2.2           # y della parete di fondo
LATO = 4.2            # x delle pareti di lato
SOFFITTO = 3.9
PIU_AVANTI = -10      # y dove finiscono davvero pareti e soffitto
SENZA_OMBRA = 9       # il numero di quel pezzo. I gruppi che si muovono contano da 1 (vedi separa_gruppi)
PORTA = (0.1, 1.1)    # da y a y, nella parete di sinistra
ALTA_PORTA = 2.0
CAMERA = (0, -7.2, 3.5)
CENTRO = (0, 0, 1.05)
SOLE = (-1, -6, 6)
SPIEGA = (-1.52, 1.74, 0, 30)    # accanto alla lavagna: da qui la testa si vede tra quelle dei posti 1 e 3
SPIEGA_IN_ALTO = (-1.5, 1.74, 0.3, 30)    # in lofi e in salotto finirebbe dietro al posto 3: sta su una pedana
PEDANA = (-1.5, 1.74, 0, 0.76, 0.5)       # x, y, giro, larga, profonda: come gli ingombri


# ------------------------------------------------------------------ aiuti

def costruisci(nome, pezzi):
    """Come crea_oggetto, ma le facce piatte e isolate guardano dalla parte giusta.

    crea_oggetto gira tutte le facce verso fuori, e per una faccia da sola "fuori" non vuol dire niente: tira a caso.
    Quelle forme (lastre, vetri, colline) nascono già girate bene: qui si rimettono come erano.
    """
    oggetto = crea_modelli.crea_oggetto(nome, pezzi)
    facce_finite = oggetto.data.polygons
    numero = 0
    for forma, colore in pezzi:
        vertici = forma[0]
        facce = forma[1]
        angoli = 0
        for faccia in facce:
            angoli += len(faccia)
        isolate = angoli == len(vertici)    # ogni vertice è di una faccia sola
        for faccia in facce:
            if isolate:
                a = Vector(vertici[faccia[0]])
                b = Vector(vertici[faccia[1]])
                c = Vector(vertici[faccia[2]])
                if (b - a).cross(c - a).dot(facce_finite[numero].normal) < 0:
                    facce_finite[numero].flip()
            numero += 1
    oggetto.data.update()
    return oggetto


def scatola(centro, misure, colore, tondo=0.12, passi=1):
    """Una scatola con gli spigoli morbidi. "misure" = larga, profonda, alta."""
    mezze = (misure[0] / 2, misure[1] / 2, misure[2] / 2)
    return colora(scatola_morbida(centro, mezze, tondo, passi), colore)


def lastra(centro, misure, colore, luce=0.0):
    """Una scatola a spigoli vivi: assi, pareti, quadri."""
    x, y, z = centro
    a = misure[0] / 2
    b = misure[1] / 2
    c = misure[2] / 2
    vertici = [(x - a, y - b, z - c), (x + a, y - b, z - c), (x + a, y + b, z - c), (x - a, y + b, z - c),
               (x - a, y - b, z + c), (x + a, y - b, z + c), (x + a, y + b, z + c), (x - a, y + b, z + c)]
    facce = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    # ogni faccia ha i suoi vertici: così la luce non la arrotonda
    separati = []
    nuove = []
    for faccia in facce:
        inizio = len(separati)
        for angolo in faccia:
            separati.append(vertici[angolo])
        nuove.append((inizio, inizio + 1, inizio + 2, inizio + 3))
    return colora((separati, nuove), colore, luce)


def metti(pezzi, x, y, z=0.0, giro=0.0, gruppo=0):
    """Porta un mobile al suo posto e lo aggiunge alla scena. "gruppo": vedi separa_gruppi in prepara_luogo.py."""
    portati = []
    for forma, colore in pezzi:
        portati.append((porta(gira(forma, z=giro), x, y, z), colore))
    mobile = costruisci("mobile", portati)
    mobile["gruppo"] = gruppo


def tinta_sfumata(nome, colori, luce=1.0):
    """Un materiale acceso che sfuma dal primo colore (in basso) all'ultimo: cieli e finestre."""
    alta = 128
    righe = []
    for riga in range(alta):
        posto = riga / (alta - 1) * (len(colori) - 1)
        sotto = min(int(posto), len(colori) - 2)
        quota = posto - sotto
        a = np.array(colore_lineare(colori[sotto])[:3])
        b = np.array(colore_lineare(colori[sotto + 1])[:3])
        riga_colorata = np.ones((4, 4))
        riga_colorata[:, :3] = prepara_luogo.in_srgb(a * (1 - quota) + b * quota)
        righe.append(riga_colorata)
    immagine = bpy.data.images.new(nome, 4, alta)
    immagine.pixels.foreach_set(np.array(righe, dtype=np.float32).ravel())
    immagine.pack()
    materia = materiale(nome, "#000000")
    nodo = materia.node_tree.nodes.new("ShaderNodeTexImage")
    nodo.image = immagine
    nodo.extension = "EXTEND"
    ingressi = materia.node_tree.nodes["Principled BSDF"].inputs
    materia.node_tree.links.new(nodo.outputs["Color"], ingressi["Emission Color"])
    ingressi["Emission Strength"].default_value = luce
    # senza il riflesso del sole, che cambia da un riquadro del cielo all'altro
    ingressi["Specular IOR Level"].default_value = 0
    return materia


def stendi_in_altezza(oggetto, basso, alto):
    """Dice alla tinta sfumata dove comincia e dove finisce, secondo l'altezza dei punti."""
    maglia = oggetto.data
    foglio = maglia.uv_layers.new(name="luce")
    for faccia in maglia.polygons:
        for angolo in faccia.loop_indices:
            z = maglia.vertices[maglia.loops[angolo].vertex_index].co.z
            foglio.data[angolo].uv = (0.5, (z - basso) / (alto - basso))


def guscio(largo, davanti, colore_pavimento, colore_pareti, colore_soffitto):
    """Pavimento di assi, tre pareti, soffitto, e a sinistra la porta da cui si entra.

    Davanti è aperto, ma le pareti vanno avanti oltre la vista: dal telefono, che guarda da lontano, si vede anche il
    soffitto sopra la testa di chi guarda. L'ultimo pezzo non fa ombra, se no la luce che entra da lì sarebbe meno.
    """
    pezzi = [
        lastra((0, FONDO + 0.05, SOFFITTO / 2), (largo * 2 + 0.2, 0.1, SOFFITTO), colore_pareti),
        lastra((0, (FONDO + davanti) / 2, SOFFITTO + 0.05), (largo * 2, FONDO - davanti, 0.1), colore_soffitto),
    ]
    da_porta, a_porta = PORTA
    tratti = [(1, davanti, -1.5), (1, -1.5, FONDO), (-1, davanti, -1.5), (-1, -1.5, da_porta), (-1, a_porta, FONDO)]
    for lato, inizio, fine in tratti:
        pezzi.append(lastra((lato * (largo + 0.05), (inizio + fine) / 2, SOFFITTO / 2), (0.1, fine - inizio, SOFFITTO),
                            colore_pareti))
    # sopra la porta, e il corridoio che si intravede dietro
    in_mezzo = (da_porta + a_porta) / 2
    pezzi.append(lastra((-largo - 0.05, in_mezzo, (SOFFITTO + ALTA_PORTA) / 2),
                        (0.1, a_porta - da_porta, SOFFITTO - ALTA_PORTA), colore_pareti))
    pezzi.append(lastra((-largo - 1.4, in_mezzo, 1.5), (0.1, 3, 3), "#E8B98A"))
    pezzi.append(lastra((-largo - 0.75, in_mezzo, -0.03), (1.3, 3, 0.05), colore_pavimento[0]))
    for y in (da_porta, a_porta):
        pezzi.append(lastra((-largo - 0.03, y, ALTA_PORTA / 2), (0.16, 0.1, ALTA_PORTA + 0.1), "#F3DFC6"))
    pezzi.append(lastra((-largo - 0.03, in_mezzo, ALTA_PORTA + 0.05), (0.16, a_porta - da_porta + 0.2, 0.1), "#F3DFC6"))
    costruisci("guscio", pezzi)
    in_mezzo = (davanti + PIU_AVANTI) / 2
    lungo = davanti - PIU_AVANTI
    prolunga = [
        lastra((0, in_mezzo, SOFFITTO + 0.05), (largo * 2, lungo, 0.1), colore_soffitto),
        lastra((0, in_mezzo, -0.05), (largo * 2, lungo, 0.1), colore_pavimento[0]),
    ]
    for lato in (-1, 1):
        prolunga.append(lastra((lato * (largo + 0.05), in_mezzo, SOFFITTO / 2), (0.1, lungo, SOFFITTO), colore_pareti))
    metti(prolunga, 0, 0, gruppo=SENZA_OMBRA)

    dadi = random.Random(7)    # sempre le stesse assi, a ogni giro
    assi = [lastra((0, (FONDO + davanti) / 2, -0.06), (largo * 2, FONDO - davanti, 0.08), "#4A2616")]
    larga = 0.42
    quante = round(largo * 2 / larga)
    for numero in range(quante):
        x = -largo + larga * (numero + 0.5)
        y = FONDO + dadi.uniform(0, 1.5)
        while y > davanti:
            lunga = dadi.choice([1.8, 2.3, 2.8])
            inizio = max(y - lunga, davanti)
            fine = min(y, FONDO)
            if fine > inizio:
                tinta = dadi.choice(colore_pavimento)
                misure = (larga - 0.012, fine - inizio - 0.012, 0.04)
                assi.append(lastra((x, (inizio + fine) / 2, -0.02), misure, tinta))
            y -= lunga
    costruisci("pavimento", assi)


def quanto_fitto(centro):
    """Soffitto e parti davanti si vedono solo dal telefono, di sfuggita: lì l'immagine della luce è più piccola."""
    if centro.z > SOFFITTO - 0.1 or centro.y < -2.9:
        return 0.35
    return 1


# ------------------------------------------------------------------ mobili

def cuscino(largo, fondo, alto, colore):
    return [scatola((0, 0, alto / 2), (largo, fondo, alto), colore, tondo=0.55, passi=2)]


def letto(largo, lungo, colore_coperta, colore_legno):
    """Un letto con la testata in fondo (+y). Il materasso arriva a 0,42."""
    alto = 0.42
    pezzi = [
        scatola((0, 0, 0.13), (largo, lungo, 0.18), colore_legno, tondo=0.1),
        scatola((0, lungo / 2 - 0.04, 0.42), (largo + 0.06, 0.1, 0.84), colore_legno, tondo=0.2),
        scatola((0, 0, 0.3), (largo - 0.05, lungo - 0.06, 0.2), "#FFF3E4", tondo=0.3, passi=2),
        scatola((0, -0.14, 0.335), (largo - 0.01, lungo - 0.34, 0.19), colore_coperta, tondo=0.3, passi=2),
        scatola((0, lungo / 2 - 0.36, alto + 0.05), (largo - 0.3, 0.34, 0.18), "#F6E7DA", tondo=0.55, passi=2),
    ]
    for x in (-largo / 2 + 0.1, largo / 2 - 0.1):
        for y in (-lungo / 2 + 0.1, lungo / 2 - 0.1):
            pezzi.append(colora(tubo([(x, y, 0.04), (x, y, 0.1)], [0.04, 0.05], spicchi=10), colore_legno))
    return pezzi


def pouf(raggio, alto, colore, colore_cucitura):
    profilo = [(0, alto), (raggio * 0.55, alto * 0.97), (raggio * 0.92, alto * 0.72), (raggio, alto * 0.42),
               (raggio * 0.88, alto * 0.1), (raggio * 0.6, 0), (0, 0)]
    pezzi = [colora(tornio(profilo, 32, 3, quadrato=2), colore)]
    for numero in range(8):
        cucitura = []
        for distanza, altezza in curva_morbida(profilo[1:5], 2):
            cucitura.append((distanza + 0.002, 0, altezza + 0.002))
        riga = tubo(cucitura, [0.008] * len(cucitura), spicchi=6, passi=1)
        pezzi.append(colora(gira(riga, z=45 * numero + 22), colore_cucitura))
    return pezzi


def sedia(colore_legno, colore_cuscino):
    """La seduta sta a 0,42."""
    pezzi = [
        scatola((0, 0, 0.35), (0.52, 0.5, 0.06), colore_legno, tondo=0.25),
        scatola((0, -0.01, 0.4), (0.47, 0.45, 0.07), colore_cuscino, tondo=0.5, passi=2),
        scatola((0, 0.27, 0.86), (0.54, 0.05, 0.16), colore_legno, tondo=0.3),
        scatola((0, 0.255, 0.62), (0.44, 0.03, 0.09), colore_legno, tondo=0.3),
    ]
    for lato in (-1, 1):
        x = 0.22 * lato
        pezzi.append(colora(tubo([(x, -0.2, 0.34), (x * 1.12, -0.23, 0.02)], [0.03, 0.022], spicchi=10), colore_legno))
        pezzi.append(colora(tubo([(x * 1.12, 0.25, 0.02), (x, 0.21, 0.36), (x, 0.27, 0.86)], [0.022, 0.03, 0.026],
                                 spicchi=10), colore_legno))
    return pezzi


def tavolino(largo, fondo, alto, colore):
    pezzi = [
        scatola((0, 0, alto - 0.035), (largo, fondo, 0.07), colore, tondo=0.15),
        scatola((0, 0, alto - 0.1), (largo - 0.16, fondo - 0.12, 0.08), colore, tondo=0.1),
    ]
    for x in (-largo / 2 + 0.1, largo / 2 - 0.1):
        for y in (-fondo / 2 + 0.08, fondo / 2 - 0.08):
            pezzi.append(colora(tubo([(x, y, alto - 0.08), (x, y, 0.02)], [0.034, 0.028], spicchi=10), colore))
    return pezzi


def fila_di_libri(largo, alto, colori, dadi):
    """Libri in piedi uno accanto all'altro, dal bordo sinistro."""
    pezzi = []
    x = -largo / 2
    while x < largo / 2 - 0.05:
        grosso = dadi.uniform(0.028, 0.055)
        lungo = alto * dadi.uniform(0.72, 0.98)
        centro = (x + grosso / 2, dadi.uniform(-0.01, 0.01), lungo / 2)
        pezzi.append(lastra(centro, (grosso - 0.003, 0.17, lungo), dadi.choice(colori)))
        x += grosso
    return pezzi


def mobile_basso(largo, fondo, alto, colore, colori_libri, dadi):
    """Una libreria bassa a due ripiani: sopra ci stanno tre oggetti guadagnati."""
    grosso = 0.045
    pezzi = [
        scatola((0, 0, alto - grosso / 2), (largo + 0.05, fondo + 0.03, grosso), colore, tondo=0.15),
        lastra((0, fondo / 2 - 0.01, alto / 2), (largo, 0.02, alto - 0.06), "#6E3F26"),
    ]
    for z in (0.06, alto / 2):
        pezzi.append(lastra((0, 0, z), (largo, fondo, grosso * 0.8), colore))
    for numero in range(4):
        x = -largo / 2 + largo * numero / 3
        pezzi.append(lastra((x, 0, alto / 2), (grosso, fondo, alto - 0.06), colore))
    vano = largo / 3
    for ripiano in (0.08, alto / 2 + 0.02):
        for numero in range(3):
            pieno = vano * dadi.uniform(0.55, 0.9)
            for forma, tinta in fila_di_libri(pieno, alto / 2 - 0.09, colori_libri, dadi):
                x = -largo / 2 + vano * (numero + 0.5) - (vano - pieno) / 2 + 0.03
                pezzi.append((porta(forma, x, -0.02, ripiano), tinta))
    return pezzi


def lavagna(largo, alto, colore_legno, colore_quadro="#4A7364"):
    """Il centro del quadro sta nell'origine e il dietro tocca la parete."""
    bordo = 0.075
    pezzi = [lastra((0, -0.02, 0), (largo + 0.02, 0.03, alto + 0.02), colore_quadro)]
    for lato in (-1, 1):
        pezzi.append(scatola((lato * (largo + bordo) / 2, -0.035, 0), (bordo, 0.07, alto + bordo * 2), colore_legno))
        pezzi.append(scatola((0, -0.035, lato * (alto + bordo) / 2), (largo + bordo * 2, 0.07, bordo), colore_legno))
    pezzi.append(scatola((0, -0.08, -alto / 2 - 0.05), (largo * 0.8, 0.12, 0.03), colore_legno))
    pezzi.append(scatola((-0.3, -0.1, -alto / 2 - 0.02), (0.12, 0.025, 0.025), "#FFFFFF"))
    pezzi.append(scatola((-0.12, -0.1, -alto / 2 - 0.02), (0.1, 0.025, 0.025), "#F2A08C"))
    pezzi.append(scatola((0.45, -0.09, -alto / 2 - 0.01), (0.16, 0.06, 0.05), "#2F7D5F"))
    return pezzi


TRAMONTO = ["#F29A7E", "#DD7089", "#A85496", "#6B3F92", "#3A2D78", "#2A2463"]


def cielo_dietro(x, y, z, largo, alto, colori):
    """Il cielo di una finestra: un rettangolo sfumato, con il centro in (x, y, z)."""
    vertici = [(x - largo / 2, y, z - alto / 2), (x + largo / 2, y, z - alto / 2), (x + largo / 2, y, z + alto / 2),
               (x - largo / 2, y, z + alto / 2)]
    cielo = costruisci("cielo", [((vertici, [(0, 1, 2, 3)]), tinta_sfumata("cielo", colori, 0.95))])
    stendi_in_altezza(cielo, z - alto / 2, z + alto / 2)


def finestra(largo, alto, colore_legno):
    """Il centro sta nell'origine. Dentro ci sono la luna e la città, accese da sole: il cielo è a parte."""
    pezzi = []
    luna = gira(disco(0.16, 0.01), x=90)
    pezzi.append(colora(porta(luna, largo * 0.22, -0.004, alto * 0.2), "#FFEFC9", luce=1.0))
    palazzi = [(-0.42, 0.2, 0.42), (-0.2, 0.17, 0.62), (0.0, 0.2, 0.36), (0.2, 0.18, 0.66), (0.4, 0.22, 0.5)]
    for x, larga, alta in palazzi:
        centro = (x * largo, -0.008, -alto / 2 + alta / 2)
        pezzi.append(lastra(centro, (larga * largo, 0.006, alta), "#1E1636", luce=0.9))
        for riga in range(int(alta / 0.15)):
            for lato in (-1, 1):
                if (riga * 3 + lato + round(x * 10)) % 3 != 0:
                    vetro = (x * largo + lato * larga * largo * 0.22, -0.013, -alto / 2 + 0.1 + riga * 0.15)
                    pezzi.append(lastra(vetro, (0.05, 0.004, 0.06), "#FFD98A", luce=1.0))
    bordo = 0.09
    for lato in (-1, 1):
        pezzi.append(scatola((lato * (largo + bordo) / 2, -0.04, 0), (bordo, 0.1, alto + bordo * 2), colore_legno))
        pezzi.append(scatola((0, -0.04, lato * (alto + bordo) / 2), (largo + bordo * 2, 0.1, bordo), colore_legno))
    pezzi.append(scatola((0, -0.035, 0), (0.045, 0.06, alto), colore_legno))
    pezzi.append(scatola((0, -0.035, 0.05), (largo, 0.06, 0.045), colore_legno))
    return pezzi


def mensola(largo, colore):
    """Il dietro tocca la parete (y = 0), il ripiano sta a 0."""
    pezzi = [scatola((0, -0.1, -0.02), (largo, 0.2, 0.04), colore, tondo=0.2)]
    for lato in (-1, 1):
        pezzi.append(scatola((lato * (largo / 2 - 0.14), -0.07, -0.08), (0.04, 0.12, 0.08), colore, tondo=0.2))
    return pezzi


def piantina(colore_vaso, dadi):
    """Un vasetto con otto foglie che si aprono, alta circa 0,3."""
    vaso = [(0, 0.12), (0.07, 0.12), (0.075, 0.11), (0.052, 0.01), (0, 0)]
    pezzi = [colora(tornio(vaso, 16, 1, quadrato=2), colore_vaso)]
    for numero in range(8):
        foglia = porta(ellissoide((0, 0, 0), (0.034, 0.009, 0.1), 8, 8), 0, 0, 0.09)
        storta = gira(foglia, y=dadi.uniform(12, 48))
        verde = dadi.choice(["#4E8F5C", "#3F7D55", "#6AA56B"])
        pezzi.append(colora(porta(gira(storta, z=numero * 45), 0, 0, 0.11), verde))
    return pezzi


def lampada_tonda(raggio):
    """Una palla di luce su un piedino di legno."""
    return [
        colora(disco(raggio * 0.6, 0.03), "#8A5230"),
        colora(ellissoide((0, 0, raggio + 0.02), (raggio, raggio, raggio), 20, 14), "#FFE9BF", luce=1.0),
    ]


def tappeto_tondo(raggio_x, raggio_y, colori, scalino=0.003):
    """Anelli di colori diversi, dal più grande al più piccolo, uno appena sopra l'altro."""
    pezzi = []
    for numero in range(len(colori)):
        quota = 1 - numero / len(colori)
        contorno = disco(1, 0.012 + scalino * numero)
        vertici = []
        for x, y, z in contorno[0]:
            vertici.append((x * raggio_x * quota, y * raggio_y * quota, z))
        pezzi.append(colora((vertici, contorno[1]), colori[numero]))
    return pezzi


def gatto(colore):
    """Un gatto che dorme acciambellato, con la testa a sinistra."""
    pezzi = [
        colora(ellissoide((0.03, 0, 0.11), (0.24, 0.17, 0.12), 20, 12), colore),
        colora(ellissoide((-0.17, -0.07, 0.1), (0.115, 0.1, 0.095), 18, 12), colore),
        colora(tubo([(0.24, 0.04, 0.06), (0.24, -0.14, 0.05), (0.06, -0.2, 0.05), (-0.06, -0.19, 0.05)],
                    [0.045, 0.042, 0.038, 0.03], spicchi=10), colore),
        colora(ellissoide((-0.2, -0.163, 0.085), (0.014, 0.01, 0.01), 8, 6), "#5A2E22"),
    ]
    for lato in (-1, 1):
        orecchio = tornio([(0, 0.07), (0.022, 0.04), (0.045, 0), (0, -0.01)], 10, 1, quadrato=2)
        pezzi.append(colora(porta(gira(orecchio, y=18 * lato), -0.17 + 0.062 * lato, -0.05, 0.175), colore))
        occhio = [(-0.2 + 0.045 * lato - 0.02, -0.155, 0.115), (-0.2 + 0.045 * lato, -0.163, 0.106),
                  (-0.2 + 0.045 * lato + 0.02, -0.155, 0.115)]
        pezzi.append(colora(tubo(occhio, [0.005, 0.005, 0.005], spicchi=6, passi=1), "#5A2E22"))
    return pezzi


def poltrona(largo, colore, colore_cuscino, posti=1):
    """L'origine è dove ci si siede, a 0,43. Larga il doppio e con posti=2 è un divano."""
    pezzi = [
        scatola((0, 0.13, 0.19), (largo, 0.74, 0.24), colore, tondo=0.35, passi=2),
        scatola((0, 0.42, 0.52), (largo, 0.24, 0.72), colore, tondo=0.5, passi=2),
    ]
    comodo = largo - 0.32
    for numero in range(posti):
        x = -comodo / 2 + comodo * (numero + 0.5) / posti
        pezzi.append(scatola((x, 0.04, 0.35), (comodo / posti, 0.6, 0.18), colore_cuscino, tondo=0.4, passi=2))
    for lato in (-1, 1):
        pezzi.append(scatola((lato * (largo / 2 - 0.09), 0.1, 0.38), (0.2, 0.72, 0.42), colore, tondo=0.55, passi=2))
        for y in (-0.16, 0.42):
            piedino = tubo([(lato * (largo / 2 - 0.12), y, 0.08), (lato * (largo / 2 - 0.12), y, 0.02)], [0.03, 0.022],
                           spicchi=8)
            pezzi.append(colora(piedino, "#8A5230"))
    return pezzi


def sacco(raggio, alto, colore):
    """Una poltrona a sacco: la seduta è a "alto", dietro (+y) sale lo schienale."""
    profilo = [(0, alto), (raggio * 0.55, alto * 0.98), (raggio * 0.92, alto * 0.75), (raggio, alto * 0.42),
               (raggio * 0.88, alto * 0.1), (raggio * 0.6, 0), (0, 0)]
    schienale = gira(ellissoide((0, 0, 0), (raggio * 0.82, raggio * 0.4, 0.36), 24, 16), x=-14)
    return [
        colora(tornio(profilo, 32, 3, quadrato=2), colore),
        colora(porta(schienale, 0, raggio * 0.72, 0.4), colore),
    ]


def fiamma(larga, alta):
    """Una lingua di fuoco: una goccia con la punta in alto."""
    profilo = [(0, alta), (larga * 0.35, alta * 0.68), (larga, alta * 0.26), (larga * 0.6, 0.02), (0, 0)]
    return tornio(profilo, 14, 3, quadrato=2, profondita=0.45)


def camino():
    """Il dietro tocca la parete (y = 0). La mensola, a 1,0, tiene due oggetti guadagnati."""
    pezzi = [
        scatola((0, -0.23, 0.98), (1.75, 0.5, 0.07), "#A9683A", tondo=0.2),
        scatola((0, -0.32, 0.03), (1.6, 0.66, 0.06), "#B9AA94", tondo=0.15),
        lastra((0, -0.03, 0.45), (0.8, 0.04, 0.9), "#3A2621"),
        lastra((0, -0.2, 0.065), (0.8, 0.36, 0.02), "#4A302A"),
        scatola((0, -0.2, 0.84), (1.5, 0.4, 0.24), "#F6EAD8", tondo=0.06),
    ]
    for lato in (-1, 1):
        pezzi.append(scatola((lato * 0.57, -0.2, 0.44), (0.36, 0.4, 0.78), "#F6EAD8", tondo=0.06))
        ceppo = tubo([(-0.24, -0.2 + lato * 0.05, 0.12), (0.24, -0.2 - lato * 0.05, 0.13)], [0.05, 0.05], spicchi=10)
        pezzi.append(colora(ceppo, "#6B4028"))
    return pezzi


def fuoco():
    """Le lingue di fuoco del camino, una per una: il sito le fa ballare. L'origine è sui ceppi."""
    fiamme = [(-0.15, 0.3, 0.1, "#F2803A"), (0.14, 0.34, 0.1, "#F2803A"), (0, 0.46, 0.13, "#F79A3C"),
              (-0.04, 0.3, 0.075, "#FFD76A"), (0.09, 0.2, 0.05, "#FFD76A")]
    pezzi = []
    avanti = 0
    for x, alta, larga, colore in fiamme:
        pezzi.append(colora(porta(fiamma(larga, alta), x, -avanti, 0), colore, luce=1.0))
        avanti += 0.025
    return pezzi


def quadretto(largo, alto, colore_cornice, colori):
    """Un quadro alla parete: la cornice e un paesaggio di strisce, dal basso in alto."""
    pezzi = [scatola((0, -0.02, 0), (largo + 0.1, 0.05, alto + 0.1), colore_cornice, tondo=0.15)]
    striscia_alta = alto / len(colori)
    for numero in range(len(colori)):
        z = -alto / 2 + striscia_alta * (numero + 0.5)
        pezzi.append(lastra((0, -0.05, z), (largo, 0.01, striscia_alta), colori[numero]))
    pezzi.append(colora(porta(gira(disco(alto * 0.12, 0.012), x=90), largo * 0.2, -0.05, alto * 0.2), "#FFF3DC"))
    return pezzi


def giradischi():
    """La cassa e il braccio. Il disco è a parte, perché gira."""
    return [
        scatola((0, 0, 0.06), (0.5, 0.4, 0.12), "#8A5230", tondo=0.15),
        colora(porta(disco(0.03, 0.05), 0.19, 0.12, 0.12), "#D9C9A8"),
        colora(tubo([(0.19, 0.12, 0.17), (0.17, -0.02, 0.16), (0.09, -0.08, 0.15)], [0.008] * 3, spicchi=6),
               "#D9C9A8"),
    ]


def vinile():
    pezzi = [
        colora(disco(0.16, 0.012), "#241C22"),
        colora(porta(disco(0.055, 0.004), 0, 0, 0.012), "#E8683A"),
        lastra((0.03, 0, 0.018), (0.03, 0.012, 0.004), "#FFF3DC"),    # il segno che fa vedere che gira
    ]
    for giro in (20, 200):
        pezzi.append((gira(lastra((0.105, 0, 0.0135), (0.08, 0.02, 0.003), "#6A5A66")[0], z=giro),
                      materiali["#6A5A66"]))
    return pezzi


def chitarra():
    """Appoggiata al muro. L'origine è in basso, in mezzo."""
    pezzi = [
        colora(ellissoide((0, 0, 0.26), (0.23, 0.06, 0.24), 20, 10), "#C9803A"),
        colora(ellissoide((0, 0, 0.56), (0.17, 0.055, 0.18), 20, 10), "#C9803A"),
        colora(porta(gira(disco(0.07, 0.01), x=90), 0, -0.055, 0.44), "#5A3420"),
        lastra((0, -0.05, 0.95), (0.06, 0.03, 0.66), "#5A3420"),
        scatola((0, -0.05, 1.33), (0.1, 0.03, 0.18), "#7A4A28", tondo=0.2),
    ]
    for x in (-0.018, 0, 0.018):
        pezzi.append(lastra((x, -0.07, 0.8), (0.003, 0.003, 0.95), "#F3E7D3"))
    return pezzi


def acquario(largo, fondo, alto):
    """La vasca, con la sabbia, le alghe e l'acqua accesa. I pesci sono a parte, perché nuotano."""
    pezzi = [
        lastra((0, fondo / 2 - 0.01, alto / 2), (largo, 0.02, alto), "#8FD8EC", luce=0.75),
        lastra((0, 0, 0.03), (largo, fondo, 0.06), "#E8CF9A"),
        scatola((0, 0, -0.015), (largo + 0.06, fondo + 0.04, 0.05), "#3A3A44", tondo=0.2),
        scatola((0, 0, alto + 0.02), (largo + 0.06, fondo + 0.04, 0.06), "#3A3A44", tondo=0.2),
    ]
    alghe = [(-0.36, 0.3, "#3F9A5E"), (-0.28, 0.2, "#58B070"), (0.3, 0.34, "#3F9A5E"), (0.4, 0.22, "#58B070"),
             (0.05, 0.16, "#E07A8E")]
    for x, alta, tinta in alghe:
        punti = [(x, 0.05, 0.05), (x + 0.03, 0.05, alta * 0.5), (x - 0.02, 0.05, alta)]
        pezzi.append(colora(tubo(punti, [0.022, 0.018, 0.006], spicchi=6), tinta))
    return pezzi


def pesce(colore):
    """Guarda verso +x."""
    coda = [(-0.05, 0, 0), (-0.1, 0, 0.035), (-0.1, 0, -0.035)]
    return [
        colora(ellissoide((0, 0, 0), (0.06, 0.02, 0.035), 10, 6), colore),
        colora((coda, [(0, 1, 2)]), colore),
        colora((coda, [(2, 1, 0)]), colore),
        colora(ellissoide((0.035, -0.016, 0.008), (0.007, 0.006, 0.007), 6, 4), "#241C22"),
    ]


def orologio():
    """Quello sulla mensola del camino, a forma di casetta. Lancette e pendolo sono a parte: segna l'ora vera."""
    pezzi = [
        scatola((0, 0, 0.15), (0.26, 0.12, 0.3), "#8A4B2C", tondo=0.12),
        colora(porta(gira(disco(0.095, 0.012), x=90), 0, -0.06, 0.2), "#FFF6E4"),
        lastra((0, -0.061, 0.055), (0.12, 0.004, 0.08), "#4A281A"),
    ]
    for numero in range(12):
        giro = 2 * math.pi * numero / 12
        posto = (0.08 * math.sin(giro), -0.074, 0.2 + 0.08 * math.cos(giro))
        pezzi.append(lastra(posto, (0.009, 0.003, 0.009), "#8A4B2C"))
    return pezzi


def lancetta(lunga, grossa):
    """Punta in alto, verso le dodici."""
    return [lastra((0, 0, lunga / 2), (grossa, 0.004, lunga), "#3A2621")]


def pendolo():
    return [
        lastra((0, 0, -0.03), (0.006, 0.003, 0.06), "#D9A441"),
        colora(porta(gira(disco(0.016, 0.006), x=90), 0, 0, -0.06), "#F2C14A"),
    ]


def lampada_di_lava():
    """Il vetro acceso con la base e il cappuccio. Le bolle sono a parte, perché salgono."""
    base = tornio([(0.03, 0.16), (0.07, 0.12), (0.11, 0), (0, 0)], 16, 1, quadrato=2)
    cappuccio = tornio([(0, 0.1), (0.04, 0.1), (0.065, 0), (0, 0)], 16, 1, quadrato=2)
    vetro_acceso = tornio([(0.064, 0.42), (0.1, 0.1), (0.075, 0)], 16, 1, quadrato=2)
    return [
        colora(base, "#C9C3DC"),
        colora(porta(cappuccio, 0, 0, 0.56), "#C9C3DC"),
        colora(porta(vetro_acceso, 0, 0, 0.14), "#7A3FD0", luce=0.8),
    ]


def bolla(raggio):
    return [colora(ellissoide((0, 0, 0), (raggio, raggio, raggio * 1.15), 12, 8), "#FF8AC4", luce=1.0)]


def tenda(largo, alto, colore):
    """Una tenda a pieghe che pende dall'origine."""
    pezzi = []
    pieghe = round(largo / 0.065)
    for numero in range(pieghe):
        x = -largo / 2 + largo * (numero + 0.5) / pieghe
        piega = tubo([(x, 0, 0), (x * 1.04, 0, -alto / 2), (x * 1.12, 0, -alto)], [0.036, 0.04, 0.046], spicchi=8)
        pezzi.append(colora(piega, colore))
    return pezzi


def finestra_di_giorno(largo, alto, colore_legno):
    """Il centro sta nell'origine. Le colline sono accese da sole, il cielo è a parte."""
    pezzi = []
    colline = [(-0.28, 0.3, 0.36, "#8CC27A"), (0.26, 0.34, 0.4, "#7DB870"), (0.02, 0.26, 0.22, "#A6D48C")]
    avanti = 0.004
    for x, larga, alta, colore in colline:
        vertici = []
        for passo in range(17):
            giro = math.pi * passo / 16
            di_lato = x * largo + larga * largo * math.cos(giro)
            di_lato = min(max(di_lato, -largo / 2), largo / 2)
            vertici.append((di_lato, -avanti, -alto / 2 + alta * math.sin(giro)))
        facce = [tuple(range(17))]
        pezzi.append(colora((vertici, facce), colore, luce=0.9))
        avanti += 0.004
    bordo = 0.08
    for lato in (-1, 1):
        pezzi.append(scatola((lato * (largo + bordo) / 2, -0.04, 0), (bordo, 0.1, alto + bordo * 2), colore_legno))
        pezzi.append(scatola((0, -0.04, lato * (alto + bordo) / 2), (largo + bordo * 2, 0.1, bordo), colore_legno))
        pezzi.append(scatola((lato * largo / 6, -0.035, 0), (0.04, 0.06, alto), colore_legno))
    return pezzi


def pedana(colore, colore_scuro):
    """Il gradino di legno di chi spiega. L'origine è in mezzo, per terra."""
    largo = PEDANA[3]
    fondo = PEDANA[4]
    alto = SPIEGA_IN_ALTO[2]
    return [
        scatola((0, 0, alto / 2 - 0.02), (largo - 0.06, fondo - 0.06, alto - 0.04), colore_scuro),
        scatola((0, 0, alto - 0.03), (largo, fondo, 0.06), colore, tondo=0.1),
    ]


def scaffale(largo, fondo, alto, ripiani, vuoto, colore, dadi):
    """Una libreria alta. Il ripiano numero "vuoto" resta libero per gli oggetti guadagnati."""
    grosso = 0.05
    pezzi = [lastra((0, fondo / 2 - 0.01, alto / 2), (largo, 0.02, alto), "#7A4A28")]
    for lato in (-1, 1):
        pezzi.append(scatola((lato * (largo - grosso) / 2, 0, alto / 2), (grosso, fondo, alto), colore, tondo=0.1))
    pezzi.append(scatola((0, 0, alto - grosso / 2), (largo + 0.04, fondo + 0.02, grosso), colore, tondo=0.15))
    for numero in range(len(ripiani)):
        z = ripiani[numero]
        pezzi.append(lastra((0, 0, z - grosso / 2), (largo - 0.06, fondo - 0.02, grosso), colore))
        if numero != vuoto:
            pieno = (largo - 0.14) * dadi.uniform(0.8, 1)
            for forma, tinta in fila_di_libri(pieno, 0.28, LIBRI, dadi):
                pezzi.append((porta(forma, (pieno - largo) / 2 + 0.07, -0.02, z), tinta))
    return pezzi


def lampada_da_terra():
    paralume = [(0, 1.62), (0.13, 1.62), (0.15, 1.6), (0.23, 1.3), (0.22, 1.29), (0, 1.31)]
    return [
        colora(disco(0.15, 0.03), "#8A5230"),
        colora(tubo([(0, 0, 0.02), (0, 0, 1.35)], [0.016, 0.016], spicchi=8), "#8A5230"),
        colora(tornio(paralume, 28, 1, quadrato=2), "#FFE6B0", luce=0.95),
    ]


def pianta_da_terra(dadi):
    pezzi = [colora(tornio([(0, 0.3), (0.16, 0.3), (0.17, 0.28), (0.12, 0.01), (0, 0)], 20, 1, quadrato=2), "#C9684A")]
    for numero in range(11):
        lunga = dadi.uniform(0.2, 0.3)
        foglia = porta(ellissoide((0, 0, 0), (0.06, 0.012, lunga), 8, 10), 0, 0, lunga * 0.9)
        storta = gira(foglia, y=dadi.uniform(8, 50))
        verde = dadi.choice(["#3F8A55", "#2F7A4A", "#58A065"])
        pezzi.append(colora(porta(gira(storta, z=numero * 33), 0, 0, 0.26), verde))
    return pezzi


def neon(punti, colore, grosso=0.018, chiuso=False):
    """Un tubo acceso lungo una linea."""
    linea = list(punti)
    if chiuso:
        linea.append(punti[0])
    return colora(tubo(linea, [grosso] * len(linea), spicchi=8, passi=4), colore, luce=1.0)


def striscia(x1, x2, y1, y2, z, colore):
    """Una striscia di luce lungo una parete."""
    centro = ((x1 + x2) / 2, (y1 + y2) / 2, z)
    return lastra(centro, (abs(x2 - x1) + 0.03, abs(y2 - y1) + 0.03, 0.04), colore, luce=1.0)


def cartuccia(colore, colore_etichetta, dadi):
    """Una cartuccia di gioco in piedi, con i contatti d'oro in basso e un disegno semplice."""
    pezzi = [
        scatola((0, 0, 0.23), (0.34, 0.07, 0.34), colore, tondo=0.2),
        scatola((0, 0, 0.035), (0.22, 0.05, 0.07), "#E8B84A", tondo=0.05),
        lastra((0, -0.037, 0.23), (0.26, 0.006, 0.24), colore_etichetta),
    ]
    forma = dadi.choice(["palla", "gradini", "croce"])
    if forma == "palla":
        pezzi.append(colora(porta(gira(disco(0.075, 0.01), x=90), 0, -0.04, 0.23), "#FFF3E4"))
    if forma == "gradini":
        for numero in range(3):
            centro = (-0.07 + 0.07 * numero, -0.043, 0.15 + 0.025 * numero)
            pezzi.append(lastra(centro, (0.055, 0.006, 0.05 * numero + 0.05), "#FFF3E4"))
    if forma == "croce":
        pezzi.append(lastra((0, -0.043, 0.23), (0.15, 0.006, 0.05), "#FFF3E4"))
        pezzi.append(lastra((0, -0.043, 0.23), (0.05, 0.007, 0.15), "#FFF3E4"))
    return pezzi


FIAMMA = ["...o...", "...oo..", "..ooo..", ".oogoo.", ".ogggo.", "oggyggo", "ogyyygo", ".gyyyg."]


def sala_giochi():
    """Un gioco da sala giochi, alto 1,75, con una fiamma a quadretti sullo schermo. Il davanti guarda -y."""
    rosso = "#D9403A"
    pezzi = [
        scatola((0, 0.04, 0.45), (0.62, 0.5, 0.9), "#2A2350", tondo=0.06),
        scatola((0, 0.14, 1.25), (0.62, 0.32, 0.86), "#2A2350", tondo=0.06),
        scatola((0, 0.02, 1.62), (0.62, 0.46, 0.2), rosso, tondo=0.15),
        lastra((0, -0.215, 1.62), (0.54, 0.01, 0.13), "#FFC2DC", luce=1.0),
        lastra((0, -0.025, 1.24), (0.5, 0.01, 0.46), "#1C1838", luce=0.8),
        scatola((0, -0.17, 0.93), (0.62, 0.32, 0.08), rosso, tondo=0.2),
        colora(tubo([(-0.14, -0.2, 0.96), (-0.14, -0.21, 1.05)], [0.012, 0.012], spicchi=8), "#F3E7D3"),
        colora(ellissoide((-0.14, -0.21, 1.07), (0.035, 0.035, 0.035), 12, 8), "#FDC84B"),
    ]
    for numero in range(3):
        bottone = porta(disco(0.026, 0.02), 0.02 + 0.08 * numero, -0.2, 0.97)
        pezzi.append(colora(bottone, ["#7FE3F0", "#FDC84B", "#8EE07A"][numero]))
    for lato in (-1, 1):
        pezzi.append(scatola((lato * 0.33, 0.04, 0.88), (0.05, 0.56, 1.74), rosso, tondo=0.3))
    colori = {"o": "#F2803A", "g": "#FDB04B", "y": "#FFE9A0"}
    for riga in range(len(FIAMMA)):
        for colonna in range(7):
            segno = FIAMMA[riga][colonna]
            if segno != ".":
                centro = ((colonna - 3) * 0.045, -0.034, 1.4 - riga * 0.045)
                pezzi.append(lastra(centro, (0.043, 0.008, 0.043), colori[segno], luce=1.0))
    return pezzi


def console(largo, fondo, alto):
    """Il tavolino a forma di vecchia console. Sopra resta libero: i tasti stanno sul bordo."""
    pezzi = [
        scatola((0, 0, alto / 2 + 0.01), (largo, fondo, alto - 0.02), "#EDE3DA", tondo=0.3, passi=2),
        lastra((0, -fondo / 2 - 0.001, alto * 0.62), (largo * 0.9, 0.006, 0.014), "#B9A9B4"),
        colora(ellissoide((0, -fondo / 2 - 0.004, alto * 0.34), (0.022, 0.01, 0.022), 12, 8), "#9CFFB0", luce=1.0),
    ]
    for x in (-0.4, -0.28):
        pezzi.append(scatola((x, -fondo / 2 - 0.005, alto * 0.36), (0.09, 0.02, 0.035), "#8D8496", tondo=0.5))
    for x, colore in ((0.3, "#E0503F"), (0.42, "#FDB84B")):
        pezzi.append(colora(porta(gira(disco(0.036, 0.016), x=90), x, -fondo / 2 - 0.002, alto * 0.36), colore))
    return pezzi


# tre colori quasi uguali: per il sito sono tre materiali, che brillano a turno
LUCINE = ["#FFE3AE", "#FFE0A6", "#FFE6B6"]


def filo_di_lucine(x, y, scende, dadi):
    """Un filo che cala dal soffitto con le sue lampadine."""
    pezzi = [lastra((x, y, SOFFITTO - scende / 2), (0.006, 0.006, scende), "#8A6A4A")]
    z = SOFFITTO - 0.35
    while z > SOFFITTO - scende:
        lampadina = ellissoide((x + dadi.uniform(-0.012, 0.012), y - 0.012, z), (0.024, 0.024, 0.032), 8, 5)
        pezzi.append(colora(lampadina, dadi.choice(LUCINE), luce=1.0))
        z -= dadi.uniform(0.11, 0.17)
    return pezzi


# ------------------------------------------------------------------ i luoghi
# Ogni luogo riempie la scena, luci comprese, e restituisce le misure da scrivere nel file (vedi prepara_luogo.py).

LIBRI = ["#C9573F", "#2B5F98", "#FDC84B", "#2F7D5F", "#F3E7D3", "#7A4E77", "#E08A4B"]


GATTO = (-2.4, FONDO - 0.2, 1.6)
DISCO = (-LATO + 0.28, -1.59, 0.92)


def ghirlanda(y, dadi):
    """Lucine da una parete all'altra, sotto il soffitto: le vede il telefono, che inquadra in alto."""
    pezzi = []
    prima = None
    for numero in range(25):
        quota = numero / 24
        punto = (-LATO + 2 * LATO * quota, y, SOFFITTO - 0.12 - 0.5 * math.sin(math.pi * quota))
        if prima is not None:
            pezzi.append(colora(tubo([prima, punto], [0.006, 0.006], spicchi=4), "#8A6A4A"))
        lampadina = ellissoide((punto[0], y, punto[2] - 0.05), (0.04, 0.04, 0.052), 8, 5)
        pezzi.append(colora(lampadina, dadi.choice(LUCINE), luce=1.0))
        prima = punto
    return pezzi


def lampadario():
    """Pende dal soffitto. L'origine è l'attacco, in alto."""
    pezzi = [colora(tubo([(0, 0, 0), (0, 0, -0.35)], [0.015, 0.015], spicchi=8), "#8A5230")]
    paralume = tornio([(0.12, 0), (0.42, -0.24), (0.4, -0.25), (0, -0.1)], 28, 1, quadrato=2)
    pezzi.append(colora(porta(paralume, 0, 0, -0.35), "#EDB13F"))
    pezzi.append(colora(ellissoide((0, 0, -0.55), (0.12, 0.12, 0.12), 14, 9), "#FFE6B0", luce=0.95))
    return pezzi


def lofi():
    """La camera da letto: tramonto alla finestra, due letti ad angolo, lucine che calano dal soffitto."""
    legno = "#B0652F"
    dadi = random.Random(3)
    guscio(LATO, -6, ["#9A6440", "#A56C46", "#8F5C3A", "#A06842"], "#B295AA", "#C4A9BA")
    zoccolo = [
        lastra((0, FONDO - 0.015, 0.09), (LATO * 2, 0.03, 0.18), "#F0DCC4"),
        lastra((-LATO + 0.015, 1.65, 0.09), (0.03, 1.1, 0.18), "#F0DCC4"),
        lastra((LATO - 0.015, 0.35, 0.09), (0.03, FONDO * 2 - 0.7, 0.18), "#F0DCC4"),
    ]
    costruisci("zoccolo", zoccolo)

    metti(finestra(1.2, 1.4, "#F3DFC6"), -2.55, FONDO, 2.4)
    cielo_dietro(-2.55, FONDO - 0.003, 2.4, 1.2, 1.4, TRAMONTO)
    davanzale = [scatola((0, 0, -0.03), (1.6, 0.42, 0.05), "#F3DFC6", tondo=0.2)]
    metti(davanzale, -2.55, FONDO - 0.21, 1.6)
    metti(gatto("#E58A2E"), *GATTO, gruppo=1)    # sul davanzale: sul letto lo coprivano le persone
    metti(lavagna(1.96, 1.47, legno), 0, FONDO, 2.5)
    metti(pedana(legno, "#7A4A28"), PEDANA[0], PEDANA[1])

    # il letto grande di traverso, in fondo: i primi due ci si siedono di lato
    metti(letto(1.1, 2.3, "#C9604F", legno), 0, 0.98, giro=-90)
    metti(cuscino(0.42, 0.18, 0.36, "#F2B66B"), -0.15, 1.36, 0.42)
    metti(cuscino(0.38, 0.17, 0.32, "#7F6AA8"), 0.24, 1.38, 0.42, giro=8)
    metti(letto(1.15, 2.1, "#3F6690", legno), 1.9, 0.5)

    metti(tappeto_tondo(2.5, 1.5, ["#F0D9B8", "#D9795C", "#F0D9B8", "#C9573F"]), 0, -1.0)
    metti(sedia(legno, "#5E8C6A"), -1.55, -0.43, giro=24)
    metti(pouf(0.43, 0.31, "#C2587E", "#E7A2B8"), -2.2, -1.5)
    metti(pouf(0.46, 0.22, "#4F7F62", "#9CC2A2"), 2.15, -1.5)
    metti(tavolino(1.25, 0.55, 0.34, legno), 0, -0.75)

    metti(mobile_basso(1.6, 0.4, 0.95, legno, LIBRI, dadi), 2.45, 1.96)
    # le mensole: quando qualcuno mostra lo schermo, lo schermo ci cala davanti
    for x, z in ((2.35, 2.62), (2.55, 2.0)):
        metti(mensola(1.5, legno), x, FONDO, z)
    metti(piantina("#F0DCC4", dadi), 1.82, FONDO - 0.11, 2.62)
    metti(fila_di_libri(0.4, 0.27, LIBRI, dadi), 2.35, FONDO - 0.11, 2.62)
    metti(lampada_tonda(0.11), 2.85, FONDO - 0.11, 2.62)
    metti(fila_di_libri(0.5, 0.27, LIBRI, dadi), 2.2, FONDO - 0.11, 2.0)
    metti(piantina("#C9684A", dadi), 2.82, FONDO - 0.11, 2.0)
    metti(piantina("#F2B66B", dadi), 3.1, FONDO - 0.11, 2.0)

    # i fili: lunghi negli angoli, corti in mezzo per non coprire la lavagna
    for numero in range(27):
        x = -4.03 + 0.31 * numero
        scende = 0.62 + 0.95 * (abs(x) / 4.03) ** 3 + dadi.uniform(0, 0.12)
        metti(filo_di_lucine(0, 0, scende, dadi), x, FONDO - 0.08)
    for lato in (-1, 1):
        for numero in range(22):
            y = 1.85 - 0.32 * numero
            metti(filo_di_lucine(0, 0, dadi.uniform(1.0, 1.7), dadi), lato * (LATO - 0.08), y)

    for y in (0.4, -1.4, -3.2, -5.0):
        metti(ghirlanda(y, dadi), 0, 0)

    # le pareti di lato, davanti alla porta: le vede chi ha lo schermo largo
    metti(mobile_basso(1.5, 0.4, 0.8, legno, LIBRI, dadi), -LATO + 0.22, -1.8, giro=90)
    metti(giradischi(), -LATO + 0.24, -1.55, 0.8, giro=90)
    metti(vinile(), *DISCO, gruppo=2)
    metti(piantina("#F0DCC4", dadi), -LATO + 0.22, -2.3, 0.8)
    copertine = [("#E8683A", "#FFF3DC"), ("#4A6EA0", "#F2B66B"), ("#5E8C6A", "#F7C4CF")]
    for numero in range(3):
        fuori, dentro = copertine[numero]
        metti(quadretto(0.36, 0.36, "#F3DFC6", [fuori, dentro, fuori]), -LATO, -1.3 - 0.55 * numero, 1.85, giro=90)
    metti(chitarra(), -LATO + 0.16, -3.1, giro=90)
    metti(pianta_da_terra(dadi), -LATO + 0.4, -3.9)
    metti(scaffale(1.3, 0.32, 1.9, [0.08, 0.5, 0.95, 1.4], 9, legno, dadi), LATO - 0.17, -1.7, giro=-90)
    metti(quadretto(0.9, 0.6, legno, ["#4A6EA0", "#7F6AA8", "#D9795C", "#F2B66B"]), LATO, -3.1, 1.9, giro=-90)
    metti(pianta_da_terra(dadi), LATO - 0.4, -2.75)
    metti(lampada_da_terra(), LATO - 0.4, -4.0)

    # le lampade vere, che Blender usa per dipingere luce e ombre
    aggiungi_luce("calda", (-1.6, -4.4, 3.7), 260, 2.4, "#FFE6CC", (0, 0.6, 0.6))
    for lato in (-1, 1):
        aggiungi_luce("lucine", (lato * 3.2, 1.2, 3.6), 52, 1.2, "#FFD9A6", (lato * 3.0, 1.0, 0))
    aggiungi_luce("lampada", (2.85, 1.7, 2.75), 9, 0.3, "#FFD9A6", (2.6, 1.9, 1.0))
    aggiungi_luce("finestra", (-2.55, 1.75, 2.5), 18, 1.1, "#C3A2FF", (-1.6, -1.0, 0.2))
    lampada_vera(2.85, 1.7, 2.8, 26, "#FFCB8A", 0.15, SOLO_DI_NOTTE)
    lampada_vera(LATO - 0.4, -4.0, 1.7, 40, "#FFCB8A", 0.2, SOLO_DI_NOTTE)
    for lato in (-1, 1):
        lampada_vera(lato * 3.4, 1.4, 3.1, 26, "#FFCB8A", 0.4, SOLO_DI_NOTTE)
    mondo("#B8A6CC", 0.75)
    return {
        "posti": [(-0.55, 0.6, 0.43, 8), (0.55, 0.6, 0.43, -8), (-1.55, -0.45, 0.43, 24), (1.62, -0.35, 0.43, -24),
                  (-2.2, -1.5, 0.3, 36), (2.15, -1.5, 0.21, -36)],
        "in_piedi": SPIEGA_IN_ALTO,
        "lavagna": (0, FONDO - 0.045, 2.5, 0, 1.96, 1.47),
        "schermo": (2.45, FONDO - 0.27, 2.28, 0, 1.72, 0.97),
        "punti": {
            "tappeto": [(0, -0.85, 0.024, 0)],
            "terra": [(-3.55, 1.7, 0, 15), (3.25, -0.3, 0, -20), (-3.2, -0.35, 0, 20), (-2.22, 1.88, 0, 0),
                      (3.78, 1.85, 0, -12), (3.75, 1.1, 0, -20)],
            "piano": [(0.3, -0.75, 0.34, 0), (3.0, 1.95, 0.95, 0), (-2.9, 2.0, 1.6, 0), (2.45, 1.95, 0.95, 0),
                      (-0.3, -0.75, 0.34, 0), (1.9, 1.95, 0.95, 0)],
            "parete": [(-1.5, FONDO, 2.4, 0), (3.72, FONDO, 2.35, 0), (-3.72, FONDO, 2.4, 0),
                       (LATO, 1.45, 2.3, -90), (-LATO, 1.45, 2.3, 90)],
            "appeso": [(-2.75, FONDO - 0.02, 3.35, 0), (2.7, FONDO - 0.02, 3.35, 0)],
        },
        "ingresso": (-4.7, 0.6, 0, 80),
        "soste": [(-3.8, 1.1, 0, 65), (3.5, 0.1, 0, -80), (3.4, 1.4, 0, -60)],
        "ingombri": [(0, 0.98, -90, 1.1, 2.3), (1.9, 0.5, 0, 1.15, 2.1), (-1.55, -0.43, 24, 0.55, 0.55),
                     (-2.2, -1.5, 0, 0.86, 0.86), (2.15, -1.5, 0, 0.92, 0.92), (0, -0.75, 0, 1.25, 0.55),
                     (2.45, 1.96, 0, 1.65, 0.43), PEDANA],
        "camera": CAMERA, "centro": CENTRO, "sole": SOLE,
        "luci": {"sfondo": "#8C6C82", "cielo": "#FFE6CC", "terra": "#D2A0A8", "forza_cielo": 2.3,
                 "colore": "#FFDDB0", "forza": 1.9},
        "togli": [], "senza_ombra": (SENZA_OMBRA, SENZA_OMBRA),
        "gruppi": [("gatto", GATTO, None), ("disco", DISCO, None)],
    }


FUOCO = (0, FONDO - 0.2, 0.14)
LANCETTE = (0, FONDO - 0.278, 1.215)
PENDOLO = (0, FONDO - 0.268, 1.105)
PESCI = [(-LATO + 0.24, -1.7, 1.12), (-LATO + 0.2, -2.0, 1.0), (-LATO + 0.27, -1.9, 1.2)]


def salotto():
    """Il salotto di giorno: due poltrone davanti al camino acceso, tende gialle, colline alla finestra."""
    legno = "#A9683A"
    crema = "#F6EAD8"
    dadi = random.Random(5)
    guscio(LATO, -6, ["#C08A55", "#C99560", "#B67F4B", "#C48E58"], "#B9C9AE", "#F1E7D6")
    zoccolo = [
        lastra((0, FONDO - 0.015, 0.09), (LATO * 2, 0.03, 0.18), crema),
        lastra((-LATO + 0.015, 1.65, 0.09), (0.03, 1.1, 0.18), crema),
        lastra((LATO - 0.015, 0.35, 0.09), (0.03, FONDO * 2 - 0.7, 0.18), crema),
    ]
    costruisci("zoccolo", zoccolo)

    metti(finestra_di_giorno(1.1, 1.3, crema), -2.25, FONDO, 2.25)
    cielo_dietro(-2.25, FONDO - 0.002, 2.25, 1.1, 1.3, ["#DDF1F7", "#A9D9F0", "#7FC0EA"])
    for lato in (-1, 1):
        metti(tenda(0.34, 1.75, "#EDB13F"), -2.25 + lato * 0.72, FONDO - 0.13, 3.06)
    bastone = [colora(tubo([(-1.05, 0, 0), (1.05, 0, 0)], [0.022, 0.022], spicchi=10), legno)]
    metti(bastone, -2.25, FONDO - 0.13, 3.08)
    metti(lavagna(1.96, 1.4, legno, "#FFFFFF"), 0, FONDO, 2.53)
    metti(pedana(legno, "#7A4A28"), PEDANA[0], PEDANA[1])

    metti(camino(), 0, FONDO)
    metti(fuoco(), *FUOCO, gruppo=1)
    metti(orologio(), 0, FONDO - 0.2, 1.015)
    metti(lancetta(0.05, 0.012), *LANCETTE, gruppo=2)
    metti(lancetta(0.075, 0.008), *LANCETTE, gruppo=3)
    metti(pendolo(), *PENDOLO, gruppo=4)
    metti(scaffale(1.3, 0.34, 2.2, [0.08, 0.5, 0.95, 1.72], 2, legno, dadi), 2.75, FONDO - 0.18)
    metti(pianta_da_terra(dadi), 1.55, FONDO - 0.3)
    metti(lampada_da_terra(), -3.9, FONDO - 0.3)

    metti(tappeto_tondo(2.5, 1.5, ["#F3E3C4", "#4A6EA0", "#F3E3C4", "#C96A45"]), 0, -1.0)
    metti(poltrona(0.86, "#C9684A", "#D97F60"), -0.72, 0.6, giro=8)
    metti(poltrona(0.86, "#4A6EA0", "#6286B5"), 0.72, 0.6, giro=-8)
    metti(poltrona(1.4, "#E8A92F", "#F2B844", posti=2), -1.87, -0.52, giro=24)
    metti(cuscino(0.36, 0.17, 0.34, "#C9483C"), -2.09, -0.4, 0.43, giro=24)
    metti(poltrona(0.94, "#2F7D5F", "#3E9271"), 1.6, -0.4, giro=-24)
    metti(pouf(0.41, 0.3, "#8FB3C9", "#D7E6EE"), -2.3, -1.62)
    metti(pouf(0.46, 0.22, "#D9715A", "#F2B9A6"), 2.15, -1.5)
    metti(tavolino(1.25, 0.55, 0.34, legno), 0, -0.75)

    # il soffitto, che vede solo il telefono: le travi e il lampadario
    travi = []
    for y in (1.2, -0.6, -2.4, -4.2):
        travi.append(scatola((0, y, SOFFITTO - 0.09), (LATO * 2, 0.22, 0.18), legno, tondo=0.1))
    metti(travi, 0, 0)
    metti(lampadario(), 0, -1.5, SOFFITTO)

    # le pareti di lato, davanti alla porta: le vede chi ha lo schermo largo
    metti(mobile_basso(1.5, 0.44, 0.75, legno, LIBRI, dadi), -LATO + 0.24, -1.9, giro=90)
    metti(acquario(1.1, 0.34, 0.5), -LATO + 0.24, -1.9, 0.78, giro=90)
    colori_dei_pesci = ["#F2803A", "#FDC84B", "#E46F8E"]
    for numero in range(3):
        metti(pesce(colori_dei_pesci[numero]), *PESCI[numero], gruppo=5 + numero)
    paesaggi = [["#5E8C6A", "#A6D48C", "#A9D9F0", "#DDF1F7"], ["#D9795C", "#F2B66B", "#F8DDB0"],
                ["#2B5F98", "#7FC0EA", "#DDF1F7"]]
    for numero in range(3):
        metti(quadretto(0.5, 0.38, legno, paesaggi[numero]), -LATO, -1.25 - 0.8 * numero, 2.1, giro=90)
    metti(pianta_da_terra(dadi), -LATO + 0.4, -3.2)
    metti(scaffale(1.5, 0.34, 2.2, [0.08, 0.5, 0.95, 1.36, 1.76], 9, legno, dadi), LATO - 0.18, -1.6, giro=-90)
    metti(quadretto(1.0, 0.7, "#EDB13F", ["#7DB870", "#A6D48C", "#A9D9F0", "#DDF1F7"]), LATO, -3.2, 1.9, giro=-90)
    metti(pianta_da_terra(dadi), LATO - 0.4, -2.75)
    metti(lampada_da_terra(), LATO - 0.4, -4.2)

    aggiungi_luce("giorno", (-1.6, -4.4, 3.7), 300, 2.6, "#FFF1DC", (0, 0.6, 0.6))
    aggiungi_luce("finestra", (-2.25, 1.8, 2.3), 40, 1.1, "#EAF6FF", (-1.2, -1.2, 0.2))
    aggiungi_luce("fuoco", (0, 1.72, 0.42), 12, 0.35, "#FF9A4A", (0, 0, 0.2))
    aggiungi_luce("lampada", (-3.7, 1.6, 1.5), 8, 0.3, "#FFDFA0", (-3.4, 0.8, 0.6))
    lampada_vera(-3.8, 1.6, 1.7, 45, "#FFC98A", 0.2, SOLO_DI_NOTTE)
    lampada_vera(LATO - 0.4, -4.2, 1.7, 40, "#FFC98A", 0.2, SOLO_DI_NOTTE)
    lampada_vera(0, 1.55, 0.45, 40, "#FF9A4A", 0.25, SOLO_DI_NOTTE)    # il camino
    mondo("#F2EBDD", 0.8)
    return {
        "posti": [(-0.72, 0.6, 0.43, 8), (0.72, 0.6, 0.43, -8), (-1.63, -0.42, 0.43, 24), (1.6, -0.4, 0.43, -24),
                  (-2.3, -1.6, 0.29, 36), (2.15, -1.5, 0.21, -36)],
        "in_piedi": SPIEGA_IN_ALTO,
        "lavagna": (0, FONDO - 0.045, 2.53, 0, 1.96, 1.4),
        "schermo": (2.72, FONDO - 0.42, 2.28, 0, 1.72, 0.97),
        "punti": {
            "tappeto": [(0, -0.85, 0.024, 0)],
            "terra": [(-3.2, 1.7, 0, 12), (3.25, -0.3, 0, -20), (-3.25, -0.35, 0, 20), (-2.3, 1.88, 0, 0),
                      (3.78, 1.6, 0, -12), (3.75, 0.85, 0, -20)],
            "piano": [(0.3, -0.75, 0.34, 0), (0.42, 1.95, 1.015, 0), (-0.42, 1.95, 1.015, 0), (2.46, 2.0, 0.95, 0),
                      (-0.3, -0.75, 0.34, 0), (3.04, 2.0, 0.95, 0)],
            "parete": [(1.58, FONDO, 2.4, 0), (-3.62, FONDO, 2.4, 0), (3.8, FONDO, 2.4, 0),
                       (LATO, 1.45, 2.3, -90), (-LATO, 1.45, 2.3, 90)],
            "appeso": [(-2.6, FONDO - 0.02, 3.4, 0), (2.6, FONDO - 0.02, 3.35, 0)],
        },
        "ingresso": (-4.7, 0.6, 0, 80),
        "soste": [(-3.8, 1.5, 0, 65), (3.5, 0.1, 0, -80), (-3.6, 0.6, 0, 80)],
        "ingombri": [(-0.72, 0.73, 8, 0.86, 0.8), (0.72, 0.73, -8, 0.86, 0.8), (-1.87, -0.4, 24, 1.4, 0.8),
                     (1.62, -0.28, -24, 0.94, 0.8), (-2.3, -1.62, 0, 0.82, 0.82), (2.15, -1.5, 0, 0.92, 0.92),
                     (0, -0.75, 0, 1.25, 0.55), (0, 1.9, 0, 1.75, 0.6), (2.75, 2.02, 0, 1.34, 0.36), PEDANA],
        "camera": CAMERA, "centro": CENTRO, "sole": SOLE,
        "luci": {"sfondo": "#F1E7D6", "cielo": "#FFF8EC", "terra": "#DCC3A0", "forza_cielo": 2.5,
                 "colore": "#FFF0D8", "forza": 1.9},
        "togli": [], "senza_ombra": (SENZA_OMBRA, SENZA_OMBRA),
        "gruppi": [("fuoco", FUOCO, None), ("lancetta_delle_ore", LANCETTE, None),
                   ("lancetta_dei_minuti", LANCETTE, None), ("pendolo", PENDOLO, None), ("pesce_1", PESCI[0], None),
                   ("pesce_2", PESCI[1], None), ("pesce_3", PESCI[2], None)],
    }


# le bolle partono dal fondo della lampada di lava
BOLLE = [(LATO - 0.24, -1.5, 1.1), (LATO - 0.22, -1.52, 1.1), (LATO - 0.26, -1.48, 1.1)]


def gaming():
    """La sala gaming: buio viola, neon, cartucce sulle mensole, il tavolino è una vecchia console."""
    azzurro = "#7FE9FF"
    rosa = "#FF9AD8"
    dadi = random.Random(9)
    guscio(LATO, -6, ["#4C467A", "#524B82", "#474173", "#4F487E"], "#7468A2", "#453D6B")

    # le strisce accese lungo gli spigoli
    strisce = [
        striscia(-LATO, LATO, FONDO - 0.02, FONDO - 0.02, 3.3, "#C9A6FF"),
        striscia(-LATO + 0.02, -LATO + 0.02, -9.5, FONDO, 3.3, rosa),
        striscia(LATO - 0.02, LATO - 0.02, -9.5, FONDO, 3.3, azzurro),
        striscia(-LATO, LATO, FONDO - 0.02, FONDO - 0.02, 0.06, "#A98BFF"),
        striscia(LATO - 0.02, LATO - 0.02, -9.5, FONDO, 0.06, azzurro),
        striscia(-LATO + 0.02, -LATO + 0.02, 1.2, FONDO, 0.06, rosa),
        striscia(-LATO + 0.02, -LATO + 0.02, -9.5, 0, 0.06, rosa),
    ]
    for y in (0.6, -1.4, -3.4):    # sul soffitto: le vede il telefono
        colore = "#C9A6FF"
        if y == -1.4:
            colore = azzurro
        strisce.append(striscia(-LATO + 1, LATO - 1, y, y, SOFFITTO - 0.02, colore))
    costruisci("strisce", strisce)

    metti(lavagna(1.96, 1.47, "#241E4A", "#28243F"), 0, FONDO, 2.42)
    # la cornice di luce attorno alla lavagna, con gli angoli tondi
    cornice = []
    for x, z, da in ((0.98, 0.735, 0), (-0.98, 0.735, 90), (-0.98, -0.735, 180), (0.98, -0.735, 270)):
        for passo in range(4):
            giro = math.radians(da + 30 * passo)
            cornice.append((x + 0.13 * math.cos(giro), -0.03, z + 0.13 * math.sin(giro)))
    metti([neon(cornice, azzurro, 0.025, chiuso=True)], 0, FONDO, 2.42)

    # il gamepad di luce, con croce e bottoni
    gamepad = [(-0.22, 0.24), (0.22, 0.24), (0.4, 0.22), (0.5, 0.02), (0.55, -0.24), (0.42, -0.3), (0.24, -0.1),
               (-0.24, -0.1), (-0.42, -0.3), (-0.55, -0.24), (-0.5, 0.02), (-0.4, 0.22)]
    contorno = []
    for x, z in gamepad:
        contorno.append((x, -0.03, z))
    insegna = [
        neon(contorno, rosa, 0.02, chiuso=True),
        neon([(-0.34, -0.03, 0.08), (-0.16, -0.03, 0.08)], azzurro),
        neon([(-0.25, -0.03, -0.01), (-0.25, -0.03, 0.17)], azzurro),
    ]
    for x, z in ((0.19, 0.13), (0.31, 0.04)):
        bottone = gira(ciambella((0, 0, 0), 0.05, 0.05, 0.014), x=90)
        insegna.append(colora(porta(bottone, x, -0.03, z), "#FFE08A", luce=1.0))
    metti(insegna, -2.62, FONDO, 2.62)
    fulmine = [(0.1, -0.03, 0.4), (-0.13, -0.03, 0.02), (-0.01, -0.03, 0.02), (-0.09, -0.03, -0.38),
               (0.15, -0.03, 0.08), (0.03, -0.03, 0.08)]
    lati = []
    for numero in range(len(fulmine)):
        dopo = fulmine[(numero + 1) % len(fulmine)]
        lati.append(neon([fulmine[numero], dopo], "#FFE08A", 0.018))
    metti(lati, 1.52, FONDO, 2.5)

    metti(sala_giochi(), -2.85, FONDO - 0.32, giro=8)
    colori = [("#E8683A", "#C93A32"), ("#D9403A", "#F2A03A"), ("#EDE3DA", "#2F8F6B"), ("#3A62C9", "#D94A4A"),
              ("#2F8F6B", "#F2C14A"), ("#8E5BD0", "#7FD9E8")]
    for x, z in ((2.75, 2.5), (2.75, 1.9)):
        metti(mensola(1.4, "#8F84C9"), x, FONDO, z)
    for numero in range(6):
        colore, etichetta = colori[numero]
        x = 2.33 + 0.42 * (numero % 3)
        z = 2.5 - 0.6 * (numero // 3)
        metti(cartuccia(colore, etichetta, dadi), x, FONDO - 0.11, z)
    metti(mobile_basso(1.5, 0.4, 0.9, "#6A5AB8", ["#E8683A", "#3A62C9", "#EDE3DA", "#2F8F6B", "#E0A93A"], dadi),
          2.75, 1.96)

    metti(tappeto_tondo(2.5, 1.5, ["#D9CCEB", "#8C7BC8", "#D9CCEB", "#3E9AA0"]), 0, -1.0)
    metti(poltrona(2.05, "#2E9C9A", "#58BDB6", posti=2), 0, 0.6)
    metti(cuscino(0.36, 0.17, 0.34, "#FF7FA6"), 0, 0.78, 0.43, giro=6)
    metti(sacco(0.47, 0.32, "#E9B23C"), -1.5, -0.4, giro=24)
    metti(sacco(0.47, 0.32, "#F06A3C"), 1.5, -0.4, giro=-24)
    metti(pouf(0.43, 0.31, "#F05A8C", "#FFB3D0"), -2.1, -1.5)
    metti(pouf(0.46, 0.22, "#4A7BE0", "#A9C4FF"), 2.1, -1.5)
    metti(console(1.3, 0.62, 0.34), 0, -0.75)
    metti([scatola((0, 0, 0.24), (0.6, 0.5, 0.48), "#6A5AB8", tondo=0.2)], -3.78, 1.92)

    # le pareti di lato, davanti alla porta: le vede chi ha lo schermo largo
    metti(sala_giochi(), -LATO + 0.36, -1.5, giro=90)
    metti(sala_giochi(), -LATO + 0.36, -2.4, giro=90)
    fantasma = [(-0.26, -0.03, -0.3), (-0.26, -0.03, 0.08), (-0.16, -0.03, 0.27), (0, -0.03, 0.33), (0.16, -0.03, 0.27),
                (0.26, -0.03, 0.08), (0.26, -0.03, -0.3), (0.13, -0.03, -0.19), (0, -0.03, -0.3), (-0.13, -0.03, -0.19)]
    occhi = []
    for x in (-0.1, 0.1):
        occhi.append(colora(ellissoide((x, -0.03, 0.08), (0.035, 0.015, 0.05), 8, 6), "#FFE08A", luce=1.0))
    metti([neon(fantasma, azzurro, 0.02, chiuso=True)] + occhi, -LATO, -3.5, 2.2, giro=90)
    metti(mobile_basso(1.5, 0.4, 0.9, "#6A5AB8", ["#E8683A", "#3A62C9", "#EDE3DA", "#2F8F6B", "#E0A93A"], dadi),
          LATO - 0.22, -1.8, giro=-90)
    metti(lampada_di_lava(), LATO - 0.24, -1.5, 0.9)
    for numero in range(3):
        metti(bolla(0.045 - 0.008 * numero), *BOLLE[numero], gruppo=1 + numero)
    for numero in range(3):
        colore, etichetta = colori[numero + 3]
        metti(cartuccia(colore, etichetta, dadi), LATO - 0.2, -1.95 - 0.28 * numero, 0.9, giro=-90)
    cuore = [(0, -0.03, -0.3), (-0.3, -0.03, 0.02), (-0.3, -0.03, 0.2), (-0.16, -0.03, 0.28), (0, -0.03, 0.14),
             (0.16, -0.03, 0.28), (0.3, -0.03, 0.2), (0.3, -0.03, 0.02)]
    metti([neon(cuore, rosa, 0.02, chiuso=True)], LATO, -1.8, 2.3, giro=-90)
    metti([neon(contorno, "#FFE08A", 0.02, chiuso=True)], LATO, -3.6, 2.2, giro=-90)

    aggiungi_luce("sala", (-1.2, -4.4, 3.7), 260, 2.8, "#D9C8FF", (0, 0.6, 0.6))
    aggiungi_luce("rosa", (-3.6, 0.6, 2.9), 48, 1.0, "#FF6FC4", (-1.4, 0.6, 0.6))
    aggiungi_luce("azzurra", (3.6, 0.6, 2.9), 48, 1.0, "#4FC8FF", (1.4, 0.6, 0.6))
    aggiungi_luce("lavagna", (0, 1.7, 2.4), 16, 1.2, "#7FDCFF", (0, 0, 0.6))
    mondo("#A79AD2", 0.7)
    return {
        "posti": [(-0.55, 0.6, 0.43, 8), (0.55, 0.6, 0.43, -8), (-1.5, -0.42, 0.32, 24), (1.5, -0.42, 0.32, -24),
                  (-2.18, -1.5, 0.3, 36), (2.1, -1.5, 0.21, -36)],  # -2.18: non copre il cartello del posto 3
        "in_piedi": SPIEGA,
        "lavagna": (0, FONDO - 0.045, 2.42, 0, 1.96, 1.47),
        "schermo": (2.72, FONDO - 0.3, 2.32, 0, 1.72, 0.97),
        "punti": {
            "tappeto": [(0, -0.85, 0.024, 0)],
            "terra": [(-2.12, 1.9, 0, 0), (3.25, -0.3, 0, -20), (-3.2, -0.35, 0, 20), (1.45, 1.85, 0, 0),
                      (3.8, 1.5, 0, -12), (3.75, 0.8, 0, -20)],
            "piano": [(0.3, -0.75, 0.34, 0), (3.25, 1.95, 0.9, 0), (2.75, 1.95, 0.9, 0), (2.25, 1.95, 0.9, 0),
                      (-0.3, -0.75, 0.34, 0), (-3.78, 1.92, 0.48, 0)],
            "parete": [(-1.55, FONDO, 2.45, 0), (3.8, FONDO, 2.4, 0), (-3.68, FONDO, 2.4, 0),
                       (LATO, 1.45, 2.3, -90), (-LATO, 1.45, 2.3, 90)],
            "appeso": [(-2.75, FONDO - 0.02, 3.35, 0), (2.7, FONDO - 0.02, 3.35, 0)],
        },
        "ingresso": (-4.7, 0.6, 0, 80),
        "soste": [(-3.8, 1.1, 0, 65), (3.5, 0.1, 0, -80), (3.05, -0.85, 0, -95)],
        "ingombri": [(0, 0.73, 0, 2.05, 0.8), (-1.45, -0.3, 24, 0.96, 1.1), (1.45, -0.3, -24, 0.96, 1.1),
                     (-2.1, -1.5, 0, 0.86, 0.86), (2.1, -1.5, 0, 0.92, 0.92), (0, -0.75, 0, 1.3, 0.62),
                     (2.75, 1.96, 0, 1.55, 0.43), (-2.85, 1.88, 8, 0.72, 0.62), (-3.78, 1.92, 0, 0.6, 0.5)],
        "camera": CAMERA, "centro": CENTRO, "sole": SOLE,
        "luci": {"sfondo": "#453D6B", "cielo": "#EFE6FF", "terra": "#B09CC8", "forza_cielo": 2.4,
                 "colore": "#FFF1E4", "forza": 2.3},
        "togli": [], "senza_ombra": (SENZA_OMBRA, SENZA_OMBRA),
        "gruppi": [("bolla_1", BOLLE[0], None), ("bolla_2", BOLLE[1], None), ("bolla_3", BOLLE[2], None)],
    }


def lampada_vera(x, y, z, potenza, colore, raggio, quando):
    """Una luce tonda che Blender usa per dipingere: nel file finito non c'è. "quando": vedi SEMPRE in prepara_luogo."""
    dati = bpy.data.lights.new("lampada", "POINT")
    dati.energy = potenza
    dati.shadow_soft_size = raggio
    dati.color = colore_lineare(colore)[:3]
    aggiungi_alla_scena("lampada", dati, (x, y, z), None)["lampada"] = quando


FINESTRE = ["finestre_1", "finestre_2", "finestre_3"]    # la notte si accendono, un gruppo dopo l'altro


def prepara_finestre(di_giorno):
    """Di giorno sono vetri scuri. Il colore della luce è già dentro: quanto è forte lo decide il sito."""
    for nome in FINESTRE:
        materiali[nome] = materiale(nome, di_giorno, 1.0)
        nodo = materiali[nome].node_tree.nodes["Principled BSDF"]
        nodo.inputs["Emission Color"].default_value = colore_lineare("#FFC46B")


def vetro(dadi, spento):
    """Il colore di una finestra lontana: due su tre la notte si accendono, le altre restano del colore "spento"."""
    if dadi.random() < 0.34:
        return spento
    return dadi.choice(FINESTRE)


def mondo(colore, forza):
    """La luce che arriva da tutte le parti, dal davanti aperto."""
    cielo = bpy.data.worlds.new("mondo")
    cielo.use_nodes = True
    sfondo = cielo.node_tree.nodes["Background"].inputs
    sfondo["Color"].default_value = colore_lineare(colore)
    sfondo["Strength"].default_value = forza
    bpy.context.scene.world = cielo


CREA = {
    "lofi": lofi,
    "salotto": salotto,
    "gaming": gaming,
}


def salva(crea, quanto_fitto_qui):
    """Legge ID e CARTELLA da come è stato lanciato il programma, e costruisce quel luogo."""
    if len(sys.argv) < 3 or sys.argv[1] not in crea:
        sys.exit("Uso: python " + sys.argv[0] + " ID CARTELLA [bozza]. Luoghi: " + ", ".join(crea))
    if len(sys.argv) > 3:
        prepara_luogo.CAMPIONI = 12
        prepara_luogo.LATO_LUCE = 1024
    svuota_scena()
    materiali.clear()
    misure = crea[sys.argv[1]]()
    prepara_luogo.finisci("luogo_" + sys.argv[1], misure, sys.argv[2], quanto_fitto=quanto_fitto_qui)


if __name__ == "__main__":
    salva(CREA, quanto_fitto)

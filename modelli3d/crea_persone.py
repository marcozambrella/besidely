"""Le persone: ossatura, testa, occhi, capelli, vestiti e scarpe. Ogni cosa che si può scegliere è un file a parte.

Uso: python crea_persone.py --glb CARTELLA [nome ...]     tutti i file, o solo quelli nominati

Davanti è -y, la sua sinistra è +x. I vestiti non hanno uno scheletro loro: ogni pezzo ha il nome dell'osso a cui il
sito lo attacca (busto, braccio, avambraccio, gamba, stinco, piede) e le misure partono da quell'osso.
"""
import math
import os
import sys

import bpy
import bmesh  # arriva insieme a bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

import crea_modelli as base
from crea_modelli import (PROFILO_TORACE, ALTEZZA_COLLO, CENTRO_TESTA, ALTEZZA_OCCHI, aggiungi_chiave, ciambella,
                          direzione_da_gradi, ellissoide, orlo_da_seduti, siedi, fascia_torace, foglio, fondi, guscio, punto_testa, punto_torace, scatola_morbida,
                          sposta, stella, sulla_faccia, tornio, tubo)


# ------------------------------------------------------------------ l'ossatura
# Le stesse misure in tutte le pose: braccia e gambe non si allungano mai.

ANCHE = 0.4                 # da terra
FIANCO = 0.105              # dal centro a ogni gamba
COSCIA = 0.18
STINCO = 0.155
CAVIGLIA = 0.065            # dalla caviglia alla suola: COSCIA + STINCO + CAVIGLIA = ANCHE
SPALLA = (0.185, 0.4)       # in fuori e in alto, dal bacino
OMERO = 0.24                # dalla spalla al gomito
ULNA = 0.24                 # dal gomito al polso: lungo il fianco la mano arriva a metà coscia

GROSSO_SPALLA = 0.079
GROSSO_GOMITO = 0.069
GROSSO_POLSO = 0.058        # il polso è più stretto del gomito


# ------------------------------------------------------------------ colori
# Quelli che il sito cambia per ogni persona sono: pelle, capelli, iride, maglia, maniche, pantaloni, scarpe.

COLORI = {
    "pelle": "#EDB796", "capelli": "#5B3828", "iride": "#6B4A2B", "maglia": "#4F7390", "maniche": "#F3E7D3",
    "pantaloni": "#3F5573", "scarpe": "#C9573F", "occhi": "#171112",
    "sopracciglia": "#3A2620", "bocca": "#421619", "lingua": "#E37B74", "denti": "#FFFDF7", "lentiggini": "#B06F4C",
    "labbra": "#C4705F", "barba": "#4A2D20", "guance": "#E08E80", "nei": "#4A2A1E",
    "gomma": "#FFF6E6", "suola": "#C98F55", "bordi": "#F3E7D3", "metallo": "#E5AE34", "calze": "#FFF6E6",
}

# quanto è lucido ogni materiale (0 = specchio, 1 = gesso). Le stoffe, che non sono qui, sono opache
RUVIDITA = {
    "pelle": 0.5, "capelli": 0.46, "occhi": 0.85, "iride": 0.85, "gomma": 0.5,
    "suola": 0.7, "metallo": 0.28, "bocca": 0.5, "lingua": 0.4, "denti": 0.35, "scarpe": 0.62,
}

OMBRA_STOFFA = (0.4, 0.35, 0.4)
OMBRA_PELLE = (0.72, 0.42, 0.36)    # la pelle in ombra diventa più rossa, non più grigia

materiali_pronti = {}


def tinta(nome):
    """Il materiale con questo nome, creato la prima volta che serve."""
    if nome not in materiali_pronti:
        nuovo = base.materiale(nome, COLORI[nome])
        nuovo.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = RUVIDITA.get(nome, 0.88)
        materiali_pronti[nome] = nuovo
    return materiali_pronti[nome]


def ricomincia():
    base.svuota_scena()
    materiali_pronti.clear()


def pezzo(nome, forme, perno=(0, 0, 0), genitore=None):
    """Come crea_oggetto, ma ogni forma dice il nome del suo colore: [(forma, "maglia"), ...]."""
    colorate = []
    for forma, colore in forme:
        colorate.append((forma, tinta(colore)))
    return base.crea_oggetto(nome, colorate, perno, genitore)


# ------------------------------------------------------------------ le ombre dipinte
# Ogni punto guarda attorno a sé: più è chiuso, più è scuro. Solchi, pieghe e dita si vedono anche con una luce piatta.

def raggi_attorno(quanti):
    """Direzioni sparse in modo regolare su una sfera."""
    raggi = []
    for indice in range(quanti):
        z = 1 - 2 * (indice + 0.5) / quanti
        largo = math.sqrt(1 - z * z)
        giro = indice * 2.39996
        raggi.append(Vector((largo * math.cos(giro), largo * math.sin(giro), z)))
    return raggi


RAGGI = raggi_attorno(72)


def colori_di(oggetto):
    """I colori dei punti, bianchi se non ci sono ancora. Nel sito si moltiplicano per il colore del materiale."""
    colori = oggetto.data.color_attributes.get("ombre")
    if colori is None:
        colori = oggetto.data.color_attributes.new("ombre", "FLOAT_COLOR", "POINT")
        for punto in colori.data:
            punto.color = (1, 1, 1, 1)
        oggetto.data.color_attributes.active_color = colori
    return colori


def quanto_chiuso(albero, partenza, normale, lontano):
    """Da 0, tutto aperto, a 1, chiuso: conta quanti raggi trovano qualcosa entro `lontano` metri."""
    liberi = 0
    tutti = 0
    for raggio in RAGGI:
        quanto = raggio.dot(normale)
        if quanto <= 0.05:
            continue
        tutti += quanto
        _, _, _, distanza = albero.ray_cast(partenza, raggio, lontano)
        if distanza is None:
            liberi += quanto
        else:
            liberi += quanto * (distanza / lontano) ** 2
    return 1 - liberi / tutti


def albero_di(oggetti):
    """Le facce di più oggetti insieme, per sapere cosa incontra un raggio."""
    vertici = []
    facce = []
    for altro in oggetti:
        partenza = len(vertici)
        for vertice in altro.data.vertices:
            vertici.append(vertice.co.copy())
        for faccia in altro.data.polygons:
            angoli = []
            for indice in faccia.vertices:
                angoli.append(indice + partenza)
            facce.append(angoli)
    return BVHTree.FromPolygons(vertici, facce)


def togli_nascoste(oggetto, attorno=None, calotta=0):
    """Via le facce che da fuori non si vedono mai (il sotto delle ciocche, la maglia sotto la giacca): pesano e basta.

    Le prime `calotta` facce restano, se guardano in fuori: tra una ciocca e l'altra si vedrebbe la pelle.
    """
    oggetti = [oggetto]
    if attorno is not None:
        oggetti.append(attorno)
    albero = albero_di(oggetti)
    maglia = oggetto.data
    nascoste = []
    for faccia in maglia.polygons:
        if faccia.index < calotta and faccia.normal.dot(faccia.center) > 0:
            continue
        punti = [faccia.center]
        for indice in faccia.vertices:
            punti.append(faccia.center.lerp(maglia.vertices[indice].co, 0.8))
        si_vede = False
        for punto in punti:
            if quanto_chiuso(albero, punto + faccia.normal * 0.002, faccia.normal, 3) < 0.985:
                si_vede = True
                break
        if not si_vede:
            nascoste.append(faccia.index)
    forma = bmesh.new()
    forma.from_mesh(maglia)
    forma.faces.ensure_lookup_table()
    via = []
    for indice in nascoste:
        via.append(forma.faces[indice])
    bmesh.ops.delete(forma, geom=via, context="FACES")
    forma.to_mesh(maglia)
    forma.free()


def dipingi_ombre(oggetto, lontano, forza, scuro, attorno=None):
    """Scurisce ogni punto quanto è chiuso. "attorno" è un altro oggetto che fa ombra su questo."""
    oggetti = [oggetto]
    if attorno is not None:
        oggetti.append(attorno)
    albero = albero_di(oggetti)
    colori = colori_di(oggetto)
    for indice, vertice in enumerate(oggetto.data.vertices):
        chiuso = forza * quanto_chiuso(albero, vertice.co + vertice.normal * 0.004, vertice.normal, lontano)
        prima = colori.data[indice].color
        nuovo = []
        for canale in range(3):
            nuovo.append(prima[canale] * (1 - chiuso * (1 - scuro[canale])))
        colori.data[indice].color = (nuovo[0], nuovo[1], nuovo[2], 1)


# ------------------------------------------------------------------ la mano

def dito(partenza, lungo, grosso, chiude):
    """Un dito che scende dalla mano sinistra. "chiude" va da 0, dritto, a 1, piegato nel pugno verso il palmo."""
    punti = [Vector(partenza)]
    angolo = math.radians(6)
    passo = lungo / 3
    for _ in range(3):
        angolo += math.radians(4 + 62 * chiude)
        punti.append(punti[-1] + Vector((-math.sin(angolo) * passo, 0, -math.cos(angolo) * passo)))
    return tubo(punti, [grosso, grosso * 1.02, grosso * 0.98, grosso * 0.86], 8, 1)


def forme_mano(chiude):
    """La mano sinistra, dal polso in giù: dorso in fuori, palmo verso il corpo, pollice in avanti."""
    forme = [scatola_morbida((0, 0, -0.052), (0.031, 0.051, 0.044), 0.72, 2)]
    forme.append(tubo([(0, 0, 0.012), (0, 0, -0.03)], [0.036, 0.038], 10, 1))     # il polso, dentro il polsino
    lunghi = [0.05, 0.057, 0.054, 0.044]
    for numero in range(4):
        dove = (0.002, -0.0385 + 0.0257 * numero, -0.082)
        forme.append(dito(dove, lunghi[numero], 0.0158, chiude))
    piega = 0.018 * chiude
    pollice = [(-0.006, -0.04, -0.034), (-0.014 - piega, -0.066 + piega, -0.056),
               (-0.02 - 2 * piega, -0.074 + 2.4 * piega, -0.084)]
    forme.append(tubo(pollice, [0.021, 0.0195, 0.0165], 8, 2))
    return forme


def crea_mano(nome, genitore):
    aperta = []
    for forma in forme_mano(0.12):
        aperta.append((forma, "pelle"))
    oggetto = pezzo(nome, aperta, (0, 0, 0), genitore)
    dipingi_ombre(oggetto, 0.03, 0.7, OMBRA_PELLE)
    chiusa, _ = base.unisci(forme_mano(1.0))
    aggiungi_chiave(oggetto, "chiusa", chiusa)
    return oggetto


# ------------------------------------------------------------------ la testa

def gradino(valore, da, a):
    """Da 0 a 1, piano piano, mentre il valore passa da `da` ad `a`."""
    quanto = min(1, max(0, (valore - da) / (a - da)))
    return quanto * quanto * (3 - 2 * quanto)


def colora_guance(testa):
    """Rosa sulle guance e un po' più calde le orecchie."""
    colori = colori_di(testa)
    for indice, vertice in enumerate(testa.data.vertices):
        punto = vertice.co - Vector((0, 0, CENTRO_TESTA))
        rosa = 0
        if abs(punto.x) > 0.365:
            rosa = 0.6
        for lato in (1, -1):
            lontano = (Vector((lato * 0.215, -0.25, -0.125)) - punto).length
            rosa = max(rosa, math.exp(-(lontano / 0.085) ** 2))
        colori.data[indice].color = (1, 1 - 0.2 * rosa, 1 - 0.2 * rosa, 1)


def orecchio(lato):
    fuori = Matrix.Translation((lato * 0.362, 0.02, -0.055)) @ Matrix.Rotation(math.radians(lato * 14), 4, "Z")
    conca = ellissoide((0, 0, 0), (0.034, 0.05, 0.068), 14, 9)
    giro = ciambella((0, 0, 0), 0.052, 0.036, 0.0145, 16, 7)
    # la ciambella è sdraiata: in piedi, e girata verso fuori
    in_piedi = Matrix.Translation((lato * 0.022, -0.008, 0)) @ Matrix.Rotation(math.radians(90), 4, "Y")
    return [sposta(conca, fuori), sposta(giro, fuori @ in_piedi)]


NASI = ["largo", "insu", "puntino", "patata", "punta", "lungo", "aquilino"]     # "bottone" sta dentro persona.glb


def crea_naso(tipo, albero=None, testa=None, al_centro=Vector((0, 0, 0))):
    """Un naso solo. Ogni forma parte dalla pelle, con -y verso chi guarda."""
    if albero is None:
        albero = albero_della_testa()
    largo = [ellissoide((0, -0.004, 0.004), (0.036, 0.036, 0.031), 14, 8)]
    lungo = [tubo([(0, 0.014, 0.1), (0, -0.004, 0.05), (0, -0.024, -0.012)], [0.017, 0.023, 0.036], 10, 2)]
    for lato in (1, -1):
        largo.append(ellissoide((lato * 0.031, 0.004, -0.007), (0.025, 0.025, 0.021), 10, 7))
        lungo.append(ellissoide((lato * 0.03, 0, -0.016), (0.022, 0.022, 0.019), 10, 7))
    forme = {
        "bottone": [ellissoide((0, 0, 0), (0.04, 0.038, 0.032), 14, 8)],
        "largo": largo,
        "insu": [tubo([(0, 0.022, 0.038), (0, 0.004, 0.016), (0, -0.014, -0.002)], [0.016, 0.022, 0.029], 10, 2)],
        "puntino": [ellissoide((0, 0.002, 0), (0.021, 0.021, 0.018), 12, 7)],
        "patata": [ellissoide((0, -0.014, -0.002), (0.07, 0.062, 0.055), 16, 9)],
        "punta": [tubo([(0, 0.024, 0.052), (0, -0.02, 0.018), (0, -0.075, -0.008)], [0.015, 0.024, 0.016], 10, 3)],
        "lungo": lungo,
        "aquilino": [tubo([(0, 0.018, 0.1), (0, -0.014, 0.058), (0, -0.022, 0.018), (0, -0.014, -0.016)],
                          [0.016, 0.027, 0.031, 0.027], 10, 3)],
    }
    triangoli = 150
    if tipo in ("lungo", "aquilino"):
        triangoli = 210
    forma = base.appoggia(albero, fondi(forme[tipo], triangoli, 0.0055, 5), 0, -0.095, 0.006)
    naso = pezzo("naso", [(forma, "pelle")], (0, 0, 0), testa)
    naso.location = al_centro
    caldo = 0.92
    if tipo not in ("bottone", "largo", "insu"):
        caldo = 0.86      # visti di fronte hanno la forma solo nell'ombra: un po' più rossi si leggono anche da lontano
    for punto in colori_di(naso).data:
        punto.color = (1, caldo, caldo - 0.01, 1)


def crea_testa(genitore):
    """La testa con orecchie, naso, sopracciglia e bocca di chi non sceglie altro. Occhi e capelli sono file a parte."""
    albero = albero_della_testa()
    al_centro = Vector((0, 0, CENTRO_TESTA))    # le altre forme del viso le fa il sito, vedi viso.ts
    su = Matrix.Translation(al_centro)

    forme = [(sposta(base.forma_testa(40, 28), su), "pelle")]
    for lato in (1, -1):
        for forma in orecchio(lato):
            forme.append((sposta(forma, su), "pelle"))
    testa = base.aggiungi_alla_scena("testa", None, (0, 0, ALTEZZA_COLLO), genitore)
    pelle = pezzo("testa_pelle", forme, (0, 0, 0), testa)
    colora_guance(pelle)
    dipingi_ombre(pelle, 0.05, 0.8, OMBRA_PELLE)
    crea_naso("bottone", albero, testa, al_centro)

    macchie = []
    for lato in (1, -1):
        for x, z in ((0.125, -0.098), (0.16, -0.118), (0.2, -0.098), (0.182, -0.142), (0.142, -0.15), (0.225, -0.135)):
            macchie.append((disco(albero, lato * x, z, cerchio(0.0072, 0.0066, 8), 0.0012, 0.001, 1), "lentiggini"))
    lentiggini = pezzo("lentiggini", macchie, (0, 0, 0), testa)
    lentiggini.location = al_centro

    rosse = []
    for lato in (1, -1):
        rosse.append((disco(albero, lato * 0.205, -0.115, cerchio(0.052, 0.042, 18), 0.001, 0.002), "guance"))
    pezzo("guance", rosse, (0, 0, 0), testa).location = al_centro
    neo = [(disco(albero, 0.088, -0.142, cerchio(0.0125, 0.0125, 10), 0.001, 0.005), "nei")]   # il sito lo sposta
    pezzo("neo", neo, (0, 0, 0), testa).location = al_centro

    base.aggiungi_alla_scena("sguardo", None, al_centro, testa)
    crea_sopracciglia(albero, "morbide", testa, al_centro)
    crea_bocche(albero, testa)
    base.aggiungi_alla_scena("aggancio_testa", None, al_centro, testa)
    return testa


# Punti della metà sinistra, da vicino al naso alla tempia, con il grosso di ogni punto
SOPRACCIGLIA = {
    "morbide": ([(0.088, 0.072), (0.138, 0.088), (0.192, 0.068)], [0.0115, 0.0135, 0.006]),
    "dritte": ([(0.082, 0.079), (0.14, 0.082), (0.2, 0.079)], [0.012, 0.0125, 0.0095]),
    "folte": ([(0.08, 0.074), (0.14, 0.094), (0.205, 0.068)], [0.021, 0.024, 0.013]),
    "sottili": ([(0.086, 0.066), (0.15, 0.106), (0.206, 0.068)], [0.0062, 0.0068, 0.004]),
    "angolate": ([(0.082, 0.056), (0.118, 0.078), (0.16, 0.108), (0.205, 0.084)], [0.014, 0.0155, 0.015, 0.005]),
    "corte": ([(0.112, 0.08), (0.138, 0.085), (0.164, 0.08)], [0.016, 0.018, 0.016]),
    "tristi": ([(0.084, 0.104), (0.14, 0.09), (0.2, 0.054)], [0.013, 0.0135, 0.007]),
    "unite": ([(-0.008, 0.07), (0.07, 0.08), (0.14, 0.09), (0.2, 0.066)], [0.0115, 0.0135, 0.0145, 0.007]),
}


def crea_sopracciglia(albero, tipo, testa=None, al_centro=Vector((0, 0, 0))):
    """Una per parte, col perno in mezzo: così si alzano e si inclinano da sole."""
    misure, raggi = SOPRACCIGLIA[tipo]
    for nome, lato in (("sopracciglio_sx", 1), ("sopracciglio_dx", -1)):
        punti = []
        for x, z in misure:
            punti.append((lato * x, z))
        riga = tubo(base.linea_sulla_faccia(albero, punti, 0.003), raggi, 8, 3)
        centro = Vector((lato * 0.14, -0.3, 0.08))
        oggetto = pezzo(nome, [(riga, "sopracciglia")], centro, testa)
        oggetto.location = centro + al_centro


def crea_sopracciglia_da_sole(tipo):
    crea_sopracciglia(albero_della_testa(), tipo)


def crea_bocche(albero, testa):
    """Tante bocche una sull'altra: il sito ne mostra una sola, e allunga quella aperta con la voce."""
    materiali = {"bocca": tinta("bocca"), "lingua": tinta("lingua"), "denti": tinta("denti")}
    bocca = base.aggiungi_alla_scena("bocca", None, (0, -0.3, CENTRO_TESTA - 0.165), testa)
    al_centro = Matrix.Translation((0, 0.3, 0.165))
    punti = [(-0.062, -0.158), (-0.034, -0.176), (0, -0.182), (0.034, -0.176), (0.062, -0.158)]
    linea = base.linea_sulla_faccia(albero, punti, 0.001)
    sorriso = (sposta(tubo(linea, [0.006, 0.0092, 0.0105, 0.0092, 0.006], 8, 2), al_centro), materiali["bocca"])
    base.crea_oggetto("bocca_chiusa", [sorriso], genitore=bocca)
    aperta = base.forma_bocca_aperta(albero, al_centro, materiali, -0.15)
    base.crea_oggetto("bocca_aperta", aperta, genitore=bocca)
    altre = base.altre_bocche(albero, al_centro, materiali)
    altre["bocca_lingua"].insert(0, sorriso)
    for nome in altre:
        base.crea_oggetto(nome, altre[nome], genitore=bocca)


# La bocca chiusa delle altre: punti e grossezze della riga. "sorriso" è quella dentro persona.glb
BOCCHE = {
    "larga": ([(-0.102, -0.14), (-0.056, -0.174), (0, -0.187), (0.056, -0.174), (0.102, -0.14)],
              [0.006, 0.0095, 0.011, 0.0095, 0.006]),
    "piccola": ([(-0.028, -0.166), (0, -0.175), (0.028, -0.166)], [0.0085, 0.0105, 0.0085]),
    "storta": ([(-0.05, -0.174), (-0.008, -0.18), (0.04, -0.17), (0.078, -0.142)], [0.007, 0.01, 0.0105, 0.006]),
    "piatta": ([(-0.058, -0.169), (0, -0.172), (0.058, -0.169)], [0.008, 0.0095, 0.008]),
    "gatto": ([(-0.066, -0.155), (-0.054, -0.174), (-0.032, -0.182), (-0.01, -0.175), (0, -0.158),
               (0.01, -0.175), (0.032, -0.182), (0.054, -0.174), (0.066, -0.155)],
              [0.006, 0.0085, 0.0095, 0.009, 0.0085, 0.009, 0.0095, 0.0085, 0.006]),
    "labbra": ([(-0.05, -0.17), (0, -0.172), (0.05, -0.17)], [0.004, 0.005, 0.004]),
    "denti": None,
}


def crea_bocca(tipo):
    """Una bocca chiusa da mettere al posto del sorriso: stesso nome e stesso perno."""
    albero = albero_della_testa()
    forme = []
    if tipo == "denti":
        for colore, largo, alto, su, fuori in (("bocca", 0.08, 0.062, 0, 0), ("denti", 0.068, 0.046, -0.005, 0.0025)):
            vertici, facce = ellissoide((0, 0, 0), (largo, 0.012, alto), 18, 8)
            mezza = []
            for x, y, z in vertici:
                if z > 0:
                    z = z * 0.16
                mezza.append((x, y, z + su))
            forme.append((base.appoggia(albero, (mezza, facce), 0, -0.148, fuori), colore))
    else:
        punti, raggi = BOCCHE[tipo]
        forme.append((tubo(base.linea_sulla_faccia(albero, punti, 0.001), raggi, 8, 2), "bocca"))
    if tipo == "labbra":
        sopra = [(-0.066, -0.168), (-0.026, -0.154), (0, -0.16), (0.026, -0.154), (0.066, -0.168)]
        sotto = [(-0.058, -0.172), (0, -0.19), (0.058, -0.172)]
        forme.append((tubo(base.linea_sulla_faccia(albero, sopra, 0), [0.004, 0.015, 0.0125, 0.015, 0.004], 8, 2), "labbra"))
        forme.append((tubo(base.linea_sulla_faccia(albero, sotto, 0), [0.005, 0.0205, 0.005], 8, 3), "labbra"))
    pezzo("bocca_chiusa", forme, (0, -0.3, -0.165)).location = (0, 0, 0)


# ------------------------------------------------------------------ barba e baffi

BAFFI = {
    "baffi": ([(0, -0.134), (0.04, -0.136), (0.088, -0.156)], [0.0165, 0.0205, 0.007]),
    "baffi_sottili": ([(0.008, -0.138), (0.04, -0.138), (0.076, -0.15)], [0.006, 0.0068, 0.004]),
    "baffi_manubrio": ([(0, -0.136), (0.046, -0.143), (0.094, -0.15), (0.122, -0.128), (0.112, -0.106)],
                       [0.0135, 0.0165, 0.0115, 0.007, 0.004]),
    "pizzetto": ([(0.006, -0.136), (0.045, -0.138), (0.084, -0.158)], [0.009, 0.0105, 0.006]),
}
BARBE = ["baffi", "baffi_sottili", "baffi_manubrio", "pizzetto", "corta", "piena"]


def quanto_barba(tipo, giro, x, z):
    """Quanti metri un punto della pelle sta dentro la zona della barba: sotto zero è pelle nuda."""
    if tipo == "pizzetto":
        return 1 - math.hypot(x / 0.075, (z + 0.29) / 0.062)
    sopra = float(np.interp(abs(giro), [0, 22, 42, 60, 74], [-0.118, -0.128, -0.13, -0.07, 0.02]))
    attorno_alla_bocca = (math.hypot(x / 0.092, (z + 0.19) / 0.054) - 1) * 0.07
    return min(sopra - z, attorno_alla_bocca, (87 - abs(giro)) * 0.002) / 0.035


def barba_sulla_pelle(tipo):
    """Una pezza sulla parte bassa della testa: dove finisce la barba entra nella pelle."""
    colonne = 52
    righe = 26
    grosso = {"pizzetto": 0.022, "corta": 0.011, "piena": 0.036}[tipo]
    vertici = []
    fuori = []
    for riga in range(righe + 1):
        altezza = 8 - 88 * riga / righe
        for colonna in range(colonne + 1):
            giro = -90 + 180 * colonna / colonne
            direzione = direzione_da_gradi(giro, altezza)
            pelle = punto_testa(direzione)
            quanto = min(1, quanto_barba(tipo, giro, pelle.x, pelle.z))
            # vicino al bordo sale dritta: così il taglio con la pelle è una linea pulita e non una scaletta
            if quanto > 0:
                quanto = quanto * (2 - quanto)
            else:
                quanto = 2 * quanto
            mento = 1
            if tipo == "piena":
                mento = 1 + 0.75 * gradino(-pelle.z, 0.2, 0.33) + 0.12 * math.sin(math.radians(giro * 9))
            alto = max(-0.012, grosso * mento * quanto)
            fuori.append(alto)
            vertici.append(tuple(punto_testa(direzione, alto)))
    facce = []
    for riga in range(righe):
        for colonna in range(colonne):
            primo = riga * (colonne + 1) + colonna
            faccia = (primo, primo + 1, primo + colonne + 2, primo + colonne + 1)
            scoperta = False
            for indice in faccia:
                if fuori[indice] > -0.011:
                    scoperta = True
            if scoperta:
                facce.append(faccia)
    return vertici, facce


def crea_barba(tipo):
    """Origine nel centro della testa."""
    albero = albero_della_testa()
    forme = []
    if tipo in BAFFI:
        misure, raggi = BAFFI[tipo]
        for lato in (1, -1):
            punti = []
            for x, z in misure:
                punti.append((lato * x, z))
            forme.append((tubo(base.linea_sulla_faccia(albero, punti, 0.004), raggi, 8, 3), "barba"))
    if tipo in ("pizzetto", "corta", "piena"):
        forme.append((barba_sulla_pelle(tipo), "barba"))
    oggetto = pezzo("barba", forme)
    togli_soli(oggetto)


def togli_soli(oggetto):
    """I punti della pezza rimasti senza facce."""
    lavoro = bmesh.new()
    lavoro.from_mesh(oggetto.data)
    soli = []
    for vertice in lavoro.verts:
        if len(vertice.link_faces) == 0:
            soli.append(vertice)
    bmesh.ops.delete(lavoro, geom=soli, context="VERTS")
    lavoro.to_mesh(oggetto.data)
    lavoro.free()


def albero_della_testa():
    vertici, facce = base.forma_testa(96, 64)
    return BVHTree.FromPolygons(vertici, facce)


# ------------------------------------------------------------------ gli occhi
# Dischi sottili che seguono la curva della faccia, uno sull'altro. Una sagoma è l'elenco dei punti del suo bordo.

def cerchio(largo, alto, punti=20):
    bordo = []
    for passo in range(punti):
        angolo = 2 * math.pi * passo / punti
        bordo.append((largo * math.cos(angolo), alto * math.sin(angolo)))
    return bordo


def mandorla(largo, alto, lato, punti=24):
    """Con l'angolo di fuori un po' più alto e la parte di sotto più piatta."""
    bordo = []
    for x, z in cerchio(1, 1, punti):
        alza = math.copysign(abs(z) ** 0.88, z)
        if z < 0:
            alza = alza * 0.86
        bordo.append((largo * x, alto * alza + 0.011 * lato * x))
    return bordo


def disco(albero, x, z, sagoma, fuori, bombato, anelli=2):
    """Una lente appoggiata sulla faccia attorno a (x, z): alta `fuori` sul bordo e `fuori + bombato` in mezzo."""
    punto, _ = sulla_faccia(albero, x, z, fuori + bombato)
    vertici = [tuple(punto)]
    for anello in range(1, anelli + 1):
        quota = anello / anelli
        for dx, dz in sagoma:
            punto, _ = sulla_faccia(albero, x + dx * quota, z + dz * quota, fuori + bombato * (1 - quota * quota))
            vertici.append(tuple(punto))
    punto, _ = sulla_faccia(albero, x, z, -0.012)    # dietro si chiude dentro la testa
    vertici.append(tuple(punto))
    return vertici, base.facce_a_anelli(anelli, len(sagoma))


def ciglio(albero, x, z, dx, dz, grosso):
    """Parte dal bordo dell'occhio e si stacca dalla faccia, curvo in su."""
    inizio, normale = sulla_faccia(albero, x, z, 0.005)
    verso = Vector((dx, 0, dz))
    meta = inizio + verso * 0.55 + normale * 0.008
    fine = inizio + verso + normale * 0.012 + Vector((0, 0, abs(dx) * 0.35))
    return tubo([inizio, meta, fine], [grosso, grosso * 0.8, grosso * 0.25], 6, 2)


def segno(albero, x, z, lato, mezzo, freccia, pende, raggi):
    """Una riga morbida lunga due volte `mezzo`: in centro sale di `freccia`, e `pende` alza l'angolo di fuori."""
    punti = []
    for passo in range(7):
        t = -1 + passo / 3
        dal_centro = lato * mezzo * t               # dall'angolo di dentro a quello di fuori
        punti.append((x + dal_centro, z + freccia * (1 - t * t) + pende * mezzo * t))
    return tubo(base.linea_sulla_faccia(albero, punti, 0.0025), raggi, 6, 2)


def seme(albero, x, z, largo, alto, taglio):
    """L'occhio: un seme scuro e opaco con dentro il colore scelto, piatto. Sopra `taglio` lo copre la palpebra."""
    forme = []
    # il colore sta un po' in basso: in alto resta l'ombra della palpebra
    for quanto, giu, fuori, colore in ((1, 0, 0, "occhi"), (0.74, 0.12, 0.004, "iride")):
        sagoma = []
        for dx, dz in cerchio(largo * quanto, alto * quanto, 22):
            sagoma.append((dx, min(dz, taglio + alto * giu)))
        forme.append((disco(albero, x, z - alto * giu, sagoma, fuori, 0.0065), colore))
    return forme


# Tutte le forme sono la stessa mano: un seme e una palpebra sottile. Cambiano quanto è aperto, la piega e le ciglia.
#             seme: largo, alto, taglio; palpebra: altezza, mezza lunghezza, freccia, quanto pende; ciglia
OCCHI = {
    "tondi": {"seme": (0.03, 0.039, 1), "palpebra": (0.036, 0.043, 0.017, 0), "ciglia": []},
    "dolci": {"seme": (0.0285, 0.04, 1), "palpebra": (0.036, 0.043, 0.019, 0),
              "ciglia": [(0.97, 0, 0.025, 0.011), (0.68, 0.011, 0.017, 0.021)]},
    "mandorla": {"seme": (0.034, 0.034, 0.025), "palpebra": (0.017, 0.053, 0.014, 0.2), "ciglia": [(0.96, 0, 0.026, 0.013)]},
    "calmi": {"seme": (0.036, 0.037, 0.013), "palpebra": (0.012, 0.053, 0.007, -0.06), "ciglia": []},
    "grandi": {"seme": (0.049, 0.063, 1), "palpebra": (0.06, 0.06, 0.021, 0), "ciglia": []},
    "puntini": {"seme": (0.0185, 0.0205, 1), "palpebra": None, "ciglia": []},
    "felini": {"seme": (0.035, 0.033, 0.021), "palpebra": (0.014, 0.06, 0.013, 0.42), "ciglia": [(0.95, 0, 0.022, 0.02)]},
    "spioventi": {"seme": (0.034, 0.038, 0.024), "palpebra": (0.018, 0.055, 0.015, -0.4), "ciglia": []},
    "stretti": {"seme": (0.047, 0.0125, 0.008), "palpebra": (0.009, 0.066, 0.011, 0.1), "ciglia": []},
    "assonnati": {"seme": (0.05, 0.056, 0.004), "palpebra": (0.003, 0.066, 0.002, -0.08), "ciglia": []},
}
PALPEBRA = [0.005, 0.0078, 0.0094, 0.0099, 0.0096, 0.0086, 0.006]     # grossa in mezzo, sottile agli angoli


def occhio_aperto(albero, lato, tipo):
    misure = OCCHI[tipo]
    x = lato * 0.135
    z = ALTEZZA_OCCHI - 0.006
    largo, alto, taglio = misure["seme"]
    forme = seme(albero, x, z, largo, alto, taglio)
    if misure["palpebra"] is None:
        return forme
    altezza, mezzo, freccia, pende = misure["palpebra"]
    forme.append((segno(albero, x, z + altezza, lato, mezzo, freccia, pende, PALPEBRA), "occhi"))
    for dove, sale, dx, dz in misure["ciglia"]:
        in_alto = z + altezza + pende * mezzo * dove + sale
        forme.append((ciglio(albero, x + lato * mezzo * dove, in_alto, lato * dx, dz, 0.0075), "occhi"))
    return forme


def crea_occhi(tipo):
    """Aperti, chiusi e felici: tre pezzi, il sito ne mostra uno. Origine nel centro della testa."""
    albero = albero_della_testa()
    perno = (0, -0.3, ALTEZZA_OCCHI)
    aperti = []
    chiusi = []
    felici = []
    for lato in (1, -1):
        aperti.extend(occhio_aperto(albero, lato, tipo))
        x = lato * 0.135
        chiusi.append((segno(albero, x, ALTEZZA_OCCHI - 0.004, lato, 0.047, -0.021, 0, PALPEBRA), tinta("occhi")))
        felici.append((segno(albero, x, ALTEZZA_OCCHI - 0.014, lato, 0.045, 0.031, 0, PALPEBRA), tinta("occhi")))
        if tipo in ("dolci", "mandorla"):
            fuori = x + lato * 0.044
            chiusi.append((ciglio(albero, fuori, ALTEZZA_OCCHI - 0.004, lato * 0.023, 0.001, 0.0068), tinta("occhi")))
            felici.append((ciglio(albero, fuori, ALTEZZA_OCCHI - 0.012, lato * 0.023, 0.004, 0.0068), tinta("occhi")))
    pezzo("occhi", aperti, perno)
    base.crea_oggetto("occhi_chiusi", chiusi, perno)
    base.crea_oggetto("occhi_felici", felici, perno)


# ------------------------------------------------------------------ capelli
# Una base scura che copre la testa e tante ciocche appoggiate sopra: i solchi sono veri.
# Ogni acconciatura ridà un elenco di (forma, luce): la luce, da 0 a 1, è quanto è chiara quella parte.

def nastro(punti, larghi, spesso, passi=4, spicchi=8, centro=(0, 0, 0)):
    """Una striscia bombata lungo una linea, a punta alle due estremità. Lo spessore guarda via dal centro."""
    dritti = []
    for punto in punti:
        dritti.append(tuple(punto))
    linea = []
    for punto in base.curva_morbida(dritti, passi):
        linea.append(Vector(punto))
    colonna = []
    for largo in larghi:
        colonna.append((largo, 0))
    grandi = []
    for coppia in base.curva_morbida(colonna, passi):
        grandi.append(max(coppia[0], 0.002))
    vertici = [tuple(linea[0])]
    for indice in range(1, len(linea) - 1):
        lungo = (linea[indice + 1] - linea[indice - 1]).normalized()
        fuori = linea[indice] - Vector(centro)
        fuori = (fuori - lungo * fuori.dot(lungo)).normalized()
        fianco = lungo.cross(fuori)
        alto = spesso * min(1, grandi[indice] / max(grandi) + 0.25)
        for spicchio in range(spicchi):
            giro = 2 * math.pi * spicchio / spicchi
            sporge = fianco * math.cos(giro) * grandi[indice] + fuori * math.sin(giro) * alto
            vertici.append(tuple(linea[indice] + sporge))
    vertici.append(tuple(linea[-1]))
    return vertici, base.facce_a_anelli(len(linea) - 2, spicchi)


def ciocca(tappe, larghi, spesso, passi=4, spicchi=8):
    """Una ciocca appoggiata sulla testa. tappe = [(giro, altezza, distanza dalla pelle)...]."""
    punti = []
    for giro, altezza, fuori in tappe:
        punti.append(punto_testa(direzione_da_gradi(giro, altezza), fuori))
    return nastro(punti, larghi, spesso, passi, spicchi)


def varia(numero):
    """Una luce un po' diversa per ogni ciocca, sempre la stessa per lo stesso numero."""
    return 0.86 + 0.14 * (abs(math.sin(numero * 12.9898)) * 43.7585 % 1)


def ciuffo():
    """Corti ai lati, pettinati all'indietro; sopra un ciuffo pieno che va di lato."""
    parti = [(fondi([guscio(0.026, davanti=40, tempia=24, orecchio=8, dietro=-36, sfuma=30)], 420), 0.62)]
    # i lati: tre file di ciocche corte che scendono all'indietro
    for lato in (1, -1):
        for fila, (altezza, lungo) in enumerate(((44, 30), (30, 26), (15, 22))):
            for passo in range(5):
                giro = lato * (52 + 25 * passo + 8 * fila)
                tappe = [(giro, altezza + 12, 0.012), (giro + lato * 12, altezza - 2, 0.03),
                         (giro + lato * 20, altezza - lungo, 0.012)]
                parti.append((ciocca(tappe, [0.03, 0.054, 0.004], 0.022, 3, 7), varia(len(parti))))
    for passo in range(7):
        giro = 180 + (passo - 3) * 22
        tappe = [(giro, 34, 0.02), (giro, 6, 0.032), (giro + 4, -24, 0.012)]
        parti.append((ciocca(tappe, [0.04, 0.058, 0.004], 0.024, 3, 7), varia(len(parti))))
    # sopra: ciocche grosse che partono da una riga a destra, salgono e ricadono a sinistra
    grosse = [(-46, 34, 0.07), (-40, 44, 0.085), (-52, 55, 0.092), (-78, 65, 0.09), (-118, 66, 0.082), (-150, 58, 0.075)]
    for indice, (giro, altezza, alto) in enumerate(grosse):
        arrivo = 58 + 16 * indice
        tappe = [(giro, altezza, 0.012), (giro + 26, altezza + 12, alto), (giro + 78, altezza + 6, alto + 0.012),
                 (arrivo, altezza - 14, 0.05), (arrivo + 10, altezza - 30, 0.014)]
        parti.append((ciocca(tappe, [0.035, 0.068, 0.078, 0.058, 0.004], 0.04, 4, 10), varia(len(parti))))
    return parti


def lunghi():
    """Mossi fin sotto le spalle, con la riga di lato e due ciocche davanti."""
    dietro = scatola_morbida((0, 0.12, -0.17), (0.37, 0.2, 0.24), 0.85, 3)
    parti = [(fondi([guscio(0.034, davanti=46, tempia=24, orecchio=-14, dietro=-55), dietro], 520), 0.55)]
    # dalla riga verso i lati e in giù
    for lato, quante in ((1, 6), (-1, 6)):
        for passo in range(quante):
            quota = passo / (quante - 1)
            giro = lato * (54 + 128 * quota)
            onda = 0.022 * (-1) ** passo
            fondo = -0.4 - 0.05 * math.sin(quota * 3.1)
            fianco = punto_testa(direzione_da_gradi(giro, -16), 0.05)
            # sotto le orecchie vanno dietro le spalle: davanti restano libere per alzare il braccio
            in_mezzo = max(fianco.y, 0.05)
            dietro_spalla = max(fianco.y, 0.15)
            punti = [punto_testa(direzione_da_gradi(-14 + lato * (4 + 18 * quota), 66 + 18 * quota), 0.018),
                     punto_testa(direzione_da_gradi(lato * (30 + 110 * quota), 42), 0.045),
                     punto_testa(direzione_da_gradi(giro, 6), 0.052),
                     (fianco.x * 0.94, in_mezzo + onda, -0.2),
                     (fianco.x * 0.82, dietro_spalla + 0.02 - onda, (fondo - 0.2) / 2),
                     (fianco.x * 0.76, dietro_spalla + 0.02 + onda * 0.6, fondo)]
            larghi = [0.03, 0.088, 0.108, 0.106, 0.094, 0.034]
            parti.append((nastro(punti, larghi, 0.036, 5, 10), varia(len(parti))))
    # due ciocche davanti, che incorniciano il viso
    tappe = [(-14, 64, 0.02), (14, 47, 0.05), (42, 30, 0.048), (62, 4, 0.045), (66, -24, 0.03)]
    parti.append((ciocca(tappe, [0.03, 0.06, 0.055, 0.04, 0.004], 0.03), 1.0))
    tappe = [(-16, 63, 0.02), (-34, 45, 0.045), (-54, 22, 0.045), (-64, -6, 0.04), (-66, -30, 0.026)]
    parti.append((ciocca(tappe, [0.03, 0.055, 0.05, 0.036, 0.004], 0.028), 0.96))
    return parti


def ricciolo(centro, fuori, grande, verso):
    """Un giro e mezzo di molla: da fuori sembra una chiocciola."""
    asse = Vector(fuori).normalized()
    a = asse.orthogonal().normalized()
    b = asse.cross(a)
    punti = []
    for passo in range(8):
        angolo = verso * passo * math.radians(62)
        largo = grande * (1 - 0.1 * passo) * 0.72
        punti.append(Vector(centro) + (a * math.cos(angolo) + b * math.sin(angolo)) * largo + asse * grande * 0.095 * passo)
    return tubo(punti, [grande * 0.34] * 8, 6, 1)


def ricci():
    """Una nuvola di riccioli, ognuno arrotolato su sé stesso."""
    parti = [(fondi([guscio(0.075, davanti=42, tempia=28, orecchio=8, dietro=-32, sfuma=30)], 420), 0.72)]
    for indice in range(50):
        altezza = math.degrees(math.asin(1 - 1.62 * (indice + 0.5) / 50))
        giro = (indice * 137.5) % 360 - 180
        dal_bordo = altezza - base.altezza_attaccatura(giro, 37, 27, 10, -29)
        if dal_bordo < 0:
            continue
        pieno = min(1, dal_bordo / 40)
        direzione = direzione_da_gradi(giro, altezza)
        centro = punto_testa(direzione, 0.04 + 0.05 * pieno)
        parti.append((ricciolo(centro, direzione, 0.106 + 0.024 * pieno, (-1) ** indice), varia(indice)))
    return parti


def rasati():
    """Rasati ai lati, sopra treccine corte attorcigliate."""
    parti = [(fondi([guscio(0.012, davanti=38, tempia=30, orecchio=6, dietro=-32, sfuma=46)], 420, 0.012, 3), 0.8),
             (fondi([guscio(0.036, davanti=43, tempia=46, orecchio=48, dietro=34, sfuma=12)], 260, 0.012, 3), 0.6)]
    for fila in range(7):
        for passo in range(8):
            numero = fila * 8 + passo
            x = -0.213 + 0.071 * fila
            y = -0.24 + 0.072 * passo + 0.034 * (fila % 2)
            pelle = punto_testa(Vector((x, y, 0.3)), 0.012)
            if pelle.z < 0.215:
                continue
            cade = Vector((0.016 * math.sin(numero * 2.4) + x * 0.2, -0.02 + 0.016 * math.cos(numero * 1.7), 0))
            su = 0.052 + 0.016 * math.sin(numero * 3.1)
            punti = [pelle, pelle + Vector((0, 0, su * 0.6)) + cade * 0.4, pelle + Vector((0, 0, su)) + cade * 1.3]
            parti.append((tubo(punti, [0.033, 0.036, 0.03], 5, 1), varia(numero)))
    return parti


def codini():
    """Tirati in due palle di ricci, con le file di treccine che ci arrivano dalla fronte."""
    parti = [(fondi([guscio(0.016, davanti=41, tempia=26, orecchio=8, dietro=-36, sfuma=20)], 420), 0.6)]
    for lato in (1, -1):
        for passo in range(6):
            quota = passo / 5
            giro = lato * (6 + 172 * quota)
            altezza = 46 - 36 * math.sin(quota * math.pi * 0.62) - 28 * quota ** 3
            inizio = punto_testa(direzione_da_gradi(giro, altezza), 0.004)
            a_meta = direzione_da_gradi(giro + (lato * 84 - giro) * 0.42, altezza + (46 - altezza) * 0.55)
            meta = punto_testa(a_meta, 0.024)
            fine = punto_testa(direzione_da_gradi(lato * 82, 46), 0.03)
            parti.append((nastro([inizio, meta, fine], [0.012, 0.05, 0.04], 0.018, 5), varia(len(parti))))
        verso = Vector((lato * 0.275, 0.03, 0.3))
        girato = Matrix.Translation(verso * 0.87) @ verso.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
        parti.append((sposta(ciambella((0, 0, 0), 0.062, 0.062, 0.022, 16, 7), girato), 0.7))
        centro = Vector((lato * 0.29, 0.03, 0.33))
        parti.append((ellissoide(centro, (0.1, 0.1, 0.1), 12, 8), 0.5))
        for indice in range(13):
            alto = math.degrees(math.asin(1 - 2 * (indice + 0.5) / 13))
            direzione = direzione_da_gradi(indice * 137.5, alto)
            parti.append((ricciolo(centro + direzione * 0.092, direzione, 0.08, (-1) ** indice), varia(indice)))
    return parti


def corti():
    """Corti e in ordine: scalati ai lati, una frangetta di ciocche che va di traverso."""
    parti = [(fondi([guscio(0.024, davanti=44, tempia=27, orecchio=8, dietro=-36, sfuma=26)], 420), 0.62)]
    for lato in (1, -1):
        for fila, (altezza, lungo) in enumerate(((42, 26), (24, 24))):
            for passo in range(5):
                giro = lato * (58 + 27 * passo + 12 * fila)
                tappe = [(giro, altezza + 14, 0.014), (giro + lato * 8, altezza - 2, 0.03),
                         (giro + lato * 13, altezza - lungo, 0.01)]
                parti.append((ciocca(tappe, [0.034, 0.058, 0.004], 0.022, 3, 7), varia(len(parti))))
    # la corona di ciocche dalla cima, e la frangetta
    for passo in range(9):
        giro = 62 + 37 * passo
        tappe = [(giro, 84, 0.034), (giro + 6, 62, 0.046), (giro + 14, 40, 0.02)]
        parti.append((ciocca(tappe, [0.04, 0.074, 0.004], 0.026, 3, 7), varia(len(parti))))
    for passo in range(6):
        giro = 46 - 20 * passo
        tappe = [(giro + 26, 80, 0.04), (giro + 10, 58, 0.056), (giro - 8, 40 - 3 * (passo % 2), 0.024)]
        parti.append((ciocca(tappe, [0.04, 0.07, 0.006], 0.028, 4, 8), varia(len(parti))))
    return parti


def tirati(giri, verso):
    """Ciocche larghe tirate dal bordo dei capelli verso un punto dietro la testa (una coda, una crocchia)."""
    forme = []
    fine = punto_testa(verso, 0.024)
    for giro in giri:
        altezza = base.altezza_attaccatura(giro, 45, 28, 9, -34) + 3
        inizio = punto_testa(direzione_da_gradi(giro, altezza), 0.004)
        in_mezzo = []
        for quota in (0.35, 0.7):
            in_mezzo.append(punto_testa(inizio.normalized().lerp(Vector(verso).normalized(), quota), 0.026))
        largo = 0.05 + 0.012 * abs(math.sin(math.radians(giro)))
        forme.append(nastro([inizio, *in_mezzo, fine], [0.03, largo, largo * 0.8, 0.02], 0.02, 4))
    return forme


GIRI_TIRATI = (0, 24, -24, 48, -48, 74, -74, 102, -102, 130, -130, 156, -156, 180)


def raccolti():
    """Tirati su in una crocchia tonda e un po' spettinata, con due ciocche sfuggite davanti alle orecchie."""
    parti = [(fondi([guscio(0.018, davanti=45, tempia=28, orecchio=9, dietro=-34, sfuma=18)], 420), 0.62)]
    verso = direzione_da_gradi(180, 70)
    for forma in tirati(GIRI_TIRATI, verso):
        parti.append((forma, varia(len(parti))))
    for lato in (1, -1):
        tappe = [(lato * 68, 36, 0.01), (lato * 73, 10, 0.03), (lato * 66, -14, 0.022)]
        parti.append((ciocca(tappe, [0.016, 0.022, 0.003], 0.012, 4, 7), 1.0))
    # la crocchia: una palla, con quattro ciocche che le si arrotolano attorno
    centro = punto_testa(verso, 0.085)
    girato = Matrix.Translation(centro) @ Vector(verso).to_track_quat("Z", "Y").to_matrix().to_4x4()
    parti.append((sposta(ellissoide((0, 0, 0), (0.118, 0.118, 0.092), 16, 10), girato), 0.72))
    parti.append((sposta(ciambella((0, 0, -0.055), 0.085, 0.085, 0.03, 16, 7), girato), 0.6))
    for passo in range(4):
        punti = []
        for tratto_di_giro in range(5):
            angolo = math.radians(90 * passo + 42 * tratto_di_giro)
            alto = -0.05 + 0.034 * tratto_di_giro
            largo = 0.128 * math.sqrt(max(0.05, 1 - (alto / 0.105) ** 2))
            punti.append(girato @ Vector((largo * math.cos(angolo), largo * math.sin(angolo), alto)))
        parti.append((nastro(punti, [0.012, 0.05, 0.056, 0.05, 0.006], 0.022, 3, 7, centro), varia(passo + 30)))
    return parti


def coda():
    """Una coda alta, legata con un elastico: sale, si apre e ricade ondulata dietro la testa."""
    parti = [(fondi([guscio(0.018, davanti=45, tempia=28, orecchio=9, dietro=-34, sfuma=18)], 420), 0.62)]
    verso = direzione_da_gradi(180, 62)
    for forma in tirati(GIRI_TIRATI, verso):
        parti.append((forma, varia(len(parti))))
    nodo = punto_testa(verso, 0.05)
    girato = Matrix.Translation(nodo) @ Vector(verso).to_track_quat("Z", "Y").to_matrix().to_4x4()
    parti.append((sposta(ciambella((0, 0, 0), 0.054, 0.054, 0.024, 14, 7), girato), 0.4))
    for passo in range(8):
        giro = 2 * math.pi * passo / 8
        x = math.cos(giro)
        y = math.sin(giro)
        punti = [nodo + Vector((0.02 * x, 0, 0)), nodo + Vector((0.075 * x, 0.05 + 0.04 * y, 0.13 + 0.035 * y)),
                 nodo + Vector((0.125 * x, 0.2 + 0.06 * y, 0.08 + 0.05 * y)), nodo + Vector((0.13 * x, 0.27 + 0.07 * y, -0.12)),
                 nodo + Vector((0.09 * x + 0.03, 0.24 + 0.06 * y, -0.34)), nodo + Vector((0.03 * x + 0.05, 0.27, -0.52))]
        parti.append((nastro(punti, [0.02, 0.055, 0.074, 0.074, 0.056, 0.004], 0.04, 3, 8, nodo + Vector((0, 0.14, -0.12))),
                      varia(passo + 40)))
    return parti


def caschetto():
    """Un caschetto pieno alla mandibola, con la frangia dritta."""
    parti = [(fondi([guscio(0.04, davanti=30, tempia=4, orecchio=-24, dietro=-44)], 480), 0.58)]
    # le ciocche partono dalla cima e girano sotto, verso il mento
    for passo in range(17):
        giro = 52 + 256 * passo / 16
        fondo = -31 - 5 * math.cos(math.radians(giro))
        tappe = [(giro, 78, 0.03), (giro, 44, 0.055), (giro, 8, 0.066), (giro, fondo + 14, 0.07), (giro, fondo, 0.03)]
        parti.append((ciocca(tappe, [0.024, 0.07, 0.082, 0.08, 0.03], 0.026, 3, 8), varia(passo)))
    for passo in range(7):
        giro = -39 + 13 * passo
        tappe = [(giro * 0.5, 82, 0.034), (giro * 0.95, 56, 0.056), (giro, 23 - 2 * (passo % 2), 0.034)]
        parti.append((ciocca(tappe, [0.024, 0.05, 0.03], 0.024, 4, 8), varia(passo + 20)))
    return parti


def treccina(punti, grosso, nodi):
    """Una treccia: un cordone che si stringe e si allarga a ogni nodo, andando un po' a zig zag."""
    linea = base.curva_morbida(punti, 8)
    fianchi = []
    raggi = []
    for passo in range(nodi * 2 + 1):
        posto = passo / (nodi * 2) * (len(linea) - 1)
        prima = Vector(linea[int(posto)])
        dopo = Vector(linea[min(int(posto) + 1, len(linea) - 1)])
        centro = prima.lerp(dopo, posto - int(posto))
        spostato = centro.cross(Vector((0, 0, 1))).normalized() * grosso * 0.2 * math.sin(passo * math.pi / 2)
        fianchi.append(centro + spostato)
        raggi.append(grosso * (1.0 if passo % 2 == 1 else 0.68) * (1 - 0.25 * passo / (nodi * 2)))
    return tubo(fianchi, raggi, 5, 1)


def treccine():
    """Lunghe treccine con la riga in mezzo, portate dietro le spalle, con una perlina in fondo."""
    parti = [(fondi([guscio(0.018, davanti=43, tempia=26, orecchio=4, dietro=-38, sfuma=10)], 420), 0.6)]
    for lato in (1, -1):
        for passo in range(8):
            quota = passo / 7
            giro = lato * (38 + 136 * quota)
            fianco = punto_testa(direzione_da_gradi(giro, -14), 0.045)
            dietro = max(fianco.y, 0.15)
            if passo == 0:
                dietro = fianco.y            # la prima scende davanti e incornicia il viso
            fondo = -0.4 - 0.05 * (passo % 2)
            punti = [tuple(punto_testa(direzione_da_gradi(lato * (10 + 160 * quota), 76 - 10 * math.sin(quota * math.pi)), 0.024)),
                     tuple(punto_testa(direzione_da_gradi(giro, 42), 0.036)),
                     tuple(punto_testa(direzione_da_gradi(giro, 6), 0.045)),
                     (fianco.x * 0.97, (fianco.y + dietro) / 2, -0.2), (fianco.x * 0.84, dietro + 0.02, fondo)]
            parti.append((treccina(punti, 0.048, 10), varia(passo + 9)))
    return parti


def afro():
    """Una nuvola tonda: tanti ricci fusi insieme, i solchi li fanno le ombre dipinte."""
    forme = [guscio(0.1, davanti=41, tempia=26, orecchio=9, dietro=-28, sfuma=26)]
    for indice in range(130):
        altezza = math.degrees(math.asin(1 - 1.6 * (indice + 0.5) / 130))
        giro = (indice * 137.5) % 360 - 180
        dal_bordo = altezza - base.altezza_attaccatura(giro, 41, 27, 10, -28)
        if dal_bordo < 0:
            continue
        pieno = min(1, dal_bordo / 30)
        centro = punto_testa(direzione_da_gradi(giro, altezza), 0.03 + 0.088 * pieno)
        grande = 0.056 + 0.014 * abs(math.sin(indice * 2.3))
        forme.append(ellissoide(centro, (grande, grande, grande), 12, 8))
    return [(fondi(forme, 3000, 0.012, 1), 1.0)]


def velo():
    """Hijab: la stoffa fa le pieghe attorno al viso, si incrocia sotto il mento e scende su una spalla."""
    sotto = ellissoide((0, 0.01, -0.33), (0.215, 0.225, 0.13), 24, 14)
    parti = [(fondi([guscio(0.046, foro=47), sotto], 900, lisciate=8), 1.0)]
    # le pieghe partono da sotto il mento e risalgono attorno al viso
    asse = Vector((0, -1, -0.12)).normalized()
    fianco = Vector((1, 0, 0))
    alto = asse.cross(fianco)    # verso il mento: le punte delle pieghe finiscono lì, sotto il lembo
    for apre, fuori, grosso in ((48, 0.05, 0.026), (59, 0.056, 0.028), (72, 0.052, 0.024)):
        largo = math.radians(apre)
        punti = []
        for passo in range(13):
            angolo = math.radians(-168 + 28 * passo)
            attorno = fianco * math.sin(angolo) - alto * math.cos(angolo)
            punti.append(punto_testa(asse * math.cos(largo) + attorno * math.sin(largo), fuori))
        parti.append((nastro(punti, [0.01] + [grosso] * 11 + [0.01], 0.017, 2), 1.0))
    # il lembo davanti, con le sue pieghe
    for sopra, in_giu in ((0.0, 0.0), (0.045, -0.03), (0.088, -0.062)):
        punti = [(-0.215, -0.09, -0.2 - sopra), (-0.12, -0.235, -0.31 - sopra), (0.05, -0.262, -0.38 - sopra * 0.8),
                 (0.17, -0.2, -0.45 + in_giu * 0.4), (0.215, -0.12, -0.55 + in_giu)]
        parti.append((nastro(punti, [0.02, 0.05, 0.055, 0.052, 0.03], 0.03, 4, 8, (0, 0, -0.4)), 1.0))
    return parti


CHIOME = {"corti": corti, "ciuffo": ciuffo, "ricci": ricci, "afro": afro, "rasati": rasati, "treccine": treccine,
          "codini": codini, "raccolti": raccolti, "coda": coda, "caschetto": caschetto, "lunghi": lunghi, "velo": velo}


def crea_chioma(nome):
    """I capelli, con dentro la versione "cappello" (nel sito vale da 0 a 1): schiacciati contro la testa."""
    forme = []
    luci = []
    parti = CHIOME[nome]()
    for forma, luce in parti:
        forme.append((forma, "capelli"))
        luci.extend([luce] * len(forma[0]))
    oggetto = pezzo("capelli", forme)
    colori = colori_di(oggetto)
    for indice, luce in enumerate(luci):
        colori.data[indice].color = (luce, luce, luce, 1)
    testa = pezzo("testa_sotto", [(base.forma_testa(32, 20), "pelle")])
    dipingi_ombre(oggetto, 0.07, 0.85, (0.3, 0.27, 0.3), testa)
    togli_nascoste(oggetto, testa, len(parti[0][0][1]))
    bpy.data.objects.remove(testa)
    schiacciati = []
    for vertice in oggetto.data.vertices:
        schiacciati.append(base.sotto_il_cappello(vertice.co))
    aggiungi_chiave(oggetto, "cappello", schiacciati)


# ------------------------------------------------------------------ vestiti
# Ogni vestito ridà i pezzi per osso: {"busto": [(forma, colore)...], "braccio": ..., "avambraccio": ..., "gamba": ...,
# "stinco": ...}. Braccia e gambe sono uguali dalle due parti: il sito le usa due volte.

def torso(colore):
    """Il corpo della maglia. Tutte hanno questa sagoma: sciarpe, camici e zaini ci stanno sopra."""
    return tornio(PROFILO_TORACE, 32, 1, 2.3, 0.84), colore


def girocollo(colore, grosso=0.03, alto=0.482):
    return ciambella((0, 0.008, alto), 0.142, 0.128, grosso, 26, 8, inclina=0.03), colore


def orlo(colore, z=0.012, grosso=0.03):
    return ciambella((0, 0, z), 0.206, 0.17, grosso, 26, 7, alto=1.2), colore


def tratto(lungo, inizio, fine, grosso_inizio, grosso_fine, colore):
    """Un tubo di stoffa, o di pelle, lungo un osso che va in giù. Inizio e fine vanno da 0 a 1."""
    punti = [(0, 0, -lungo * inizio), (0, 0, -lungo * (inizio + fine) / 2), (0, 0, -lungo * fine)]
    return tubo(punti, [grosso_inizio, (grosso_inizio + grosso_fine) / 2, grosso_fine], 14, 2), colore


def polsino(lungo, quota, raggio, grosso, colore, alto=1.2):
    return ciambella((0, 0, -lungo * quota), raggio, raggio, grosso, 16, 7, alto=alto), colore


def manica_lunga(colore, bordo):
    """Le due punte tonde si toccano al gomito: piegandolo non si vede lo stacco."""
    sotto = [tratto(ULNA, 0, 0.86, GROSSO_GOMITO, GROSSO_POLSO, colore), polsino(ULNA, 0.96, 0.037, 0.021, bordo)]
    return {"braccio": [tratto(OMERO, 0, 1, GROSSO_SPALLA, GROSSO_GOMITO, colore)], "avambraccio": sotto}


def manica_corta(colore, bordo):
    """Fino a poco sopra il gomito, più larga del braccio che ci sta dentro."""
    sopra = [tratto(OMERO, 0.4, 1, 0.06, 0.055, "pelle"), tratto(OMERO, 0, 0.42, GROSSO_SPALLA, 0.078, colore)]
    sopra.append(polsino(OMERO, 0.72, 0.069, 0.0115, bordo, 1.5))
    return {"braccio": sopra, "avambraccio": [tratto(ULNA, 0, 1, 0.055, 0.044, "pelle")]}


def pantaloni_lunghi(risvolto, largo=0.078):
    sotto = [tratto(STINCO, 0, 0.72, 0.088, largo, "pantaloni"), polsino(STINCO, 0.93, largo - 0.012, 0.021, risvolto, 1.3)]
    return {"gamba": [tratto(COSCIA, 0, 1, 0.102, 0.088, "pantaloni")], "stinco": sotto}


def bottone(giro, z, fuori, colore, grande=0.013):
    return ellissoide(punto_torace(giro, z, fuori), (grande, 0.008, grande), 10, 6), colore


def toppa(da, a, sopra, sotto, fuori, spesso, colore, colonne=7, righe=4):
    """Un pezzo di stoffa cucito sul davanti, tra due angoli e due altezze: segue la pancia."""
    griglia = []
    for numero in range(righe):
        z = sopra + (sotto - sopra) * numero / (righe - 1)
        fila = []
        for colonna in range(colonne):
            fila.append(punto_torace(da + (a - da) * colonna / (colonne - 1), z, fuori))
        griglia.append(fila)
    return foglio(griglia, spesso), colore


def felpa():
    """La felpa con il cappuccio: tasca davanti, cordini ed elastico in fondo."""
    cappuccio = fondi([ciambella((0, 0.02, 0.475), 0.17, 0.15, 0.058, 32, 12, inclina=0.035),
                       ellissoide((0, 0.17, 0.4), (0.165, 0.08, 0.125), 20, 14)], 480, lisciate=8)
    busto = [torso("maglia"), (cappuccio, "maglia"), orlo("bordi", 0.012, 0.034)]
    busto.append((scatola_morbida((0, -0.176, 0.12), (0.13, 0.034, 0.062), 0.75, 2), "maglia"))
    for lato in (1, -1):
        punti = [(lato * 0.05, -0.178, 0.44), (lato * 0.056, -0.202, 0.38), (lato * 0.054, -0.206, 0.32)]
        busto.append((tubo(punti, [0.01, 0.01, 0.013], 6, 1), "bordi"))
    return {"busto": busto, **manica_lunga("maniche", "bordi"), **pantaloni_lunghi("pantaloni")}


def bretella(lato):
    """Dalla pettorina, sopra la spalla, fino a dietro."""
    punti = [punto_torace(lato * 27, 0.33, 0.017), punto_torace(lato * 27, 0.41, 0.02), (lato * 0.098, -0.09, 0.515),
             (lato * 0.098, 0.01, 0.532), (lato * 0.09, 0.11, 0.5), punto_torace(180 - lato * 24, 0.38, 0.014),
             punto_torace(180 - lato * 16, 0.24, 0.013)]
    return nastro(punti, [0.024] * 7, 0.011, 3, 8, (0, 0, 0.2))


def salopette():
    """Maglietta a righe sotto, salopette sopra: pettorina con la tasca, bretelle e bottoni."""
    busto = [torso("maglia"), girocollo("bordi", 0.024)]
    for z in (0.44, 0.385, 0.33, 0.275):
        busto.append((fascia_torace(z + 0.011, z - 0.011, 0.0035), "bordi"))
    pancia = [(0, 0.21)]
    for z in (0.21, 0.15, 0.09, 0.05, 0.015):
        pancia.append((-punto_torace(0, z, 0)[1] / 0.84 + 0.013, z))
    pancia.extend([(0.205, -0.02), (0.17, -0.052), (0.1, -0.072), (0, -0.078)])    # tondo sotto
    busto.append((tornio(pancia, 32, 1, 2.3, 0.84), "pantaloni"))
    busto.append((fascia_torace(0.222, 0.196, 0.019), "pantaloni"))
    busto.append(toppa(-40, 40, 0.375, 0.2, 0.013, 0.02, "pantaloni", 9, 5))
    busto.append(toppa(-21, 21, 0.318, 0.238, 0.028, 0.014, "pantaloni"))
    cucitura = [punto_torace(-21, 0.316, 0.036), punto_torace(0, 0.316, 0.038), punto_torace(21, 0.316, 0.036)]
    busto.append((tubo(cucitura, [0.0065] * 3, 6, 3), "bordi"))
    for lato in (1, -1):
        busto.append((bretella(lato), "pantaloni"))
        busto.append(bottone(lato * 28, 0.35, 0.034, "metallo", 0.017))
        busto.append(bottone(lato * 66, 0.18, 0.026, "metallo", 0.012))
    return {"busto": busto, **manica_corta("maglia", "bordi"), **pantaloni_lunghi("bordi", 0.082)}


def lettera_b(giro, z):
    """Una B di feltro sul petto, dalla parte del cuore."""
    posto = Matrix.Translation(punto_torace(giro, z, 0.007)) @ Matrix.Rotation(math.radians(giro * 0.86), 4, "Z")
    posto = posto @ Matrix.Rotation(math.radians(8), 4, "X")
    linee = [[(-0.022, 0, 0.04), (-0.022, 0, 0.0), (-0.022, 0, -0.04)],
             [(-0.022, 0, 0.04), (0.012, 0, 0.038), (0.02, 0, 0.02), (0.01, 0, 0.003), (-0.022, 0, 0.0)],
             [(-0.022, 0, 0.0), (0.014, 0, -0.002), (0.025, 0, -0.02), (0.014, 0, -0.038), (-0.022, 0, -0.04)]]
    forme = []
    for linea in linee:
        forme.append((sposta(tubo(linea, [0.0095] * len(linea), 6, 3), posto), "bordi"))
    return forme


def giacca_college():
    """Corpo di un colore, maniche di un altro, bordi a costine, bottoni e la B di Besidely."""
    busto = [torso("maglia"), girocollo("bordi", 0.034), orlo("maglia", 0.016, 0.036)]
    for z in (0.034, 0.004):
        busto.append((ciambella((0, 0, z), 0.212, 0.176, 0.0325, 26, 6, alto=0.22), "bordi"))
    busto.append(toppa(-5, 5, 0.44, 0.055, 0.004, 0.013, "maglia", 3, 7))    # la chiusura davanti
    for z in (0.405, 0.325, 0.245, 0.165, 0.085):
        busto.append(bottone(0, z, 0.014, "bordi", 0.0145))
    for lato in (1, -1):
        tasca = [punto_torace(lato * 34, 0.19, 0.004), punto_torace(lato * 42, 0.15, 0.005), punto_torace(lato * 47, 0.1, 0.004)]
        busto.append((tubo(tasca, [0.009, 0.01, 0.009], 6, 2), "bordi"))
    busto.extend(lettera_b(33, 0.33))
    maniche = manica_lunga("maniche", "maglia")
    maniche["avambraccio"].append(polsino(ULNA, 0.96, 0.0395, 0.021, "bordi", 0.35))
    return {"busto": busto, **maniche, **pantaloni_lunghi("pantaloni", 0.074)}


def camicia_aperta():
    """Una maglietta chiara e sopra una camicia aperta, con il colletto e le maniche arrotolate."""
    busto = [torso("bordi"), girocollo("bordi", 0.022, 0.488)]
    # altezza, metà apertura in gradi, distanza dalla maglietta
    strati = [(0.45, 38, 0.018), (0.4, 31, 0.015), (0.33, 25, 0.013), (0.25, 22, 0.013), (0.17, 21, 0.014),
              (0.09, 22, 0.017), (0.0, 25, 0.034), (-0.05, 28, 0.056)]
    righe = []
    for numero, (z, apre, fuori) in enumerate(strati):
        fila = []
        for passo in range(33):
            giro = apre + (360 - 2 * apre) * passo / 32
            piega = 0.004 * math.sin(math.radians(giro * 9)) * numero / 7
            x, y, _ = punto_torace(giro, max(z, 0.0), fuori + piega)
            fila.append((x, y, z))
        righe.append(fila)
    busto.append((foglio(righe, 0.015), "maglia"))
    for lato in (1, -1):
        colletto = []
        for z, dentro, largo in ((0.5, 58, 88), (0.468, 40, 78), (0.415, 27, 50), (0.375, 26, 30)):
            fila = []
            for giro, fuori in ((dentro, 0.05), ((dentro + largo) / 2, 0.056), (largo, 0.046)):
                x, y, _ = punto_torace(lato * giro, min(z, 0.44), fuori)
                fila.append((x, y, z))
            colletto.append(fila)
        busto.append((foglio(colletto, 0.014), "maglia"))
    busto.append(toppa(30, 58, 0.31, 0.225, 0.024, 0.01, "maglia", 5, 4))
    for z in (0.29, 0.21, 0.13, 0.05):
        busto.append(bottone(-26, z, 0.024, "bordi", 0.0105))
    sotto = [tratto(ULNA, 0.2, 1, 0.055, 0.044, "pelle"), tratto(ULNA, 0, 0.14, GROSSO_GOMITO, 0.066, "maglia")]
    sotto.append(polsino(ULNA, 0.3, 0.052, 0.022, "maglia", 1.5))
    sotto.append(polsino(ULNA, 0.42, 0.049, 0.018, "maglia", 1.0))
    braccio = [tratto(OMERO, 0, 1, GROSSO_SPALLA, GROSSO_GOMITO, "maglia")]
    return {"busto": busto, "braccio": braccio, "avambraccio": sotto, **pantaloni_lunghi("pantaloni", 0.076)}


def riga_manica(lungo, quota, grosso):
    """Una fascia di un altro colore attorno a una manica."""
    profilo = [(0, 0.024), (grosso, 0.024), (grosso + 0.0045, 0.018), (grosso + 0.004, -0.018), (grosso - 0.001, -0.024),
               (0, -0.024)]
    return sposta(tornio(profilo, 16, 1, 2.0), Matrix.Translation((0, 0, -lungo * quota))), "maniche"


def maglione():
    """A righe larghe, di lana grossa, con il collo alto."""
    busto = [torso("maglia"), orlo("maglia", 0.014, 0.036), girocollo("maglia", 0.04, 0.478)]
    busto.append((ciambella((0, 0.004, 0.514), 0.134, 0.124, 0.031, 26, 8, inclina=0.03), "maglia"))
    for z in (0.405, 0.3, 0.195, 0.09):
        busto.append((fascia_torace(z + 0.026, z - 0.026, 0.006), "maniche"))
    maniche = manica_lunga("maglia", "maglia")
    maniche["braccio"].append(riga_manica(OMERO, 0.32, 0.0758))
    maniche["braccio"].append(riga_manica(OMERO, 0.78, 0.0712))
    maniche["avambraccio"].append(riga_manica(ULNA, 0.3, 0.0652))
    maniche["avambraccio"].append(riga_manica(ULNA, 0.68, 0.0603))
    return {"busto": busto, **maniche, **pantaloni_lunghi("bordi", 0.078)}


def maglietta():
    """Maniche corte, orlo diritto e una saetta sul petto."""
    busto = [torso("maglia"), girocollo("bordi", 0.026), orlo("maglia", 0.004, 0.024)]
    davanti = []
    dietro = []
    for x, z in ((0.022, 0.071), (-0.037, -0.007), (0.0, -0.005), (-0.017, -0.069), (0.045, 0.016), (0.007, 0.014)):
        _, y, _ = punto_torace(math.degrees(math.atan2(x, 0.2)), 0.29 + z, 0.012)
        davanti.append((x, y, 0.29 + z))
        dietro.append((x, y + 0.03, 0.29 + z))
    facce = [(0, 1, 2, 5), (2, 3, 4, 5), (11, 8, 7, 6), (11, 10, 9, 8)]
    for indice in range(6):
        dopo = (indice + 1) % 6
        facce.append((indice, indice + 6, dopo + 6, dopo))
    busto.append(((davanti + dietro, facce), "bordi"))
    return {"busto": busto, **manica_corta("maglia", "bordi"), **pantaloni_lunghi("bordi", 0.082)}


# Seduta la gonna è un tubo che segue le cosce: per ogni fila il centro (in avanti, in alto), di quanti gradi guarda
# in avanti invece che in giù, e quanto è larga e alta. Le ginocchia del sito stanno 17 cm avanti e 6 in alto.
TUBO_SEDUTA = [(0.0, 0.045, 0, 0.212, 0.185), (0.02, 0.03, 40, 0.216, 0.165), (0.055, 0.028, 88, 0.216, 0.12),
               (0.1, 0.04, 108, 0.218, 0.108), (0.145, 0.052, 100, 0.222, 0.106), (0.182, 0.05, 78, 0.224, 0.107),
               (0.212, 0.034, 58, 0.224, 0.107), (0.236, 0.012, 46, 0.222, 0.106), (0.254, -0.012, 40, 0.222, 0.106)]


def squadrato(numero):
    """Per seno e coseno: il giro diventa un rettangolo molto tondo, che copre anche i fianchi delle cosce."""
    return math.copysign(abs(numero) ** 0.7, numero)


def forma_gonna(seduta):
    """Una campana a pieghe, dal bacino. Seduta segue le cosce e ricade dalle ginocchia."""
    vertici = []
    righe = len(TUBO_SEDUTA)
    colonne = 40
    for numero in range(righe):
        quota = numero / (righe - 1)
        for colonna in range(colonne):
            a = 2 * math.pi * colonna / colonne
            piega = 0.013 * quota ** 0.6 * (-1) ** colonna
            x = (0.212 + 0.075 * quota + piega) * math.sin(a)
            y = -(0.212 + 0.075 * quota + piega) * 0.86 * math.cos(a)
            z = 0.045 - 0.3 * quota
            if seduta:
                avanti, alto, gira, largo, spesso = TUBO_SEDUTA[numero]
                gira = math.radians(gira)
                piega = piega * 0.55 * max(0, quota - 0.3)     # vicino alla vita, sotto il cardigan, è liscia
                davanti = (spesso + piega) * squadrato(math.cos(a))
                x = (largo + piega) * squadrato(math.sin(a))
                y = -(avanti + davanti * math.cos(gira))
                z = alto + davanti * math.sin(gira)
            vertici.append((x, y, z))
    facce = []
    for numero in range(righe - 1):
        for colonna in range(colonne):
            dopo = (colonna + 1) % colonne
            a = numero * colonne + colonna
            b = numero * colonne + dopo
            facce.append((a, a + colonne, b + colonne, b))
    # chiusa in vita e in fondo
    facce.append(tuple(range(colonne)))
    facce.append(tuple(reversed(range((righe - 1) * colonne, righe * colonne))))
    return vertici, facce


def cardigan_e_gonna():
    """Un cardigan abbottonato e una gonna lunga a pieghe."""
    busto = [torso("maglia"), girocollo("maglia", 0.03), orlo("maglia", 0.05, 0.03)]
    busto.append(toppa(-5.5, 5.5, 0.44, 0.07, 0.005, 0.013, "bordi", 3, 7))
    for z in (0.37, 0.29, 0.21, 0.13):
        busto.append(bottone(0, z, 0.016, "metallo", 0.0125))
    for lato in (1, -1):
        busto.append(toppa(lato * 30, lato * 58, 0.165, 0.09, 0.008, 0.014, "maglia", 5, 3))
    gambe = {"gamba": [tratto(COSCIA, 0, 1, 0.08, 0.07, "calze")], "stinco": [tratto(STINCO, 0, 1, 0.07, 0.056, "calze")]}
    return {"busto": busto, "gonna": [(forma_gonna(False), "pantaloni")], **manica_lunga("maglia", "bordi"), **gambe}


VESTITI = {"felpa": felpa, "salopette": salopette, "giacca_college": giacca_college, "camicia_aperta": camicia_aperta,
           "maglione": maglione, "maglietta": maglietta, "cardigan_e_gonna": cardigan_e_gonna}


def crea_vestito(nome):
    forme = VESTITI[nome]()
    for osso in forme:
        oggetto = pezzo(osso, forme[osso])
        dipingi_ombre(oggetto, 0.055, 0.8, OMBRA_STOFFA)
        if osso == "gonna":
            seduta, _ = forma_gonna(True)
            aggiungi_chiave(oggetto, "seduta", seduta)
        else:
            togli_nascoste(oggetto)
        # la salopette non ha un orlo: pettorina e gambe sono la stessa stoffa
        if osso == "busto" and nome != "salopette":
            siedi(oggetto, orlo_da_seduti)


# ------------------------------------------------------------------ scarpe
# Dalla caviglia: la suola è 6,5 cm più in basso. Vanno bene a tutti e due i piedi.

def suola(largo, davanti, dietro, alta, colore, vita=0.88):
    """La sagoma di un piede, con la vita un po' più stretta."""
    vertici = []
    spicchi = 26
    strati = ((-CAVIGLIA + alta, 0.985), (-CAVIGLIA + alta * 0.55, 1.03), (-CAVIGLIA + 0.002, 1.0), (-CAVIGLIA, 0.93))
    for z, quanto in strati:
        for spicchio in range(spicchi):
            a = 2 * math.pi * spicchio / spicchi
            y = (dietro - davanti) / 2 - (davanti + dietro) / 2 * math.cos(a) * quanto
            stretto = 1 - (1 - vita) * math.exp(-((y - 0.02) / 0.035) ** 2)
            x = largo * math.copysign(abs(math.sin(a)) ** 0.8, math.sin(a)) * quanto * stretto
            vertici.append((x, y, z))
    facce = [tuple(range(spicchi)), tuple(reversed(range(3 * spicchi, 4 * spicchi)))]
    for strato in range(3):
        for spicchio in range(spicchi):
            dopo = (spicchio + 1) % spicchi
            sopra = strato * spicchi
            sotto = sopra + spicchi
            facce.append((sopra + spicchio, sotto + spicchio, sotto + dopo, sopra + dopo))
    return (vertici, facce), colore


def disegno_sotto(largo, davanti, dietro):
    """Le righe in rilievo sotto la suola."""
    forme = []
    for passo in range(6):
        y = -davanti + 0.03 + (davanti + dietro - 0.05) * passo / 5
        forme.append((scatola_morbida((0, y, -CAVIGLIA - 0.001), (largo * 0.72, 0.007, 0.004), 0.3, 1), "suola"))
    return forme


def lacci(posti):
    """Righe di traverso sul collo del piede: [(y, z, metà larghezza)...]."""
    forme = []
    for y, z, largo in posti:
        punti = [(-largo, y, z - 0.008), (0, y - 0.003, z + 0.002), (largo, y, z - 0.008)]
        forme.append((tubo(punti, [0.0062] * 3, 6, 2), "gomma"))
    return forme


def tela():
    """Di tela, alte alla caviglia, con la punta di gomma chiara e una stella di lato."""
    tomaia = fondi([ellissoide((0, -0.055, -0.03), (0.058, 0.078, 0.036), 18, 10),
                    ellissoide((0, 0.02, -0.018), (0.056, 0.056, 0.045), 18, 10),
                    tubo([(0, 0.012, -0.02), (0, 0.012, 0.03)], [0.052, 0.051], 14, 2)], 460, 0.008, 5)
    punta = fondi([ellissoide((0, -0.103, -0.04), (0.05, 0.034, 0.026), 16, 9)], 160, 0.006, 3)
    forme = [(tomaia, "scarpe"), (punta, "gomma"), suola(0.062, 0.14, 0.076, 0.024, "gomma")]
    forme.append((ciambella((0, -0.032, -0.047), 0.0585, 0.1035, 0.0035, 26, 5), "suola"))
    forme.extend(lacci([(-0.078, 0.004, 0.026), (-0.056, 0.014, 0.026), (-0.041, 0.03, 0.025)]))
    for lato in (1, -1):
        posto = Matrix.Translation((lato * 0.054, 0.012, 0.0)) @ Matrix.Rotation(math.radians(90 * lato), 4, "Z")
        forme.append((sposta(stella(0.019, 0.005), posto), "gomma"))
    return forme + disegno_sotto(0.062, 0.14, 0.076)


def corsa():
    """Da corsa: suola alta, striscia di lato e tallone rinforzato."""
    tomaia = fondi([ellissoide((0, -0.062, -0.028), (0.054, 0.08, 0.034), 18, 10),
                    ellissoide((0, 0.026, -0.012), (0.053, 0.053, 0.042), 18, 10)], 460, 0.008, 5)
    forme = [(tomaia, "scarpe"), suola(0.061, 0.148, 0.088, 0.03, "gomma", 0.84)]
    forme.append((ciambella((0, 0.022, 0.018), 0.037, 0.037, 0.015, 16, 7, inclina=0.006), "bordi"))
    forme.append((scatola_morbida((0, 0.068, -0.012), (0.034, 0.012, 0.026), 0.6, 2), "bordi"))
    for lato in (1, -1):
        punti = [(lato * 0.05, 0.03, -0.034), (lato * 0.056, -0.004, -0.02), (lato * 0.05, -0.04, -0.004),
                 (lato * 0.034, -0.052, 0.005)]
        forme.append((nastro(punti, [0.011, 0.012, 0.01, 0.003], 0.006, 3, 6, (0, -0.01, -0.03)), "bordi"))
    forme.extend(lacci([(-0.074, 0.006, 0.025), (-0.054, 0.013, 0.025), (-0.034, 0.02, 0.024)]))
    return forme + disegno_sotto(0.061, 0.148, 0.088)


def stivaletto():
    """Di pelle, con l'elastico ai lati e il tacchetto."""
    tomaia = fondi([ellissoide((0, -0.058, -0.026), (0.056, 0.08, 0.036), 18, 10),
                    ellissoide((0, 0.02, -0.015), (0.055, 0.054, 0.045), 18, 10),
                    tubo([(0, 0.014, -0.01), (0, 0.014, 0.05)], [0.053, 0.055], 14, 2)], 480, 0.008, 5)
    forme = [(tomaia, "scarpe"), suola(0.061, 0.143, 0.079, 0.017, "suola")]
    for lato in (1, -1):
        forme.append((scatola_morbida((lato * 0.0505, 0.014, 0.026), (0.006, 0.021, 0.034), 0.45, 2), "bordi"))
    forme.append((scatola_morbida((0, 0.05, -0.058), (0.047, 0.027, 0.009), 0.4, 1), "suola"))
    return forme


SCARPE = {"tela": tela, "corsa": corsa, "stivaletto": stivaletto}


def crea_scarpa(nome):
    oggetto = pezzo("piede", SCARPE[nome]())
    dipingi_ombre(oggetto, 0.03, 0.8, OMBRA_STOFFA)
    togli_nascoste(oggetto)


# ------------------------------------------------------------------ lo scheletro, con la testa e le mani

def crea_corpo():
    """Quello che hanno tutti. I nomi degli ossi sono gli stessi di prima, così le animazioni restano valide."""
    vuoto = base.aggiungi_alla_scena
    busto = vuoto("busto", None, (0, 0, ANCHE), None)
    vuoto("tronco", None, (0, 0, 0), busto)
    crea_testa(busto)
    destra = None
    for nome, lato in (("sx", 1), ("dx", -1)):
        braccio = vuoto("braccio_" + nome, None, (lato * SPALLA[0], 0, SPALLA[1]), busto)
        avambraccio = vuoto("avambraccio_" + nome, None, (0, 0, -OMERO), braccio)
        mano = vuoto("mano_" + nome, None, (0, 0, -ULNA), avambraccio)
        gamba = vuoto("gamba_" + nome, None, (lato * FIANCO, 0, ANCHE), None)
        stinco = vuoto("stinco_" + nome, None, (0, 0, -COSCIA), gamba)
        vuoto("piede_" + nome, None, (0, 0, -STINCO), stinco)
        if lato > 0:
            sinistra = crea_mano("forma_mano_sx", mano)
        else:
            destra = vuoto("forma_mano_dx", sinistra.data, (0, 0, 0), mano)
    destra.scale = (-1, 1, 1)       # la stessa mano, allo specchio


# ------------------------------------------------------------------ esportazione

def esporta(percorso):
    bpy.ops.export_scene.gltf(filepath=os.path.abspath(percorso), export_format="GLB", export_yup=True,
                              export_animations=False, export_morph=True, export_morph_normal=False,
                              export_cameras=False, export_lights=False, export_vertex_color="ACTIVE",
                              export_all_vertex_colors=False, use_visible=False)
    print(os.path.basename(percorso), os.path.getsize(percorso) // 1024, "KB,", base.conta_triangoli(), "triangoli", flush=True)


def esporta_tutto(cartella, solo):
    os.makedirs(cartella, exist_ok=True)
    if not solo or "persona" in solo:
        ricomincia()
        crea_corpo()
        esporta(os.path.join(cartella, "persona.glb"))
    gruppi = (("occhi_", OCCHI, crea_occhi), ("chioma_", CHIOME, crea_chioma), ("vestito_", VESTITI, crea_vestito),
              ("scarpe_", SCARPE, crea_scarpa), ("sopracciglia_", SOPRACCIGLIA, crea_sopracciglia_da_sole),
              ("naso_", NASI, crea_naso), ("bocca_", BOCCHE, crea_bocca), ("barba_", BARBE, crea_barba))
    for inizio, voci, crea in gruppi:
        for voce in voci:
            nome = inizio + voce
            if solo and nome not in solo:
                continue
            ricomincia()
            crea(voce)
            esporta(os.path.join(cartella, nome + ".glb"))


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] != "--glb":
        print("Uso: python crea_persone.py --glb CARTELLA [nome ...]")
    else:
        esporta_tutto(sys.argv[2], sys.argv[3:])

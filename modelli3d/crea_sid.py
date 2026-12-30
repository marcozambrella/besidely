"""Sid acceso: una fiamma con il viso dentro una goccia chiara. Fa mascotte_allegro.glb e mascotte_sgargiante.glb, e le
stesse due negli stili che si sbloccano: mascotte_allegro_strati.glb, mascotte_allegro_selvaggio.glb...

python crea_sid.py CARTELLA      poi comprimi.sh CARTELLA web/public/modelli -vp 16 -kv -vtf (tiene la uv, che sembra inutile)
Sid spento (mascotte_assonnato) resta in crea_modelli.py.

Corpo, testa e goccia sono una pelle sola, mossa da ossa: così non ci sono giunture. Le ossa hanno i nomi dei pezzi di
tutti gli altri (busto, testa, braccio_sx, mano_sx...) e ferme sono dritte: le animazioni sono le stesse.
La sfumatura non è un colore: ogni punto sa solo quanto è in alto (v della uv). I due colori li mette il sito.
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

import crea_modelli as base

# Il disegno della testa, in pixel: cerchio con centro e raggio qui sotto, e la fiamma che gli sale sopra
CENTRO_X, CENTRO_Y, RAGGIO = 1051, 401, 196
FIAMMA = [(1050, 597), (1005, 592), (955, 575), (905, 538), (868, 485), (854, 425), (862, 372), (886, 325), (915, 288),
          (932, 255), (948, 243), (964, 255), (970, 285), (985, 314), (1002, 306), (1007, 270), (998, 225), (994, 180),
          (1006, 132), (1038, 94), (1056, 110), (1066, 150), (1108, 200), (1172, 253), (1224, 328), (1249, 410),
          (1232, 490), (1182, 555), (1112, 590)]
GOCCIA = [(1055, 581), (1000, 566), (961, 530), (949, 488), (962, 444), (1000, 404), (1036, 370), (1050, 332), (1058, 303),
          (1078, 309), (1098, 336), (1132, 380), (1157, 430), (1164, 482), (1151, 532), (1111, 570)]

# Gli stili che si sbloccano con la streak: stesso corpo e stesso viso, cambia la testa.
# "strati": la testa è la fiamma più scura e davanti ha due veli in rilievo, sempre più chiari, come la goccia
TESTA_STRATI = [(1050, 598), (1004, 593), (952, 576), (902, 538), (866, 484), (850, 424), (850, 366), (846, 312),
          (832, 258), (838, 212), (860, 192),
                (884, 214), (908, 258), (938, 286), (966, 272), (980, 224), (982, 170), (996, 112), (1032, 58),
          (1054, 72), (1066, 122),
                (1100, 176), (1144, 226), (1176, 268), (1204, 282), (1222, 258), (1236, 220), (1256, 236),
          (1264, 290), (1266, 354), (1258, 424),
                (1236, 494), (1186, 556), (1114, 591)]
VELO_LARGO = [(1052, 592), (1002, 584), (950, 562), (908, 522), (882, 470), (878, 414), (890, 362), (898, 320),
          (902, 282), (922, 278), (944, 306), (972, 326),
              (996, 310), (1008, 264), (1012, 214), (1028, 162), (1050, 148), (1068, 176), (1088, 222), (1126, 270),
          (1160, 306), (1184, 318), (1202, 298), (1214, 276),
              (1226, 318), (1232, 376), (1230, 432), (1212, 490), (1170, 548), (1112, 584)]
VELO_STRETTO = [(1054, 588), (1000, 577), (952, 550), (920, 508), (912, 462), (922, 414), (944, 368), (956, 326),
          (964, 316), (980, 344), (1006, 362), (1026, 330), (1034, 284),
                (1046, 240), (1064, 236), (1080, 272), (1104, 314), (1146, 356), (1182, 400), (1200, 452),
          (1194, 506), (1162, 552), (1110, 578)]
# "selvaggio": tante lingue. Ognuna è tonda fuori e scavata dentro, con la punta verso il centro: in fuori sembrano orecchie
LINGUE = [(1050, 598), (1000, 592), (945, 572), (892, 534), (854, 484), (836, 428), (830, 374), (836, 322),
          (856, 276), (876, 254), (886, 280),
          (892, 322), (908, 342), (916, 318), (906, 272), (900, 222), (912, 172), (940, 128), (954, 152), (954, 206),
          (968, 262), (986, 286), (1000, 262), (1000, 212), (990, 160), (1000, 106), (1030, 50), (1058, 8),
          (1068, 44), (1068, 98),
          (1088, 150), (1112, 200), (1128, 236), (1144, 230), (1150, 190), (1142, 142), (1152, 100), (1174, 126),
          (1196, 178), (1212, 236), (1218, 288), (1230, 300),
          (1238, 264), (1236, 226), (1256, 246), (1272, 304), (1276, 370), (1266, 436), (1240, 500), (1190, 557),
          (1116, 591)]
# quelle dietro, dalla nuca in su, contando dal centro della testa (raggio 1): punti e grossezze di ognuna
DIETRO = [([(-0.32, 0.36, 0.15), (-0.42, 0.54, 0.55), (-0.38, 0.52, 0.92),
          (-0.43, 0.42, 1.26)], [0.44, 0.33, 0.2, 0.03]),
          ([(0.34, 0.36, 0.2), (0.45, 0.52, 0.62), (0.4, 0.5, 1.02), (0.46, 0.4, 1.42)], [0.44, 0.33, 0.2, 0.03]),
          ([(0.0, 0.42, -0.05), (0.05, 0.68, 0.35), (-0.03, 0.68, 0.76), (0.05, 0.56, 1.12)], [0.48, 0.35, 0.21, 0.03])]
STILI = ["", "strati", "selvaggio"]

# Metri. anche: altezza da terra. busto: palle (altezza, raggio) dal basso. spalla: dove gira il braccio, dalle anche.
# apre: quanto il braccio fermo sta in fuori, a metà e al polso, per non entrare nei fianchi. alta: quanto si allunga
# la punta della fiamma. cima: dove finisce la sfumatura
STATI = {
    "allegro": {"anche": 0.25, "busto": [(0.135, 0.196), (0.215, 0.166)], "spalla": (0.145, 0.262), "apre": (0.05, 0.075),
                "braccio": (0.056, 0.052, 0.046, 0.041), "mano": 0.92, "testa": 0.4, "alta": 1.0, "cima": 1.55},
    "sgargiante": {"anche": 0.285, "busto": [(0.115, 0.17), (0.225, 0.186)], "spalla": (0.178, 0.272), "apre": (0.045, 0.062),
                   "braccio": (0.067, 0.061, 0.054, 0.047), "mano": 1.0, "testa": 0.41, "alta": 1.2, "cima": 1.76},
}
COLLO = 0.36           # dalle anche al perno della testa
SCHIACCIATO = 0.84     # quanto il busto è profondo rispetto a quanto è largo
BRACCIO = 0.235        # dalla spalla al polso
META = 48              # gradi: il braccio si modella alzato a metà, così si piega poco sia scendendo sia salendo
TRIANGOLI = {"corpo": 3600, "fiamma": 4200, "goccia": 1100, "velo": 1500}
PASSO = 0.004          # la griglia su cui si misura il disegno


# ---------- La testa: dal disegno al volume ----------

def contorno(disegno, raggio, alta, grande=1.0, su=0.0):
    """Da pixel a metri dal centro del cerchio, con la curva morbida. Sopra il centro si allunga di `alta` volte."""
    punti = []
    for px, py in disegno:
        x = (px - CENTRO_X) / RAGGIO * raggio * grande
        z = (CENTRO_Y - py) / RAGGIO * raggio * grande + su * raggio
        if z > 0.1:
            z = 0.1 + (z - 0.1) * alta
        punti.append(np.array((x, z)))
    linea = []
    for indice in range(len(punti)):
        a = punti[indice - 1]
        b = punti[indice]
        c = punti[(indice + 1) % len(punti)]
        d = punti[(indice + 2) % len(punti)]
        for passo in range(12):
            t = passo / 12
            linea.append(((1 - t) ** 3 * a + (3 * t ** 3 - 6 * t ** 2 + 4) * b
                          + (-3 * t ** 3 + 3 * t ** 2 + 3 * t + 1) * c + t ** 3 * d) / 6)
    return np.array(linea)


def lontano_dal_bordo(linea):
    """Una griglia attorno al contorno e, per ogni punto, i metri dal bordo: positivi dentro, negativi fuori."""
    xs = np.arange(linea[:, 0].min() - 0.02, linea[:, 0].max() + 0.02, PASSO)
    zs = np.arange(linea[:, 1].min() - 0.02, linea[:, 1].max() + 0.02, PASSO)
    x, z = np.meshgrid(xs, zs, indexing="ij")
    dentro = np.zeros(x.shape, bool)
    lontano = np.full(x.shape, 9.0)
    for indice in range(len(linea)):
        x1, z1 = linea[indice]
        x2, z2 = linea[(indice + 1) % len(linea)]
        if z1 != z2:
            taglia = (z1 > z) != (z2 > z)
            dentro ^= taglia & (x < (x2 - x1) * (z - z1) / (z2 - z1) + x1)
        lontano = np.minimum(lontano, np.hypot(x - x1, z - z1))
    return x, z, np.where(dentro, lontano, -lontano)


def gonfia(linea, triangoli):
    """Riempie il contorno di palle, ognuna grande quanto c'è posto, e le fonde. Salendo piega un po' all'indietro."""
    x, z, bordo = lontano_dal_bordo(linea)
    scoperto = bordo > PASSO
    forme = []
    for indice in np.argsort(-bordo, axis=None):
        i, j = np.unravel_index(indice, bordo.shape)
        raggio = bordo[i, j]
        if raggio < 0.012:
            break
        if scoperto[i, j]:
            indietro = 0.16 * max(0.0, z[i, j] - 0.05) ** 1.4
            forme.append(base.ellissoide((x[i, j], indietro, z[i, j]), (raggio, raggio * 0.9, raggio), 24, 16))
            scoperto &= np.hypot(x - x[i, j], z - z[i, j]) > max(raggio * 0.15, 0.008)      # più rade lascerebbero delle onde
    return base.fondi(forme, triangoli, 0.008, 26)


def appoggia_goccia(massa, linea, triangoli):
    """La goccia segue la massa della testa, in rilievo e con l'orlo tondo."""
    x, z, bordo = lontano_dal_bordo(linea)
    albero = BVHTree.FromPolygons(massa[0], massa[1])
    numeri = np.full(x.shape, -1)
    sopra = []
    sotto = []
    for i, j in np.argwhere(bordo > 0):
        punto, _, _, _ = albero.ray_cast(Vector((x[i, j], -2, z[i, j])), Vector((0, 1, 0)))
        if punto is not None:
            numeri[i, j] = len(sopra)
            salita = 1 - min(bordo[i, j] / 0.03, 1)
            sopra.append((x[i, j], punto.y - 0.028 * math.sqrt(1 - salita * salita), z[i, j]))
            sotto.append((x[i, j], punto.y + 0.03, z[i, j]))
    facce = []
    orlo = set()
    for i in range(x.shape[0] - 1):
        for j in range(x.shape[1] - 1):
            quadro = [int(numeri[i, j]), int(numeri[i + 1, j]), int(numeri[i + 1, j + 1]), int(numeri[i, j + 1])]
            if min(quadro) < 0:
                continue
            facce.append(quadro)
            facce.append([quadro[3] + len(sopra), quadro[2] + len(sopra), quadro[1] + len(sopra), quadro[0] + len(sopra)])
            for angolo in range(4):
                lato = (quadro[angolo], quadro[(angolo + 1) % 4])
                if (lato[1], lato[0]) in orlo:
                    orlo.remove((lato[1], lato[0]))
                else:
                    orlo.add(lato)
    for a, b in orlo:
        facce.append([b, a, a + len(sopra), b + len(sopra)])
    return base.fondi([(sopra + sotto, facce)], triangoli, 0.005, 10)


def testa_con_veli(raggio, alta):
    """La testa a strati: la sua forma, i due veli, e tutto insieme per appoggiarci la goccia e il viso."""
    testa = gonfia(contorno(TESTA_STRATI, raggio, alta), TRIANGOLI["fiamma"])
    vertici = list(testa[0])
    facce = list(testa[1])
    veli = []
    for disegno in (VELO_LARGO, VELO_STRETTO):
        velo = appoggia_goccia((vertici, facce), contorno(disegno, raggio, 1 + (alta - 1) * 0.8), TRIANGOLI["velo"])
        prima = len(vertici)
        vertici = vertici + list(velo[0])
        for faccia in velo[1]:
            facce.append([numero + prima for numero in faccia])
        veli.append(velo)
    return testa, veli, (vertici, facce)


def testa_selvaggia(raggio, alta):
    davanti = gonfia(contorno(LINGUE, raggio, alta), 9000)
    forme = [(davanti[0], davanti[1])]
    for punti, grossi in DIETRO:
        linea = []
        for x, y, z in punti:
            if z > 0.3:
                z = z * alta
            linea.append((x * raggio, y * raggio, z * raggio))
        spessi = []
        for grosso in grossi:
            spessi.append(grosso * raggio)
        forme.append(base.tubo(linea, spessi, 20, 6))
    return base.fondi(forme, 5200, 0.009, 14)


# ---------- Il corpo: una distanza sola, senza giunture ----------

def palle(punti, centri, raggi):
    """Quanto dista ogni punto dalla superficie di una fila di palle. Negativo: è dentro."""
    vicino = np.full(len(punti), 9.0)
    for centro, raggio in zip(centri, raggi):
        vicino = np.minimum(vicino, np.linalg.norm(punti - centro, axis=1) - raggio)
    return vicino


def unione_morbida(una, altra, quanto):
    """La più vicina delle due distanze, con un raccordo largo `quanto` dove le forme si toccano."""
    vicine = np.maximum(quanto - np.abs(una - altra), 0) / quanto
    return np.minimum(una, altra) - vicine ** 3 * quanto / 6


def fila(punti, raggi, quante=40):
    """Tante palle lungo una curva che passa per i punti."""
    passi = quante // (len(punti) - 1)
    colonna = []
    for raggio in raggi:
        colonna.append((raggio, 0))
    return np.array(base.curva_morbida(punti, passi)), np.array(base.curva_morbida(colonna, passi))[:, 0]


def gradino(quanto):
    """Da 0 a 1 senza spigoli."""
    dentro = np.clip(quanto, 0, 1)
    return dentro * dentro * (3 - 2 * dentro)


def a_sinistra(punti):
    """Sid è uguale dalle due parti: si misura tutto a sinistra."""
    specchiati = punti.copy()
    specchiati[:, 0] = np.abs(specchiati[:, 0])
    return specchiati


class Corpo:
    """Busto, braccia, mani e gambe di uno stato. Le misure partono dalle anche."""

    def __init__(self, misure):
        self.anche = misure["anche"]
        self.spalla = np.array([misure["spalla"][0], 0, misure["spalla"][1]])
        altezze = []
        raggi = []
        for altezza, raggio in misure["busto"]:
            altezze.append((0, 0, altezza))
            raggi.append(raggio)
        self.busto = fila(altezze, raggi)

        # il braccio fermo, contando dalla spalla: scende, si apre appena e viene un po' in avanti
        meta, fine = misure["apre"]
        linea = [(0, 0, 0), (meta * 0.62, 0, -BRACCIO * 0.33), (meta, -0.006, -BRACCIO * 0.66), (fine, -0.02, -BRACCIO)]
        self.braccio = fila(linea, misure["braccio"])
        self.polso = Vector(linea[3])
        self.in_giu = (Vector(linea[3]) - Vector(linea[2])).normalized()
        # la mano è una muffola: larga verso il pollice, più sottile nell'altro verso
        grande = misure["mano"]
        pollice = Vector((-0.2, -0.98, 0)).normalized()
        attacco = self.polso + self.in_giu * 0.022 * grande + pollice * 0.022 * grande
        punta = self.polso + self.in_giu * 0.05 * grande + pollice * 0.082 * grande
        self.pollice = fila([tuple(attacco), tuple(punta)], [0.036 * grande, 0.025 * grande], 12)
        larga = (pollice - self.in_giu * pollice.dot(self.in_giu)).normalized()
        self.assi_mano = np.array([larga, larga.cross(self.in_giu), self.in_giu])
        self.raggi_mano = np.array([0.058, 0.047, 0.074]) * grande
        self.centro_mano = np.array(self.polso + self.in_giu * 0.056 * grande)
        self.alza = np.array(Matrix.Rotation(math.radians(-META), 3, "Y"))

        fondo = 0.075 - self.anche
        self.gamba = fila([(0.088, 0, 0), (0.096, 0, fondo / 2), (0.099, 0, fondo)], [0.081, 0.073, 0.062])

    def dal_braccio(self, punti):
        """Gli stessi punti, come se il braccio fosse abbassato e la spalla fosse il centro."""
        return (a_sinistra(punti) - self.spalla) @ self.alza

    def distanza_busto(self, punti):
        return palle(punti / [1, SCHIACCIATO, 1], *self.busto)

    def distanza_gamba(self, punti):
        return palle(a_sinistra(punti), *self.gamba)

    def distanza_braccio(self, punti):
        fermi = self.dal_braccio(punti)
        dentro = (fermi - self.centro_mano) @ self.assi_mano.T / self.raggi_mano
        lungo = np.linalg.norm(dentro, axis=1)
        palmo = lungo * (lungo - 1) / np.maximum(np.linalg.norm(dentro / self.raggi_mano, axis=1), 1e-6)
        mano = unione_morbida(palmo, palle(fermi, *self.pollice), 0.04)
        return unione_morbida(palle(fermi, *self.braccio), mano, 0.075)

    def distanza(self, punti):
        tronco = unione_morbida(self.distanza_busto(punti), self.distanza_gamba(punti), 0.07)
        return unione_morbida(tronco, self.distanza_braccio(punti), 0.085)

    def pendenza(self, punti):
        """In che verso la distanza cresce: sulla superficie è la normale."""
        parti = []
        for asse in range(3):
            salto = np.zeros(3)
            salto[asse] = 0.0015
            parti.append((self.distanza(punti + salto) - self.distanza(punti - salto)) / 0.003)
        return np.stack(parti, axis=1)

    def sulla_superficie(self, punti):
        for _ in range(9):
            pendenza = self.pendenza(punti)
            quanta = np.maximum((pendenza ** 2).sum(axis=1), 0.2)
            passo = np.clip(self.distanza(punti) / quanta, -0.02, 0.02)
            punti = punti - pendenza * passo[:, None]
        return punti

    def segue(self, punti):
        """Da 0 a 1, quanto ogni punto segue il braccio, quanto di quello segue la mano, e quanto segue la gamba."""
        busto = self.distanza_busto(punti)
        braccio = gradino((busto - self.distanza_braccio(punti) + 0.09) / 0.16)
        lungo = (self.dal_braccio(punti) - np.array(self.polso)) @ np.array(self.in_giu)
        mano = gradino((lungo + 0.15) / 0.17) * braccio
        gamba = gradino((busto - self.distanza_gamba(punti) + 0.04) / 0.08) * (1 - braccio)
        return braccio, mano, gamba

    def maglia(self, triangoli):
        """Prima una massa grossolana, poi ogni vertice scivola sulla superficie vera."""
        forme = []
        for centro, raggio in zip(self.busto[0][::13], self.busto[1][::13]):
            forme.append(base.ellissoide(centro, (raggio, raggio * SCHIACCIATO, raggio), 24, 14))
        messi = self.braccio[0][::13] @ self.alza.T + self.spalla
        mano = self.centro_mano @ self.alza.T + self.spalla
        pollice = self.pollice[0][-1] @ self.alza.T + self.spalla
        for lato in (1, -1):
            verso = np.array([lato, 1, 1])
            forme.append(base.tubo(list(messi * verso) + [mano * verso], list(self.braccio[1][::13] * 0.95) + [0.046], 18, 2))
            forme.append(base.tubo([mano * verso, pollice * verso], [0.034, 0.024], 12, 2))
            forme.append(base.tubo(list(self.gamba[0][::13] * verso), list(self.gamba[1][::13]), 18, 2))
        vertici, facce, _ = base.fondi(forme, 60000, 0.008, 4)
        vertici, facce = self.alleggerisci(self.sulla_superficie(np.array(vertici)), facce, triangoli)
        vertici = self.sulla_superficie(np.array(vertici))
        normali = self.pendenza(vertici)
        return vertici, facce, normali / np.linalg.norm(normali, axis=1)[:, None]

    def alleggerisci(self, vertici, facce, triangoli):
        """Toglie triangoli, ma meno dove la pelle si piega e nelle mani: lì si vedrebbero gli spigoli."""
        maglia = bpy.data.meshes.new("pesante")
        maglia.from_pydata([tuple(v) for v in vertici], [], facce)
        oggetto = base.aggiungi_alla_scena("pesante", maglia, (0, 0, 0), None)
        braccio, mano, gamba = self.segue(vertici)
        tieni = np.maximum(np.maximum(4 * braccio * (1 - braccio), 4 * gamba * (1 - gamba)), mano)
        gruppo = oggetto.vertex_groups.new(name="togli")
        for indice in range(len(vertici)):
            gruppo.add([indice], float(1 - 0.6 * tieni[indice]), "REPLACE")
        quanti = 0
        for faccia in maglia.polygons:
            quanti += len(faccia.vertices) - 2
        leggero = oggetto.modifiers.new("leggero", "DECIMATE")
        leggero.ratio = min(1.0, triangoli / quanti)
        leggero.vertex_group = "togli"
        leggera = base.maglia_finita(oggetto)
        bpy.data.objects.remove(oggetto)
        return [tuple(v.co) for v in leggera.vertices], [tuple(f.vertices) for f in leggera.polygons]


# ---------- Le ossa ----------

LATI = ((1, "sx"), (-1, "dx"))
IN_SU = Matrix.Rotation(math.radians(90), 4, "X")      # un osso che guarda in alto: nel file esce senza giri


def crea_osso(ossa, nome, messo, genitore):
    osso = ossa.edit_bones.new(nome)
    osso.head = (0, 0, 0)
    osso.tail = (0, 0.05, 0)
    osso.matrix = messo @ IN_SU
    osso.parent = genitore
    return osso


def crea_ossa(corpo, punta):
    """L'armatura è la radice. Le braccia nascono alzate a metà come la pelle; poi si abbassano. punta: dove piega la fiamma."""
    ossa = bpy.data.armatures.new("ossa")
    radice = base.aggiungi_alla_scena("radice", ossa, (0, 0, 0), None)
    bpy.context.view_layer.objects.active = radice
    bpy.ops.object.mode_set(mode="EDIT")
    busto = crea_osso(ossa, "busto", Matrix.Translation((0, 0, corpo.anche)), None)
    testa = crea_osso(ossa, "testa", Matrix.Translation((0, 0, corpo.anche + COLLO)), busto)
    crea_osso(ossa, "fiamma", Matrix.Translation((0, 0, punta)), testa)
    fermi = {}
    for lato, nome in LATI:
        spalla = Matrix.Translation((lato * corpo.spalla[0], 0, corpo.anche + corpo.spalla[2]))
        polso = Matrix.Translation((lato * corpo.polso.x, corpo.polso.y, corpo.polso.z))
        alzato = spalla @ Matrix.Rotation(math.radians(-lato * META), 4, "Y")
        braccio = crea_osso(ossa, "braccio_" + nome, alzato, busto)
        crea_osso(ossa, "mano_" + nome, alzato @ polso, braccio)
        crea_osso(ossa, "gamba_" + nome, Matrix.Translation((lato * 0.088, 0, corpo.anche)), None)
        fermi["braccio_" + nome] = spalla
        fermi["mano_" + nome] = spalla @ polso
    bpy.ops.object.mode_set(mode="OBJECT")
    for nome in fermi:          # prima il braccio e poi la mano, che gli sta attaccata
        radice.pose.bones[nome].matrix = fermi[nome] @ IN_SU
        bpy.context.view_layer.update()
    return radice


def attacca(oggetto, radice, osso, posto):
    """Un pezzo rigido che segue un osso. posto: dove sta, da terra."""
    oggetto.parent = radice
    oggetto.parent_type = "BONE"
    oggetto.parent_bone = osso
    bpy.context.view_layer.update()
    oggetto.matrix_world = Matrix.Translation(posto)


def rivesti(nome, forma, colore, radice, pesi, da, a):
    """Una pelle che segue le ossa. pesi: per ogni osso, quanto lo segue ogni vertice. da, a: dove comincia e finisce la
    sfumatura, da terra."""
    pelle = base.crea_oggetto(nome, [(forma, colore)], (0, 0, 0), radice)
    for osso in pesi:
        gruppo = pelle.vertex_groups.new(name=osso)
        for indice in range(len(forma[0])):
            if pesi[osso][indice] > 0.002:
                gruppo.add([indice], float(pesi[osso][indice]), "REPLACE")
    pelle.modifiers.new("ossa", "ARMATURE").object = radice
    uv = pelle.data.uv_layers.new(name="altezza")
    for angolo in pelle.data.loops:
        alto = pelle.data.vertices[angolo.vertex_index].co.z
        uv.data[angolo.index].uv = (0.5, min(1, max(0, (alto - da) / (a - da))))
    return pelle


# ---------- Il viso ----------

def crea_viso(albero, radice, centro, raggio):
    """Occhi, bocca chiusa e bocca aperta, appoggiati sulla goccia. centro: da terra al centro della testa."""
    grande = raggio / 0.36
    occhi_a = -0.36 * raggio           # dove la goccia è più larga
    scuro = base.materiale("occhi", "#3B211C")
    bocca = base.materiale("bocca", "#6A1F1B")
    denti = base.materiale("denti", "#FFF3DC")

    occhi = []
    for lato in (1, -1):
        occhio = base.ellissoide((0, 0, 0), (0.0275 * grande, 0.009, 0.039 * grande), 24, 14)
        occhi.append((base.appoggia(albero, occhio, lato * 0.098 * grande, occhi_a + 0.004 * grande), scuro))
    perno = (0, -raggio * 0.8, occhi_a)
    attacca(base.crea_oggetto("occhi", occhi, perno), radice, "testa", (0, perno[1], centro + occhi_a))

    perno = (0, -raggio * 0.8, occhi_a - 0.058 * grande)
    messa = (0, perno[1], centro + perno[2])
    nodo = base.aggiungi_alla_scena("bocca", None, (0, 0, 0), None)
    attacca(nodo, radice, "testa", messa)
    punti = []
    for x, z in ((-0.05, -0.066), (-0.026, -0.087), (0, -0.094), (0.026, -0.087), (0.05, -0.066)):
        punti.append((x * grande, occhi_a + z * grande))
    raggi = []
    for spesso in (0.006, 0.0095, 0.0105, 0.0095, 0.006):
        raggi.append(spesso * grande)
    sorriso = base.tubo(base.linea_sulla_faccia(albero, punti, 0.002), raggi, 10, 4)
    chiusa = base.crea_oggetto("bocca_chiusa", [(sorriso, scuro)], perno, None)
    # il sito apre la bocca a 0.7 anche quando Sid ride soltanto: qui è disegnata tutta aperta
    aperta = []
    for colore, fuori, alta, larga in ((bocca, 0.0, 0.091, 0.065), (denti, 0.004, 0.029, 0.0545)):
        vertici, facce = base.ellissoide((0, 0, 0), (larga * grande, 0.011, 1.0), 24, 14)
        mezza_luna = []
        for x, y, z in vertici:
            quota = 0.01
            if z < 0:
                quota = alta
            mezza_luna.append((x, y, z * quota * grande))
        aperta.append((base.appoggia(albero, (mezza_luna, facce), 0, perno[2], fuori), colore))
    aperta = base.crea_oggetto("bocca_aperta", aperta, perno, None)
    for pezzo in (chiusa, aperta):
        pezzo.parent = nodo
        pezzo.location = (0, 0, 0)


def crea_scarpa(lato, nome, radice, anche, chiaro):
    in_fuori = Matrix.Translation((lato * 0.1, 0, 0)) @ Matrix.Rotation(lato * math.radians(12), 4, "Z")
    sopra = base.fondi([base.ellissoide((0, -0.07, 0.06), (0.08, 0.098, 0.056), 24, 14),
                        base.ellissoide((0, 0.012, 0.075), (0.074, 0.078, 0.07), 24, 14)], 360, 0.01, 6)
    suola = base.tornio([(0, 0.022), (0.075, 0.022), (0.09, 0.011), (0.092, -0.004), (0.086, -0.018), (0, -0.02)], 22, 1, 2.3, 1.6)
    suola = base.sposta(suola, Matrix.Translation((0, -0.036, 0.02)))
    perno = (lato * 0.088, 0, anche)
    scarpa = base.crea_oggetto("scarpa_" + nome, [(base.sposta(sopra, in_fuori), chiaro), (base.sposta(suola, in_fuori), chiaro)], perno)
    attacca(scarpa, radice, "gamba_" + nome, perno)


# ---------- Sid ----------

def crea_sid(stato, stile=""):
    misure = STATI[stato]
    corpo = Corpo(misure)
    raggio = misure["testa"]
    centro = corpo.anche + COLLO + raggio - 0.07
    fuoco = base.materiale("fiamma", "#FF8A14")
    sopra = [fuoco, 0.1, misure["cima"]]          # il materiale della testa e la sua sfumatura: è la stessa del corpo
    veli = []
    if stile == "strati":
        sopra = [base.materiale("fiamma_scura", "#E8420C"), centro - raggio, centro + raggio * 1.7]
        fuori, veli, massa = testa_con_veli(raggio, misure["alta"])
    elif stile == "selvaggio":
        fuori = massa = testa_selvaggia(raggio, misure["alta"])
    else:
        fuori = massa = gonfia(contorno(FIAMMA, raggio, misure["alta"]), TRIANGOLI["fiamma"])
    goccia = appoggia_goccia(massa, contorno(GOCCIA, raggio, 1 + (misure["alta"] - 1) * 0.6, 1.02, 0.07), TRIANGOLI["goccia"])
    punta = centro + raggio * 0.35
    radice = crea_ossa(corpo, punta)

    # la pelle del corpo, e quanto ogni punto segue ogni osso
    vertici, facce, normali = corpo.maglia(TRIANGOLI["corpo"])
    braccio, mano, gamba = corpo.segue(vertici)
    pesi = {"busto": 1 - braccio - gamba}
    for lato, nome in LATI:
        di_qua = vertici[:, 0] * lato >= 0
        pesi["braccio_" + nome] = (braccio - mano) * di_qua
        pesi["mano_" + nome] = mano * di_qua
        pesi["gamba_" + nome] = gamba * di_qua
    messi = [tuple(v) for v in vertici + np.array([0, 0, corpo.anche])]
    rivesti("pelle", (messi, facce, [tuple(n) for n in normali]), fuoco, radice, pesi, 0.1, misure["cima"])

    # testa e goccia: più si sale e più seguono la punta, che guizza
    chiara = base.materiale("goccia", "#FFF3C8")
    teste = [("chioma", fuori, *sopra), ("goccia", goccia, chiara, centro - raggio, centro + 0.1)]
    for numero, velo in enumerate(veli):
        nome = "velo_" + str(numero + 1)
        teste.append((nome, velo, base.materiale(nome, "#FFB417"), centro - raggio, centro + raggio * (1.3 - numero * 0.4)))
    for nome, forma, colore, da, a in teste:
        messa = base.sposta(forma, Matrix.Translation((0, 0, centro)))
        alti = np.array([v[2] for v in messa[0]])
        guizza = gradino((alti - punta) / (raggio * 1.1))
        rivesti(nome, messa, colore, radice, {"testa": 1 - guizza, "fiamma": guizza}, da, a)
    unite = list(massa[1])
    for faccia in goccia[1]:
        unite.append([numero + len(massa[0]) for numero in faccia])
    crea_viso(BVHTree.FromPolygons(list(massa[0]) + list(goccia[0]), unite), radice, centro, raggio)
    chiaro = base.materiale("dettagli", "#F6ECD9")
    for lato, nome in LATI:
        crea_scarpa(lato, nome, radice, corpo.anche, chiaro)
    return radice


def esporta(percorso):
    """Come in crea_modelli.py, ma le ossa escono nella posa di adesso (braccia giù) e non in quella in cui sono nate."""
    bpy.ops.export_scene.gltf(filepath=os.path.abspath(percorso), export_format="GLB", export_yup=True, export_animations=False,
                              export_cameras=False, export_lights=False, export_rest_position_armature=False)
    print(os.path.basename(percorso), os.path.getsize(percorso) // 1024, "KB,", base.conta_triangoli(), "triangoli")


if __name__ == "__main__":
    for stato in STATI:
        for stile in STILI:
            base.svuota_scena()
            crea_sid(stato, stile)
            nome = "mascotte_" + stato
            if stile != "":
                nome = nome + "_" + stile
            esporta(os.path.join(sys.argv[1], nome + ".glb"))

# Besidely: crea tutti i modelli 3D dell'app con Blender, senza aprire finestre.
#
# Uso:
#   python crea_modelli.py --glb CARTELLA          salva i modelli per il sito (.glb)
#   python crea_modelli.py --anteprime CARTELLA    salva le immagini di prova (.png)
#   python crea_modelli.py --negozio CARTELLA      salva le foto degli oggetti in vendita (.webp)
#
# Regole di questo file:
# - in Blender z è l'alto e il davanti guarda verso -y; nel sito (three.js) diventa y in alto e davanti +z;
# - "sx" e "dx" sono la sinistra e la destra del personaggio, quindi sx sta dal lato +x;
# - ogni pezzo ha il perno (origine) dove deve ruotare: spalla, polso, collo, anca;
# - i materiali hanno nomi fissi (pelle, capelli, maglia...): il sito cambia i colori cercandoli per nome.

import math
import os
import sys

import bpy    # va caricato per primo: dà lui bmesh e mathutils
import bmesh
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree


# ------------------------------------------------------------------ colori

PELLI = {
    "chiara": "#F6D3BC",
    "rosata": "#EDB796",
    "olivastra": "#D79E72",
    "ambrata": "#B97849",
    "bruna": "#8A5434",
    "scura": "#5E3826",
}

COLORI_CAPELLI = {
    "nero": "#2A2426",
    "castano": "#5B3828",
    "rame": "#A65A38",
    "biondo": "#DDAE62",
    "menta": "#7FB8A4",
}

# colori di partenza dei materiali; chi crea un personaggio può cambiarli
COLORI_BASE = {
    "pelle": "#EDB796",
    "capelli": "#5B3828",
    "maglia": "#C9573F",
    "maniche": "#C9573F",
    "bordi": "#F3E7D3",
    "pantaloni": "#3F5573",
    "scarpe": "#F3E7D3",
    "suole": "#FFFFFF",
    "occhi": "#241C1E",
    "luce_occhi": "#FFFFFF",
    "sopracciglia": "#3A2620",
    "bocca": "#421619",
    "lingua": "#E37B74",
    "denti": "#FFFDF7",
    "montatura": "#33302E",
}

# quanto è lucido ogni materiale (0 = specchio, 1 = gesso); gli altri usano 0.5
RUVIDITA = {
    "occhi": 0.12,
    "luce_occhi": 0.3,
    "capelli": 0.5,
    "pelle": 0.48,
    "maglia": 0.62,
    "maniche": 0.62,
    "bordi": 0.62,
    "pantaloni": 0.65,
    "scarpe": 0.55,
    "montatura": 0.25,
    "montatura_scura": 0.25,
    "lenti": 0.12,
    "oro": 0.28,
    "gemma": 0.15,
    "smalto": 0.25,
}


def colore_lineare(esadecimale):
    """Blender vuole i colori in forma lineare: converte "#RRGGBB"."""
    canali = []
    for inizio in (1, 3, 5):
        valore = int(esadecimale[inizio:inizio + 2], 16) / 255
        if valore <= 0.04045:
            valore = valore / 12.92
        else:
            valore = ((valore + 0.055) / 1.055) ** 2.4
        canali.append(valore)
    return (canali[0], canali[1], canali[2], 1.0)


def materiale(nome, colore, luce=0.0):
    """Crea un materiale opaco. "luce" sopra zero lo fa brillare da solo."""
    nuovo = bpy.data.materials.new(nome)
    nuovo.use_nodes = True
    nodo = nuovo.node_tree.nodes["Principled BSDF"]
    nodo.inputs["Base Color"].default_value = colore_lineare(colore)
    nodo.inputs["Roughness"].default_value = RUVIDITA.get(nome, 0.5)
    if luce > 0:
        nodo.inputs["Emission Color"].default_value = colore_lineare(colore)
        nodo.inputs["Emission Strength"].default_value = luce
    return nuovo


def crea_materiali(colori_scelti):
    """Tutti i materiali di un personaggio: quelli base più i colori scelti."""
    materiali = {}
    for nome in COLORI_BASE:
        colore = COLORI_BASE[nome]
        if nome in colori_scelti:
            colore = colori_scelti[nome]
        materiali[nome] = materiale(nome, colore)
    return materiali


# ------------------------------------------------------------------ forme di base
# Una "forma" è (vertici, facce): si costruisce, si sposta e solo alla fine diventa un oggetto.
# Le forme fuse hanno anche un terzo elemento, le normali: dicono alla luce dove guarda la superficie in ogni punto.

def facce_a_anelli(numero_anelli, spicchi):
    """Facce di una forma fatta così: un punto in alto, tanti anelli, un punto in basso."""
    facce = []
    ultimo = 1 + numero_anelli * spicchi
    for spicchio in range(spicchi):
        dopo = (spicchio + 1) % spicchi
        facce.append((0, 1 + spicchio, 1 + dopo))
        fondo = 1 + (numero_anelli - 1) * spicchi
        facce.append((ultimo, fondo + dopo, fondo + spicchio))
    for anello in range(numero_anelli - 1):
        sopra = 1 + anello * spicchi
        sotto = sopra + spicchi
        for spicchio in range(spicchi):
            dopo = (spicchio + 1) % spicchi
            facce.append((sopra + spicchio, sotto + spicchio, sotto + dopo, sopra + dopo))
    return facce


def ellissoide(centro, raggi, spicchi=20, anelli=12):
    """Una sfera schiacciata nelle tre direzioni."""
    vertici = [(centro[0], centro[1], centro[2] + raggi[2])]
    for anello in range(1, anelli):
        alto = math.pi * anello / anelli
        for spicchio in range(spicchi):
            giro = 2 * math.pi * spicchio / spicchi
            x = centro[0] + raggi[0] * math.sin(alto) * math.cos(giro)
            y = centro[1] + raggi[1] * math.sin(alto) * math.sin(giro)
            z = centro[2] + raggi[2] * math.cos(alto)
            vertici.append((x, y, z))
    vertici.append((centro[0], centro[1], centro[2] - raggi[2]))
    return vertici, facce_a_anelli(anelli - 1, spicchi)


def curva_morbida(punti, passi):
    """Aggiunge punti in mezzo a quelli dati, così la linea diventa curva (Catmull-Rom)."""
    risultato = []
    for indice in range(len(punti) - 1):
        prima = np.array(punti[max(indice - 1, 0)], dtype=float)
        inizio = np.array(punti[indice], dtype=float)
        fine = np.array(punti[indice + 1], dtype=float)
        dopo = np.array(punti[min(indice + 2, len(punti) - 1)], dtype=float)
        for passo in range(passi):
            t = passo / passi
            punto = 0.5 * (2 * inizio + (fine - prima) * t
                           + (2 * prima - 5 * inizio + 4 * fine - dopo) * t ** 2
                           + (3 * inizio - prima - 3 * fine + dopo) * t ** 3)
            risultato.append(punto)
    risultato.append(np.array(punti[-1], dtype=float))
    return risultato


def tornio(profilo, spicchi=28, passi=2, quadrato=2.4, profondita=1.0):
    """Gira un profilo [(raggio, altezza)...] dall'alto in basso attorno all'asse z.

    "quadrato" 2 dà una sezione tonda, di più la squadra un po'; "profondita" schiaccia davanti e dietro.
    """
    linea = curva_morbida(profilo, passi)
    vertici = [(0, 0, linea[0][1])]
    for raggio, altezza in linea[1:-1]:
        for spicchio in range(spicchi):
            giro = 2 * math.pi * spicchio / spicchi
            coseno = math.cos(giro)
            seno = math.sin(giro)
            norma = (abs(coseno) ** quadrato + abs(seno) ** quadrato) ** (1 / quadrato)
            vertici.append((raggio * coseno / norma, raggio * seno / norma * profondita, altezza))
    vertici.append((0, 0, linea[-1][1]))
    return vertici, facce_a_anelli(len(linea) - 2, spicchi)


def tubo(punti, raggi, spicchi=12, passi=2):
    """Un salsicciotto lungo una linea, con un raggio per ogni punto e le punte tonde."""
    linea = []
    for punto in curva_morbida(punti, passi):
        linea.append(Vector(punto))
    colonna = []
    for raggio in raggi:
        colonna.append((raggio, 0))
    grandezze = []
    for coppia in curva_morbida(colonna, passi):
        grandezze.append(max(coppia[0], 0.0005))

    direzione_inizio = (linea[1] - linea[0]).normalized()
    direzione_fine = (linea[-1] - linea[-2]).normalized()
    # anelli: prima punta tonda, linea, seconda punta tonda
    centri = []
    larghezze = []
    for gradi in (62, 32):
        angolo = math.radians(gradi)
        centri.append(linea[0] - direzione_inizio * grandezze[0] * math.sin(angolo))
        larghezze.append(grandezze[0] * math.cos(angolo))
    for indice in range(len(linea)):
        centri.append(linea[indice])
        larghezze.append(grandezze[indice])
    for gradi in (32, 62):
        angolo = math.radians(gradi)
        centri.append(linea[-1] + direzione_fine * grandezze[-1] * math.sin(angolo))
        larghezze.append(grandezze[-1] * math.cos(angolo))

    vertici = [tuple(linea[0] - direzione_inizio * grandezze[0])]
    lato = direzione_inizio.orthogonal().normalized()
    for indice in range(len(centri)):
        if indice == 0:
            direzione = direzione_inizio
        elif indice == len(centri) - 1:
            direzione = direzione_fine
        else:
            direzione = (centri[indice + 1] - centri[indice - 1]).normalized()
        # il lato segue la curva senza attorcigliarsi
        lato = (lato - direzione * lato.dot(direzione)).normalized()
        altro_lato = direzione.cross(lato)
        for spicchio in range(spicchi):
            giro = 2 * math.pi * spicchio / spicchi
            fuori = lato * math.cos(giro) + altro_lato * math.sin(giro)
            vertici.append(tuple(centri[indice] + fuori * larghezze[indice]))
    vertici.append(tuple(linea[-1] + direzione_fine * grandezze[-1]))
    return vertici, facce_a_anelli(len(centri), spicchi)


def ciambella(centro, raggio_x, raggio_y, spessore, spicchi=28, lati=10, inclina=0.0, alto=1.0):
    """Un anello grosso (colletto, elastico, risvolto). "inclina" alza la parte dietro."""
    vertici = []
    facce = []
    for spicchio in range(spicchi):
        giro = 2 * math.pi * spicchio / spicchi
        for lato in range(lati):
            # mezzo passo in più: verso fuori c'è una faccia, non uno spigolo a punta
            angolo = 2 * math.pi * (lato + 0.5) / lati
            fuori = spessore * math.cos(angolo)
            x = centro[0] + (raggio_x + fuori) * math.cos(giro)
            y = centro[1] + (raggio_y + fuori) * math.sin(giro)
            z = centro[2] + spessore * alto * math.sin(angolo) + inclina * math.sin(giro)
            vertici.append((x, y, z))
    for spicchio in range(spicchi):
        dopo = (spicchio + 1) % spicchi
        for lato in range(lati):
            sopra = (lato + 1) % lati
            facce.append((spicchio * lati + lato, dopo * lati + lato, dopo * lati + sopra, spicchio * lati + sopra))
    return vertici, facce


def scatola_morbida(centro, misure, tondo=0.35, passi=3):
    """Una scatola con gli spigoli molto arrotondati. "tondo" va da 0 (spigoli vivi) a 1 (uovo)."""
    lavoro = bmesh.new()
    bmesh.ops.create_cube(lavoro, size=2.0)
    bmesh.ops.subdivide_edges(lavoro, edges=lavoro.edges, cuts=passi * 2, use_grid_fill=True)
    potenza = 2 + 8 * (1 - tondo)
    for vertice in lavoro.verts:
        x, y, z = vertice.co
        norma = (abs(x) ** potenza + abs(y) ** potenza + abs(z) ** potenza) ** (1 / potenza)
        vertice.co = Vector((x / norma * misure[0], y / norma * misure[1], z / norma * misure[2])) + Vector(centro)
    vertici = []
    for vertice in lavoro.verts:
        vertici.append(tuple(vertice.co))
    facce = []
    for faccia in lavoro.faces:
        angoli = []
        for vertice in faccia.verts:
            angoli.append(vertice.index)
        facce.append(tuple(angoli))
    lavoro.free()
    return vertici, facce


def foglio(righe, spessore):
    """Una stoffa: una griglia di punti (righe tutte lunghe uguali) con un po' di spessore."""
    quante_righe = len(righe)
    quante_colonne = len(righe[0])
    davanti = []
    dietro = []
    for riga in range(quante_righe):
        for colonna in range(quante_colonne):
            lungo_riga = (Vector(righe[riga][min(colonna + 1, quante_colonne - 1)])
                          - Vector(righe[riga][max(colonna - 1, 0)]))
            lungo_colonna = (Vector(righe[min(riga + 1, quante_righe - 1)][colonna])
                             - Vector(righe[max(riga - 1, 0)][colonna]))
            fuori = lungo_riga.cross(lungo_colonna).normalized() * spessore / 2
            davanti.append(tuple(Vector(righe[riga][colonna]) + fuori))
            dietro.append(tuple(Vector(righe[riga][colonna]) - fuori))
    altra_parte = len(davanti)
    facce = []
    for riga in range(quante_righe - 1):
        for colonna in range(quante_colonne - 1):
            a = riga * quante_colonne + colonna
            b = a + quante_colonne
            facce.append((a, a + 1, b + 1, b))
            facce.append((altra_parte + b, altra_parte + b + 1, altra_parte + a + 1, altra_parte + a))
    # il bordo tutto intorno, che chiude le due facce
    bordo = []
    for colonna in range(quante_colonne - 1):
        bordo.append((colonna, colonna + 1))
        fondo = (quante_righe - 1) * quante_colonne + colonna
        bordo.append((fondo + 1, fondo))
    for riga in range(quante_righe - 1):
        inizio = riga * quante_colonne
        fine = inizio + quante_colonne - 1
        bordo.append((inizio + quante_colonne, inizio))
        bordo.append((fine, fine + quante_colonne))
    for a, b in bordo:
        facce.append((a, altra_parte + a, altra_parte + b, b))
    return davanti + dietro, facce


def stella(raggio, spessore):
    """Una stella a cinque punte, bombata, nell'origine e rivolta verso -y."""
    vertici = [(0, -spessore, 0), (0, spessore, 0)]
    for punta in range(10):
        lontano = raggio
        if punta % 2 == 1:
            lontano = raggio * 0.5
        giro = math.pi * punta / 5
        vertici.append((lontano * math.sin(giro), 0, lontano * math.cos(giro)))
    facce = []
    for punta in range(10):
        dopo = (punta + 1) % 10
        facce.append((0, 2 + punta, 2 + dopo))
        facce.append((1, 2 + dopo, 2 + punta))
    return vertici, facce


def sposta(forma, matrice):
    """Applica una rotazione o uno spostamento a tutta la forma."""
    vertici = []
    for vertice in forma[0]:
        vertici.append(tuple(matrice @ Vector(vertice)))
    if len(forma) == 2:
        return vertici, forma[1]
    normali = []
    for normale in forma[2]:
        normali.append(tuple(matrice.to_3x3() @ Vector(normale)))
    return vertici, forma[1], normali


def specchia(forma):
    """Copia speculare: da sinistra a destra."""
    vertici = []
    for x, y, z in forma[0]:
        vertici.append((-x, y, z))
    return vertici, forma[1]


def unisci(forme):
    """Mette più forme in una lista sola di vertici e facce, senza fonderle."""
    vertici = []
    facce = []
    for forma in forme:
        partenza = len(vertici)
        vertici.extend(forma[0])
        for faccia in forma[1]:
            nuova = []
            for indice in faccia:
                nuova.append(indice + partenza)
            facce.append(nuova)
    return vertici, facce


# ------------------------------------------------------------------ dalle forme agli oggetti

def svuota_scena():
    """Riparte da una scena vuota."""
    bpy.ops.wm.read_factory_settings(use_empty=True)


def aggiungi_alla_scena(nome, contenuto, perno, genitore):
    """Mette nella scena una maglia (o un aggancio vuoto se il contenuto è None)."""
    oggetto = bpy.data.objects.new(nome, contenuto)
    bpy.context.scene.collection.objects.link(oggetto)
    oggetto.location = perno
    if genitore is not None:
        oggetto.parent = genitore
    return oggetto


def raddrizza_facce(maglia):
    """Tutte le facce devono guardare in fuori, altrimenti la luce è sbagliata."""
    lavoro = bmesh.new()
    lavoro.from_mesh(maglia)
    bmesh.ops.recalc_face_normals(lavoro, faces=lavoro.faces)
    lavoro.to_mesh(maglia)
    lavoro.free()


def crea_oggetto(nome, pezzi, perno=(0, 0, 0), genitore=None):
    """Unisce più forme colorate in un oggetto. "pezzi" = [(forma, materiale)...].

    Forme e perno si misurano dal perno del genitore: qui si sottrae il perno, così l'oggetto ruota attorno a lui.
    """
    forme = []
    normali = []
    materiali = []
    indici_materiali = []
    for forma, colore in pezzi:
        forme.append(forma)
        if len(forma) == 3:
            normali.extend(forma[2])
        else:
            # normale zero: Blender la calcola da solo
            normali.extend([(0, 0, 0)] * len(forma[0]))
        if colore not in materiali:
            materiali.append(colore)
        for _ in forma[1]:
            indici_materiali.append(materiali.index(colore))
    vertici, facce = sposta(unisci(forme), Matrix.Translation(-Vector(perno)))

    maglia = bpy.data.meshes.new(nome)
    maglia.from_pydata(vertici, [], facce)
    for colore in materiali:
        maglia.materials.append(colore)
    maglia.polygons.foreach_set("material_index", indici_materiali)
    maglia.update()
    raddrizza_facce(maglia)
    maglia.shade_smooth()
    maglia.normals_split_custom_set_from_vertices(normali)
    return aggiungi_alla_scena(nome, maglia, perno, genitore)


def maglia_finita(oggetto):
    """La maglia con tutti i modificatori già applicati."""
    grafo = bpy.context.evaluated_depsgraph_get()
    grafo.update()
    return bpy.data.meshes.new_from_object(oggetto.evaluated_get(grafo))


def fondi(forme, triangoli, grana=0.012, lisciate=6):
    """Fonde più forme in una sola massa morbida, come plastilina, e poi la alleggerisce.

    Le normali restano quelle della versione dettagliata: così anche con pochi triangoli sembra liscia.
    """
    vertici, facce = unisci(forme)
    maglia = bpy.data.meshes.new("fusione")
    maglia.from_pydata(vertici, [], facce)
    maglia.update()
    raddrizza_facce(maglia)
    oggetto = aggiungi_alla_scena("fusione", maglia, (0, 0, 0), None)
    unione = oggetto.modifiers.new("unione", "REMESH")
    unione.mode = "VOXEL"
    unione.voxel_size = grana
    liscio = oggetto.modifiers.new("liscio", "SMOOTH")
    liscio.iterations = lisciate
    liscio.factor = 0.5

    dettagliata = maglia_finita(oggetto)
    quanti = 0
    for faccia in dettagliata.polygons:
        quanti += len(faccia.vertices) - 2
    ricerca = KDTree(len(dettagliata.vertices))
    for vertice in dettagliata.vertices:
        ricerca.insert(vertice.co, vertice.index)
    ricerca.balance()
    leggero = oggetto.modifiers.new("leggero", "DECIMATE")
    leggero.ratio = min(1.0, triangoli / quanti)
    leggera = maglia_finita(oggetto)
    bpy.data.objects.remove(oggetto)

    nuovi_vertici = []
    normali = []
    for vertice in leggera.vertices:
        nuovi_vertici.append(tuple(vertice.co))
        _, vicino, _ = ricerca.find(vertice.co)
        normali.append(tuple(dettagliata.vertices[vicino].normal))
    nuove_facce = []
    for faccia in leggera.polygons:
        nuove_facce.append(tuple(faccia.vertices))
    return nuovi_vertici, nuove_facce, normali


# ------------------------------------------------------------------ la testa
# Misure dal centro della testa. Un sasso liscio, un po' squadrato, con le guance piene.

TESTA_LARGA = 0.355
TESTA_PROFONDA = 0.325
TESTA_ALTA = 0.35


def direzione_da_gradi(giro, altezza):
    """giro 0 = davanti, 90 = verso sx, 180 = dietro; altezza 90 = cima della testa."""
    g = math.radians(giro)
    a = math.radians(altezza)
    return Vector((math.cos(a) * math.sin(g), -math.cos(a) * math.cos(g), math.sin(a)))


def punto_testa(direzione, in_fuori=0.0):
    """Il punto della pelle in una certa direzione, più un po' di distanza in fuori."""
    verso = Vector(direzione).normalized()
    potenza = 2.35
    norma = (abs(verso.x / TESTA_LARGA) ** potenza + abs(verso.y / TESTA_PROFONDA) ** potenza
             + abs(verso.z / TESTA_ALTA) ** potenza) ** (1 / potenza)
    punto = verso / norma
    # guance: la testa è più larga poco sotto la metà e si stringe un po' verso l'alto
    guance = math.exp(-((punto.z + 0.11) / 0.15) ** 2)
    punto.x = punto.x * (1 + 0.05 * guance - 0.03 * max(0, punto.z / TESTA_ALTA))
    punto.y = punto.y * (1 + 0.03 * guance)
    return punto + verso * in_fuori


def forma_testa(spicchi=32, anelli=20):
    vertici = [tuple(punto_testa((0, 0, 1)))]
    for anello in range(1, anelli):
        for spicchio in range(spicchi):
            direzione = direzione_da_gradi(360 * spicchio / spicchi, 90 - 180 * anello / anelli)
            vertici.append(tuple(punto_testa(direzione)))
    vertici.append(tuple(punto_testa((0, 0, -1))))
    return vertici, facce_a_anelli(anelli - 1, spicchi)


def sulla_faccia(albero, x, z, in_fuori=0.0):
    """Punto della faccia davanti a (x, z) e la direzione in cui guarda la pelle lì."""
    punto, normale, _, _ = albero.ray_cast(Vector((x, -2, z)), Vector((0, 1, 0)))
    if normale.y > 0:
        normale = -normale
    return punto + normale * in_fuori, normale


def appoggia(albero, forma, x, z, in_fuori=0.0, gira=0.0):
    """Appoggia sulla faccia una forma costruita nell'origine e rivolta verso -y."""
    punto, normale = sulla_faccia(albero, x, z, in_fuori)
    rotazione = normale.to_track_quat("-Y", "Z").to_matrix().to_4x4()
    return sposta(forma, Matrix.Translation(punto) @ rotazione @ Matrix.Rotation(gira, 4, "Y"))


def linea_sulla_faccia(albero, punti, in_fuori):
    """Trasforma dei punti (x, z) in punti 3D appoggiati sulla faccia."""
    linea = []
    for x, z in punti:
        punto, _ = sulla_faccia(albero, x, z, in_fuori)
        linea.append(tuple(punto))
    return linea


# ------------------------------------------------------------------ capelli
# Il guscio è una testa un po' più grande: dove ci sono i capelli esce dalla pelle, sulla faccia rientra.

def altezza_attaccatura(giro, davanti, tempia, orecchio, dietro):
    """Da che altezza (in gradi) partono i capelli, girando attorno alla testa."""
    tappe = [0, 36, 62, 86, 104, 135, 180]
    altezze = [davanti, davanti - 2, tempia, orecchio, dietro + 14, dietro + 3, dietro]
    return float(np.interp(abs(giro), tappe, altezze))


def guscio(spessore, davanti=34, tempia=18, orecchio=2, dietro=-38, onde=0.0, sfuma=0, foro=0):
    """Il casco di capelli (o di stoffa).

    "onde" scolpisce ciocche verticali; "sfuma" = in quanti gradi i capelli crescono da rasati a pieni;
    "foro" = invece dell'attaccatura, un'apertura tonda attorno al viso larga tanti gradi (per il velo).
    """
    spicchi = 120
    anelli = 80
    vertici = [tuple(punto_testa((0, 0, 1), spessore))]
    for anello in range(1, anelli):
        altezza = 90 - 180 * anello / anelli
        for spicchio in range(spicchi):
            giro = 360 * spicchio / spicchi - 180
            direzione = direzione_da_gradi(giro, altezza)
            dentro = altezza - altezza_attaccatura(giro, davanti, tempia, orecchio, dietro)
            if foro > 0:
                dentro = math.degrees(direzione.angle(Vector((0, -1, -0.12)))) - foro
            # da 0 (pelle nuda) a 1 (capelli) in pochi gradi, con un bordo tondo
            quanto = min(1, max(0, dentro / 9))
            quanto = math.sqrt(1 - (1 - quanto) ** 2)
            pieno = spessore
            if sfuma > 0:
                pieno = spessore * min(1, 0.25 + 0.75 * max(0, dentro) / sfuma)
            scolpito = onde * abs(math.sin(math.radians(giro * 4.5))) * math.cos(math.radians(altezza))
            fuori = -0.045 + (pieno + 0.045 + scolpito) * quanto
            vertici.append(tuple(punto_testa(direzione, fuori)))
    vertici.append(tuple(punto_testa((0, 0, -1), -0.045)))
    return vertici, facce_a_anelli(anelli - 1, spicchi)


def ciocca(tappe, raggi):
    """Una ciocca grossa appoggiata sulla testa. tappe = [(giro, altezza, distanza dalla pelle)...]."""
    punti = []
    for giro, altezza, fuori in tappe:
        punti.append(tuple(punto_testa(direzione_da_gradi(giro, altezza), fuori)))
    return tubo(punti, raggi, spicchi=16, passi=6)


def palla_di_ricci(centro, raggio, quanti, ricciolo):
    """Una palla coperta di palline: i ricci."""
    forme = [ellissoide(centro, (raggio, raggio, raggio), 20, 14)]
    for indice in range(quanti):
        altezza = math.degrees(math.asin(1 - 2 * (indice + 0.5) / quanti))
        punto = Vector(centro) + direzione_da_gradi(indice * 137.5, altezza) * raggio * 0.86
        forme.append(ellissoide(punto, (ricciolo, ricciolo, ricciolo), 12, 8))
    return forme


def capelli_corti():
    """Rasati ai lati, più alti e piatti sopra."""
    forme = [guscio(0.024, davanti=38, tempia=24, orecchio=8, dietro=-36, sfuma=50)]
    cima = guscio(0.05, davanti=42, tempia=44, orecchio=46, dietro=30, sfuma=14)
    forme.append(sposta(cima, Matrix.Translation((0, -0.004, 0.014))))
    return fondi(forme, 1100, lisciate=6)


def capelli_ciuffo():
    """Corti ai lati, con un ciuffo pieno pettinato di lato."""
    forme = [guscio(0.04, davanti=40, tempia=22, orecchio=6, dietro=-38, sfuma=55)]
    forme.append(ciocca([(-34, 41, 0.01), (-8, 47, 0.05), (22, 42, 0.06), (50, 27, 0.02)], [0.045, 0.075, 0.075, 0.025]))
    forme.append(ciocca([(-44, 56, 0.01), (-6, 63, 0.06), (34, 56, 0.06), (70, 36, 0.01)], [0.055, 0.09, 0.085, 0.03]))
    forme.append(ciocca([(-84, 64, 0.0), (-60, 84, 0.04), (80, 70, 0.04), (98, 42, 0.0)], [0.055, 0.095, 0.085, 0.03]))
    forme.append(ciocca([(-125, 58, 0.0), (180, 78, 0.03), (132, 56, 0.02), (124, 28, 0.0)], [0.05, 0.09, 0.08, 0.03]))
    return fondi(forme, 1400, lisciate=5)


def capelli_ricci():
    """Una nuvola di ricci grossi e tondi."""
    forme = [guscio(0.07, davanti=38, tempia=24, orecchio=6, dietro=-34, sfuma=40)]
    # palline distribuite a spirale su tutta la zona dei capelli, più piccole vicino al bordo
    for indice in range(64):
        altezza = math.degrees(math.asin(1 - 1.62 * (indice + 0.5) / 64))
        giro = (indice * 137.5) % 360 - 180
        dal_bordo = altezza - altezza_attaccatura(giro, 42, 30, 14, -26)
        if dal_bordo < 0:
            continue
        grandezza = 0.072 + 0.028 * min(1, dal_bordo / 40)
        centro = punto_testa(direzione_da_gradi(giro, altezza), 0.03 + 0.055 * min(1, dal_bordo / 40))
        forme.append(ellissoide(centro, (grandezza, grandezza, grandezza), 14, 9))
    return fondi(forme, 1700, lisciate=4)


def capelli_lunghi():
    """Lisci fino alle spalle, con la frangia di lato."""
    forme = [guscio(0.045, davanti=44, tempia=20, orecchio=-20, dietro=-60)]
    # dietro: una massa sola, piena, che arriva alle spalle
    forme.append(scatola_morbida((0, 0.12, -0.15), (0.4, 0.235, 0.36), 0.93, 5))
    for lato in (1, -1):
        forme.append(ciocca([(lato * 8 - 14, 66, 0.0), (lato * 52, 42, 0.03), (lato * 74, 6, 0.035),
                             (lato * 78, -30, 0.05), (lato * 80, -52, 0.09)], [0.05, 0.08, 0.075, 0.07, 0.035]))
        forme.append(ciocca([(lato * 90, 40, 0.0), (lato * 98, 0, 0.02), (lato * 100, -34, 0.04)], [0.08, 0.09, 0.07]))
    forme.append(ciocca([(-30, 60, 0.01), (4, 48, 0.04), (36, 33, 0.04), (64, 12, 0.02)], [0.05, 0.065, 0.055, 0.03]))
    return fondi(forme, 1400, lisciate=8)


def capelli_codini():
    """Due palle di ricci in alto, ai lati."""
    forme = [guscio(0.03, davanti=40, tempia=25, orecchio=8, dietro=-36, sfuma=30)]
    for lato in (1, -1):
        forme.extend(palla_di_ricci((lato * 0.28, 0.03, 0.31), 0.135, 20, 0.066))
    return fondi(forme, 1700, lisciate=4)


def capelli_raccolti():
    """Tirati indietro, con lo chignon in alto."""
    forme = [guscio(0.04, davanti=42, tempia=26, orecchio=8, dietro=-34, onde=0.012, sfuma=30)]
    forme.append(ellissoide((0, 0.08, 0.44), (0.155, 0.15, 0.13), 24, 16))
    forme.append(ciambella((0, 0.07, 0.345), 0.075, 0.075, 0.035))
    # due ciuffetti liberi davanti alle orecchie
    for lato in (1, -1):
        forme.append(ciocca([(lato * 58, 30, 0.02), (lato * 66, 8, 0.022), (lato * 64, -14, 0.02)], [0.03, 0.027, 0.012]))
    return fondi(forme, 1400, lisciate=4)


def velo():
    """Hijab: una stoffa liscia che incornicia il viso e scende sul collo."""
    forme = [guscio(0.05, foro=46)]
    forme.append(ellissoide((0, 0.0, -0.34), (0.27, 0.245, 0.13), 24, 14))
    # il lembo che passa sotto il mento da una spalla all'altra
    forme.append(tubo([(0.24, -0.1, -0.22), (0.12, -0.23, -0.33), (-0.04, -0.24, -0.4), (-0.17, -0.18, -0.46)],
                      [0.045, 0.07, 0.075, 0.045], 14, 6))
    return fondi(forme, 1400, lisciate=8)


ACCONCIATURE = {
    "corti": capelli_corti,
    "ciuffo": capelli_ciuffo,
    "ricci": capelli_ricci,
    "lunghi": capelli_lunghi,
    "codini": capelli_codini,
    "raccolti": capelli_raccolti,
    "velo": velo,
}


def sotto_il_cappello(vertice):
    """Dove va un punto dei capelli quando sopra c'è un cappello: schiacciato contro la testa."""
    punto = Vector(vertice)
    # il bordo del cappello è più alto davanti e più basso dietro
    bordo = 0.075 - 0.2 * punto.y
    # comincia un ricciolo più sotto, o buca il bordo; di lato no, o dal velo spunta la punta dell'orecchio
    sotto = 0.06 - 0.04 * piano_piano(abs(punto.x), 0.26, 0.34)
    quanto = min(1, max(0, (punto.z - bordo + sotto) / 0.05))
    # sulla fronte la frangia sparisce sotto la pelle: ne spuntavano solo dei pezzetti dalla tesa
    resta = 0.014 - 0.03 * piano_piano(-punto.y, 0.24, 0.3)
    schiacciato = punto_testa(punto, min(resta, punto.length - punto_testa(punto).length))
    return punto.lerp(schiacciato, quanto)


def crea_capelli(nome, colore, genitore=None):
    """I capelli, con dentro la versione "cappello" (una shape key: nel sito vale da 0 a 1)."""
    oggetto = crea_oggetto("capelli", [(ACCONCIATURE[nome](), colore)], genitore=genitore)
    oggetto.shape_key_add(name="Basis")
    chiave = oggetto.shape_key_add(name="cappello")
    for indice in range(len(oggetto.data.vertices)):
        chiave.data[indice].co = sotto_il_cappello(oggetto.data.vertices[indice].co)
    chiave.value = 0
    return oggetto


# ------------------------------------------------------------------ cappelli
# Origine nel centro della testa: nel sito basta appenderli ad "aggancio_testa".

def calotta(spessore):
    """La parte che calza sulla testa, uguale per tutti i cappelli."""
    return guscio(spessore, davanti=24, tempia=20, orecchio=11, dietro=-8)


def giro_cappello(raggio, fuori):
    """Il risvolto: un tubo che segue il bordo del cappello."""
    punti = []
    for passo in range(25):
        giro = 360 * passo / 24 - 180
        altezza = altezza_attaccatura(giro, 26, 22, 13, -6) + 3
        punti.append(tuple(punto_testa(direzione_da_gradi(giro, altezza), fuori)))
    return tubo(punti, [raggio] * 25, 10, 1)


def fascia_del_cappello(cappello, posto, sotto, sopra, fuori, spessa):
    """Un nastro che segue la stoffa giro per giro: di lato la testa la spinge in fuori, e un anello tondo ci spariva."""
    dritto = sposta(cappello, posto.inverted())
    albero = BVHTree.FromPolygons(dritto[0], dritto[1])
    righe = []
    for passo in range(4):
        z = sotto + (sopra - sotto) * passo / 3
        riga = []
        for colonna in range(41):
            giro = 2 * math.pi * colonna / 40
            verso = Vector((math.cos(giro), math.sin(giro), 0))
            trovato, _, _, _ = albero.ray_cast(verso * 0.9 + Vector((0, 0, z)), -verso)
            raggio = math.hypot(trovato.x, trovato.y) + fuori
            riga.append((raggio * verso.x, raggio * verso.y, z))
        righe.append(riga)
    return sposta(foglio(righe, spessa), posto)


def berretto():
    lana = materiale("lana", "#2F6F73")
    risvolto = materiale("risvolto", "#F3E7D3")
    cupola = fondi([calotta(0.055), ellissoide((0, 0.02, 0.22), (0.3, 0.29, 0.22))], 600, lisciate=8)
    pompon = palla_di_ricci((0, 0.03, 0.49), 0.075, 22, 0.034)
    return [(cupola, lana), (giro_cappello(0.052, 0.045), risvolto), (fondi(pompon, 500, lisciate=2), risvolto)]


def cappello_da_laurea():
    stoffa = materiale("stoffa", "#27364F")
    nappa = materiale("nappa", "#E2A93B")
    pezzi = [(fondi([calotta(0.05)], 500, lisciate=4), stoffa)]
    storta = Matrix.Translation((0, 0.02, 0.4)) @ Matrix.Rotation(math.radians(-7), 4, "X") @ Matrix.Rotation(math.radians(45), 4, "Z")
    pezzi.append((sposta(scatola_morbida((0, 0, 0), (0.34, 0.34, 0.024), 0.02, 2), storta), stoffa))
    pezzi.append((ellissoide((0, 0.02, 0.43), (0.03, 0.03, 0.018), 14, 8), nappa))
    pezzi.append((tubo([(0, 0.02, 0.435), (0.17, -0.1, 0.44), (0.3, -0.17, 0.42), (0.325, -0.19, 0.33), (0.325, -0.19, 0.24)],
                       [0.011, 0.011, 0.011, 0.011, 0.011], 8, 3), nappa))
    pezzi.append((tubo([(0.325, -0.19, 0.24), (0.325, -0.19, 0.19), (0.325, -0.19, 0.12)], [0.02, 0.026, 0.032], 12, 2), nappa))
    return pezzi


def cappello_da_mago():
    stoffa = materiale("stoffa", "#3F4E78")
    fascia = materiale("fascia", "#D9A441")
    # davanti il cappello sta un po' più su che dietro, così gli occhi restano liberi
    inclinato = Matrix.Translation((0, 0.01, 0.13)) @ Matrix.Rotation(math.radians(-13), 4, "X")
    tesa = tornio([(0, 0.03), (0.3, 0.03), (0.47, 0.014), (0.51, -0.008), (0.47, -0.026), (0.3, -0.014), (0, -0.014)], 32, 2, 2.0)
    cono = tubo([(0, 0, 0.02), (0, 0, 0.14), (0.01, 0.01, 0.3), (0.05, 0.02, 0.45), (0.15, 0.03, 0.56), (0.25, 0.03, 0.54)],
                [0.37, 0.33, 0.21, 0.125, 0.07, 0.035], 28, 4)
    # il tubo ha il fondo tondo: si appiattisce, altrimenti scende sulla fronte
    piatti = []
    for x, y, z in cono[0]:
        piatti.append((x, y, max(z, 0.0)))
    cono = (piatti, cono[1])
    cappello = fondi([sposta(tesa, inclinato), sposta(cono, inclinato), calotta(0.05)], 1300, lisciate=4)
    return [(cappello, stoffa), (fascia_del_cappello(cappello, inclinato, 0.05, 0.11, 0.004, 0.018), fascia)]


def cappellino():
    tela = materiale("tela", "#B8432F")
    chiara = materiale("tela_chiara", "#FFF3DC")
    pezzi = [(fondi([calotta(0.052), ellissoide((0, 0.01, 0.19), (0.32, 0.3, 0.26))], 700, lisciate=6), tela)]
    # la visiera parte dal bordo davanti e scende un po'
    righe = []
    for passo in range(6):
        quota = passo / 5
        riga = []
        for colonna in range(15):
            giro = -56 + 8 * colonna
            bordo = punto_testa(direzione_da_gradi(giro, 27), 0.03)
            avanti = 0.31 * quota * math.cos(math.radians(giro * 1.45))
            riga.append((bordo.x * (1 + 0.04 * quota), bordo.y - avanti, bordo.z + 0.02 - 0.22 * avanti - 0.2 * quota * bordo.x ** 2))
        righe.append(riga)
    pezzi.append((foglio(righe, 0.024), tela))
    pezzi.append((ellissoide((0, 0.01, 0.452), (0.03, 0.03, 0.016), 12, 8), chiara))
    posto = punto_testa(direzione_da_gradi(0, 50), 0.068)
    girata = Matrix.Translation(posto) @ Matrix.Rotation(math.radians(-38), 4, "X")
    pezzi.append((sposta(stella(0.075, 0.022), girata), chiara))
    return pezzi


def cilindro():
    stoffa = materiale("feltro", "#2C2A33")
    fascia = materiale("fascia", "#A3341F")
    inclinato = Matrix.Translation((0, 0.01, 0.13)) @ Matrix.Rotation(math.radians(-13), 4, "X")
    tesa = tornio([(0, 0.03), (0.3, 0.028), (0.45, 0.03), (0.485, 0.02), (0.45, -0.012), (0.3, -0.014), (0, -0.014)],
                  32, 2, 2.0)
    canna = tornio([(0, 0.42), (0.25, 0.42), (0.318, 0.405), (0.322, 0.37), (0.304, 0.22), (0.325, 0.05), (0.33, 0.0),
                    (0, 0.0)], 32, 2, 2.0)
    cappello = fondi([sposta(tesa, inclinato), sposta(canna, inclinato), calotta(0.05)], 1300, lisciate=3)
    return [(cappello, stoffa), (fascia_del_cappello(cappello, inclinato, 0.055, 0.16, 0.004, 0.018), fascia)]


def fiocco():
    stoffa = materiale("nastro", "#C9415A")
    pezzi = []
    for lato in (1, -1):
        cappio = tubo([(lato * 0.02, 0, 0), (lato * 0.08, 0, 0.014), (lato * 0.15, 0, 0.022)], [0.024, 0.062, 0.07], 14, 3)
        coda = tubo([(lato * 0.015, 0, -0.01), (lato * 0.05, 0, -0.075), (lato * 0.075, 0, -0.135)], [0.02, 0.03, 0.036], 10, 3)
        pezzi.append((sposta(cappio, Matrix.Scale(0.55, 4, (0, 1, 0))), stoffa))
        pezzi.append((sposta(coda, Matrix.Scale(0.4, 4, (0, 1, 0))), stoffa))
    pezzi.append((ellissoide((0, -0.012, 0), (0.036, 0.042, 0.04), 12, 8), stoffa))
    # da una parte, dove finisce la fronte
    posto = punto_testa(direzione_da_gradi(34, 50), 0.085)
    girato = Matrix.Translation(posto) @ Matrix.Rotation(math.radians(26), 4, "Z")
    girato = girato @ Matrix.Rotation(math.radians(18), 4, "Y") @ Matrix.Rotation(math.radians(-32), 4, "X")
    appoggiati = []
    for forma, colore in pezzi:
        appoggiati.append((sposta(forma, girato), colore))
    return appoggiati


def arco_sulla_testa(da, a, fuori, y):
    """Punti di un cerchietto da un orecchio all'altro. Gradi: 0 = orecchio sx, 90 = in cima."""
    punti = []
    for passo in range(13):
        gradi = math.radians(da + (a - da) * passo / 12)
        punto = punto_testa((math.cos(gradi), y, math.sin(gradi)), fuori)
        punti.append(tuple(punto))
    return punti


def cuffie():
    guscio_cuffie = materiale("cuffie", "#2F6F73")
    morbido = materiale("cuscinetti", "#33302E")
    archetto = materiale("archetto", "#FFF3DC")
    pezzi = [(tubo(arco_sulla_testa(4, 176, 0.08, 0.0), [0.026] * 13, 12, 2), archetto)]
    di_lato = Matrix.Rotation(math.radians(90), 4, "Y")
    for lato in (1, -1):
        cuscinetto = ciambella((0, 0, 0), 0.075, 0.068, 0.036, 22, 10)
        pezzi.append((sposta(cuscinetto, Matrix.Translation((lato * 0.415, 0.01, -0.05)) @ di_lato), morbido))
        coppa = tornio([(0, 0.042), (0.07, 0.04), (0.098, 0.02), (0.104, -0.012), (0.09, -0.035), (0, -0.036)], 24, 2, 2.0)
        if lato > 0:
            giro = di_lato
        else:
            giro = Matrix.Rotation(math.radians(-90), 4, "Y")
        pezzi.append((sposta(coppa, Matrix.Translation((lato * 0.465, 0.01, -0.05)) @ giro), guscio_cuffie))
    return pezzi


def orecchie_da_gatto():
    pelo = materiale("pelo", "#4A3A44")
    interno = materiale("interno", "#EFA7A0")
    pezzi = [(tubo(arco_sulla_testa(18, 162, 0.045, -0.12), [0.014] * 13, 8, 2), pelo)]
    for lato in (1, -1):
        base = punto_testa((lato * 0.62, -0.2, 0.78), 0.03)
        posto = Matrix.Translation(base) @ Matrix.Rotation(lato * math.radians(24), 4, "Y")
        for largo, alto, avanti, colore in ((0.112, 0.25, 0.0, pelo), (0.07, 0.175, -0.034, interno)):
            orecchio = tubo([(0, 0, 0), (0, 0, alto * 0.45), (0, 0, alto * 0.85)], [largo, largo * 0.66, largo * 0.16], 16, 4)
            orecchio = sposta(orecchio, Matrix.Translation((0, avanti, 0.01)) @ Matrix.Scale(0.42, 4, (0, 1, 0)))
            pezzi.append((sposta(orecchio, posto), colore))
    return pezzi


def corona():
    oro = materiale("oro", "#E5AE34")
    gemma = materiale("gemma", "#B8304A")
    in_basso = []
    in_mezzo = []
    in_alto = []
    # la striscia comincia e finisce dietro; cinque punte, e tra una e l'altra si abbassa
    for passo in range(81):
        giro = 2 * math.pi * passo / 80 + math.pi / 2
        onda = 5 * passo / 80 % 1
        punta = abs(2 * onda - 1)
        in_basso.append((0.228 * math.cos(giro), 0.218 * math.sin(giro), 0.0))
        in_mezzo.append((0.236 * math.cos(giro), 0.226 * math.sin(giro), 0.075))
        alto = 0.1 + 0.115 * punta
        largo = 1 + 0.16 * alto
        in_alto.append((0.236 * largo * math.cos(giro), 0.226 * largo * math.sin(giro), alto))
    pezzi = [(foglio([in_basso, in_mezzo, in_alto], 0.026), oro)]
    pezzi.append((ciambella((0, 0, 0.008), 0.232, 0.222, 0.022, 40, 8), oro))
    for punta in range(5):
        giro = 2 * math.pi * punta / 5 + math.pi / 2
        pezzi.append((ellissoide((0.246 * math.cos(giro), 0.236 * math.sin(giro), 0.228), (0.03, 0.03, 0.03), 12, 8), oro))
        tra_due = giro + math.pi / 5
        pietra = ellissoide((0.25 * math.cos(tra_due), 0.24 * math.sin(tra_due), 0.06), (0.026, 0.026, 0.03), 10, 8)
        pezzi.append((pietra, gemma))
    inclinata = Matrix.Translation((0, 0.02, 0.335)) @ Matrix.Rotation(math.radians(-6), 4, "X")
    storte = []
    for forma, colore in pezzi:
        storte.append((sposta(forma, inclinata), colore))
    return storte


# i nomi sono gli id del catalogo (web/src/catalogo.json)
CAPPELLI = {
    "berretto": berretto,
    "cappellino": cappellino,
    "cilindro": cilindro,
    "cappello_da_laurea": cappello_da_laurea,
    "cappello_da_mago": cappello_da_mago,
    "fiocco": fiocco,
    "cuffie": cuffie,
    "orecchie_da_gatto": orecchie_da_gatto,
    "corona": corona,
}


def crea_cappello(nome, genitore=None):
    return crea_oggetto(nome, CAPPELLI[nome](), genitore=genitore)


# ------------------------------------------------------------------ il personaggio
# Altezze da terra. Alto circa 1.55: due teste e un quarto, come un pupazzetto ma non un neonato.

ALTEZZA_ANCHE = 0.36
ALTEZZA_COLLO = 0.48      # dal perno del busto
CENTRO_TESTA = 0.3        # dal collo
ALTEZZA_OCCHI = -0.035    # dal centro della testa

# (raggio, altezza) dall'alto in basso, dal perno del busto
PROFILO_TORACE = [(0, 0.51), (0.1, 0.5), (0.16, 0.46), (0.198, 0.38), (0.225, 0.27), (0.242, 0.15), (0.236, 0.05),
                  (0.2, -0.015), (0.1, -0.035), (0, -0.04)]


def crea_testa(genitore, materiali, colori):
    """Testa con orecchie e naso, più i pezzi che si muovono da soli: occhi, sopracciglia, bocca."""
    su = Matrix.Translation((0, 0, CENTRO_TESTA))
    vertici, facce = forma_testa(96, 64)
    albero = BVHTree.FromPolygons(vertici, facce)
    pelle = materiali["pelle"]

    orecchio = ellissoide((0.366, 0.02, -0.06), (0.05, 0.045, 0.066), 12, 8)
    naso = appoggia(albero, ellissoide((0, 0, 0), (0.042, 0.04, 0.034), 14, 8), 0, -0.095, 0.006)
    dal_busto = Matrix.Translation((0, 0, ALTEZZA_COLLO + CENTRO_TESTA))
    pezzi = []
    for forma in (forma_testa(28, 18), orecchio, specchia(orecchio), naso):
        pezzi.append((sposta(forma, dal_busto), pelle))
    testa = crea_oggetto("testa", pezzi, (0, 0, ALTEZZA_COLLO), genitore)

    # girando questo attorno al centro della testa, gli occhi scivolano sulla faccia: è lo sguardo
    sguardo = aggiungi_alla_scena("sguardo", None, (0, 0, CENTRO_TESTA), testa)
    # occhi: due ovali lucidi con un punto di luce, dalla stessa parte in entrambi
    pezzi = []
    for lato in (1, -1):
        occhio = appoggia(albero, ellissoide((0, 0, 0), (0.041, 0.017, 0.058), 14, 9), lato * 0.137, ALTEZZA_OCCHI)
        luce = appoggia(albero, ellissoide((0.013, -0.014, 0.022), (0.013, 0.005, 0.016), 8, 5), lato * 0.137, ALTEZZA_OCCHI)
        pezzi.append((occhio, materiali["occhi"]))
        pezzi.append((luce, materiali["luce_occhi"]))
    occhi = crea_oggetto("occhi", pezzi, (0, -0.3, ALTEZZA_OCCHI), sguardo)
    # gli stessi occhi chiusi: un arco in giù quando dorme, in su quando ride
    dorme = crea_oggetto("occhi_chiusi", archi_occhi(albero, -0.022, materiali), (0, -0.3, ALTEZZA_OCCHI), sguardo)
    ride = crea_oggetto("occhi_felici", archi_occhi(albero, 0.034, materiali), (0, -0.3, ALTEZZA_OCCHI), sguardo)
    dorme.hide_render = True
    ride.hide_render = True

    # una per parte, col perno in mezzo: così si alzano e si inclinano da sole
    sopracciglia = {}
    for nome, lato in (("sopracciglio_sx", 1), ("sopracciglio_dx", -1)):
        punti = [(lato * 0.096, 0.077), (lato * 0.14, 0.088), (lato * 0.186, 0.07)]
        riga = tubo(linea_sulla_faccia(albero, punti, 0.004), [0.0095, 0.012, 0.0085], 8, 3)
        perno = Vector((lato * 0.14, -0.3, CENTRO_TESTA + 0.08))
        sopracciglia[nome] = crea_oggetto(nome, [(sposta(riga, su), materiali["sopracciglia"])], perno, testa)

    # tante bocche una sull'altra: il sito ne mostra una sola, e allunga quella aperta con la voce
    centro_bocca = (0, -0.3, CENTRO_TESTA - 0.165)
    bocca = aggiungi_alla_scena("bocca", None, centro_bocca, testa)
    al_centro = Matrix.Translation((0, 0.3, 0.165))
    punti = [(-0.062, -0.158), (-0.034, -0.176), (0, -0.182), (0.034, -0.176), (0.062, -0.158)]
    sorriso = tubo(linea_sulla_faccia(albero, punti, 0.001), [0.007, 0.0095, 0.0105, 0.0095, 0.007], 8, 2)
    chiusa = crea_oggetto("bocca_chiusa", [(sposta(sorriso, al_centro), materiali["bocca"])], genitore=bocca)
    aperta = crea_oggetto("bocca_aperta", forma_bocca_aperta(albero, al_centro, materiali, -0.15), genitore=bocca)
    aperta.hide_render = True
    altre = altre_bocche(albero, al_centro, materiali)
    altre["bocca_lingua"].insert(0, (sposta(sorriso, al_centro), materiali["bocca"]))
    for nome in altre:
        crea_oggetto(nome, altre[nome], genitore=bocca).hide_render = True

    aggancio = aggiungi_alla_scena("aggancio_testa", None, (0, 0, CENTRO_TESTA), testa)
    capelli = crea_capelli(colori["capelli"], materiali["capelli"], aggancio)
    nuovi = {"testa": testa, "occhi": occhi, "bocca": bocca, "bocca_chiusa": chiusa, "bocca_aperta": aperta,
             "aggancio_testa": aggancio, "capelli": capelli}
    nuovi.update(sopracciglia)
    return nuovi


def archi_occhi(albero, freccia, materiali):
    """Gli occhi chiusi, due archi: con la freccia in giù dorme, in su ride."""
    pezzi = []
    for lato in (1, -1):
        centro = lato * 0.137
        # i due capi dell'arco stanno alla stessa altezza, il mezzo sale o scende
        capi = ALTEZZA_OCCHI - freccia / 2
        punti = [(centro - 0.05, capi), (centro - 0.027, capi + freccia * 0.75), (centro, capi + freccia),
                 (centro + 0.027, capi + freccia * 0.75), (centro + 0.05, capi)]
        riga = tubo(linea_sulla_faccia(albero, punti, 0.004), [0.009, 0.0115, 0.0125, 0.0115, 0.009], 8, 2)
        pezzi.append((riga, materiali["occhi"]))
    return pezzi


def altre_bocche(albero, al_centro, materiali):
    """Le bocche delle espressioni: tonda, dritta, triste, incerta, e la lingua fuori di chi si concentra."""
    scura = materiali["bocca"]
    rosa = materiali["lingua"]
    bocche = {}
    tonda = appoggia(albero, ellissoide((0, 0, 0), (0.043, 0.012, 0.05), 16, 8), 0, -0.172, 0.001)
    sotto = appoggia(albero, ellissoide((0, 0, -0.024), (0.028, 0.012, 0.02), 12, 6), 0, -0.172, 0.0035)
    bocche["bocca_tonda"] = [(sposta(tonda, al_centro), scura), (sposta(sotto, al_centro), rosa)]

    righe = {
        "bocca_dritta": [(-0.045, -0.168), (0, -0.168), (0.045, -0.168)],
        "bocca_triste": [(-0.05, -0.188), (-0.027, -0.171), (0, -0.166), (0.027, -0.171), (0.05, -0.188)],
        "bocca_incerta": [(-0.056, -0.176), (-0.034, -0.162), (-0.011, -0.176), (0.011, -0.162), (0.034, -0.176),
                          (0.056, -0.162)],
    }
    for nome in righe:
        riga = tubo(linea_sulla_faccia(albero, righe[nome], 0.001), [0.0095] * len(righe[nome]), 8, 3)
        bocche[nome] = [(sposta(riga, al_centro), scura)]

    lingua = appoggia(albero, ellissoide((0, 0, 0), (0.021, 0.02, 0.026), 12, 8), 0.034, -0.192, 0.004)
    bocche["bocca_lingua"] = [(sposta(lingua, al_centro), rosa)]
    return bocche


def forma_bocca_aperta(albero, al_centro, materiali, altezza_bocca):
    """Una bocca a mezza luna, dritta sopra e tonda sotto, con denti e lingua."""
    pezzi = []
    parti = [
        ("bocca", (0.068, 0.012, 0.085), 0.0, 0.004),
        ("denti", (0.05, 0.012, 0.022), -0.004, 0.0065),
        ("lingua", (0.04, 0.01, 0.03), -0.052, 0.0075),
    ]
    for nome, misure, altezza, in_fuori in parti:
        vertici, facce = ellissoide((0, 0, 0), misure, 14, 8)
        mezza = []
        for x, y, z in vertici:
            if z > 0 and nome != "lingua":
                z = z * 0.18
            mezza.append((x, y, z + altezza))
        forma = appoggia(albero, (mezza, facce), 0, altezza_bocca, in_fuori - 0.004)
        pezzi.append((sposta(forma, al_centro), materiali[nome]))
    return pezzi


def crea_busto(genitore, materiali):
    """Felpa con cappuccio: tronco, tasca, cordini ed elastico in fondo."""
    maglia = materiali["maglia"]
    bordi = materiali["bordi"]
    tronco = tornio(PROFILO_TORACE, 24, 1, 2.3, 0.84)
    cappuccio = fondi([ciambella((0, 0.02, 0.475), 0.17, 0.15, 0.058, 32, 12, inclina=0.035),
                       ellissoide((0, 0.17, 0.4), (0.165, 0.08, 0.125), 20, 14)], 480, lisciate=8)
    tasca = scatola_morbida((0, -0.176, 0.12), (0.13, 0.034, 0.062), 0.75, 2)
    pezzi = [(tronco, maglia), (cappuccio, maglia), (tasca, maglia)]
    pezzi.append((ciambella((0, 0, 0.012), 0.2, 0.165, 0.036, 24, 7, alto=1.05), bordi))
    for lato in (1, -1):
        cordino = tubo([(lato * 0.05, -0.178, 0.44), (lato * 0.056, -0.202, 0.38), (lato * 0.054, -0.206, 0.32)],
                       [0.01, 0.01, 0.013], 6, 1)
        pezzi.append((cordino, bordi))
    da_terra = []
    for forma, colore in pezzi:
        da_terra.append((sposta(forma, Matrix.Translation((0, 0, ALTEZZA_ANCHE))), colore))
    return crea_oggetto("busto", da_terra, (0, 0, ALTEZZA_ANCHE), genitore)


def crea_braccio(lato, busto, materiali):
    """Braccio in due pezzi che si piega al gomito. Le punte tonde stanno una dentro l'altra: non si vede lo stacco."""
    nome = "sx"
    if lato < 0:
        nome = "dx"
    spalla = Vector((lato * 0.175, 0, 0.395))
    gomito = Vector((lato * 0.075, 0, -0.115))    # dal perno della spalla
    sopra = tubo([spalla, spalla + gomito], [0.076, 0.079], 14, 2)
    sotto = tubo([spalla + gomito, spalla + Vector((lato * 0.105, -0.025, -0.205))], [0.079, 0.074], 14, 2)
    polso = Vector((lato * 0.114, -0.038, -0.262))
    polsino = ciambella((0, 0, 0), 0.046, 0.046, 0.026, 14, 6)
    polsino = sposta(polsino, Matrix.Translation(spalla + polso) @ Matrix.Rotation(math.radians(-14), 4, "X"))
    braccio = crea_oggetto("braccio_" + nome, [(sopra, materiali["maniche"])], spalla, busto)
    # da qui in poi le misure partono dalla spalla, che è il perno del pezzo sopra
    giu = Matrix.Translation(-spalla)
    parti = [(sposta(sotto, giu), materiali["maniche"]), (sposta(polsino, giu), materiali["bordi"])]
    avambraccio = crea_oggetto("avambraccio_" + nome, parti, gomito, braccio)

    # mano a manopola: palmo e pollice fusi insieme; il pollice guarda in avanti
    palmo = ellissoide(polso + Vector((0, -0.012, -0.06)), (0.056, 0.066, 0.072), 18, 12)
    pollice = tubo([polso + Vector((-lato * 0.012, -0.05, -0.03)), polso + Vector((-lato * 0.026, -0.092, -0.052))],
                   [0.027, 0.024], 12, 3)
    dal_gomito = Matrix.Translation(-gomito)
    palmo = sposta(palmo, dal_gomito)
    pollice = sposta(pollice, dal_gomito)
    mano = crea_oggetto("mano_" + nome, [(fondi([palmo, pollice], 240, 0.008, 5), materiali["pelle"])], polso - gomito,
                        avambraccio)
    return braccio, mano


def crea_gamba(lato, radice, materiali):
    nome = "sx"
    if lato < 0:
        nome = "dx"
    anca = Vector((lato * 0.108, 0, ALTEZZA_ANCHE))
    linea = [anca + Vector((0, 0, -0.01)), anca + Vector((lato * 0.006, 0, -0.12)), anca + Vector((lato * 0.01, 0, -0.215))]
    pantalone = tubo(linea, [0.104, 0.102, 0.096], 14, 1)
    risvolto = ciambella(anca + Vector((lato * 0.01, 0, -0.235)), 0.078, 0.078, 0.028, 16, 6)
    # scarpe grosse, con le punte un po' in fuori
    in_fuori = Matrix.Translation(anca + Vector((lato * 0.012, 0, 0))) @ Matrix.Rotation(lato * math.radians(9), 4, "Z")
    punta = ellissoide((0, -0.088, -0.298), (0.094, 0.112, 0.062), 18, 10)
    tallone = ellissoide((0, 0.012, -0.282), (0.086, 0.09, 0.076), 18, 10)
    scarpa = sposta(fondi([punta, tallone], 300, 0.01, 6), in_fuori)
    suola = tornio([(0, 0.024), (0.085, 0.024), (0.104, 0.012), (0.106, -0.004), (0.1, -0.02), (0, -0.022)], 18, 1, 2.3, 1.6)
    suola = sposta(suola, in_fuori @ Matrix.Translation((0, -0.046, -0.338)))
    pezzi = [(pantalone, materiali["pantaloni"]), (risvolto, materiali["pantaloni"]), (scarpa, materiali["scarpe"]),
             (suola, materiali["suole"])]
    return crea_oggetto("gamba_" + nome, pezzi, anca, radice)


def occhiali(montatura):
    """Occhiali tondi, dal centro della testa."""
    pezzi = []
    in_piedi = Matrix.Rotation(math.radians(90), 4, "X")
    for lato in (1, -1):
        lente = ciambella((0, 0, 0), 0.078, 0.078, 0.011, 20, 6)
        giro = Matrix.Translation((lato * 0.137, -0.35, ALTEZZA_OCCHI)) @ Matrix.Rotation(lato * math.radians(12), 4, "Z") @ in_piedi
        pezzi.append((sposta(lente, giro), montatura))
        pezzi.append((tubo([(lato * 0.213, -0.332, -0.02), (lato * 0.32, -0.25, -0.02), (lato * 0.385, -0.02, -0.02)],
                           [0.01, 0.01, 0.01], 6, 2), montatura))
    pezzi.append((tubo([(-0.06, -0.366, -0.025), (0, -0.372, -0.012), (0.06, -0.366, -0.025)], [0.01, 0.01, 0.01], 6, 2), montatura))
    return pezzi


def occhiali_da_sole():
    montatura = materiale("montatura_scura", "#2A2426")
    lenti = materiale("lenti", "#3B2F55")
    pezzi = []
    for lato in (1, -1):
        giro = Matrix.Translation((lato * 0.14, -0.352, ALTEZZA_OCCHI - 0.004)) @ Matrix.Rotation(lato * math.radians(13), 4, "Z")
        pezzi.append((sposta(scatola_morbida((0, 0, 0), (0.102, 0.013, 0.08), 0.86, 3), giro), montatura))
        pezzi.append((sposta(scatola_morbida((0, -0.007, -0.005), (0.084, 0.013, 0.061), 0.88, 3), giro), lenti))
        pezzi.append((tubo([(lato * 0.228, -0.326, 0.01), (lato * 0.325, -0.24, 0.0), (lato * 0.385, -0.02, -0.02)],
                           [0.014, 0.013, 0.012], 8, 2), montatura))
    pezzi.append((tubo([(-0.06, -0.37, 0.012), (0, -0.377, 0.018), (0.06, -0.37, 0.012)], [0.013] * 3, 8, 2), montatura))
    return pezzi


# ------------------------------------------------------------------ vestiti, zaini e tazza
# Misure dal perno del busto: nel sito basta appenderli a "busto". La tazza parte invece dal palmo della mano.

def punto_torace(giro, altezza, fuori=0.0):
    """Il punto della felpa a una certa altezza. giro 0 = davanti, 90 = verso sx, 180 = dietro."""
    altezze = []
    raggi = []
    for raggio, z in reversed(PROFILO_TORACE):
        altezze.append(z)
        raggi.append(raggio)
    raggio = float(np.interp(altezza, altezze, raggi)) + fuori
    g = math.radians(giro)
    norma = (abs(math.sin(g)) ** 2.3 + abs(math.cos(g)) ** 2.3) ** (1 / 2.3)
    return raggio * math.sin(g) / norma, -raggio * math.cos(g) / norma * 0.84, altezza


def piano_piano(numero, da, a):
    """Da 0 a 1 mentre il numero va da `da` ad `a`, senza spigoli."""
    quota = min(1, max(0, (numero - da) / (a - da)))
    return quota * quota * (3 - 2 * quota)


def aggiungi_chiave(oggetto, nome, posti):
    """Una seconda forma dello stesso pezzo: nel sito si passa dall'una all'altra con un numero da 0 a 1."""
    if oggetto.data.shape_keys is None:
        oggetto.shape_key_add(name="Basis")
    chiave = oggetto.shape_key_add(name=nome)
    for indice in range(len(posti)):
        chiave.data[indice].co = posti[indice]
    chiave.value = 0


def siedi(oggetto, dove_va):
    """La forma che un vestito prende da seduti. `dove_va` dice, per ogni punto in piedi, dove finisce."""
    posti = []
    for vertice in oggetto.data.vertices:
        posti.append(dove_va(vertice.co.x, vertice.co.y, vertice.co.z))
    aggiungi_chiave(oggetto, "seduta", posti)


def mantello_da_seduti(x, y, z):
    """Seduti, il mantello cade dritto lungo la schiena: largo com'è in piedi passerebbe attraverso lo schienale."""
    schiena = 0.25
    if y > schiena:
        y = schiena + (y - schiena) * 0.4
    return x, y, z


def zaino_da_seduti(x, y, z):
    """Contro uno schienale lo zaino si schiaccia; le bretelle, davanti, restano dove sono."""
    schiena = 0.2
    if y > schiena:
        y = schiena + (y - schiena) * 0.72
    return x, y, z


def orlo_da_seduti(x, y, z):
    """Sedendosi, l'orlo davanti si alza e si appoggia sulle cosce: se resta dov'è, le gambe lo tagliano."""
    davanti = piano_piano(-y, 0.0, 0.13)
    fianco = 0.105                                      # dal centro a ogni gamba
    dalla_coscia = min(1, abs(abs(x) - fianco) / fianco)
    quanto = 0.108 - 0.035 * dalla_coscia ** 2          # tra una coscia e l'altra la stoffa scende un po'
    return x, y, z + davanti * quanto * min(1, max(0, (0.3 - z) / 0.29))


def fascia_torace(sopra, sotto, fuori):
    """Una striscia di stoffa che gira tutto attorno alla felpa."""
    alto = -punto_torace(0, sopra)[1] / 0.84
    basso = -punto_torace(0, sotto)[1] / 0.84
    profilo = [(0, sopra), (alto, sopra), (alto + fuori, sopra - 0.006), (basso + fuori, sotto + 0.006), (basso, sotto),
               (0, sotto)]
    return tornio(profilo, 32, 1, 2.3, 0.84)


def sciarpa():
    lana = materiale("lana_sciarpa", "#D9812F")
    righe = materiale("righe_sciarpa", "#FFF3DC")
    pezzi = [(ciambella((0, 0.0, 0.458), 0.205, 0.19, 0.06, 32, 12, inclina=0.03), lana)]
    pezzi.append((ciambella((0, -0.006, 0.495), 0.19, 0.178, 0.045, 32, 10, inclina=0.05), lana))
    lembi = [(0.085, 0.13, -0.236, 5), (0.012, 0.23, -0.252, -4)]
    for x, fondo, y, storto in lembi:
        su = Matrix.Translation((x, y, 0.43)) @ Matrix.Rotation(math.radians(storto), 4, "Y")
        lungo = (0.43 - fondo) / 2
        pezzi.append((sposta(scatola_morbida((0, 0, -lungo), (0.05, 0.02, lungo), 0.3, 3), su), lana))
        for riga in (0.05, 0.085):
            z = -2 * lungo + riga
            pezzi.append((sposta(scatola_morbida((0, 0, z), (0.0515, 0.022, 0.009), 0.3, 2), su), righe))
        for frangia in range(4):
            dove = -0.036 + 0.024 * frangia
            filo = tubo([(dove, 0, -2 * lungo + 0.01), (dove, 0, -2 * lungo - 0.028)], [0.009, 0.008], 6, 1)
            pezzi.append((sposta(filo, su), righe))
    return pezzi


def felpa_con_cappuccio():
    """La felpa c'è già: questa le aggiunge la fascia sul petto e la stella."""
    crema = materiale("fascia_felpa", "#FFF3DC")
    riga = materiale("riga_felpa", "#B8432F")
    pezzi = [(fascia_torace(0.315, 0.2, 0.008), crema)]
    pezzi.append((fascia_torace(0.327, 0.311, 0.012), riga))
    pezzi.append((fascia_torace(0.204, 0.188, 0.012), riga))
    pezzi.append((sposta(stella(0.06, 0.02), Matrix.Translation((0, -0.2, 0.256))), riga))
    return pezzi


def cravatta():
    seta = materiale("seta", "#2B4F87")
    riga = materiale("righe_seta", "#F0B93A")
    pezzi = [(ellissoide((0, -0.232, 0.415), (0.042, 0.028, 0.034), 14, 8), seta)]
    # la lama segue la pancia: stretta sotto il nodo, larga in fondo, con la punta
    larghezze = [(0.4, 0.024), (0.33, 0.034), (0.26, 0.044), (0.2, 0.05), (0.175, 0.03), (0.155, 0.002)]
    strisce = []
    for z, largo in larghezze:
        avanti = min(punto_torace(0, z)[1] - 0.03, -0.23)
        strisce.append([(-largo, avanti + 0.006, z), (0, avanti, z), (largo, avanti + 0.006, z)])
    pezzi.append((foglio(strisce, 0.02), seta))
    for z in (0.33, 0.26):
        largo = float(np.interp(z, [0.2, 0.26, 0.33, 0.4], [0.05, 0.044, 0.034, 0.024]))
        avanti = min(punto_torace(0, z)[1] - 0.03, -0.23)
        obliqua = [[(-largo, avanti - 0.001, z + 0.004), (largo, avanti - 0.001, z + 0.034)],
                   [(-largo, avanti - 0.001, z - 0.014), (largo, avanti - 0.001, z + 0.016)]]
        pezzi.append((foglio(obliqua, 0.024), riga))
    return pezzi


def camice_da_seduti(x, y, z):
    """Sbottonato, da seduti si apre: i due lembi scivolano di fianco alle cosce. Dietro non scende sotto la sedia."""
    giro = math.degrees(math.atan2(x, -y))
    lato = math.copysign(1, giro)
    giro = abs(giro)
    if giro < 95:
        si_apre = piano_piano(0.27 - z, 0, 0.17)
        stretto = 1 - 0.58 * si_apre                    # quanto resta largo il lembo
        felpa = punto_torace(giro, max(z, 0))
        staccato = math.hypot(x, y) - math.hypot(felpa[0], felpa[1])
        nuovo = 95 - (95 - giro) * stretto
        x, y, _ = punto_torace(lato * nuovo, max(z, 0), staccato)
        z = z + 0.05 * si_apre * (1 - giro / 95)
    if z < 0:
        z = z * 0.7
    return x, y, z


def camice():
    tela = materiale("tela_camice", "#FBFAF5")
    bottoni = materiale("bottoni", "#4F7390")
    # aperto davanti: in alto si allarga come un colletto, in fondo si allarga un po'
    altezze = [0.44, 0.4, 0.34, 0.27, 0.19, 0.1, 0.02, -0.06, -0.12]
    aperture = [44, 36, 26, 19, 16, 16, 18, 22, 26]
    fuori = [0.03, 0.026, 0.024, 0.022, 0.022, 0.024, 0.032, 0.085, 0.1]
    righe = []
    for indice in range(len(altezze)):
        riga = []
        for passo in range(37):
            giro = aperture[indice] + (360 - 2 * aperture[indice]) * passo / 36
            riga.append(punto_torace(giro, max(altezze[indice], 0.0), fuori[indice]))
        abbassata = []
        for x, y, _ in riga:
            abbassata.append((x, y, altezze[indice]))
        righe.append(abbassata)
    pezzi = [(foglio(righe, 0.018), tela)]
    for lato in (1, -1):
        # il risvolto del colletto
        risvolto = []
        for z, giro_dentro, giro_fuori in ((0.45, 40, 62), (0.38, 32, 58), (0.32, 24, 44), (0.27, 19, 24)):
            risvolto.append([punto_torace(lato * giro_dentro, z, 0.048), punto_torace(lato * giro_fuori, z, 0.05)])
        pezzi.append((foglio(risvolto, 0.016), tela))
        tasca = []
        for z in (0.12, 0.03):
            tasca.append([punto_torace(lato * 34, z, 0.038), punto_torace(lato * 48, z, 0.04), punto_torace(lato * 62, z, 0.038)])
        pezzi.append((foglio(tasca, 0.016), tela))
    for z in (0.22, 0.14, 0.06):
        pezzi.append((ellissoide(punto_torace(21, z, 0.036), (0.013, 0.01, 0.013), 10, 6), bottoni))
    return pezzi


def zaino():
    tela = materiale("tela_zaino", "#C9573F")
    tasche = materiale("tasche_zaino", "#8E3B32")
    fibbie = materiale("fibbie", "#F0C060")
    pezzi = [(scatola_morbida((0, 0.275, 0.2), (0.175, 0.105, 0.21), 0.5, 4), tela)]
    pezzi.append((scatola_morbida((0, 0.37, 0.11), (0.125, 0.05, 0.085), 0.5, 3), tasche))
    pezzi.append((scatola_morbida((0, 0.365, 0.33), (0.15, 0.035, 0.05), 0.5, 3), tasche))
    pezzi.append((scatola_morbida((0, 0.42, 0.155), (0.022, 0.012, 0.02), 0.4, 2), fibbie))
    pezzi.append((tubo([(-0.05, 0.27, 0.4), (-0.03, 0.28, 0.45), (0.03, 0.28, 0.45), (0.05, 0.27, 0.4)], [0.013] * 4, 8, 3), tasche))
    for lato in (1, -1):
        linea = [(lato * 0.12, 0.19, 0.41), (lato * 0.15, 0.12, 0.49), (lato * 0.165, 0.0, 0.505),
                 (lato * 0.15, -0.12, 0.45)]
        for giro, z in ((48, 0.36), (50, 0.27), (62, 0.18), (90, 0.11), (130, 0.08)):
            linea.append(punto_torace(lato * giro, z, 0.018))
        pezzi.append((tubo(linea, [0.026] * len(linea), 10, 2), tasche))
    return pezzi


def mantello():
    stoffa = materiale("stoffa_mantello", "#B5303C")
    oro = materiale("fermaglio", "#E5AE34")
    righe = []
    for passo in range(9):
        quota = passo / 8
        raggio = 0.235 + 0.15 * quota ** 0.8
        mezzo_giro = 68 - 6 * quota
        riga = []
        for colonna in range(33):
            a = math.radians(mezzo_giro * (colonna / 16 - 1))
            piega = 0.032 * quota * math.cos(8 * a)
            riga.append(((raggio * 1.05 + piega) * math.sin(a), 0.03 + (raggio + piega) * math.cos(a), 0.455 - 0.68 * quota))
        righe.append(riga)
    pezzi = [(foglio(righe, 0.02), stoffa)]
    pezzi.append((ciambella((0, 0.012, 0.462), 0.198, 0.18, 0.05, 32, 10, inclina=0.03), stoffa))
    pezzi.append((sposta(stella(0.062, 0.03), Matrix.Translation((0, -0.226, 0.425))), oro))
    return pezzi


def tazza():
    """Nell'origine c'è il palmo: la tazza gli sta davanti, con il manico verso la mano."""
    smalto = materiale("smalto", "#F6EBDD")
    riga = materiale("riga_tazza", "#C9573F")
    caffe = materiale("caffe", "#5B3424")
    centro = (0.0, -0.085, 0.03)
    corpo = tornio([(0, 0.052), (0.05, 0.052), (0.06, 0.068), (0.067, 0.066), (0.066, 0.0), (0.06, -0.056), (0.05, -0.066),
                    (0, -0.066)], 24, 1, 2.0)
    pezzi = [(sposta(corpo, Matrix.Translation(centro)), smalto)]
    pezzi.append((ellissoide((centro[0], centro[1], centro[2] + 0.052), (0.057, 0.057, 0.006), 18, 6), caffe))
    pezzi.append((ciambella((centro[0], centro[1], centro[2] - 0.012), 0.0645, 0.0645, 0.006, 24, 6, alto=2.4), riga))
    manico = ciambella((0, 0, 0), 0.036, 0.036, 0.011, 16, 8)
    in_piedi = Matrix.Translation((0.062, -0.085, 0.028)) @ Matrix.Rotation(math.radians(90), 4, "X")
    pezzi.append((sposta(manico, in_piedi), smalto))
    return pezzi


# ------------------------------------------------------------------ le cose delle animazioni
# Non si comprano: compaiono in mano, o sopra la testa, mentre una persona scrive, legge, beve o ha un'idea.
# Quelle in mano hanno l'origine nel palmo. Tutte guardano verso -y.

def matita():
    """La punta è in basso, un po' in avanti: come la tiene chi scrive."""
    giallo = materiale("matita", "#E9B24A")
    legno = materiale("legno_matita", "#EBCFA4")
    punta = materiale("punta_matita", "#33302E")
    gomma = materiale("gomma_matita", "#D9786C")
    inclina = Matrix.Rotation(math.radians(-24), 4, "X")
    pezzi = [(tubo([(0, 0, 0.15), (0, 0, -0.07)], [0.017, 0.017], 8, 1), giallo),
             (tornio([(0, -0.068), (0.0175, -0.07), (0.007, -0.108), (0, -0.109)], 8, 1, 2.0), legno),
             (tornio([(0, -0.1), (0.0085, -0.104), (0.002, -0.124), (0, -0.125)], 8, 1, 2.0), punta),
             (tubo([(0, 0, 0.16), (0, 0, 0.178)], [0.019, 0.018], 8, 1), gomma)]
    girati = []
    for forma, colore in pezzi:
        girati.append((sposta(forma, inclina), colore))
    return girati


def pagine_aperte(largo, alto, colore_copertina):
    """Un libro aperto, sdraiato: la rilegatura va da davanti a dietro, le pagine sono un po' bombate."""
    copertina = materiale(colore_copertina[0], colore_copertina[1])
    carta = materiale("carta", "#FBF6EA")
    scritte = materiale("righe_carta", "#A9B4B8")
    righe_carta = []
    righe_copertina = []
    for y in (-alto / 2, 0, alto / 2):
        riga = []
        sotto = []
        for passo in range(-6, 7):
            x = largo / 2 * passo / 6
            gobba = 0.03 * math.sin(math.pi * min(1, abs(passo) / 6 * 1.15)) + 0.012 * abs(passo) / 6
            riga.append((x * 0.95, y * 0.94, gobba + 0.012))
            sotto.append((x, y, 0.014 * abs(passo) / 6 - 0.006))
        righe_carta.append(riga)
        righe_copertina.append(sotto)
    pezzi = [(foglio(righe_copertina, 0.012), copertina), (foglio(righe_carta, 0.02), carta)]
    for lato in (1, -1):
        for numero in range(4):
            y = alto * (0.3 - 0.2 * numero)
            lungo = 0.36
            if numero == 3:
                lungo = 0.24
            linea = []
            for quota in (0.1, 0.1 + lungo / 2, 0.1 + lungo):
                gobba = 0.03 * math.sin(math.pi * min(1, quota * 2 * 1.15)) + 0.012 * quota * 2
                linea.append((lato * largo * quota * 0.95, y, gobba + 0.0235))
            pezzi.append((tubo(linea, [0.0035, 0.0035, 0.0035], 4, 1), scritte))
    return pezzi


def quaderno():
    return pagine_aperte(0.4, 0.27, ("copertina_quaderno", "#2F6166"))


def libro():
    return pagine_aperte(0.42, 0.29, ("copertina_libro", "#BC6350"))


def borraccia():
    corpo = materiale("borraccia", "#6FA39A")
    tappo = materiale("tappo_borraccia", "#F3E7D3")
    return [(tornio([(0, 0.11), (0.035, 0.108), (0.052, 0.085), (0.055, 0.04), (0.055, -0.07), (0.048, -0.09), (0, -0.092)],
                    18, 1, 2.0), corpo),
            (tornio([(0, 0.152), (0.024, 0.15), (0.028, 0.135), (0.028, 0.108), (0, 0.106)], 14, 1, 2.0), tappo)]


def lampadina():
    """L'idea, sopra la testa. L'origine è in basso."""
    vetro = materiale("lampadina", "#FFD35C", 1.2)
    metallo = materiale("attacco_lampadina", "#8C8F94")
    return [(tornio([(0, 0.27), (0.05, 0.262), (0.088, 0.225), (0.097, 0.18), (0.08, 0.13), (0.045, 0.09), (0.04, 0.065),
                     (0, 0.06)], 20, 2, 2.0), vetro),
            (tornio([(0, 0.072), (0.042, 0.07), (0.042, 0.02), (0.022, 0.0), (0, -0.002)], 16, 1, 2.0), metallo)]


def zeta():
    """La Z di chi dorme, in piedi."""
    blu = materiale("zeta", "#5B7FA6")
    linea = [(-0.05, 0, 0.06), (0.05, 0, 0.06), (-0.05, 0, -0.06), (0.05, 0, -0.06)]
    pezzi = []
    for numero in range(3):
        pezzi.append((tubo([linea[numero], linea[numero + 1]], [0.016, 0.016], 8, 1), blu))
    return pezzi


def nota_musicale():
    viola = materiale("nota_musicale", "#7A4E57")
    return [(sposta(ellissoide((0, 0, 0), (0.042, 0.022, 0.031), 14, 8), Matrix.Rotation(math.radians(-20), 4, "Y")), viola),
            (tubo([(0.036, 0, 0.01), (0.036, 0, 0.15)], [0.009, 0.009], 8, 1), viola),
            (tubo([(0.036, 0, 0.15), (0.07, 0, 0.12), (0.082, 0, 0.075)], [0.013, 0.011, 0.007], 8, 2), viola)]


def domanda():
    """Il punto interrogativo di chi non ha capito."""
    rosso = materiale("domanda", "#C9573F")
    linea = [(-0.052, 0, 0.11), (-0.035, 0, 0.155), (0.012, 0, 0.17), (0.05, 0, 0.135), (0.035, 0, 0.085), (0, 0, 0.055),
             (0, 0, 0.012)]
    return [(tubo(linea, [0.018] * len(linea), 10, 3), rosso), (ellissoide((0, 0, -0.045), (0.022, 0.022, 0.022), 12, 8), rosso)]


COSE = {
    "matita": matita,
    "quaderno": quaderno,
    "libro": libro,
    "borraccia": borraccia,
    "lampadina": lampadina,
    "zeta": zeta,
    "nota_musicale": nota_musicale,
    "domanda": domanda,
}


# gli id del catalogo che non vanno sulla testa
ACCESSORI = {
    "occhiali_da_sole": occhiali_da_sole,
    "sciarpa": sciarpa,
    "felpa_con_cappuccio": felpa_con_cappuccio,
    "cravatta": cravatta,
    "camice": camice,
    "zaino": zaino,
    "mantello": mantello,
    "tazza": tazza,
}


# Le persone delle bozze e della demo: servono anche a controllare che il modello rappresenti tutti.
PERSONE = {
    "Maya": {"pelle": "bruna", "capelli": "codini", "colore_capelli": "nero", "maglia": "#D3A24C", "maniche": "#F3E7D3",
             "pantaloni": "#3F5573"},
    "Jordan": {"pelle": "scura", "capelli": "corti", "colore_capelli": "nero", "maglia": "#4F7390", "maniche": "#4F7390",
               "pantaloni": "#B9A88C"},
    "Priya": {"pelle": "ambrata", "capelli": "lunghi", "colore_capelli": "nero", "maglia": "#BC6350", "maniche": "#BC6350",
              "pantaloni": "#3B4A60"},
    "Theo": {"pelle": "chiara", "capelli": "ciuffo", "colore_capelli": "rame", "maglia": "#6C8468", "maniche": "#F3E7D3",
             "pantaloni": "#4A4F58", "occhiali": True},
    "Amira": {"pelle": "olivastra", "capelli": "velo", "colore_velo": "#C78C84", "maglia": "#2F6166", "maniche": "#2F6166",
              "pantaloni": "#4A4F58"},
    "Luis": {"pelle": "rosata", "capelli": "ricci", "colore_capelli": "castano", "maglia": "#7A4E57", "maniche": "#7A4E57",
             "pantaloni": "#3F5573"},
}


def crea_avatar(nome, cappello=None):
    """Un personaggio completo. Ridà un dizionario con tutti i pezzi, per nome."""
    persona = PERSONE[nome]
    colori = {"pelle": PELLI[persona["pelle"]], "maglia": persona["maglia"], "maniche": persona["maniche"],
              "pantaloni": persona["pantaloni"]}
    if persona["capelli"] == "velo":
        colori["capelli"] = persona["colore_velo"]
    else:
        colori["capelli"] = COLORI_CAPELLI[persona["colore_capelli"]]
        colori["sopracciglia"] = colori["capelli"]
    materiali = crea_materiali(colori)
    if persona["capelli"] == "velo":
        materiali["capelli"].node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.65

    radice = aggiungi_alla_scena("radice", None, (0, 0, 0), None)
    pezzi = {"radice": radice}
    busto = crea_busto(radice, materiali)
    pezzi["busto"] = busto
    pezzi.update(crea_testa(busto, materiali, persona))
    pezzi["braccio_sx"], pezzi["mano_sx"] = crea_braccio(1, busto, materiali)
    pezzi["braccio_dx"], pezzi["mano_dx"] = crea_braccio(-1, busto, materiali)
    pezzi["gamba_sx"] = crea_gamba(1, radice, materiali)
    pezzi["gamba_dx"] = crea_gamba(-1, radice, materiali)
    pezzi["schiena"] = aggiungi_alla_scena("schiena", None, (0, 0.21, 0.26), busto)

    if "occhiali" in persona:
        pezzi["occhiali"] = crea_oggetto("occhiali", occhiali(materiali["montatura"]), genitore=pezzi["aggancio_testa"])
    if cappello is not None:
        pezzi["cappello"] = crea_cappello(cappello, pezzi["aggancio_testa"])
        pezzi["capelli"].data.shape_keys.key_blocks["cappello"].value = 1
    return pezzi


# ------------------------------------------------------------------ la mascotte
# Un omino tutto di un colore, con la testa a goccia: la punta è il termometro della streak.
# A zero pende di lato come un berretto da notte, poi si raddrizza, poi diventa alta e chiara come una fiamma.

# "fiamma": "no" = la goccia di quando è spenta; "testa" = la testa stessa sale in una fiamma; "sopra" = la fiamma è un
# pezzo a sé, un po' staccato dalla fascetta, e nel sito ondeggia.
STATI_MASCOTTE = {
    "assonnato": {"corpo": "#93A9AE", "punta": "#C9D6D5", "basso": "#93A9AE", "luce": 0.0, "fiamma": "no",
                  "spalle": 0.125, "torace": 0.165, "vita": 0.2, "bicipite": 0.052, "gamba": 0.2, "occhi": "chiusi",
                  "bocca": "piccola", "fascia": False},
    "allegro": {"corpo": "#F0812F", "punta": "#FFDD6B", "basso": "#DE5426", "luce": 0.12, "fiamma": "testa",
                "spalle": 0.15, "torace": 0.19, "vita": 0.182, "bicipite": 0.056, "gamba": 0.25, "occhi": "aperti",
                "bocca": "sorriso", "fascia": False},
    "sgargiante": {"corpo": "#F0592B", "punta": "#FFE071", "basso": "#B8321F", "luce": 0.3, "fiamma": "sopra",
                   "spalle": 0.215, "torace": 0.245, "vita": 0.165, "bicipite": 0.074, "gamba": 0.31, "occhi": "aperti",
                   "bocca": "aperta", "fascia": True},
}

LUNGHEZZA_GOCCIA = 0.3
CURVA_GOCCIA = 7.2    # la punta ricade di lato, come un berretto da notte

# I profili delle fiamme: (raggio, altezza) dalla punta in giù, dal centro della testa e dalla fascetta.
TESTA_FIAMMA = [(0, 0.76), (0.018, 0.72), (0.05, 0.62), (0.105, 0.48), (0.185, 0.33), (0.252, 0.19), (0.284, 0.06),
                (0.285, -0.05), (0.255, -0.155), (0.16, -0.235), (0, -0.265)]
TESTA_TONDA = [(0, 0.17), (0.15, 0.155), (0.235, 0.115), (0.279, 0.05), (0.285, -0.05), (0.255, -0.155),
               (0.16, -0.235), (0, -0.265)]
FIAMMA_SOPRA = [(0, 0.74), (0.02, 0.695), (0.055, 0.6), (0.115, 0.485), (0.205, 0.36), (0.295, 0.24), (0.332, 0.14),
                (0.3, 0.045), (0.215, -0.01), (0, -0.025)]


def fiamma(profilo, comincia, onda, rilievo):
    """Una fiamma sola, che sale a S. Sotto "comincia" resta liscia e dritta: lì c'è la faccia.

    Tre lingue appena in rilievo le girano intorno salendo: danno il movimento senza rompere la sagoma.
    """
    cima = profilo[0][1]
    vertici, facce = tornio(profilo, 40, 4, 2.0, 0.94)
    mossi = []
    for x, y, z in vertici:
        quota = min(1, max(0, (z - comincia) / (cima - comincia)))
        giro = math.atan2(y, x)
        lingue = 1 + rilievo * math.sin(math.pi * quota) * math.cos(3 * giro + 6 * quota)
        di_lato = -onda * math.sin(1.5 * math.pi * quota) * (0.35 + 0.65 * quota)
        mossi.append((x * lingue + di_lato, y * lingue, z))
    return mossi, facce


def testa_a_goccia(lunghezza, curva):
    """Una palla che in alto si allunga in una punta, piegata verso sx quanto dice "curva"."""
    profilo = [(0, 0.2 + lunghezza), (0.026, 0.188 + lunghezza), (0.055, 0.14 + lunghezza * 0.85), (0.1, 0.16 + lunghezza * 0.45),
               (0.19, 0.17), (0.265, 0.06), (0.285, -0.05), (0.255, -0.155), (0.16, -0.235), (0, -0.265)]
    vertici, facce = tornio(profilo, 32, 3, 2.1, 0.95)
    inizio_piega = 0.12
    piegati = []
    for x, y, z in vertici:
        if z > inizio_piega and curva > 0:
            # la parte alta segue un arco di cerchio invece di salire dritta
            angolo = curva * (z - inizio_piega) ** 1.0 * min(1, (z - inizio_piega) / 0.2)
            raggio = (z - inizio_piega) / max(angolo, 0.0001)
            z_nuovo = inizio_piega + raggio * math.sin(angolo) - x * math.sin(angolo)
            x = raggio * (1 - math.cos(angolo)) + x * math.cos(angolo)
            z = z_nuovo
        piegati.append((x, y, z))
    return piegati, facce


def sfuma_colore(oggetto, sotto, sopra, da, a, luce):
    """Colora i vertici: "sotto" fino all'altezza "da", poi passa piano a "sopra" fino ad "a"."""
    basso = Vector(colore_lineare(sotto))
    alto = Vector(colore_lineare(sopra))
    colori = oggetto.data.color_attributes.new("sfumatura", "FLOAT_COLOR", "POINT")
    for indice in range(len(oggetto.data.vertices)):
        quanto = min(1, max(0, (oggetto.data.vertices[indice].co.z - da) / (a - da)))
        colori.data[indice].color = basso.lerp(alto, quanto * quanto * (3 - 2 * quanto))
    nodi = oggetto.data.materials[0].node_tree
    lettore = nodi.nodes.new("ShaderNodeVertexColor")
    lettore.layer_name = "sfumatura"
    nodi.links.new(lettore.outputs["Color"], nodi.nodes["Principled BSDF"].inputs["Base Color"])
    if luce > 0:
        nodi.links.new(lettore.outputs["Color"], nodi.nodes["Principled BSDF"].inputs["Emission Color"])
        nodi.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = luce


def crea_mascotte(stato):
    """Sid nello stato scelto. Stessi nomi dei pezzi degli avatar, così si anima allo stesso modo."""
    misure = STATI_MASCOTTE[stato]
    corpo = materiale("corpo", misure["corpo"])
    corpo_gambe = materiale("corpo_gambe", misure["basso"])
    chiaro = materiale("dettagli", "#F6ECD9")
    sportivo = materiale("sportivo", "#1F5B63")
    scuro = materiale("occhi", COLORI_BASE["occhi"])
    materiali = {"bocca": materiale("bocca", "#421619"), "denti": materiale("denti", COLORI_BASE["denti"]),
                 "lingua": materiale("lingua", COLORI_BASE["lingua"])}
    anche = misure["gamba"] + 0.05
    spalle = misure["spalle"]
    atletico = misure["bicipite"] > 0.07

    radice = aggiungi_alla_scena("radice", None, (0, 0, 0), None)
    pezzi = {"radice": radice}

    # busto: da pera (assonnato) a trapezio con le spalle larghe (sgargiante)
    altezza = 0.34
    if atletico:
        altezza = 0.4
    forme = [tornio([(0, altezza + 0.05), (spalle * 0.55, altezza + 0.035), (spalle, altezza - 0.03), (misure["torace"], altezza - 0.12),
                     ((misure["torace"] + misure["vita"]) / 2, altezza * 0.42), (misure["vita"], 0.09), (misure["vita"] * 1.02, 0.02),
                     (misure["vita"] * 0.8, -0.045), (0, -0.065)], 32, 3, 2.3, 0.8)]
    if atletico:
        for lato in (1, -1):
            forme.append(ellissoide((lato * 0.095, -0.132, altezza - 0.12), (0.098, 0.068, 0.072), 18, 12))
            forme.append(ellissoide((lato * 0.215, 0, altezza - 0.055), (0.085, 0.08, 0.085), 18, 12))
    tronco = sposta(fondi(forme, 1000, 0.011, 4), Matrix.Translation((0, 0, anche)))
    if atletico:
        pantaloncini = tornio([(0, 0.105), (0.13, 0.105), (0.178, 0.098), (0.186, 0.085), (0.188, 0.02), (0.15, -0.055), (0, -0.07)], 32, 2, 2.3, 0.84)
    corpo_busto = materiale("corpo_busto", misure["corpo"])
    pezzi["busto"] = crea_oggetto("busto", [(tronco, corpo_busto)], (0, 0, anche), radice)
    sfuma_colore(pezzi["busto"], misure["basso"], misure["corpo"], 0, altezza, 0)

    if atletico:
        crea_oggetto("pantaloncini", [(pantaloncini, sportivo)], genitore=pezzi["busto"])

    # testa
    collo = altezza + 0.02
    centro = 0.225
    if misure["fiamma"] == "no":
        forma = testa_a_goccia(LUNGHEZZA_GOCCIA, CURVA_GOCCIA)
    elif misure["fiamma"] == "testa":
        forma = fiamma(TESTA_FIAMMA, 0.1, 0.075, 0.07)
    else:
        forma = tornio(TESTA_TONDA, 32, 3, 2.1, 0.95)
    albero = BVHTree.FromPolygons(forma[0], forma[1])
    corpo_testa = materiale("corpo_testa", misure["corpo"])
    testa_messa = sposta(forma, Matrix.Translation((0, 0, collo + centro)))
    testa = crea_oggetto("testa", [(testa_messa, corpo_testa)], (0, 0, collo), pezzi["busto"])
    if misure["fiamma"] == "no":
        # la punta che pende: il colore cambia di lato, quindi si misura prima di piegare
        dritta = testa_a_goccia(LUNGHEZZA_GOCCIA, 0)
        for indice in range(len(testa.data.vertices)):
            testa.data.vertices[indice].co.z = dritta[0][indice][2] + centro
        sfuma_colore(testa, misure["corpo"], misure["punta"], centro + 0.14, centro + 0.2 + LUNGHEZZA_GOCCIA, 0)
        for indice in range(len(testa.data.vertices)):
            testa.data.vertices[indice].co.z = forma[0][indice][2] + centro
    elif misure["fiamma"] == "testa":
        sfuma_colore(testa, misure["corpo"], misure["punta"], centro - 0.05, centro + 0.62, misure["luce"])
    else:
        sopra = fiamma(FIAMMA_SOPRA, 0.06, 0.12, 0.13)
        posto = centro + 0.12
        messa = sposta(sopra, Matrix.Translation((0, 0, posto)))
        pezzi["fiamma"] = crea_oggetto("fiamma", [(messa, materiale("fiamma", misure["punta"]))], (0, 0, posto), testa)
        sfuma_colore(pezzi["fiamma"], "#F2672A", misure["punta"], 0, 0.6, misure["luce"])
    pezzi["testa"] = testa
    su = Matrix.Translation((0, 0, centro))
    pezzi["occhi"] = crea_oggetto("occhi", occhi_mascotte(misure["occhi"], albero, su, scuro, materiali["denti"]), (0, -0.27, centro), testa)
    crea_bocca_mascotte(misure["bocca"], albero, materiali, pezzi)

    if misure["fascia"]:
        # una fascetta da corsa sulla fronte, che segue la testa
        fascia = tornio([(0, 0.116), (0.21, 0.116), (0.243, 0.112), (0.258, 0.1), (0.279, 0.066), (0.281, 0.052), (0.25, 0.046),
                         (0, 0.046)], 36, 2, 2.1, 0.95)
        fascia = sposta(fascia, Matrix.Translation((0, 0, centro)))
        pezzi["fascia"] = crea_oggetto("fascia", [(fascia, sportivo)], genitore=testa)

    for lato, nome in ((1, "sx"), (-1, "dx")):
        braccio, mano = braccio_mascotte(lato, nome, misure, altezza, pezzi["busto"], corpo, sportivo)
        pezzi["braccio_" + nome] = braccio
        pezzi["mano_" + nome] = mano
        pezzi["gamba_" + nome] = gamba_mascotte(lato, nome, misure["gamba"], anche, radice, corpo_gambe, chiaro, sportivo)
    return pezzi


def occhi_mascotte(tipo, albero, su, scuro, bianco):
    pezzi = []
    for lato in (1, -1):
        if tipo == "chiusi":
            # due archi rivolti in basso: dorme tranquillo
            punti = [(lato * 0.06, -0.022), (lato * 0.078, -0.042), (lato * 0.104, -0.05), (lato * 0.13, -0.042), (lato * 0.148, -0.022)]
            pezzi.append((sposta(tubo(linea_sulla_faccia(albero, punti, 0.002), [0.0085, 0.0105, 0.0115, 0.0105, 0.0085], 8, 3), su), scuro))
        else:
            occhio = appoggia(albero, ellissoide((0, 0, 0), (0.036, 0.015, 0.06), 16, 10), lato * 0.096, -0.02)
            luce = appoggia(albero, ellissoide((0.011, -0.013, 0.024), (0.012, 0.005, 0.016), 10, 6), lato * 0.096, -0.02)
            pezzi.append((sposta(occhio, su), scuro))
            pezzi.append((sposta(luce, su), bianco))
    return pezzi


def crea_bocca_mascotte(tipo, albero, materiali, pezzi):
    centro_bocca = (0, -0.27, 0.225 - 0.12)
    al_centro = Matrix.Translation((0, 0.27, 0.12))
    bocca = aggiungi_alla_scena("bocca", None, centro_bocca, pezzi["testa"])
    larga = 0.075
    if tipo == "piccola":
        larga = 0.03
    punti = [(-larga, -0.108), (-larga * 0.55, -0.108 - larga * 0.32), (0, -0.108 - larga * 0.45), (larga * 0.55, -0.108 - larga * 0.32), (larga, -0.108)]
    sorriso = tubo(linea_sulla_faccia(albero, punti, 0.001), [0.007, 0.009, 0.01, 0.009, 0.007], 8, 2)
    pezzi["bocca"] = bocca
    pezzi["bocca_chiusa"] = crea_oggetto("bocca_chiusa", [(sposta(sorriso, al_centro), materiali["bocca"])], genitore=bocca)
    forme = forma_bocca_aperta(albero, Matrix.Translation((0, 0.27, 0.12)), materiali, -0.095)
    pezzi["bocca_aperta"] = crea_oggetto("bocca_aperta", forme, genitore=bocca)
    bocca_aperta(pezzi, 0)
    if tipo == "aperta":
        bocca_aperta(pezzi, 0.9)


def braccio_mascotte(lato, nome, misure, altezza, busto, corpo, sportivo):
    grosso = misure["bicipite"]
    spalla = Vector((lato * (misure["spalle"] + 0.015), 0, altezza - 0.055))
    linea = [spalla, spalla + Vector((lato * 0.05, 0, -0.085)), spalla + Vector((lato * 0.066, -0.006, -0.16)),
             spalla + Vector((lato * 0.07, -0.022, -0.235))]
    # bicipite e avambraccio: due pienezze con il gomito più stretto in mezzo
    forma = tubo(linea, [grosso, grosso * 1.08, 0.05, 0.05 + (grosso - 0.05) * 0.6], 16, 3)
    parti = [(forma, corpo)]
    if misure["fascia"]:
        polsino = ciambella((0, 0, 0), 0.056, 0.056, 0.014, 16, 7, alto=2.2)
        parti.append((sposta(polsino, Matrix.Translation(linea[3]) @ Matrix.Rotation(math.radians(-10), 4, "X")), sportivo))
    braccio = crea_oggetto("braccio_" + nome, parti, spalla, busto)
    polso = Vector((lato * 0.072, -0.028, -0.26))
    palmo = ellissoide(polso + Vector((0, -0.008, -0.045)), (0.056, 0.062, 0.064), 18, 12)
    pollice = tubo([polso + Vector((-lato * 0.01, -0.045, -0.02)), polso + Vector((-lato * 0.022, -0.082, -0.036))], [0.026, 0.023], 12, 3)
    mano = crea_oggetto("mano_" + nome, [(fondi([palmo, pollice], 240, 0.008, 5), corpo)], polso, braccio)
    return braccio, mano


def gamba_mascotte(lato, nome, lunga, anche, radice, corpo, chiaro, sportivo):
    anca = Vector((lato * 0.088, 0, anche))
    fondo = -anche + 0.07
    linea = [anca + Vector((0, 0, -0.01)), anca + Vector((lato * 0.008, 0, fondo * 0.5)), anca + Vector((lato * 0.01, 0, fondo))]
    gamba = tubo(linea, [0.084, 0.076, 0.062], 14, 2)
    in_fuori = Matrix.Translation((anca.x + lato * 0.012, 0, 0)) @ Matrix.Rotation(lato * math.radians(12), 4, "Z")
    scarpa = fondi([ellissoide((0, -0.07, 0.06), (0.08, 0.098, 0.056), 18, 10), ellissoide((0, 0.012, 0.075), (0.074, 0.078, 0.07), 18, 10)],
                   300, 0.01, 6)
    suola = tornio([(0, 0.022), (0.075, 0.022), (0.09, 0.011), (0.092, -0.004), (0.086, -0.018), (0, -0.02)], 18, 1, 2.3, 1.6)
    parti = [(gamba, corpo), (sposta(scarpa, in_fuori), chiaro), (sposta(suola, in_fuori @ Matrix.Translation((0, -0.036, 0.02))), chiaro)]
    if lunga > 0.3:
        # la gamba corta dei pantaloncini
        parti.append((tubo([linea[0], linea[0] + Vector((lato * 0.006, 0, -0.06))], [0.094, 0.096], 16, 2), sportivo))
        parti.append((ciambella(linea[0] + Vector((lato * 0.008, 0, -0.105)), 0.082, 0.082, 0.021, 20, 8), sportivo))
    return crea_oggetto("gamba_" + nome, parti, anca, radice)


# ------------------------------------------------------------------ le mascotte dei gruppi
# Animali e creature inventate. Ognuna deve avere una sagoma sua, riconoscibile anche a 48 pixel.
# I pezzi si chiamano come quelli di Sid, così nel sito valgono le stesse animazioni. Chi non ha un pezzo
# (la lumaca non ha braccia) semplicemente non lo muove.
# Qui tutte le misure partono da terra: ci pensa "monta" a contarle dal perno del genitore.


def posto_da_terra(pezzo):
    """Dove sta il perno di un pezzo: la somma dei perni di tutti i suoi genitori."""
    posto = Vector((0, 0, 0))
    while pezzo is not None:
        posto = posto + pezzo.location
        pezzo = pezzo.parent
    return posto


def monta(pezzi, nome, parti, perno, genitore):
    """Come crea_oggetto, ma forme e perno si misurano da terra."""
    partenza = posto_da_terra(pezzi[genitore])
    indietro = Matrix.Translation(-partenza)
    spostate = []
    for forma, colore in parti:
        spostate.append((sposta(forma, indietro), colore))
    pezzi[nome] = crea_oggetto(nome, spostate, Vector(perno) - partenza, pezzi[genitore])


def monta_vuoto(pezzi, nome, perno, genitore):
    """Un perno senza niente attaccato."""
    partenza = posto_da_terra(pezzi[genitore])
    pezzi[nome] = aggiungi_alla_scena(nome, None, Vector(perno) - partenza, pezzi[genitore])


def inizia_creatura(colori):
    """La radice, i materiali di tutti (occhi, bocca) e quelli di questa creatura."""
    materiali = {}
    for nome in ("occhi", "luce_occhi", "bocca", "denti", "lingua"):
        materiali[nome] = materiale(nome, COLORI_BASE[nome])
    for nome in colori:
        materiali[nome] = materiale(nome, colori[nome])
    return {"radice": aggiungi_alla_scena("radice", None, (0, 0, 0), None)}, materiali


def palla(x, y, z, largo, profondo, alto):
    """Un ellissoide ben tondo, da fondere con altri."""
    return ellissoide((x, y, z), (largo, profondo, alto), 24, 16)


def pallina(x, y, z, largo, profondo, alto):
    """Un ellissoide con meno facce, per i pezzi piccoli che restano da soli."""
    return ellissoide((x, y, z), (largo, profondo, alto), 14, 9)


def doppio(forma):
    """Il pezzo e la sua copia speculare, in una forma sola."""
    vertici, facce = unisci([forma, specchia(forma)])
    if len(forma) == 2:
        return vertici, facce
    normali = list(forma[2])
    for x, y, z in forma[2]:
        normali.append((-x, y, z))
    return vertici, facce, normali


def albero_di(forma):
    """Serve ad appoggiare occhi e bocca sulla pelle."""
    return BVHTree.FromPolygons(forma[0], forma[1])


def occhi_creatura(pezzi, materiali, albero, x, z, largo, alto):
    """Due occhi lucidi con il riflesso, a distanza x dal centro."""
    parti = []
    for lato in (1, -1):
        occhio = ellissoide((0, 0, 0), (largo, largo * 0.42, alto), 14, 9)
        luce = ellissoide((largo * 0.3, -largo * 0.36, alto * 0.4), (largo * 0.34, largo * 0.14, alto * 0.27), 8, 5)
        parti.append((appoggia(albero, occhio, lato * x, z), materiali["occhi"]))
        parti.append((appoggia(albero, luce, lato * x, z), materiali["luce_occhi"]))
    punto, _ = sulla_faccia(albero, 0, z)
    monta(pezzi, "occhi", parti, punto, "testa")


def bocca_creatura(pezzi, materiali, albero, z, larga, grossa=0.009):
    """La bocca chiusa (un sorriso) e quella aperta, come quelle di Sid."""
    centro, _ = sulla_faccia(albero, 0, z)
    monta_vuoto(pezzi, "bocca", centro, "testa")
    punti = [
        (-larga, z),
        (-larga * 0.55, z - larga * 0.32),
        (0, z - larga * 0.42),
        (larga * 0.55, z - larga * 0.32),
        (larga, z),
    ]
    raggi = [grossa * 0.7, grossa * 0.9, grossa, grossa * 0.9, grossa * 0.7]
    sorriso = tubo(linea_sulla_faccia(albero, punti, 0.001), raggi, 6, 2)
    monta(pezzi, "bocca_chiusa", [(sorriso, materiali["bocca"])], centro, "bocca")
    aperta = forma_bocca_aperta(albero, Matrix.Identity(4), materiali, z)
    monta(pezzi, "bocca_aperta", aperta, centro, "bocca")
    bocca_aperta(pezzi, 0)


def braccia_creatura(pezzi, spalla, polso, raggi, mano, colore, colore_mani):
    """Le due braccia appese alle spalle. "raggi" = spalla, gomito, polso; "mano" = raggio della mano."""
    for lato, nome in ((1, "sx"), (-1, "dx")):
        sopra = Vector((lato * spalla[0], spalla[1], spalla[2]))
        sotto = Vector((lato * polso[0], polso[1], polso[2]))
        gomito = (sopra + sotto) / 2 + Vector((lato * 0.02, 0.01, 0))
        monta(pezzi, "braccio_" + nome, [(tubo([sopra, gomito, sotto], raggi, 12, 3), colore)], sopra, "busto")
        verso = (sotto - sopra).normalized()
        palmo = sotto + verso * mano * 0.7
        monta(
            pezzi,
            "mano_" + nome,
            [(ellissoide(palmo, (mano, mano, mano * 1.08), 14, 9), colore_mani)],
            sotto,
            "braccio_" + nome,
        )


def gambe_creatura(pezzi, anca, grossa, piede, colore, colore_piedi):
    """Due gambe corte. "piede" = mezza larghezza, mezza lunghezza, altezza."""
    for lato, nome in ((1, "sx"), (-1, "dx")):
        sopra = Vector((lato * anca[0], anca[1], anca[2]))
        gamba = tubo([sopra, (sopra.x, sopra.y, piede[2] * 0.8)], [grossa, grossa * 0.88], 14, 2)
        scarpa = ellissoide((0, -piede[1] * 0.35, piede[2] * 0.5), piede, 16, 10)
        # sotto è piatta: poggia per terra
        vertici = []
        for x, y, z in scarpa[0]:
            vertici.append((x, y, max(z, 0)))
        in_fuori = Matrix.Translation((sopra.x, sopra.y, 0)) @ Matrix.Rotation(lato * math.radians(14), 4, "Z")
        parti = [(gamba, colore), (sposta((vertici, scarpa[1]), in_fuori), colore_piedi)]
        monta(pezzi, "gamba_" + nome, parti, sopra, "radice")


def cuscino(contorno, spessore, y=0.0, passi=3):
    """Una sagoma piatta (x, z) con i bordi tondi: orecchie, ali, stelle. "passi" smussa gli angoli del contorno."""
    chiuso = [contorno[-1]] + contorno + [contorno[0], contorno[1]]
    morbido = curva_morbida(chiuso, passi)[passi : -passi - 1]
    quanti = len(morbido)
    centro_x = 0
    centro_z = 0
    for x, z in morbido:
        centro_x += x / quanti
        centro_z += z / quanti
    # anelli dal davanti al dietro: quanto si stringe verso il centro e quanto sporge
    vertici = [(centro_x, y - spessore / 2, centro_z)]
    for stretto, fuori in ((0.6, -0.5), (0.88, -0.4), (1, 0), (0.88, 0.4), (0.6, 0.5)):
        for x, z in morbido:
            vertici.append(
                (centro_x + (x - centro_x) * stretto, y + spessore * fuori, centro_z + (z - centro_z) * stretto)
            )
    vertici.append((centro_x, y + spessore / 2, centro_z))
    return vertici, facce_a_anelli(5, quanti)


def toppa(albero, x, z, largo, alto, spessore=0.012, spicchi=22):
    """Una macchia ovale appoggiata sul davanti: segue la pelle e ha il bordo pulito."""
    punto, _ = sulla_faccia(albero, x, z, spessore)
    vertici = [tuple(punto)]
    for lontano in (0.4, 0.75, 0.93, 1):
        fuori = spessore * math.sqrt(1 - lontano**2) + 0.002  # mai a filo, o il bordo viene seghettato
        for spicchio in range(spicchi):
            giro = 2 * math.pi * spicchio / spicchi
            punto, _ = sulla_faccia(
                albero, x + largo * lontano * math.cos(giro), z + alto * lontano * math.sin(giro), fuori
            )
            vertici.append(tuple(punto))
    # il fondo resta nascosto dentro la pelle
    punto, _ = sulla_faccia(albero, x, z, -0.03)
    vertici.append(tuple(punto))
    return vertici, facce_a_anelli(4, spicchi)


def sasso(centro, misure, seme, inclina=0.0, spicchi=18, anelli=12):
    """Un masso: una palla spianata da tagli in direzioni a caso, ma sempre le stesse per lo stesso "seme"."""
    caso = np.random.default_rng(seme)
    tagli = []
    for _ in range(13):
        verso = Vector(caso.normal(size=3)).normalized()
        tagli.append((verso, caso.uniform(0.76, 0.9)))
    vertici, facce = ellissoide((0, 0, 0), (1, 1, 1), spicchi, anelli)
    tagliati = []
    for vertice in vertici:
        punto = Vector(vertice)
        for verso, distanza in tagli:
            sporge = punto.dot(verso) - distanza
            if sporge > 0:
                punto = punto - verso * sporge * 0.85
        tagliati.append((punto.x * misure[0], punto.y * misure[1], punto.z * misure[2]))
    return sposta((tagliati, facce), Matrix.Translation(centro) @ Matrix.Rotation(math.radians(inclina), 4, "Y"))


def sposta_creatura(pezzi, x):
    """Le facce si costruiscono al centro; chi ha il corpo tutto da una parte si centra alla fine."""
    for figlio in pezzi["radice"].children:
        figlio.location.x += x


def assolotto():
    """Testa larga e piatta, tre ciuffi rosa per lato, coda con la pinna."""
    pezzi, m = inizia_creatura({"corpo": "#F2A7B5", "chiaro": "#FBDDDD", "ciuffi": "#C23E68"})
    tronco = fondi(
        [
            palla(0, 0, 0.36, 0.2, 0.17, 0.24),
            palla(0, 0.02, 0.22, 0.215, 0.18, 0.15),
            tubo(
                [(0, 0.12, 0.2), (0.2, 0.24, 0.13), (0.4, 0.22, 0.17), (0.52, 0.16, 0.33)],
                [0.12, 0.09, 0.06, 0.03],
                14,
                4,
            ),
        ],
        900,
    )
    pinna = tubo(
        [(0.17, 0.235, 0.19), (0.33, 0.245, 0.215), (0.48, 0.19, 0.31), (0.55, 0.15, 0.42)],
        [0.045, 0.052, 0.04, 0.018],
        10,
        3,
    )
    pancia = toppa(albero_di(tronco), 0, 0.33, 0.115, 0.15)
    monta(pezzi, "busto", [(tronco, m["corpo"]), (pancia, m["chiaro"]), (pinna, m["ciuffi"])], (0, 0, 0.14), "radice")
    testa = fondi([palla(0, 0, 0.77, 0.36, 0.26, 0.22), palla(0, -0.08, 0.7, 0.33, 0.22, 0.15)], 1100)
    parti = [(testa, m["corpo"])]
    for giro, lunga in ((58, 0.27), (24, 0.32), (-10, 0.26)):
        verso = Vector((math.cos(math.radians(giro)), 0.12, math.sin(math.radians(giro))))
        base = Vector((0.27, 0.06, 0.79)) + verso * 0.03
        forme = [
            tubo(
                [base, base + verso * lunga * 0.6, base + verso * lunga + Vector((0, 0, 0.05))],
                [0.035, 0.034, 0.02],
                10,
                3,
            )
        ]
        traverso = Vector((-verso.z, 0, verso.x))
        for passo in (0.45, 0.68, 0.9):
            for lato in (1, -1):
                centro = base + verso * lunga * passo + traverso * lato * 0.042
                forme.append(ellissoide(centro, (0.032, 0.026, 0.032), 10, 7))
        parti.append((doppio(fondi(forme, 200, 0.01, 3)), m["ciuffi"]))
    monta(pezzi, "testa", parti, (0, 0, 0.56), "busto")
    albero = albero_di(testa)
    occhi_creatura(pezzi, m, albero, 0.225, 0.79, 0.034, 0.042)
    bocca_creatura(pezzi, m, albero, 0.715, 0.1)
    braccia_creatura(pezzi, (0.17, -0.01, 0.48), (0.27, -0.06, 0.3), [0.055, 0.05, 0.042], 0.05, m["corpo"], m["corpo"])
    gambe_creatura(pezzi, (0.12, 0, 0.17), 0.085, (0.085, 0.12, 0.075), m["corpo"], m["corpo"])
    return pezzi


def rana():
    """Larga e bassa, con due occhi che sporgono in cima."""
    pezzi, m = inizia_creatura({"corpo": "#78AC3E", "chiaro": "#F2EBC4", "zampe": "#5C8C2F"})
    tronco = fondi([palla(0, 0.02, 0.27, 0.33, 0.26, 0.24)], 600)
    pancia = palla(0, -0.09, 0.25, 0.235, 0.185, 0.2)
    monta(pezzi, "busto", [(tronco, m["corpo"]), (pancia, m["chiaro"])], (0, 0, 0.1), "radice")
    testa = fondi(
        [
            palla(0, -0.02, 0.55, 0.36, 0.27, 0.19),
            palla(0.2, -0.07, 0.73, 0.125, 0.12, 0.125),
            palla(-0.2, -0.07, 0.73, 0.125, 0.12, 0.125),
        ],
        1200,
    )
    monta(pezzi, "testa", [(testa, m["corpo"])], (0, 0, 0.42), "busto")
    albero = albero_di(testa)
    parti = []
    for lato in (1, -1):
        parti.append(
            (appoggia(albero, ellissoide((0, 0, 0), (0.088, 0.03, 0.088), 18, 10), lato * 0.2, 0.755), m["chiaro"])
        )
        parti.append(
            (appoggia(albero, ellissoide((0, -0.02, 0), (0.054, 0.022, 0.06), 14, 9), lato * 0.2, 0.755), m["occhi"])
        )
        parti.append(
            (
                appoggia(albero, ellissoide((0.018, -0.037, 0.025), (0.018, 0.008, 0.017), 8, 5), lato * 0.2, 0.755),
                m["luce_occhi"],
            )
        )
    monta(pezzi, "occhi", parti, (0, -0.2, 0.75), "testa")
    bocca_creatura(pezzi, m, albero, 0.56, 0.2, 0.011)
    braccia_creatura(
        pezzi, (0.25, -0.14, 0.33), (0.22, -0.27, 0.1), [0.065, 0.055, 0.045], 0.055, m["corpo"], m["zampe"]
    )
    for lato, nome in ((1, "sx"), (-1, "dx")):
        coscia = fondi([palla(lato * 0.33, 0.03, 0.19, 0.13, 0.19, 0.17)], 260, 0.012, 3)
        dita = []
        for largo in (-0.08, 0, 0.08):
            dita.append(tubo([(lato * 0.35, -0.08, 0.04), (lato * 0.38 + largo, -0.24, 0.035)], [0.05, 0.035], 10, 2))
        monta(
            pezzi,
            "gamba_" + nome,
            [(coscia, m["corpo"]), (fondi(dita, 260, 0.01, 3), m["zampe"])],
            (lato * 0.3, 0.05, 0.2),
            "radice",
        )
    return pezzi


def lumaca():
    """Di profilo, con la faccia girata verso di noi: chiocciola a spirale e occhi in cima alle antenne."""
    pezzi, m = inizia_creatura({"corpo": "#EBCB87", "guscio": "#7A57A6"})
    piede = fondi(
        [
            tubo(
                [(-0.83, 0, 0.045), (-0.58, 0, 0.08), (-0.28, 0, 0.095), (-0.08, 0, 0.1), (-0.01, -0.02, 0.22)],
                [0.035, 0.085, 0.105, 0.11, 0.1],
                16,
                4,
            )
        ],
        600,
    )
    # la chiocciola è un tubo arrotolato che si stringe verso il centro
    spirale = []
    raggi = []
    for passo in range(33):
        quanto = passo / 32
        giro = math.radians(-60 + 800 * quanto)
        lontano = 0.225 * (1 - quanto) ** 1.05
        spirale.append((-0.45 - lontano * math.cos(giro), 0.01 - 0.05 * quanto, 0.44 + lontano * math.sin(giro)))
        raggi.append(0.125 * (1 - quanto) ** 0.8 + 0.028)
    monta(pezzi, "busto", [(piede, m["corpo"]), (tubo(spirale, raggi, 12, 2), m["guscio"])], (0, 0, 0.02), "radice")
    collo = tubo([(-0.02, -0.02, 0.2), (0, -0.03, 0.4)], [0.105, 0.11], 16, 2)
    testa = fondi([collo, palla(0, -0.05, 0.55, 0.19, 0.17, 0.165)], 700)
    antenna = tubo([(0.08, -0.05, 0.66), (0.12, -0.06, 0.78), (0.15, -0.07, 0.88)], [0.034, 0.028, 0.03], 10, 3)
    monta(pezzi, "testa", [(testa, m["corpo"]), (doppio(antenna), m["corpo"])], (-0.01, -0.02, 0.24), "busto")
    parti = [
        (doppio(ellissoide((0.15, -0.075, 0.93), (0.075, 0.07, 0.075), 18, 11)), m["luce_occhi"]),
        (doppio(pallina(0.15, -0.125, 0.935, 0.042, 0.03, 0.046)), m["occhi"]),
    ]
    for x in (0.163, -0.137):
        parti.append((ellissoide((x, -0.152, 0.955), (0.013, 0.007, 0.014), 8, 5), m["luce_occhi"]))
    monta(pezzi, "occhi", parti, (0, -0.07, 0.93), "testa")
    bocca_creatura(pezzi, m, albero_di(testa), 0.55, 0.085)
    sposta_creatura(pezzi, 0.33)
    return pezzi


def drago():
    """Corna, ali e coda: un cucciolo di drago rosso con la pancia a scaglie."""
    pezzi, m = inizia_creatura({"corpo": "#C8443A", "chiaro": "#F4D79C", "ali": "#7C2740"})
    tronco = fondi(
        [
            palla(0, 0, 0.42, 0.18, 0.16, 0.22),
            palla(0, -0.01, 0.29, 0.225, 0.2, 0.2),
            tubo(
                [(0, 0.12, 0.22), (-0.18, 0.26, 0.12), (-0.38, 0.22, 0.12), (-0.5, 0.12, 0.25)],
                [0.13, 0.095, 0.065, 0.035],
                14,
                4,
            ),
        ],
        760,
    )
    parti = [(tronco, m["corpo"])]
    albero = albero_di(tronco)
    for altezza, largo in ((0.475, 0.078), (0.4, 0.104), (0.32, 0.12), (0.24, 0.112)):
        parti.append((toppa(albero, 0, altezza, largo, 0.032, 0.018, 18), m["chiaro"]))
    parti.append((cuscino([(-0.5, 0.2), (-0.62, 0.31), (-0.57, 0.48), (-0.44, 0.35)], 0.055, 0.11, 4), m["ali"]))
    contorno = [
        (0.1, 0.4),
        (0.26, 0.66),
        (0.44, 0.8),
        (0.62, 0.76),
        (0.6, 0.62),
        (0.53, 0.53),
        (0.45, 0.55),
        (0.4, 0.44),
        (0.3, 0.46),
        (0.22, 0.34),
    ]
    osso = tubo(
        [(0.1, 0.16, 0.42), (0.28, 0.16, 0.68), (0.45, 0.16, 0.8), (0.63, 0.16, 0.75)],
        [0.034, 0.033, 0.03, 0.022],
        8,
        3,
    )
    parti.append((doppio(cuscino(contorno, 0.04, 0.17, 1)), m["ali"]))
    parti.append((doppio(osso), m["ali"]))
    monta(pezzi, "busto", parti, (0, 0, 0.2), "radice")
    testa = fondi([palla(0, 0, 0.84, 0.25, 0.22, 0.21), palla(0, -0.12, 0.77, 0.2, 0.18, 0.135)], 860)
    parti = [(testa, m["corpo"])]
    corno = tubo([(0.13, 0.03, 0.98), (0.19, 0.06, 1.1), (0.18, 0.08, 1.22)], [0.055, 0.042, 0.012], 12, 3)
    orecchio = cuscino([(0.2, 0.88), (0.35, 0.99), (0.43, 0.96), (0.37, 0.81), (0.22, 0.75)], 0.055, 0.04)
    parti.append((doppio(corno), m["chiaro"]))
    parti.append((doppio(orecchio), m["ali"]))
    for y, z, alto in ((-0.06, 1.05, 0.05), (0.06, 1.06, 0.06), (0.17, 0.98, 0.055)):
        parti.append((pallina(0, y, z, 0.026, 0.045, alto), m["ali"]))
    albero = albero_di(testa)
    for lato in (1, -1):
        parti.append(
            (appoggia(albero, ellissoide((0, 0, 0), (0.015, 0.006, 0.011), 8, 5), lato * 0.05, 0.83), m["ali"])
        )
    monta(pezzi, "testa", parti, (0, 0, 0.62), "busto")
    occhi_creatura(pezzi, m, albero, 0.135, 0.885, 0.036, 0.055)
    bocca_creatura(pezzi, m, albero, 0.76, 0.105)
    braccia_creatura(
        pezzi, (0.155, -0.03, 0.52), (0.25, -0.1, 0.38), [0.05, 0.046, 0.04], 0.046, m["corpo"], m["corpo"]
    )
    gambe_creatura(pezzi, (0.13, 0, 0.2), 0.1, (0.095, 0.14, 0.08), m["corpo"], m["corpo"])
    return pezzi


def leprecervo():
    """Il jackalope delle leggende americane: una lepre con le corna da cervo."""
    pezzi, m = inizia_creatura({"corpo": "#EADBC4", "chiaro": "#FFF8EA", "corna": "#6E4630", "rosa": "#E58F86"})
    tronco = fondi([palla(0, 0.01, 0.39, 0.15, 0.14, 0.21), palla(0, 0.02, 0.24, 0.185, 0.165, 0.16)], 600)
    petto = []
    for x, z, raggio in (
        (0, 0.5, 0.085),
        (0.07, 0.47, 0.07),
        (-0.07, 0.47, 0.07),
        (0.04, 0.4, 0.07),
        (-0.04, 0.4, 0.07),
        (0, 0.33, 0.055),
    ):
        petto.append(palla(x, -0.105, z, raggio, 0.075, raggio))
    parti = [
        (tronco, m["corpo"]),
        (fondi(petto, 350, 0.01, 3), m["chiaro"]),
        (pallina(0.05, 0.2, 0.22, 0.085, 0.08, 0.085), m["chiaro"]),
    ]
    monta(pezzi, "busto", parti, (0, 0, 0.16), "radice")
    testa = fondi(
        [
            palla(0, 0, 0.77, 0.215, 0.2, 0.2),
            palla(0.09, -0.07, 0.7, 0.13, 0.13, 0.11),
            palla(-0.09, -0.07, 0.7, 0.13, 0.13, 0.11),
        ],
        900,
    )
    parti = [(testa, m["corpo"])]
    inclina = Matrix.Translation((0.075, 0.04, 0.93)) @ Matrix.Rotation(math.radians(7), 4, "Y")
    orecchio = sposta(
        tubo([(0, 0, 0), (0, 0, 0.18), (0, 0, 0.36), (0, 0, 0.44)], [0.045, 0.07, 0.058, 0.03], 14, 3), inclina
    )
    dentro = sposta(
        cuscino(
            [
                (0, 0.03),
                (0.034, 0.12),
                (0.042, 0.24),
                (0.024, 0.37),
                (0, 0.42),
                (-0.024, 0.37),
                (-0.042, 0.24),
                (-0.034, 0.12),
            ],
            0.06,
            -0.045,
            2,
        ),
        inclina,
    )
    parti.append((doppio(orecchio), m["corpo"]))
    parti.append((doppio(dentro), m["rosa"]))
    corno = [
        tubo(
            [(0.14, -0.02, 0.9), (0.25, -0.02, 1.0), (0.35, -0.02, 1.1), (0.37, -0.02, 1.26)],
            [0.034, 0.032, 0.029, 0.018],
            10,
            4,
        ),
        tubo([(0.25, -0.02, 1.0), (0.24, -0.03, 1.13)], [0.026, 0.016], 10, 3),
        tubo([(0.34, -0.02, 1.08), (0.46, -0.03, 1.15)], [0.026, 0.016], 10, 3),
    ]
    parti.append((doppio(fondi(corno, 420, 0.009, 2)), m["corna"]))
    albero = albero_di(testa)
    parti.append((appoggia(albero, ellissoide((0, 0, 0), (0.03, 0.018, 0.022), 12, 8), 0, 0.755), m["rosa"]))
    monta(pezzi, "testa", parti, (0, 0, 0.58), "busto")
    occhi_creatura(pezzi, m, albero, 0.115, 0.81, 0.034, 0.05)
    bocca_creatura(pezzi, m, albero, 0.69, 0.055)
    braccia_creatura(
        pezzi, (0.125, -0.01, 0.47), (0.2, -0.07, 0.29), [0.046, 0.043, 0.04], 0.046, m["corpo"], m["corpo"]
    )
    gambe_creatura(pezzi, (0.1, 0, 0.18), 0.08, (0.07, 0.17, 0.07), m["corpo"], m["corpo"])
    return pezzi


def nuvola():
    """Una nuvoletta con gli stivali da pioggia gialli."""
    pezzi, m = inizia_creatura({"corpo": "#B9E0EE", "stivali": "#F3C531", "guance": "#EE9FBF"})
    monta_vuoto(pezzi, "busto", (0, 0, 0.28), "radice")
    sbuffi = [
        palla(0, 0, 0.56, 0.3, 0.24, 0.27),
        palla(0.31, 0.02, 0.48, 0.2, 0.18, 0.18),
        palla(-0.31, 0.02, 0.46, 0.19, 0.18, 0.17),
        palla(0.17, 0.02, 0.8, 0.2, 0.19, 0.19),
        palla(-0.16, 0.02, 0.76, 0.18, 0.18, 0.17),
        palla(0.02, 0.1, 0.86, 0.17, 0.16, 0.17),
        palla(-0.4, 0.02, 0.62, 0.11, 0.12, 0.11),
        palla(0.4, 0.02, 0.66, 0.12, 0.12, 0.12),
        palla(0, 0, 0.38, 0.33, 0.2, 0.12),
    ]
    testa = fondi(sbuffi, 1700, 0.012, 4)
    parti = [(testa, m["corpo"])]
    albero = albero_di(testa)
    for lato in (1, -1):
        parti.append(
            (appoggia(albero, ellissoide((0, 0, 0), (0.045, 0.01, 0.028), 14, 7), lato * 0.2, 0.52), m["guance"])
        )
    monta(pezzi, "testa", parti, (0, 0, 0.32), "busto")
    occhi_creatura(pezzi, m, albero, 0.12, 0.6, 0.036, 0.058)
    bocca_creatura(pezzi, m, albero, 0.53, 0.06)
    braccia_creatura(pezzi, (0.4, -0.04, 0.44), (0.5, -0.09, 0.3), [0.05, 0.045, 0.042], 0.055, m["corpo"], m["corpo"])
    gambe_creatura(pezzi, (0.13, 0, 0.34), 0.05, (0.095, 0.14, 0.085), m["corpo"], m["stivali"])
    for lato, nome in ((1, "sx"), (-1, "dx")):
        gambale = tubo([(lato * 0.13, 0, 0.2), (lato * 0.13, 0, 0.07)], [0.075, 0.072], 14, 1)
        monta(pezzi, "gambale_" + nome, [(gambale, m["stivali"])], (lato * 0.13, 0, 0.34), "gamba_" + nome)
    return pezzi


def golem():
    """Massi impilati con il muschio in testa e gli occhi accesi."""
    pezzi, m = inizia_creatura(
        {"corpo": "#A39E95", "scuro": "#7F7A74", "muschio": "#86AD3F", "occhi_accesi": "#FFD56B", "petali": "#FFF8EA"}
    )
    parti = [
        (sasso((0, 0, 0.51), (0.36, 0.25, 0.27), 4, 6, 24, 16), m["corpo"]),
        (sasso((0.01, 0.01, 0.24), (0.22, 0.18, 0.14), 9), m["scuro"]),
    ]
    parti.append(
        (
            fondi(
                [palla(0.2, -0.02, 0.73, 0.14, 0.14, 0.05), palla(0.29, -0.04, 0.68, 0.08, 0.11, 0.07)], 200, 0.012, 3
            ),
            m["muschio"],
        )
    )
    monta(pezzi, "busto", parti, (0, 0, 0.24), "radice")
    testa = sasso((0, -0.06, 0.86), (0.23, 0.2, 0.175), 21, -4, 24, 16)
    muschio = fondi(
        [
            palla(0, -0.05, 1.0, 0.17, 0.15, 0.045),
            palla(-0.13, -0.1, 0.965, 0.075, 0.09, 0.07),
            palla(0.09, -0.14, 0.975, 0.07, 0.07, 0.05),
            palla(-0.03, -0.16, 0.985, 0.05, 0.06, 0.04),
        ],
        320,
        0.011,
        3,
    )
    parti = [
        (testa, m["corpo"]),
        (muschio, m["muschio"]),
        (tubo([(0.05, -0.05, 1.01), (0.08, -0.05, 1.12)], [0.013, 0.011], 8, 2), m["muschio"]),
    ]
    for petalo in range(5):
        giro = math.radians(72 * petalo + 18)
        parti.append(
            (
                ellissoide(
                    (0.085 + 0.046 * math.cos(giro), -0.06, 1.16 + 0.046 * math.sin(giro)), (0.032, 0.015, 0.032), 10, 6
                ),
                m["petali"],
            )
        )
    parti.append((ellissoide((0.085, -0.07, 1.16), (0.024, 0.018, 0.024), 10, 6), m["occhi_accesi"]))
    monta(pezzi, "testa", parti, (0, 0, 0.7), "busto")
    albero = albero_di(testa)
    parti = []
    for lato in (1, -1):
        parti.append(
            (appoggia(albero, ellissoide((0, 0, 0), (0.052, 0.02, 0.052), 16, 9), lato * 0.092, 0.875), m["occhi"])
        )
        parti.append(
            (
                appoggia(albero, ellissoide((0, -0.008, 0), (0.039, 0.02, 0.039), 14, 8), lato * 0.092, 0.875),
                m["occhi_accesi"],
            )
        )
    monta(pezzi, "occhi", parti, (0, -0.22, 0.875), "testa")
    bocca_creatura(pezzi, m, albero, 0.79, 0.06)
    for lato, nome in ((1, "sx"), (-1, "dx")):
        spalla = sasso((lato * 0.39, 0, 0.56), (0.13, 0.13, 0.135), 30 + lato, lato * 12)
        pugno = sasso((lato * 0.45, -0.04, 0.27), (0.155, 0.15, 0.175), 40 + lato, lato * -8)
        monta(pezzi, "braccio_" + nome, [(spalla, m["scuro"])], (lato * 0.33, 0, 0.6), "busto")
        monta(pezzi, "mano_" + nome, [(pugno, m["corpo"])], (lato * 0.42, -0.01, 0.43), "braccio_" + nome)
        piede = sasso((lato * 0.155, -0.03, 0.085), (0.125, 0.15, 0.105), 50 + lato)
        vertici = []
        for x, y, z in piede[0]:
            vertici.append((x, y, max(z, 0)))
        monta(pezzi, "gamba_" + nome, [((vertici, piede[1]), m["corpo"])], (lato * 0.14, 0, 0.2), "radice")
    return pezzi


def a_strisce(tubo_intero, spicchi, colori):
    """Colora un tubo a strisce larghe uguali, dalla base alla punta: una forma per ogni colore della lista."""
    vertici, facce = tubo_intero
    anelli = (len(vertici) - 2) // spicchi
    strisce = []
    for _ in colori:
        strisce.append([])
    for faccia in facce:
        anello = (max(faccia) - 1) // spicchi
        quale = min(anello * len(colori) // anelli, len(colori) - 1)
        strisce[quale].append(faccia)
    parti = []
    for indice in range(len(colori)):
        parti.append(((vertici, strisce[indice]), colori[indice]))
    return parti


def panda_rosso():
    """Guanciotte e sopracciglia chiare, zampe scure e una coda a strisce grande quanto lui."""
    pezzi, m = inizia_creatura({"corpo": "#CC5527", "chiaro": "#FBEEDB", "scuro": "#4A2A26", "strisce": "#E9A968"})
    tronco = fondi(
        [
            palla(0, 0, 0.42, 0.145, 0.14, 0.19),
            palla(0, -0.01, 0.29, 0.175, 0.16, 0.18),
            palla(0, 0, 0.58, 0.1, 0.1, 0.1),  # il collo: entra nella testa, o si vede una fessura
        ],
        560,
    )
    parti = [(tronco, m["corpo"]), (toppa(albero_di(tronco), 0, 0.33, 0.115, 0.165), m["scuro"])]
    coda = tubo(
        [
            (0.05, 0.13, 0.2),
            (0.24, 0.21, 0.13),
            (0.42, 0.2, 0.22),
            (0.52, 0.18, 0.42),
            (0.49, 0.17, 0.62),
            (0.44, 0.16, 0.73),
        ],
        [0.075, 0.095, 0.105, 0.1, 0.078, 0.045],
        14,
        4,
    )
    colori = []
    for nome in ("strisce", "corpo", "strisce", "corpo", "strisce", "corpo", "scuro", "scuro"):
        colori.append(m[nome])
    parti.extend(a_strisce(coda, 14, colori))
    monta(pezzi, "busto", parti, (0, 0, 0.16), "radice")
    testa = fondi(
        [
            palla(0, 0, 0.81, 0.255, 0.22, 0.2),
            palla(0.13, -0.03, 0.74, 0.16, 0.17, 0.14),
            palla(-0.13, -0.03, 0.74, 0.16, 0.17, 0.14),
        ],
        900,
    )
    muso = palla(0, -0.18, 0.725, 0.085, 0.075, 0.066)
    albero = albero_di(testa)
    parti = [(testa, m["corpo"]), (muso, m["chiaro"])]
    parti.append((doppio(palla(0.205, 0.03, 0.985, 0.08, 0.045, 0.085)), m["chiaro"]))
    parti.append((doppio(pallina(0.2, -0.005, 0.98, 0.047, 0.025, 0.055)), m["scuro"]))
    for lato in (1, -1):
        parti.append((toppa(albero, lato * 0.18, 0.715, 0.072, 0.062, 0.022), m["chiaro"]))
        parti.append((toppa(albero, lato * 0.1, 0.905, 0.036, 0.022, 0.014, 14), m["chiaro"]))
    davanti = albero_di(unisci([testa, muso]))
    parti.append((appoggia(davanti, ellissoide((0, 0, 0), (0.033, 0.02, 0.023), 14, 8), 0, 0.768), m["scuro"]))
    monta(pezzi, "testa", parti, (0, 0, 0.6), "busto")
    occhi_creatura(pezzi, m, albero, 0.1, 0.82, 0.031, 0.048)
    bocca_creatura(pezzi, m, davanti, 0.722, 0.05, 0.008)
    braccia_creatura(
        pezzi, (0.13, -0.01, 0.53), (0.235, -0.07, 0.3), [0.055, 0.058, 0.055], 0.055, m["scuro"], m["scuro"]
    )
    gambe_creatura(pezzi, (0.1, 0, 0.19), 0.075, (0.08, 0.125, 0.08), m["scuro"], m["scuro"])
    sposta_creatura(pezzi, -0.12)
    return pezzi


def polpo():
    """Testone verde acqua: due tentacoli in alto, che nel sito ondeggiano, e sei su cui sta seduto."""
    pezzi, m = inizia_creatura({"corpo": "#2A9D96", "macchie": "#1F827D", "ventose": "#F2A287"})
    sotto = [palla(0, 0, 0.33, 0.165, 0.15, 0.17)]
    # due davanti, due di lato, due dietro: scendono, si appoggiano e in punta si arricciano
    for lato in (1, -1):
        sotto.append(
            tubo(
                [
                    (lato * 0.07, -0.06, 0.36),
                    (lato * 0.1, -0.17, 0.15),
                    (lato * 0.14, -0.3, 0.07),
                    (lato * 0.17, -0.36, 0.15),
                    (lato * 0.155, -0.31, 0.2),
                ],
                [0.075, 0.075, 0.065, 0.048, 0.034],
                12,
                3,
            )
        )
        sotto.append(
            tubo(
                [
                    (lato * 0.1, 0, 0.34),
                    (lato * 0.24, -0.04, 0.1),
                    (lato * 0.41, -0.06, 0.08),
                    (lato * 0.48, -0.06, 0.18),
                    (lato * 0.41, -0.06, 0.225),
                ],
                [0.08, 0.075, 0.062, 0.045, 0.032],
                12,
                3,
            )
        )
        sotto.append(
            tubo(
                [
                    (lato * 0.09, 0.08, 0.3),
                    (lato * 0.24, 0.22, 0.09),
                    (lato * 0.36, 0.25, 0.13),
                    (lato * 0.37, 0.23, 0.25),
                    (lato * 0.31, 0.22, 0.28),
                ],
                [0.075, 0.065, 0.055, 0.042, 0.03],
                12,
                3,
            )
        )
    gonna = fondi(sotto, 1700, 0.012, 4)
    parti = [(gonna, m["corpo"])]
    ventosa = ellissoide((0, 0, 0), (0.016, 0.008, 0.016), 10, 6)
    albero = albero_di(gonna)
    for x, z in ((0.165, 0.13), (0.485, 0.15)):
        parti.append((doppio(appoggia(albero, ventosa, x, z)), m["ventose"]))
    monta(pezzi, "busto", parti, (0, 0, 0.1), "radice")
    testa = fondi([palla(0, 0, 0.745, 0.255, 0.235, 0.25), palla(0, -0.02, 0.53, 0.195, 0.18, 0.15)], 900)
    parti = [(testa, m["corpo"])]
    albero = albero_di(testa)
    for x, z, largo in ((-0.13, 0.85, 0.024), (0.105, 0.875, 0.031), (0.163, 0.815, 0.018)):
        parti.append((toppa(albero, x, z, largo, largo * 0.95, 0.009, 16), m["macchie"]))
    for lato in (1, -1):
        guancia = ellissoide((0, 0, 0), (0.024, 0.009, 0.016), 12, 7)
        parti.append((appoggia(albero, guancia, lato * 0.165, 0.575), m["ventose"]))
    monta(pezzi, "testa", parti, (0, 0, 0.42), "busto")
    occhi_creatura(pezzi, m, albero, 0.1, 0.635, 0.033, 0.05)
    bocca_creatura(pezzi, m, albero, 0.56, 0.058)
    linea = [
        (0.1, -0.02, 0.38),
        (0.28, -0.05, 0.41),
        (0.4, -0.07, 0.52),
        (0.41, -0.07, 0.66),
        (0.34, -0.07, 0.71),
        (0.29, -0.07, 0.65),
    ]
    tentacolo = tubo(linea, [0.07, 0.066, 0.056, 0.045, 0.036, 0.026], 14, 4)
    albero = albero_di(tentacolo)
    alto = [(tentacolo, m["corpo"])]
    for x, z in ((0.3, 0.435), (0.385, 0.525), (0.4, 0.6)):
        alto.append((appoggia(albero, ventosa, x, z), m["ventose"]))
    for lato, nome in ((1, "sx"), (-1, "dx")):
        parti = []
        for forma, colore in alto:
            if lato == -1:
                forma = specchia(forma)
            parti.append((forma, colore))
        monta(pezzi, "tentacolo_" + nome, parti, (lato * 0.13, -0.02, 0.39), "busto")
    return pezzi


def lenzuolo():
    """Il corpo del fantasma: scende dritto, si allarga in fondo e finisce a onde."""
    spicchi = 64
    # raggio e altezza, dal collo al fondo; l'ultimo rientra, così da sotto non si vede il vuoto
    anelli = [(0.17, 0.72), (0.225, 0.69), (0.235, 0.6), (0.245, 0.48), (0.262, 0.36), (0.285, 0.25)]
    anelli += [(0.28, 0.235), (0.2, 0.3)]
    vertici = [(0, 0, 0.73)]
    for raggio, altezza in anelli:
        quanto = max(0, (0.62 - altezza) / 0.37)  # le pieghe crescono verso il fondo
        for spicchio in range(spicchi):
            giro = 2 * math.pi * spicchio / spicchi
            piega = 1 - 2 * abs(math.sin(4 * giro)) ** 2.6  # lobi tondi in basso, archi in mezzo
            largo = raggio * (1 + 0.06 * quanto * piega)
            z = altezza - 0.04 * quanto * piega
            vertici.append((largo * math.cos(giro), largo * math.sin(giro) * 0.88, z))
    vertici.append((0, 0, 0.42))
    return vertici, facce_a_anelli(len(anelli), spicchi)


def fantasmino():
    """Un lenzuolo che vola, con la sciarpa e il quaderno sotto braccio."""
    pezzi, m = inizia_creatura(
        {"corpo": "#F3F1FA", "lana": "#E0A531", "guance": "#F3AFC2", "quaderno": "#2F57C0", "etichetta": "#F6E9CF"}
    )
    parti = [(lenzuolo(), m["corpo"])]
    parti.append((ciambella((0, 0, 0.665), 0.225, 0.2, 0.045, 32, 12, inclina=0.015), m["lana"]))
    lembi = [
        tubo([(0.12, -0.225, 0.66), (0.135, -0.265, 0.56), (0.12, -0.275, 0.49)], [0.035, 0.045, 0.04], 12, 3),
        tubo([(0.14, -0.215, 0.66), (0.185, -0.26, 0.54), (0.205, -0.265, 0.43)], [0.035, 0.047, 0.043], 12, 3),
    ]
    parti.append((fondi(lembi, 320, 0.01, 3), m["lana"]))
    monta(pezzi, "busto", parti, (0, 0, 0.3), "radice")
    testa = palla(0, 0, 0.8, 0.24, 0.22, 0.255)
    parti = [(testa, m["corpo"])]
    albero = albero_di(testa)
    for lato in (1, -1):
        guancia = ellissoide((0, 0, 0), (0.028, 0.008, 0.017), 12, 7)
        parti.append((appoggia(albero, guancia, lato * 0.155, 0.775), m["guance"]))
    monta(pezzi, "testa", parti, (0, 0, 0.67), "busto")
    occhi_creatura(pezzi, m, albero, 0.085, 0.835, 0.032, 0.053)
    bocca_creatura(pezzi, m, albero, 0.77, 0.052)
    braccia_creatura(pezzi, (0.2, -0.03, 0.58), (0.31, -0.1, 0.42), [0.06, 0.056, 0.05], 0.05, m["corpo"], m["corpo"])
    # il quaderno sta nella mano: quando il fantasmino esulta lo alza con lei
    posto = Matrix.Translation((0.325, -0.125, 0.36)) @ Matrix.Rotation(math.radians(-14), 4, "Y")
    copertina = sposta(scatola_morbida((0, 0, 0), (0.1, 0.02, 0.135), 0.12, 2), posto)
    targa = sposta(scatola_morbida((-0.02, -0.019, 0.045), (0.055, 0.004, 0.028), 0.12, 1), posto)
    dita = ellissoide((0.34, -0.155, 0.385), (0.038, 0.025, 0.036), 12, 8)
    parti = [(copertina, m["quaderno"]), (targa, m["etichetta"]), (dita, m["corpo"])]
    monta(pezzi, "quaderno", parti, (0.31, -0.1, 0.42), "mano_sx")
    return pezzi


# id usato dal sito e dal server, funzione che la crea, nome per le persone
MASCOTTE_GRUPPI = {
    "assolotto": (assolotto, "Axolotl"),
    "rana": (rana, "Frog"),
    "lumaca": (lumaca, "Snail"),
    "drago": (drago, "Dragon"),
    "leprecervo": (leprecervo, "Jackalope"),
    "nuvola": (nuvola, "Cloud"),
    "golem": (golem, "Golem"),
    "panda_rosso": (panda_rosso, "Red panda"),
    "polpo": (polpo, "Octopus"),
    "fantasmino": (fantasmino, "Ghost"),
}


# ------------------------------------------------------------------ pose (nel sito le stesse, ma animate)

def ruota(pezzo, x=0, y=0, z=0):
    """Rotazione in gradi attorno al perno."""
    pezzo.rotation_euler = (math.radians(x), math.radians(y), math.radians(z))


def bocca_aperta(pezzi, quanto):
    """0 = sorriso chiuso, 1 = spalancata. Nel sito "quanto" è il volume della voce."""
    aperta = quanto > 0.08
    pezzi["bocca_chiusa"].hide_render = aperta
    pezzi["bocca_aperta"].hide_render = not aperta
    pezzi["bocca_aperta"].scale = (0.75 + 0.25 * quanto, 1, max(0.15, quanto))


def alza_braccio(pezzi, lato, gradi, allunga=1.0):
    """Alza un braccio di fianco. Le braccia sono corte e la testa è grande: alzandole si allungano, come nei cartoni."""
    verso = 1
    if lato == "sx":
        verso = -1
    ruota(pezzi["braccio_" + lato], x=-12, y=verso * gradi)
    pezzi["braccio_" + lato].scale = (1, 1, allunga)
    pezzi["mano_" + lato].scale = (1, 1, 1 / allunga)


def posa(pezzi, nome):
    """Mette il personaggio in posa. x negativo porta braccia e gambe in avanti."""
    if nome == "fermo":
        ruota(pezzi["braccio_sx"], x=-6)
        ruota(pezzi["braccio_dx"], x=-6)
    if nome in ("seduto", "seduto_mano_alzata", "seduto_mostra"):
        ruota(pezzi["gamba_sx"], x=-84, z=4)
        ruota(pezzi["gamba_dx"], x=-84, z=-4)
        ruota(pezzi["braccio_sx"], x=-52, z=-14)
        ruota(pezzi["braccio_dx"], x=-52, z=14)
    if nome in ("mano_alzata", "seduto_mano_alzata"):
        alza_braccio(pezzi, "dx", 122, 1.4)
        ruota(pezzi["testa"], y=4)
    if nome in ("mostra", "seduto_mostra"):
        ruota(pezzi["braccio_dx"], x=-82, z=24)
        ruota(pezzi["braccio_sx"], x=-82, z=-24)
    if nome == "spiega":
        alza_braccio(pezzi, "dx", 88, 1.15)
        ruota(pezzi["braccio_sx"], x=-48, z=-10)
        ruota(pezzi["testa"], y=4, z=-6)
    if nome == "saluta":
        alza_braccio(pezzi, "dx", 112, 1.2)
        ruota(pezzi["testa"], y=7)
    if nome == "riposa":
        # seduto a terra, mani in grembo, testa un po' di lato
        ruota(pezzi["gamba_sx"], x=-86, z=16)
        ruota(pezzi["gamba_dx"], x=-86, z=-16)
        ruota(pezzi["braccio_sx"], x=-46, z=-30)
        ruota(pezzi["braccio_dx"], x=-46, z=30)
        ruota(pezzi["testa"], x=8, y=9)
    if nome == "festeggia":
        alza_braccio(pezzi, "dx", 116, 1.25)
        alza_braccio(pezzi, "sx", 116, 1.25)
        ruota(pezzi["testa"], x=-6)


# ------------------------------------------------------------------ luci, camera, immagini di prova

def prepara_studio(fondo="#E9DFCF", larghezza=640, altezza=800, campioni=48, trasparente=False):
    """Fondale curvo, tre luci grandi e morbide, colori fedeli."""
    scena = bpy.context.scene
    scena.render.engine = "CYCLES"
    scena.cycles.device = "CPU"
    scena.cycles.samples = campioni
    scena.cycles.use_denoising = True
    scena.cycles.max_bounces = 5
    scena.render.resolution_x = larghezza
    scena.render.resolution_y = altezza
    scena.render.film_transparent = trasparente
    scena.view_settings.view_transform = "Khronos PBR Neutral"
    mondo = bpy.data.worlds.new("mondo")
    mondo.use_nodes = True
    mondo.node_tree.nodes["Background"].inputs["Color"].default_value = colore_lineare("#F7F5F1")
    mondo.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.55
    scena.world = mondo
    if not trasparente:
        # pavimento che sale dietro con una curva: niente spigolo in vista
        vertici = []
        facce = []
        linea = [(-6, 0), (0.8, 0), (2.4, 0.25), (3.6, 1.0), (4.3, 2.3), (4.6, 7)]
        for y, z in curva_morbida(linea, 10):
            vertici.append((-9, y, z))
            vertici.append((9, y, z))
        for indice in range(0, len(vertici) - 2, 2):
            facce.append((indice, indice + 1, indice + 3, indice + 2))
        crea_oggetto("fondale", [((vertici, facce), materiale("fondale", fondo))])
    aggiungi_luce("principale", (-2.4, -3.2, 3.6), 135, 2.2, "#FFF7EC")
    aggiungi_luce("riempimento", (3.2, -2.6, 1.8), 45, 3.0, "#EEF3FF")
    aggiungi_luce("controluce", (1.6, 2.4, 3.2), 90, 1.4, "#FFF3E4")


def aggiungi_luce(nome, posto, potenza, misura, colore, verso=(0, 0, 0.8)):
    dati = bpy.data.lights.new(nome, "AREA")
    dati.energy = potenza
    dati.size = misura
    lineare = colore_lineare(colore)
    dati.color = (lineare[0], lineare[1], lineare[2])
    luce = aggiungi_alla_scena(nome, dati, posto, None)
    luce.rotation_euler = (Vector(verso) - Vector(posto)).to_track_quat("-Z", "Y").to_euler()
    return luce


def punta_camera(posto, verso, obiettivo=80):
    """Mette (o sposta) la camera e la fa guardare verso un punto."""
    scena = bpy.context.scene
    if scena.camera is None:
        scena.camera = aggiungi_alla_scena("camera", bpy.data.cameras.new("camera"), (0, 0, 0), None)
    scena.camera.data.lens = obiettivo
    scena.camera.location = posto
    scena.camera.rotation_euler = (Vector(verso) - Vector(posto)).to_track_quat("-Z", "Y").to_euler()


def scatta(percorso):
    bpy.context.scene.render.filepath = os.path.abspath(percorso)
    bpy.ops.render.render(write_still=True)


def fai_anteprime(cartella):
    """Le immagini da guardare a ogni modifica: il personaggio dai quattro lati."""
    svuota_scena()
    prepara_studio()
    pezzi = crea_avatar("Maya")
    posa(pezzi, "fermo")
    for nome, gradi in (("davanti", 0), ("tre_quarti", 38), ("lato", 90), ("dietro", 180)):
        ruota(pezzi["radice"], z=gradi)
        punta_camera((0, -5.2, 1.15), (0, 0, 0.8), 85)
        scatta(os.path.join(cartella, "maya_" + nome + ".png"))


# ------------------------------------------------------------------ le foto per il negozio

LATO_FOTO = 288    # punti: nel negozio si vedono grandi circa un terzo

# da che parte si guardano; gli altri un po' di lato
GIRATI = {"zaino": 158, "mantello": 160, "tazza": -28, "cravatta": 12}
CHE_CALZANO = ["berretto", "cappellino", "cilindro", "cappello_da_laurea", "cappello_da_mago"]


def fotografa_accessorio(nome, pezzi, percorso):
    """Una foto quadrata con lo sfondo trasparente: ogni oggetto riempie il quadrato, appoggiato in fondo."""
    svuota_scena()
    oggetto = crea_oggetto(nome, pezzi())
    ruota(oggetto, z=GIRATI.get(nome, 24))
    bpy.context.view_layer.update()
    if nome in CHE_CALZANO:
        crea_testa_invisibile(oggetto)
    punti = []
    for vertice in oggetto.data.vertices:
        if nome in CHE_CALZANO and vertice.co.length < punto_testa(vertice.co).length:
            continue    # sta dentro la testa: non si vede
        punti.append(oggetto.matrix_world @ vertice.co)
    minimo = np.min(np.array(punti), axis=0)
    massimo = np.max(np.array(punti), axis=0)
    grande = 1.85 / max(massimo[0] - minimo[0], massimo[2] - minimo[2])
    oggetto.scale = (grande, grande, grande)
    posto = Vector((minimo + massimo) / 2) * -grande
    posto.z = -0.93 - minimo[2] * grande    # in fondo all'immagine: nel negozio sta appoggiato sullo scaffale
    oggetto.location = posto
    prepara_studio(larghezza=LATO_FOTO, altezza=LATO_FOTO, campioni=64, trasparente=True)
    punta_camera((0, -7.6, 1.9), (0, 0, 0), 116)
    immagine = bpy.context.scene.render.image_settings
    immagine.file_format = "WEBP"
    immagine.color_mode = "RGBA"
    immagine.quality = 84
    scatta(percorso)


def crea_testa_invisibile(cappello):
    """Una testa che si vede come un buco: nasconde la parte del cappello che ci sta dentro."""
    buco = bpy.data.materials.new("buco")
    buco.use_nodes = True
    nodi = buco.node_tree.nodes
    vuoto = nodi.new("ShaderNodeHoldout")
    buco.node_tree.links.new(vuoto.outputs["Holdout"], nodi["Material Output"].inputs["Surface"])
    crea_oggetto("testa", [(forma_testa(), buco)], genitore=cappello)


def felpa_intera():
    """Nella foto la felpa si vede tutta; nel modello c'è solo quello che si aggiunge alla felpa di base."""
    stoffa = materiale("stoffa_felpa", "#4F7390")
    crema = materiale("bordi_felpa", "#F3E7D3")
    pezzi = [(tornio(PROFILO_TORACE, 32, 2, 2.3, 0.84), stoffa)]
    pezzi.append((ciambella((0, 0.02, 0.475), 0.17, 0.15, 0.058, 32, 12, inclina=0.035), stoffa))
    pezzi.append((ciambella((0, 0, 0.012), 0.2, 0.165, 0.036, 24, 7, alto=1.05), crema))
    for lato in (1, -1):
        linea = [(lato * 0.175, 0, 0.395), (lato * 0.25, 0, 0.28), (lato * 0.28, -0.025, 0.19)]
        pezzi.append((tubo(linea, [0.076, 0.08, 0.074], 16, 3), stoffa))
        pezzi.append((ciambella((lato * 0.288, -0.036, 0.135), 0.046, 0.046, 0.026, 16, 8), crema))
    return pezzi + felpa_con_cappuccio()


def occhiali_tondi():
    return occhiali(materiale("montatura", COLORI_BASE["montatura"]))


def fotografa_accessori(cartella):
    os.makedirs(cartella, exist_ok=True)
    da_fotografare = {"occhiali_tondi": occhiali_tondi}
    da_fotografare.update(CAPPELLI)
    da_fotografare.update(ACCESSORI)
    da_fotografare["felpa_con_cappuccio"] = felpa_intera
    for nome in da_fotografare:
        fotografa_accessorio(nome, da_fotografare[nome], os.path.join(cartella, nome + ".webp"))


# ------------------------------------------------------------------ esportazione per il sito

def esporta(percorso):
    """Salva tutta la scena in un file .glb: nomi, perni, materiali e normali restano."""
    bpy.ops.export_scene.gltf(filepath=os.path.abspath(percorso), export_format="GLB", export_yup=True,
                              export_animations=False, export_morph=True, export_morph_normal=True,
                              export_cameras=False, export_lights=False, use_visible=False)
    print(os.path.basename(percorso), os.path.getsize(percorso) // 1024, "KB,", conta_triangoli(), "triangoli")


def conta_triangoli():
    totale = 0
    for oggetto in bpy.data.objects:
        if oggetto.type == "MESH":
            for faccia in oggetto.data.polygons:
                totale += len(faccia.vertices) - 2
    return totale


def esporta_tutto(cartella):
    """Un file per ogni cosa: cappelli, occhiali, accessori, mascotte. Le persone le fa crea_persone.py."""
    os.makedirs(cartella, exist_ok=True)
    for nome in CAPPELLI:
        svuota_scena()
        crea_cappello(nome)
        esporta(os.path.join(cartella, nome + ".glb"))
    for nome in ACCESSORI:
        svuota_scena()
        oggetto = crea_oggetto(nome, ACCESSORI[nome]())
        if nome == "camice":
            siedi(oggetto, camice_da_seduti)
        elif nome == "mantello":
            siedi(oggetto, mantello_da_seduti)
        elif nome == "zaino":
            siedi(oggetto, zaino_da_seduti)
        esporta(os.path.join(cartella, nome + ".glb"))
    svuota_scena()
    crea_oggetto("occhiali", occhiali_tondi())
    esporta(os.path.join(cartella, "occhiali_tondi.glb"))
    svuota_scena()
    for nome in COSE:
        crea_oggetto(nome, COSE[nome]())
    esporta(os.path.join(cartella, "cose.glb"))
    for stato in STATI_MASCOTTE:
        svuota_scena()
        crea_mascotte(stato)
        # un .glb non sa far brillare una sfumatura e la schiarirebbe tutta: la luce propria la mette il sito
        for materia in bpy.data.materials:
            materia.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 0
        esporta(os.path.join(cartella, "mascotte_" + stato + ".glb"))
    for nome in MASCOTTE_GRUPPI:
        svuota_scena()
        crea, _ = MASCOTTE_GRUPPI[nome]
        crea()
        esporta(os.path.join(cartella, "gruppo_" + nome + ".glb"))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Uso: python crea_modelli.py --glb CARTELLA, --anteprime CARTELLA oppure --negozio CARTELLA")
    elif sys.argv[1] == "--glb":
        esporta_tutto(sys.argv[2])
    elif sys.argv[1] == "--anteprime":
        fai_anteprime(sys.argv[2])
    elif sys.argv[1] == "--negozio":
        fotografa_accessori(sys.argv[2])

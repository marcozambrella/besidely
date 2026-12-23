# Besidely: crea tutti i modelli 3D dell'app con Blender, senza aprire finestre.
#
# Uso:
#   python crea_modelli.py --glb CARTELLA          salva i modelli per il sito (.glb)
#   python crea_modelli.py --anteprime CARTELLA    salva le immagini di prova (.png)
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
    quanto = min(1, max(0, (punto.z - bordo + 0.03) / 0.05))
    schiacciato = punto_testa(punto, min(0.014, punto.length - punto_testa(punto).length))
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
    pezzi = [(fondi([sposta(tesa, inclinato), sposta(cono, inclinato), calotta(0.05)], 1300, lisciate=4), stoffa)]
    nastro = ciambella((0, 0, 0.07), 0.352, 0.352, 0.018, 32, 8, alto=2.0)
    pezzi.append((sposta(nastro, inclinato), fascia))
    return pezzi


# i nomi sono gli id del catalogo (web/src/catalogo.json)
CAPPELLI = {"berretto": berretto, "cappello_da_laurea": cappello_da_laurea, "cappello_da_mago": cappello_da_mago}


def crea_cappello(nome, genitore=None):
    return crea_oggetto(nome, CAPPELLI[nome](), genitore=genitore)


# ------------------------------------------------------------------ il personaggio
# Altezze da terra. Alto circa 1.55: due teste e un quarto, come un pupazzetto ma non un neonato.

ALTEZZA_ANCHE = 0.36
ALTEZZA_COLLO = 0.48      # dal perno del busto
CENTRO_TESTA = 0.3        # dal collo
ALTEZZA_OCCHI = -0.035    # dal centro della testa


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

    # occhi: due ovali lucidi con un punto di luce, dalla stessa parte in entrambi
    pezzi = []
    for lato in (1, -1):
        occhio = appoggia(albero, ellissoide((0, 0, 0), (0.041, 0.017, 0.058), 14, 9), lato * 0.137, ALTEZZA_OCCHI)
        luce = appoggia(albero, ellissoide((0.013, -0.014, 0.022), (0.013, 0.005, 0.016), 8, 5), lato * 0.137, ALTEZZA_OCCHI)
        pezzi.append((sposta(occhio, su), materiali["occhi"]))
        pezzi.append((sposta(luce, su), materiali["luce_occhi"]))
    occhi = crea_oggetto("occhi", pezzi, (0, -0.3, CENTRO_TESTA + ALTEZZA_OCCHI), testa)

    pezzi = []
    for lato in (1, -1):
        punti = [(lato * 0.096, 0.077), (lato * 0.14, 0.088), (lato * 0.186, 0.07)]
        riga = tubo(linea_sulla_faccia(albero, punti, 0.004), [0.0095, 0.012, 0.0085], 8, 3)
        pezzi.append((sposta(riga, su), materiali["sopracciglia"]))
    sopracciglia = crea_oggetto("sopracciglia", pezzi, (0, -0.3, CENTRO_TESTA + 0.06), testa)

    # bocca: un sorriso chiuso e una bocca aperta; il sito mostra l'una o l'altra e allunga quella aperta
    centro_bocca = (0, -0.3, CENTRO_TESTA - 0.165)
    bocca = aggiungi_alla_scena("bocca", None, centro_bocca, testa)
    al_centro = Matrix.Translation((0, 0.3, 0.165))
    punti = [(-0.062, -0.158), (-0.034, -0.176), (0, -0.182), (0.034, -0.176), (0.062, -0.158)]
    sorriso = tubo(linea_sulla_faccia(albero, punti, 0.001), [0.007, 0.0095, 0.0105, 0.0095, 0.007], 8, 2)
    chiusa = crea_oggetto("bocca_chiusa", [(sposta(sorriso, al_centro), materiali["bocca"])], genitore=bocca)
    aperta = crea_oggetto("bocca_aperta", forma_bocca_aperta(albero, al_centro, materiali, -0.15), genitore=bocca)
    aperta.hide_render = True

    aggancio = aggiungi_alla_scena("aggancio_testa", None, (0, 0, CENTRO_TESTA), testa)
    capelli = crea_capelli(colori["capelli"], materiali["capelli"], aggancio)
    return {"testa": testa, "occhi": occhi, "sopracciglia": sopracciglia, "bocca": bocca, "bocca_chiusa": chiusa,
            "bocca_aperta": aperta, "aggancio_testa": aggancio, "capelli": capelli}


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
    tronco = tornio([(0, 0.51), (0.1, 0.5), (0.16, 0.46), (0.198, 0.38), (0.225, 0.27), (0.242, 0.15), (0.236, 0.05),
                     (0.2, -0.015), (0.1, -0.035), (0, -0.04)], 24, 1, 2.3, 0.84)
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
    """Braccio leggermente piegato, così ruotando la spalla la mano arriva davanti al petto."""
    nome = "sx"
    if lato < 0:
        nome = "dx"
    spalla = Vector((lato * 0.175, 0, 0.395))
    linea = [spalla, spalla + Vector((lato * 0.075, 0, -0.115)), spalla + Vector((lato * 0.105, -0.025, -0.205))]
    manica = tubo(linea, [0.076, 0.08, 0.074], 14, 2)
    polso = Vector((lato * 0.114, -0.038, -0.262))
    polsino = ciambella((0, 0, 0), 0.046, 0.046, 0.026, 14, 6)
    polsino = sposta(polsino, Matrix.Translation(spalla + polso) @ Matrix.Rotation(math.radians(-14), 4, "X"))
    braccio = crea_oggetto("braccio_" + nome, [(manica, materiali["maniche"]), (polsino, materiali["bordi"])], spalla, busto)

    # mano a manopola: palmo e pollice fusi insieme; il pollice guarda in avanti
    palmo = ellissoide(polso + Vector((0, -0.012, -0.06)), (0.056, 0.066, 0.072), 18, 12)
    pollice = tubo([polso + Vector((-lato * 0.012, -0.05, -0.03)), polso + Vector((-lato * 0.026, -0.092, -0.052))],
                   [0.027, 0.024], 12, 3)
    mano = crea_oggetto("mano_" + nome, [(fondi([palmo, pollice], 240, 0.008, 5), materiali["pelle"])], polso, braccio)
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

STATI_MASCOTTE = {
    "assonnato": {"corpo": "#93A9AE", "punta": "#C9D6D5", "luce": 0.0, "lunghezza": 0.3, "curva": 7.2, "spalle": 0.125,
                  "torace": 0.165, "vita": 0.2, "bicipite": 0.052, "gamba": 0.2, "occhi": "chiusi", "bocca": "piccola",
                  "fascia": False},
    "allegro": {"corpo": "#E3A644", "punta": "#FBE0A0", "luce": 0.0, "lunghezza": 0.27, "curva": 2.6, "spalle": 0.15,
                "torace": 0.19, "vita": 0.182, "bicipite": 0.056, "gamba": 0.25, "occhi": "aperti", "bocca": "sorriso",
                "fascia": False},
    "sgargiante": {"corpo": "#E8703F", "punta": "#FFD75E", "luce": 0.3, "lunghezza": 0.4, "curva": 2.0, "spalle": 0.215,
                   "torace": 0.245, "vita": 0.165, "bicipite": 0.074, "gamba": 0.31, "occhi": "aperti", "bocca": "aperta",
                   "fascia": True},
}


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
    parti = [(tronco, corpo)]
    if atletico:
        pantaloncini = tornio([(0, 0.105), (0.13, 0.105), (0.178, 0.098), (0.186, 0.085), (0.188, 0.02), (0.15, -0.055), (0, -0.07)], 32, 2, 2.3, 0.84)
        parti.append((sposta(pantaloncini, Matrix.Translation((0, 0, anche))), sportivo))
    pezzi["busto"] = crea_oggetto("busto", parti, (0, 0, anche), radice)

    # testa
    collo = altezza + 0.02
    centro = 0.225
    goccia = testa_a_goccia(misure["lunghezza"], misure["curva"])
    albero = BVHTree.FromPolygons(goccia[0], goccia[1])
    corpo_testa = materiale("corpo_testa", misure["corpo"])
    testa = crea_oggetto("testa", [(sposta(goccia, Matrix.Translation((0, 0, collo + centro))), corpo_testa)], (0, 0, collo), pezzi["busto"])
    if misure["curva"] > 5:
        # la punta che pende: il colore cambia di lato, quindi si misura prima di piegare
        dritta = testa_a_goccia(misure["lunghezza"], 0)
        for indice in range(len(testa.data.vertices)):
            testa.data.vertices[indice].co.z = dritta[0][indice][2] + centro
        sfuma_colore(testa, misure["corpo"], misure["punta"], centro + 0.14, centro + 0.2 + misure["lunghezza"], misure["luce"])
        for indice in range(len(testa.data.vertices)):
            testa.data.vertices[indice].co.z = goccia[0][indice][2] + centro
    else:
        sfuma_colore(testa, misure["corpo"], misure["punta"], centro + 0.1, centro + 0.17 + misure["lunghezza"], misure["luce"])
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
        pezzi["gamba_" + nome] = gamba_mascotte(lato, nome, misure["gamba"], anche, radice, corpo, chiaro, sportivo)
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
# Dieci tra animali e creature inventate. Ognuna deve avere una sagoma sua, riconoscibile anche a 48 pixel.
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


def elefante():
    """Orecchie enormi e proboscide arricciata."""
    pezzi, m = inizia_creatura({"corpo": "#7F9FCB", "chiaro": "#EBB9BE", "unghie": "#F4EBDC"})
    tronco = fondi([palla(0, 0, 0.34, 0.225, 0.19, 0.25), palla(0, -0.01, 0.27, 0.235, 0.2, 0.18)], 700)
    monta(pezzi, "busto", [(tronco, m["corpo"])], (0, 0, 0.16), "radice")
    testa = fondi([palla(0, 0, 0.83, 0.25, 0.235, 0.24), palla(0, -0.06, 0.74, 0.22, 0.2, 0.16)], 900)
    proboscide = tubo(
        [
            (0, -0.18, 0.79),
            (0, -0.33, 0.74),
            (0.02, -0.4, 0.62),
            (0.07, -0.42, 0.53),
            (0.16, -0.42, 0.52),
            (0.2, -0.42, 0.6),
        ],
        [0.085, 0.075, 0.062, 0.054, 0.048, 0.044],
        14,
        4,
    )
    parti = [(testa, m["corpo"]), (proboscide, m["corpo"])]
    # orecchie a ventaglio, larghe in alto e a punta in basso: tonde sembrerebbero di un topo
    bordo = [
        (0.15, 0.98),
        (0.3, 1.05),
        (0.47, 1.02),
        (0.57, 0.9),
        (0.56, 0.74),
        (0.47, 0.6),
        (0.37, 0.52),
        (0.31, 0.6),
        (0.2, 0.7),
    ]
    interno = [
        (0.24, 0.94),
        (0.33, 0.99),
        (0.44, 0.96),
        (0.51, 0.87),
        (0.5, 0.75),
        (0.43, 0.65),
        (0.37, 0.6),
        (0.33, 0.68),
        (0.25, 0.76),
    ]
    gira = (
        Matrix.Translation((0.2, 0, 0)) @ Matrix.Rotation(math.radians(16), 4, "Z") @ Matrix.Translation((-0.2, 0, 0))
    )
    orecchio = sposta(cuscino(bordo, 0.065, 0.04), gira)
    dentro = sposta(cuscino(interno, 0.05, 0.022), gira)
    parti.append((doppio(orecchio), m["corpo"]))
    parti.append((doppio(dentro), m["chiaro"]))
    monta(pezzi, "testa", parti, (0, 0, 0.6), "busto")
    albero = albero_di(testa)
    occhi_creatura(pezzi, m, albero, 0.125, 0.86, 0.031, 0.045)
    bocca_creatura(pezzi, m, albero, 0.685, 0.1)
    braccia_creatura(pezzi, (0.18, 0, 0.5), (0.29, -0.05, 0.3), [0.07, 0.068, 0.062], 0.066, m["corpo"], m["corpo"])
    gambe_creatura(pezzi, (0.12, 0, 0.2), 0.105, (0.105, 0.125, 0.09), m["corpo"], m["corpo"])
    for lato, nome in ((1, "sx"), (-1, "dx")):
        unghie = []
        for largo in (-0.05, 0, 0.05):
            unghie.append(
                (
                    ellissoide((lato * 0.14 + largo, -0.158 + abs(largo) * 0.25, 0.035), (0.02, 0.014, 0.022), 8, 6),
                    m["unghie"],
                )
            )
        monta(pezzi, "unghie_" + nome, unghie, (lato * 0.12, 0, 0.2), "gamba_" + nome)
    return pezzi


def capibara():
    """Un salsicciotto su quattro zampe corte, muso squadrato, occhi mezzi chiusi e un mandarino in testa."""
    pezzi, m = inizia_creatura(
        {"corpo": "#B07848", "muso": "#6F4329", "chiaro": "#D2A474", "mandarino": "#F08A24", "foglia": "#4F8A3C"}
    )
    tronco = fondi(
        [
            palla(-0.3, 0.1, 0.39, 0.4, 0.25, 0.26),
            palla(-0.48, 0.12, 0.4, 0.24, 0.24, 0.25),
            palla(-0.06, 0.06, 0.42, 0.21, 0.22, 0.24),
        ],
        900,
    )
    monta(pezzi, "busto", [(tronco, m["corpo"])], (-0.2, 0.08, 0.2), "radice")
    testa = fondi(
        [
            scatola_morbida((0, 0, 0.74), (0.225, 0.2, 0.19), 0.5),
            scatola_morbida((0, -0.14, 0.665), (0.195, 0.18, 0.125), 0.55),
        ],
        900,
    )
    muso = scatola_morbida((0, -0.2, 0.65), (0.172, 0.14, 0.1), 0.55, 3)
    parti = [(testa, m["corpo"]), (muso, m["chiaro"])]
    faccia = albero_di(unisci([testa, muso]))
    naso = ellissoide((0, 0, 0), (0.092, 0.03, 0.045), 16, 9)
    parti.append((appoggia(faccia, naso, 0, 0.72), m["muso"]))
    parti.append((doppio(pallina(0.17, 0.07, 0.92, 0.055, 0.035, 0.055)), m["muso"]))
    parti.append((palla(0, 0.02, 1.0, 0.105, 0.105, 0.09), m["mandarino"]))
    foglia = Matrix.Translation((0, 0.02, 1.095)) @ Matrix.Rotation(math.radians(-25), 4, "Y")
    parti.append((sposta(pallina(0.05, 0, 0, 0.055, 0.03, 0.014), foglia), m["foglia"]))
    monta(pezzi, "testa", parti, (0, 0.06, 0.55), "busto")
    parti = []
    for lato in (1, -1):
        rilassato = lato * math.radians(5)
        parti.append(
            (
                appoggia(faccia, ellissoide((0, 0, 0), (0.04, 0.02, 0.042), 14, 9), lato * 0.135, 0.845, 0, rilassato),
                m["occhi"],
            )
        )
        parti.append(
            (
                appoggia(
                    faccia,
                    ellissoide((0.012, -0.018, -0.008), (0.011, 0.005, 0.01), 8, 5),
                    lato * 0.135,
                    0.845,
                    0,
                    rilassato,
                ),
                m["luce_occhi"],
            )
        )
        # la palpebra è mezza palla sopra l'occhio: sempre rilassato
        vertici = []
        palpebra = ellissoide((0, 0, 0), (0.05, 0.029, 0.052), 14, 10)
        for x, y, z in palpebra[0]:
            vertici.append((x, y, max(z, 0.008)))
        parti.append((appoggia(faccia, (vertici, palpebra[1]), lato * 0.135, 0.845, 0, rilassato), m["corpo"]))
    monta(pezzi, "occhi", parti, (0, -0.2, 0.845), "testa")
    bocca_creatura(pezzi, m, faccia, 0.635, 0.075)
    for nome, x, y in (
        ("gamba_sx", 0.08, -0.04),
        ("gamba_dx", -0.13, -0.06),
        ("zampa_dietro_sx", -0.4, -0.02),
        ("zampa_dietro_dx", -0.58, 0.14),
    ):
        zampa = tubo([(x, y, 0.27), (x, y - 0.01, 0.07)], [0.085, 0.07], 14, 2)
        piede = scatola_morbida((x, y - 0.035, 0.038), (0.075, 0.095, 0.038), 0.6, 2)
        monta(pezzi, nome, [(zampa, m["corpo"]), (piede, m["muso"])], (x, y, 0.27), "radice")
    sposta_creatura(pezzi, 0.24)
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
        900,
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
    testa = fondi([palla(0, 0, 0.84, 0.25, 0.22, 0.21), palla(0, -0.12, 0.77, 0.2, 0.18, 0.135)], 1000)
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


def luna():
    """Una falce di luna in piedi, con una stella appesa alla punta."""
    pezzi, m = inizia_creatura({"corpo": "#F4E9B0", "crateri": "#DCCB85", "blu": "#2E3A70", "stella": "#F0A92E"})
    monta_vuoto(pezzi, "busto", (0, 0, 0.26), "radice")
    # un tubo lungo un arco: grosso in mezzo, a punta ai due capi. L'apertura guarda in alto verso sx
    arco = []
    raggi = []
    for passo in range(17):
        quanto = passo / 16
        giro = math.radians(222 - 130 + 260 * quanto)
        arco.append((0.21 + 0.3 * math.cos(giro), 0, 0.78 + 0.3 * math.sin(giro)))
        raggi.append(0.018 + 0.225 * math.sin(math.pi * quanto) ** 1.15)
    testa = fondi([tubo(arco, raggi, 20, 3)], 1500, 0.012, 4)
    parti = [(testa, m["corpo"])]
    albero = albero_di(testa)
    for x, z, raggio in ((-0.17, 0.83, 0.045), (-0.08, 0.96, 0.03), (0.3, 0.46, 0.035)):
        parti.append(
            (appoggia(albero, ellissoide((0, 0, 0), (raggio, raggio * 0.25, raggio), 14, 7), x, z), m["crateri"])
        )
    monta(pezzi, "testa", parti, (0, 0, 0.3), "busto")
    occhi_creatura(pezzi, m, albero, 0.085, 0.655, 0.033, 0.052)
    bocca_creatura(pezzi, m, albero, 0.56, 0.065)
    contorno = []
    for punta in range(10):
        lontano = 0.1
        if punta % 2 == 1:
            lontano = 0.053
        giro = math.radians(90 + 36 * punta)
        contorno.append((0.33 + lontano * math.cos(giro), 0.83 + lontano * math.sin(giro)))
    stella = cuscino(contorno, 0.07, 0, 2)
    filo = tubo([(0.22, 0, 1.07), (0.33, 0, 0.92)], [0.006, 0.006], 6, 1)
    monta(pezzi, "stella", [(stella, m["stella"]), (filo, m["blu"])], (0.22, 0, 1.07), "testa")
    for lato, nome in ((1, "sx"), (-1, "dx")):
        centro = 0.06
        spalla = Vector((centro + lato * 0.29, -0.04, 0.5))
        polso = Vector((centro + lato * 0.36, -0.08, 0.31))
        monta(
            pezzi,
            "braccio_" + nome,
            [(tubo([spalla, (spalla + polso) / 2, polso], [0.036, 0.034, 0.034], 12, 3), m["blu"])],
            spalla,
            "busto",
        )
        monta(
            pezzi,
            "mano_" + nome,
            [(pallina(polso.x + lato * 0.02, polso.y, polso.z - 0.025, 0.05, 0.05, 0.054), m["blu"])],
            polso,
            "braccio_" + nome,
        )
    gambe_creatura(pezzi, (0.09, 0, 0.36), 0.045, (0.08, 0.13, 0.075), m["blu"], m["blu"])
    for nome in ("gamba_sx", "gamba_dx"):
        pezzi[nome].location.x += 0.06
    sposta_creatura(pezzi, -0.06)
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


# id usato dal sito e dal server, funzione che la crea, nome per le persone
MASCOTTE_GRUPPI = {
    "assolotto": (assolotto, "Axolotl"),
    "rana": (rana, "Frog"),
    "elefante": (elefante, "Elephant"),
    "capibara": (capibara, "Capybara"),
    "lumaca": (lumaca, "Snail"),
    "drago": (drago, "Dragon"),
    "leprecervo": (leprecervo, "Jackalope"),
    "nuvola": (nuvola, "Cloud"),
    "luna": (luna, "Moon"),
    "golem": (golem, "Golem"),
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
    """Un file per il corpo e uno per ogni cosa che si può cambiare: capelli, cappelli, occhiali, mascotte."""
    os.makedirs(cartella, exist_ok=True)
    svuota_scena()
    pezzi = crea_avatar("Maya")
    bpy.data.objects.remove(pezzi["capelli"])
    esporta(os.path.join(cartella, "avatar_base.glb"))
    for nome in ACCONCIATURE:
        svuota_scena()
        crea_capelli(nome, materiale("capelli", COLORI_BASE["capelli"]))
        esporta(os.path.join(cartella, "capelli_" + nome + ".glb"))
    for nome in CAPPELLI:
        svuota_scena()
        crea_cappello(nome)
        esporta(os.path.join(cartella, nome + ".glb"))
    svuota_scena()
    crea_oggetto("occhiali", occhiali(materiale("montatura", COLORI_BASE["montatura"])))
    esporta(os.path.join(cartella, "occhiali_tondi.glb"))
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
        print("Uso: python crea_modelli.py --glb CARTELLA   oppure   --anteprime CARTELLA")
    elif sys.argv[1] == "--glb":
        esporta_tutto(sys.argv[2])
    elif sys.argv[1] == "--anteprime":
        fai_anteprime(sys.argv[2])

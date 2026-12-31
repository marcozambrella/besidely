# Besidely: rende pronto per il sito il modello di un luogo.
#
# Uso:
#   python prepara_luogo.py ID INGRESSO.glb CARTELLA    prende un modello già fatto e salva luogo_<ID>.glb
# I luoghi disegnati da noi passano da qui dentro: li crea crea_luoghi.py, e poi chiama finisci().
#
# Un modello nasce con centinaia di pezzi, e il telefono rallenta per i pezzi più che per i triangoli. Qui:
# 1. tutto quello che sta fermo diventa un oggetto solo, con i colori scritti nei vertici;
# 2. si tolgono le facce che la camera non può vedere;
# 3. si dipinge la luce: un'immagine dice quanta ne arriva in ogni punto, ombre comprese (vedi cuoci_la_luce);
# 4. si aggiungono i punti che cerca Luogo3D.tsx: posti, lavagna, oggetti, camera, sole, dove si cammina;
# 5. gltfpack comprime il file, e se i triangoli sono troppi lo alleggerisce;
# 6. si controllano i limiti.

import json
import math
import os
import struct
import subprocess
import sys
import tempfile

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector

from crea_modelli import (aggiungi_alla_scena, colore_lineare, conta_triangoli, crea_oggetto, maglia_finita, materiale,
                          svuota_scena)

MASSIMO_PEZZI = 100
MASSIMO_TRIANGOLI = 200_000
MASSIMO_PESO = 1_500_000    # byte
LATO_LUCE = 1536            # punti per lato dell'immagine con la luce
QUALITA_IMMAGINI = 75
LATO_SERA = 768             # e di quella con i soli lampioni accesi: è tutta sfumature, ne bastano meno
CAMPIONI = 48               # raggi per punto: di più = meno grana, ma più tempo. La grana poi si toglie
# quando sta accesa una lampada (proprietà "lampada" della luce): anche di giorno, come in una bottega, o solo la notte.
# Quelle accese la notte vanno nell'immagine a parte (vedi cuoci_la_sera). Le luci senza la proprietà sono il giorno
SEMPRE = 1
SOLO_DI_NOTTE = 2
QUANTI_POSTI = 6
QUANTI_PUNTI = {"tappeto": 1, "terra": 6, "piano": 6, "parete": 5, "appeso": 2}    # come in oggetti_stanza.json

# Le misure di ogni luogo, in metri, con z in alto e il davanti verso -y. I giri sono in gradi: 0 guarda verso -y,
# positivo gira verso +x. Sono uguali per tutti i luoghi: le ha provate `stanze` (nota "come è fatto un palco").
#   posti      (x, y, z della seduta, giro); il primo è il primo che si riempie
#   in_piedi   (x, y, z, giro) di chi spiega
#   lavagna, schermo    (x, y, z del centro, giro, larghezza, altezza)
#   punti      per ogni tipo di oggetto, dove si appoggia: (x, y, z, giro)
#   ingresso, soste     (x, y, z, giro): da dove si entra, e dove ci si ferma camminando
#   ingombri   (x, y, giro, largo, fondo): i mobili, che camminando non si attraversano
#   camera, centro, sole    (x, y, z)
#   luci       i colori che legge Luogo3D.tsx
#   gruppi                 solo nel palazzo: i pezzi che il sito muove
#   interi                 i numeri dei gruppi che si vedono da tutte le parti
#   senza_ombra            il primo e l'ultimo numero dei gruppi che non fanno ombra
#   sfumati    il numero del gruppo a cui basta una luce meno dettagliata: foglie e petali
#   togli      inizio dei nomi dei pezzi che nel sito non servono: le persone, le scritte sulla lavagna
LUOGHI = {}


# ------------------------------------------------------------------ un oggetto solo

def e_solo_un_colore(materia):
    """True se il materiale è una tinta unita opaca. Luci accese, vetri e immagini restano a parte."""
    if materia is None:
        return True
    nodo = materia.node_tree.nodes.get("Principled BSDF")
    if nodo is None:
        return False
    ingressi = nodo.inputs
    if ingressi["Base Color"].is_linked or ingressi["Alpha"].is_linked:
        return False
    accesa = ingressi["Emission Strength"].default_value > 0 and max(ingressi["Emission Color"].default_value[:3]) > 0
    trasparente = ingressi["Alpha"].default_value < 1 or ingressi["Transmission Weight"].default_value > 0
    return not accesa and not trasparente


def colore_di(materia):
    if materia is None:
        return (0.8, 0.8, 0.8, 1.0)
    return tuple(materia.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value)


def da_togliere(oggetto, inizi):
    for inizio in inizi:
        if oggetto.name.startswith(inizio):
            return True
    return False


def raccogli_fermi(inizi_da_togliere):
    """Toglie dalla scena tutto tranne le luci, e restituisce le forme già nel loro posto vero."""
    maglie = []
    for oggetto in list(bpy.data.objects):
        if oggetto.type == "MESH" and not da_togliere(oggetto, inizi_da_togliere):
            maglia = maglia_finita(oggetto)
            maglia.transform(oggetto.matrix_world)
            if oggetto.matrix_world.determinant() < 0:
                maglia.flip_normals()    # specchiato: le facce guarderebbero in dentro
            # i pezzi di un gruppo (per esempio il portone, che si apre) restano staccati nel file finito
            gruppo = oggetto.get("gruppo", 0)
            numeri = maglia.attributes.new("gruppo", "INT", "FACE")
            numeri.data.foreach_set("value", [gruppo] * len(maglia.polygons))
            maglie.append(maglia)
    for oggetto in list(bpy.data.objects):
        if oggetto.type != "LIGHT":
            bpy.data.objects.remove(oggetto)
    return maglie


def scrivi_i_colori(maglia, tutti):
    """Passa il colore di ogni materiale nei vertici delle sue facce, e dà a quelle facce il materiale "tutti"."""
    if len(maglia.materials) == 0:
        maglia.materials.append(None)
    tinte = []
    for numero in range(len(maglia.materials)):
        materia = maglia.materials[numero]
        if e_solo_un_colore(materia):
            tinte.append(colore_di(materia))
            maglia.materials[numero] = tutti    # uno per uno: svuotando l'elenco le facce perderebbero il loro numero
        else:
            tinte.append((1.0, 1.0, 1.0, 1.0))
    colori = maglia.color_attributes.new("tinta", "FLOAT_COLOR", "CORNER")
    for faccia in maglia.polygons:
        for angolo in faccia.loop_indices:
            colori.data[angolo].color = tinte[faccia.material_index]


def scegli_solo(oggetti):
    for oggetto in bpy.data.objects:
        oggetto.select_set(False)
    for oggetto in oggetti:
        oggetto.select_set(True)
    bpy.context.view_layer.objects.active = oggetti[0]


def unisci_tutto(maglie):
    """Un oggetto solo con dentro tutte le forme: la scheda grafica disegna un pezzo per materiale."""
    tutti = materiale("a_colori", "#FFFFFF")
    tutti.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
    lettore = tutti.node_tree.nodes.new("ShaderNodeVertexColor")
    lettore.layer_name = "tinta"
    tutti.node_tree.links.new(lettore.outputs["Color"], tutti.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    oggetti = []
    for maglia in maglie:
        scrivi_i_colori(maglia, tutti)
        oggetti.append(aggiungi_alla_scena("luogo", maglia, (0, 0, 0), None))
    scegli_solo(oggetti)
    bpy.ops.object.join()
    return oggetti[0]


def stacca(oggetto, scelte, nome):
    """Porta le facce scelte (una lista di True e False) in un oggetto nuovo. None se non ce ne sono."""
    if True not in scelte:
        return None
    maglia = oggetto.data
    # nascono tutti selezionati: si toglie la selezione anche a punti e spigoli
    maglia.vertices.foreach_set("select", [False] * len(maglia.vertices))
    maglia.edges.foreach_set("select", [False] * len(maglia.edges))
    maglia.polygons.foreach_set("select", scelte)
    scegli_solo([oggetto])
    bpy.context.tool_settings.mesh_select_mode = (False, False, True)    # si scelgono le facce
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.separate(type="SELECTED")
    bpy.ops.object.mode_set(mode="OBJECT")
    for nuovo in bpy.context.selected_objects:
        if nuovo != oggetto:
            nuovo.name = nome
            for pezzo in (nuovo, oggetto):
                scegli_solo([pezzo])
                bpy.ops.object.material_slot_remove_unused()
            return nuovo


def separa_accesi(luogo):
    """Stacca lampadine, vetri e immagini dal resto: su quelli la luce non si dipinge. None se non ce ne sono."""
    maglia = luogo.data
    scelte = []
    for faccia in maglia.polygons:
        scelte.append(maglia.materials[faccia.material_index].name != "a_colori")
    return stacca(luogo, scelte, "accesi")


def separa_gruppi(oggetti, gruppi):
    """Ogni gruppo diventa un nodo con il suo nome e il suo perno, e dentro i suoi pezzi: il sito può muoverlo.

    Un gruppo può stare dentro un altro, che ha il perno nell'origine.
    """
    for numero in range(len(gruppi)):
        nome, perno, dentro = gruppi[numero]
        nodo = aggiungi_punto(nome, perno)
        if dentro is not None:
            nodo.parent = bpy.data.objects[dentro]
        for oggetto in oggetti:
            valori = [0] * len(oggetto.data.polygons)
            oggetto.data.attributes["gruppo"].data.foreach_get("value", valori)
            scelte = []
            for valore in valori:
                scelte.append(valore == numero + 1)
            pezzo = stacca(oggetto, scelte, nome + "_" + oggetto.name)
            if pezzo is not None:
                pezzo.data.transform(Matrix.Translation(-Vector(perno)))
                pezzo.parent = nodo


def e_nascosta(faccia, camere):
    """True se la faccia dà le spalle a tutti i punti da cui si può guardare."""
    centro = faccia.calc_center_median()
    for camera in camere:
        if faccia.normal.dot(camera - centro) > 0:
            return False
    return True


def togli_nascoste(oggetto, da_dove, interi):
    """Via il dietro e il sotto dei mobili. La camera nel sito può spostarsi un po', quindi si prova da più punti.

    I gruppi "interi" girano su sé stessi: di loro si vedono tutte le parti.
    """
    camere = []
    for camera in da_dove:
        for x in (-2, 2):
            for z in (-1, 1):
                camere.append(Vector(camera) + Vector((x, 0, z)))
    lavoro = bmesh.new()
    lavoro.from_mesh(oggetto.data)
    lavoro.normal_update()
    gruppo = lavoro.faces.layers.int["gruppo"]
    nascoste = []
    for faccia in lavoro.faces:
        if faccia[gruppo] not in interi and e_nascosta(faccia, camere):
            nascoste.append(faccia)
    bmesh.ops.delete(lavoro, geom=nascoste, context="FACES")
    lavoro.to_mesh(oggetto.data)
    lavoro.free()


# ------------------------------------------------------------------ la luce dipinta
# Nel sito le luci sono due, il cielo e il sole, uguali per tutto il luogo e senza ombre dei mobili. Le ombre, gli
# angoli scuri e il chiarore delle lampade li calcola Blender una volta sola, e li mette in un'immagine. Il sito
# moltiplica l'immagine per le sue due luci: qui si divide per quelle, così si rivede quello che si vede in Blender.

def distendi(luogo, quanto_fitto, sfumati):
    """Apre le facce su un foglio, come una scatola di cartone. Quello che si vede poco occupa meno posto.

    "sfumati" è il numero di un gruppo: anche quello ne occupa meno.
    """
    maglia = luogo.data
    while len(maglia.uv_layers) > 0:    # quelli rimasti dai pezzi con un'immagine, già staccati
        maglia.uv_layers.remove(maglia.uv_layers[0])
    maglia.uv_layers.new(name="luce")
    scegli_solo([luogo])
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.0, correct_aspect=False, scale_to_bounds=False)
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode="OBJECT")
    foglio = maglia.uv_layers["luce"]    # si riprende: quello di prima non vale più dopo la modifica
    gruppi = maglia.attributes["gruppo"].data
    for faccia in maglia.polygons:
        scala = quanto_fitto(faccia.center)
        if gruppi[faccia.index].value == sfumati:
            scala = min(scala, 0.6)
        if scala != 1:
            for angolo in faccia.loop_indices:
                foglio.data[angolo].uv = foglio.data[angolo].uv * scala
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="FRACTION", margin=0.0015, shape_method="AABB")
    bpy.ops.object.mode_set(mode="OBJECT")


def cuoci(materia, tipo, lato):
    """Fa calcolare a Blender un'immagine del foglio. Restituisce i colori, una riga per punto."""
    immagine = bpy.data.images.new("cotta_" + tipo, lato, lato, float_buffer=True)
    nodo = materia.node_tree.nodes.new("ShaderNodeTexImage")
    nodo.image = immagine
    materia.node_tree.nodes.active = nodo
    if tipo == "DIFFUSE":
        bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"}, margin=6)
    elif tipo == "SERA":    # anche con i colori: nel sito questa luce si aggiunge, non si moltiplica
        bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT", "COLOR"}, margin=4)
    else:
        bpy.ops.object.bake(type="NORMAL", normal_space="OBJECT", margin=6)
    punti = np.empty(lato * lato * 4, dtype=np.float32)
    immagine.pixels.foreach_get(punti)
    materia.node_tree.nodes.remove(nodo)
    bpy.data.images.remove(immagine)
    return punti.reshape(-1, 4)[:, :3]


def luce_del_sito(normali, luogo):
    """Quanta luce danno cielo e sole a una superficie, secondo dove guarda: gli stessi conti di three.js."""
    luci = luogo["luci"]
    cielo = np.array(colore_lineare(luci["cielo"])[:3]) * luci["forza_cielo"]
    terra = np.array(colore_lineare(luci["terra"])[:3]) * luci["forza_cielo"]
    colore = np.array(colore_lineare(luci["colore"])[:3]) * luci["forza"]
    verso_il_sole = (Vector(luogo["sole"]) - Vector(luogo["centro"])).normalized()
    in_su = (normali[:, 2:3] + 1) / 2
    al_sole = np.maximum(normali @ np.array(verso_il_sole), 0)[:, None]
    return (terra * (1 - in_su) + cielo * in_su + colore * al_sole) / math.pi


def togli_ombra(materia, primo, ultimo):
    """I pezzi di quei gruppi, dal primo all'ultimo, diventano invisibili per ombre e riflessi.

    Il sito può nasconderli e il muro dietro resta pulito.

    Restituisce i nodi aggiunti, da togliere dopo.
    """
    nodi = materia.node_tree.nodes
    collega = materia.node_tree.links.new
    numero = nodi.new("ShaderNodeAttribute")
    numero.attribute_name = "gruppo"
    e_del_gruppo = nodi.new("ShaderNodeMath")
    e_del_gruppo.operation = "COMPARE"
    e_del_gruppo.inputs[1].default_value = (primo + ultimo) / 2
    e_del_gruppo.inputs[2].default_value = (ultimo - primo) / 2 + 0.1
    raggio = nodi.new("ShaderNodeLightPath")
    di_passaggio = nodi.new("ShaderNodeMath")
    di_passaggio.operation = "MAXIMUM"
    insieme = nodi.new("ShaderNodeMath")
    insieme.operation = "MULTIPLY"
    vuoto = nodi.new("ShaderNodeBsdfTransparent")
    scelta = nodi.new("ShaderNodeMixShader")
    collega(numero.outputs["Fac"], e_del_gruppo.inputs[0])
    collega(raggio.outputs["Is Shadow Ray"], di_passaggio.inputs[0])
    collega(raggio.outputs["Is Diffuse Ray"], di_passaggio.inputs[1])
    collega(e_del_gruppo.outputs[0], insieme.inputs[0])
    collega(di_passaggio.outputs[0], insieme.inputs[1])
    collega(insieme.outputs[0], scelta.inputs[0])
    collega(nodi["Principled BSDF"].outputs[0], scelta.inputs[1])
    collega(vuoto.outputs[0], scelta.inputs[2])
    collega(scelta.outputs[0], nodi["Material Output"].inputs["Surface"])
    return [numero, e_del_gruppo, raggio, di_passaggio, insieme, vuoto, scelta]


def media_dei_vicini(luce, guida, normali, lontano):
    """Ogni punto diventa la media dei vicini che guardano dalla sua parte e che nella guida hanno una luce simile."""
    somma = np.zeros_like(luce)
    pesi = np.zeros_like(guida)
    for riga in range(-lontano, lontano + 1):
        for colonna in range(-lontano, lontano + 1):
            passo = (riga, colonna)
            diversa = (np.roll(guida, passo, axis=(0, 1)) - guida) / (guida + 0.05)
            stesso_verso = (np.roll(normali, passo, axis=(0, 1)) * normali).sum(axis=2, keepdims=True) > 0.97
            peso = np.exp(-(diversa / 0.35) ** 2) * stesso_verso
            somma += np.roll(luce, passo, axis=(0, 1)) * peso
            pesi += peso
    return np.where(pesi > 0, somma / np.maximum(pesi, 0.001), luce)


def togli_la_grana(luce, normali):
    """Toglie i puntini e lascia i bordi delle ombre: con quattro volte i raggi verrebbe uguale, in molto più tempo.

    La guida è la luce già un po' sfocata: con quella piena di puntini, i punti più diversi resterebbero come sono.
    """
    luce = luce.reshape(LATO_LUCE, LATO_LUCE, 3)
    normali = normali.reshape(LATO_LUCE, LATO_LUCE, 3).astype(np.float32)
    quanta = luce.mean(axis=2, keepdims=True)
    guida = media_dei_vicini(quanta, np.ones_like(quanta), normali, 2)
    return media_dei_vicini(luce, guida, normali, 4).reshape(-1, 3)


def togli_la_grana_di_sera(sera):
    """La luce della sera ha dentro anche i colori: nella guida non si mescolano, se no libri e mattoni sbiadiscono."""
    sera = sera.reshape(LATO_SERA, LATO_SERA, 3)
    somma = np.zeros_like(sera)
    quanti = np.zeros_like(sera)
    for riga in (-1, 0, 1):
        for colonna in (-1, 0, 1):
            vicino = np.roll(sera, (riga, colonna), axis=(0, 1))
            diverso = np.abs(vicino - sera) / (np.maximum(vicino, sera) + 0.02)
            simile = diverso.max(axis=2, keepdims=True) < 0.6
            somma += vicino * simile
            quanti += simile
    # i versi non servono: tra un pezzo e l'altro c'è il buio, che è già diverso
    versi_uguali = np.full_like(sera, 3 ** -0.5)
    return media_dei_vicini(sera, somma / quanti, versi_uguali, 4).reshape(-1, 3)


def cuoci_la_luce(luogo_intero, luogo):
    """Calcola la luce vera e la dà al materiale come immagine, da moltiplicare per i colori nei vertici."""
    materia = luogo_intero.data.materials[0]
    scena = bpy.context.scene
    scena.render.engine = "CYCLES"
    scena.cycles.device = "CPU"
    scena.cycles.max_bounces = 4
    scegli_solo([luogo_intero])
    scena.cycles.samples = 4
    normali = cuoci(materia, "NORMAL", LATO_LUCE) * 2 - 1
    lunghe = np.linalg.norm(normali, axis=1, keepdims=True)
    normali = normali / np.maximum(lunghe, 0.001)
    scena.cycles.samples = CAMPIONI
    aggiunti = []
    if "senza_ombra" in luogo:
        aggiunti = togli_ombra(materia, luogo["senza_ombra"][0], luogo["senza_ombra"][1])
    accendi_solo([0, SEMPRE])
    vera = cuoci(materia, "DIFFUSE", LATO_LUCE)
    sera = None
    if accendi_solo([SEMPRE, SOLO_DI_NOTTE]) > 0:
        sera = cuoci_la_sera(materia)
    for nodo in aggiunti:
        materia.node_tree.nodes.remove(nodo)
    principale = materia.node_tree.nodes["Principled BSDF"].outputs[0]
    materia.node_tree.links.new(principale, materia.node_tree.nodes["Material Output"].inputs["Surface"])
    dipinta = togli_la_grana(vera, normali) / luce_del_sito(normali, luogo)
    # i bordi più sottili di un punto non ricevono niente e resterebbero neri: hanno una luce qualunque, di quelle medie
    vuoti = vera.max(axis=1) == 0
    dipinta[vuoti] = np.median(dipinta[~vuoti], axis=0)
    print("luce: media %.2f, punti troppo chiari %.1f%%" % (dipinta.mean(), 100 * (dipinta.max(axis=1) > 1).mean()))
    for nodo in list(materia.node_tree.nodes):
        if nodo.type == "VERTEX_COLOR":
            materia.node_tree.nodes.remove(nodo)
    # nel file finito i colori dei vertici si moltiplicano da soli con l'immagine
    collega_immagine(materia, "Base Color", "luce", dipinta, LATO_LUCE)
    if sera is not None:
        collega_immagine(materia, "Emission Color", "sera", sera, LATO_SERA)
        materia.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 1


def accendi_solo(quali):
    """Spegne le altre luci. Restituisce quante ne ha lasciate accese."""
    accese = 0
    for oggetto in bpy.data.objects:
        if oggetto.type == "LIGHT":
            oggetto.hide_render = oggetto.get("lampada", 0) not in quali
            if not oggetto.hide_render:
                accese += 1
    return accese


def cuoci_la_sera(materia):
    """La luce delle sole lampade, senza sole e senza cielo. Il sito l'accende quando viene sera."""
    sfondo = bpy.context.scene.world.node_tree.nodes["Background"].inputs["Strength"]
    forza_di_giorno = sfondo.default_value
    sfondo.default_value = 0
    sera = togli_la_grana_di_sera(cuoci(materia, "SERA", LATO_SERA))
    sfondo.default_value = forza_di_giorno
    print("sera: media %.3f, punti troppo chiari %.1f%%" % (sera.mean(), 100 * (sera.max(axis=1) > 1).mean()))
    return sera


def collega_immagine(materia, ingresso, nome, punti, lato):
    """I punti cotti diventano un'immagine, attaccata a quell'ingresso del materiale."""
    colori = np.ones((len(punti), 4), dtype=np.float32)
    colori[:, :3] = in_srgb(np.clip(punti, 0, 1))
    immagine = bpy.data.images.new(nome, lato, lato)
    immagine.pixels.foreach_set(colori.ravel())
    immagine.pack()
    nodo = materia.node_tree.nodes.new("ShaderNodeTexImage")
    nodo.image = immagine
    materia.node_tree.links.new(nodo.outputs["Color"], materia.node_tree.nodes["Principled BSDF"].inputs[ingresso])


def in_srgb(colori):
    """Il contrario di colore_lineare, per tanti punti insieme."""
    scuri = colori * 12.92
    chiari = 1.055 * np.power(np.maximum(colori, 0.0031308), 1 / 2.4) - 0.055
    return np.where(colori <= 0.0031308, scuri, chiari)


# ------------------------------------------------------------------ i punti

def aggiungi_punto(nome, misure):
    """Un nodo vuoto. "misure" è (x, y, z) oppure (x, y, z, giro)."""
    punto = aggiungi_alla_scena(nome, None, misure[:3], None)
    if len(misure) > 3:
        punto.rotation_euler = (0, 0, math.radians(misure[3]))
    return punto


def aggiungi_rettangolo(nome, misure):
    """Serve solo a dire dove va l'immagine e quanto è grande: nel sito non si vede."""
    x, y, z, giro, largo, alto = misure
    lati = [(-largo / 2, 0, -alto / 2), (largo / 2, 0, -alto / 2), (largo / 2, 0, alto / 2), (-largo / 2, 0, alto / 2)]
    rettangolo = crea_oggetto(nome, [((lati, [(0, 1, 2, 3)]), materiale(nome, "#FFFFFF"))])
    rettangolo.matrix_world = Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(giro), 4, "Z")


def aggiungi_punti(luogo):
    if len(luogo["posti"]) != QUANTI_POSTI:
        sys.exit("Servono %d posti." % QUANTI_POSTI)
    for numero in range(QUANTI_POSTI):
        aggiungi_punto("posto_" + str(numero + 1), luogo["posti"][numero])
    for tipo in QUANTI_PUNTI:
        misure = luogo["punti"][tipo]
        if len(misure) != QUANTI_PUNTI[tipo]:
            sys.exit("Servono %d punti di tipo %s." % (QUANTI_PUNTI[tipo], tipo))
        for numero in range(len(misure)):
            aggiungi_punto(tipo + "_" + str(numero + 1), misure[numero])
    for numero in range(len(luogo["soste"])):
        aggiungi_punto("sosta_" + str(numero + 1), luogo["soste"][numero])
    for numero in range(len(luogo["ingombri"])):
        x, y, giro, largo, fondo = luogo["ingombri"][numero]
        ingombro = aggiungi_punto("ingombro_" + str(numero + 1), (x, y, 0, giro))
        ingombro["largo"] = largo
        ingombro["fondo"] = fondo
    aggiungi_punto("ingresso", luogo["ingresso"])
    aggiungi_punto("posto_lavagna", luogo["in_piedi"])
    aggiungi_punto("camera", luogo["camera"])
    aggiungi_punto("centro", luogo["centro"])
    sole = aggiungi_punto("sole", luogo["sole"])
    for nome in luogo["luci"]:
        sole[nome] = luogo["luci"][nome]
    aggiungi_rettangolo("lavagna", luogo["lavagna"])
    aggiungi_rettangolo("schermo", luogo["schermo"])


# ------------------------------------------------------------------ peso e limiti

def comprimi(grezzo, finito, quota):
    """Come comprimi.sh. "quota" è la parte dei triangoli da tenere: 1 li tiene tutti."""
    # quante cifre tenere per la posizione dei punti
    posizione = "14"
    if "palazzo" in finito:    # ha un cielo largo 190 metri: con 14 cifre i vetri finivano dietro ai mattoni
        posizione = "15"
    # -vc 11: con i colori scuri 8 cifre non bastano
    comando = ["npx", "--yes", "gltfpack@1.3.0", "-i", grezzo, "-o", finito, "-cc", "-kn", "-km", "-ke",
               "-vc", "11", "-vt", "12", "-vp", posizione]
    if quota < 1:
        comando.extend(["-si", str(round(quota, 3))])
    subprocess.run(comando, check=True)


def leggi_glb(percorso):
    """La descrizione scritta all'inizio del file: nodi, pezzi, immagini."""
    with open(percorso, "rb") as file:
        dati = file.read()
    lunga = struct.unpack("<I", dati[12:16])[0]
    return json.loads(dati[20:20 + lunga])


def controlla_limiti(percorso):
    """Stampa le misure del file finito. Restituisce True se sta nei limiti."""
    contenuto = leggi_glb(percorso)
    pezzi = 0
    triangoli = 0
    for maglia in contenuto["meshes"]:
        for pezzo in maglia["primitives"]:
            pezzi += 1
            triangoli += contenuto["accessors"][pezzo["indices"]]["count"] // 3
    peso = os.path.getsize(percorso)
    print(percorso)
    print("  pezzi", pezzi, "su", MASSIMO_PEZZI)
    print("  triangoli", triangoli, "su", MASSIMO_TRIANGOLI)
    print("  peso", peso // 1000, "KB su", MASSIMO_PESO // 1000)
    return pezzi <= MASSIMO_PEZZI and triangoli <= MASSIMO_TRIANGOLI and peso <= MASSIMO_PESO


def tutto_uguale(centro):
    return 1


def finisci(nome, misure, cartella, aggiungi_nodi=aggiungi_punti, quanto_fitto=tutto_uguale):
    """Dalla scena aperta in Blender, con le sue luci, al file per il sito.

    "aggiungi_nodi" scrive i punti con il nome. "quanto_fitto" dice, per un punto della scena, quanto grande è lì
    l'immagine della luce: 1 è normale, 0.35 va bene per quello che si vede di sfuggita.
    """
    print("prima:", conta_triangoli(), "triangoli")
    intero = unisci_tutto(raccogli_fermi(misure["togli"]))
    accesi = separa_accesi(intero)
    # le lampadine piccole non fanno luce: riempirebbero l'immagine di puntini. La fanno le lampade vere della scena
    camere = misure.get("camere", [misure["camera"]])
    interi = misure.get("interi", [])
    if accesi is not None:
        accesi.hide_render = True
        togli_nascoste(accesi, camere, interi)
    togli_nascoste(intero, camere, interi)
    distendi(intero, quanto_fitto, misure.get("sfumati"))
    cuoci_la_luce(intero, misure)
    pezzi = [intero]
    if accesi is not None:
        accesi.hide_render = False
        pezzi.append(accesi)
    for luce in list(bpy.data.objects):
        if luce.type == "LIGHT":
            bpy.data.objects.remove(luce)
    separa_gruppi(pezzi, misure.get("gruppi", []))
    quota = min(1.0, MASSIMO_TRIANGOLI * 0.95 / conta_triangoli())
    aggiungi_nodi(misure)
    finito = os.path.join(cartella, nome + ".glb")
    with tempfile.TemporaryDirectory(dir=cartella) as lavoro:
        grezzo = os.path.join(lavoro, "grezzo.glb")
        bpy.ops.export_scene.gltf(filepath=os.path.abspath(grezzo), export_format="GLB", export_yup=True,
                                  export_animations=False, export_extras=True, export_image_format="WEBP",
                                  export_image_quality=QUALITA_IMMAGINI, export_vertex_color="ACTIVE")
        comprimi(grezzo, finito, quota)
    if not controlla_limiti(finito):
        sys.exit("Troppo pesante.")


def prepara(quale, ingresso, cartella):
    svuota_scena()
    bpy.ops.import_scene.gltf(filepath=os.path.abspath(ingresso))
    finisci("luogo_" + quale, LUOGHI[quale], cartella)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print("Uso: python prepara_luogo.py ID INGRESSO.glb CARTELLA")
    elif sys.argv[1] not in LUOGHI:
        print("Luoghi conosciuti:", ", ".join(LUOGHI))
    else:
        prepara(sys.argv[1], sys.argv[2], sys.argv[3])

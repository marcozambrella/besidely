# Besidely: prende il modello di un luogo e lo rende pronto per il sito.
#
# Uso:
#   python prepara_luogo.py ID INGRESSO.glb CARTELLA    salva luogo_<ID>.glb e dice se sta nei limiti
#
# Un modello nasce con centinaia di pezzi, e il telefono rallenta per i pezzi più che per i triangoli. Qui:
# 1. tutto quello che sta fermo diventa un oggetto solo, con i colori scritti nei vertici;
# 2. si aggiungono i punti che cerca Luogo3D.tsx: posti, lavagna, schermo, oggetti, camera, sole;
# 3. gltfpack lo comprime, e se i triangoli sono troppi lo alleggerisce;
# 4. si controllano i limiti.

import json
import math
import os
import struct
import subprocess
import sys
import tempfile

import bpy
from mathutils import Matrix

from crea_modelli import aggiungi_alla_scena, conta_triangoli, crea_oggetto, maglia_finita, materiale, svuota_scena

MASSIMO_PEZZI = 100
MASSIMO_TRIANGOLI = 200_000
MASSIMO_PESO = 1_500_000    # byte
LATO_TESSITURA = 2048
QUANTI_POSTI = 6
QUANTI_OGGETTI = 12

# Le misure di ogni luogo, in metri, con z in alto e il davanti verso -y. I giri sono in gradi: 0 guarda verso -y,
# positivo gira verso +x.
#   posti      (x, y, z della seduta, giro); il primo è il primo che si riempie
#   in_piedi   (x, y, z, giro) di chi spiega
#   lavagna, schermo    (x, y, z del centro, giro, larghezza, altezza)
#   oggetti    (x, y, z, giro), nell'ordine di oggetti.ts
#   camera, centro, sole    (x, y, z)
#   luci       i colori che legge Luogo3D.tsx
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
    """Toglie dalla scena tutto quello che c'è, e restituisce le forme già nel loro posto vero."""
    maglie = []
    for oggetto in list(bpy.data.objects):
        if oggetto.type == "MESH" and not da_togliere(oggetto, inizi_da_togliere):
            maglia = maglia_finita(oggetto)
            maglia.transform(oggetto.matrix_world)
            if oggetto.matrix_world.determinant() < 0:
                maglia.flip_normals()    # specchiato: le facce guarderebbero in dentro
            maglie.append(maglia)
    for oggetto in list(bpy.data.objects):
        bpy.data.objects.remove(oggetto)
    return maglie


def scrivi_i_colori(maglia, tutti):
    """Passa il colore di ogni materiale nei vertici delle sue facce, e dà a quelle facce il materiale "tutti"."""
    materiali = list(maglia.materials)
    if len(materiali) == 0:
        materiali = [None]
    nuovi = []
    tinte = []
    for materia in materiali:
        if e_solo_un_colore(materia):
            nuovi.append(tutti)
            tinte.append(colore_di(materia))
        else:
            nuovi.append(materia)
            tinte.append((1.0, 1.0, 1.0, 1.0))
    colori = maglia.color_attributes.new("tinta", "FLOAT_COLOR", "CORNER")
    for faccia in maglia.polygons:
        for angolo in faccia.loop_indices:
            colori.data[angolo].color = tinte[faccia.material_index]
    maglia.materials.clear()
    for materia in nuovi:
        maglia.materials.append(materia)


def unisci_tutto(maglie):
    """Un oggetto solo con dentro tutte le forme: la scheda grafica disegna un pezzo per materiale."""
    tutti = materiale("a_colori", "#FFFFFF")
    tutti.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.8
    lettore = tutti.node_tree.nodes.new("ShaderNodeVertexColor")
    lettore.layer_name = "tinta"
    tutti.node_tree.links.new(lettore.outputs["Color"], tutti.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    oggetti = []
    for maglia in maglie:
        scrivi_i_colori(maglia, tutti)
        oggetti.append(aggiungi_alla_scena("luogo", maglia, (0, 0, 0), None))
    for oggetto in oggetti:
        oggetto.select_set(True)
    bpy.context.view_layer.objects.active = oggetti[0]
    bpy.ops.object.join()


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
    if len(luogo["posti"]) != QUANTI_POSTI or len(luogo["oggetti"]) != QUANTI_OGGETTI:
        sys.exit("Servono %d posti e %d oggetti." % (QUANTI_POSTI, QUANTI_OGGETTI))
    for numero in range(QUANTI_POSTI):
        aggiungi_punto("posto_" + str(numero + 1), luogo["posti"][numero])
    for numero in range(QUANTI_OGGETTI):
        aggiungi_punto("oggetto_" + str(numero + 1), luogo["oggetti"][numero])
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
    comando = ["npx", "--yes", "gltfpack@1.3.0", "-i", grezzo, "-o", finito, "-cc", "-kn", "-km", "-ke"]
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


def rimpicciolisci_immagini():
    for immagine in bpy.data.images:
        lato = max(immagine.size)
        if lato > LATO_TESSITURA:
            quota = LATO_TESSITURA / lato
            immagine.scale(int(immagine.size[0] * quota), int(immagine.size[1] * quota))


def prepara(quale, ingresso, cartella):
    luogo = LUOGHI[quale]
    svuota_scena()
    bpy.ops.import_scene.gltf(filepath=os.path.abspath(ingresso))
    print("prima:", conta_triangoli(), "triangoli")
    unisci_tutto(raccogli_fermi(luogo["togli"]))
    rimpicciolisci_immagini()
    quota = min(1.0, MASSIMO_TRIANGOLI * 0.95 / conta_triangoli())
    aggiungi_punti(luogo)
    finito = os.path.join(cartella, "luogo_" + quale + ".glb")
    with tempfile.TemporaryDirectory(dir=cartella) as lavoro:
        grezzo = os.path.join(lavoro, "grezzo.glb")
        bpy.ops.export_scene.gltf(filepath=os.path.abspath(grezzo), export_format="GLB", export_yup=True,
                                  export_animations=False, export_extras=True, export_image_format="WEBP")
        comprimi(grezzo, finito, quota)
    if not controlla_limiti(finito):
        sys.exit("Troppo pesante.")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print("Uso: python prepara_luogo.py ID INGRESSO.glb CARTELLA")
    elif sys.argv[1] not in LUOGHI:
        print("Luoghi conosciuti:", ", ".join(LUOGHI))
    else:
        prepara(sys.argv[1], sys.argv[2], sys.argv[3])

# Besidely: controlla i luoghi già salvati nel sito, senza costruirli.
#
# Uso: python prova_luoghi.py ../web/public/modelli
# Per ogni luogo_*.glb e per palazzo.glb: ci sono tutti i nodi che il sito cerca per nome, le misure hanno senso,
# il file sta nei limiti. Se qualcosa non va lo scrive ed esce con un errore.

import glob
import math
import os
import sys

from crea_palazzo import ETICHETTE, GRUPPI, VISTE
from prepara_luogo import QUANTI_POSTI, QUANTI_PUNTI, controlla_limiti, leggi_glb

LUCI = ["sfondo", "cielo", "terra", "forza_cielo", "colore", "forza"]
SEDUTA_MASSIMA = 0.5
ANGOLO_MINIMO = 7    # gradi tra due persone viste dalla camera: con meno una copre l'altra


def nodi_di(percorso):
    """I nodi del file, dal nome alla descrizione."""
    nodi = {}
    for nodo in leggi_glb(percorso)["nodes"]:
        if "name" in nodo:
            nodi[nodo["name"]] = nodo
    return nodi


def nomi_di_un_luogo():
    nomi = ["posto_lavagna", "ingresso", "lavagna", "schermo", "camera", "centro", "sole", "sosta_1", "ingombro_1"]
    for numero in range(QUANTI_POSTI):
        nomi.append("posto_" + str(numero + 1))
    for tipo in QUANTI_PUNTI:
        for numero in range(QUANTI_PUNTI[tipo]):
            nomi.append(tipo + "_" + str(numero + 1))
    return nomi


def nomi_del_palazzo():
    nomi = ["sole"]
    for nome in VISTE:
        nomi.append("vista_" + nome)
        nomi.append("guarda_" + nome)
    for nome in ETICHETTE:
        nomi.append("etichetta_" + nome)
    for nome, perno, dentro in GRUPPI:
        nomi.append(nome)
    return nomi


def errori_di_un_luogo(nodi):
    """Sedute troppo alte e persone che si coprono. Nel file y è in alto e il davanti è +z."""
    errori = []
    camera = nodi["camera"]["translation"]
    angoli = []
    for numero in range(QUANTI_POSTI):
        x, y, z = nodi["posto_" + str(numero + 1)]["translation"]
        if y > SEDUTA_MASSIMA:
            errori.append("posto_%d ha la seduta a %.2f" % (numero + 1, y))
        angoli.append(math.degrees(math.atan2(x - camera[0], camera[2] - z)))
    angoli.sort()
    for numero in range(1, len(angoli)):
        distanza = angoli[numero] - angoli[numero - 1]
        if distanza < ANGOLO_MINIMO:
            errori.append("due posti a %.1f gradi l'uno dall'altro" % distanza)
    for nome in nodi:
        if nome.startswith("ingombro_"):
            misure = nodi[nome].get("extras", {})
            if "largo" not in misure or "fondo" not in misure:
                errori.append(nome + " non ha largo e fondo")
    return errori


def prova(percorso):
    """La lista di quello che non va in un file."""
    nodi = nodi_di(percorso)
    e_il_palazzo = os.path.basename(percorso) == "palazzo.glb"
    nomi = nomi_di_un_luogo()
    if e_il_palazzo:
        nomi = nomi_del_palazzo()
    errori = []
    for nome in nomi:
        if nome not in nodi:
            errori.append("manca il nodo " + nome)
    if errori:
        return errori
    for luce in LUCI:
        if luce not in nodi["sole"].get("extras", {}):
            errori.append("il nodo sole non ha " + luce)
    if e_il_palazzo:
        for nome in VISTE:
            if "larga" not in nodi["vista_" + nome].get("extras", {}):
                errori.append("vista_" + nome + " non ha larga")
    else:
        errori.extend(errori_di_un_luogo(nodi))
    if not controlla_limiti(percorso):
        errori.append("fuori dai limiti")
    return errori


if __name__ == "__main__":
    cartella = sys.argv[1]
    percorsi = sorted(glob.glob(os.path.join(cartella, "luogo_*.glb")))
    percorsi.extend(glob.glob(os.path.join(cartella, "palazzo.glb")))
    sbagliati = 0
    for percorso in percorsi:
        for errore in prova(percorso):
            print("ERRORE", os.path.basename(percorso) + ":", errore)
            sbagliati += 1
    if sbagliati > 0 or not percorsi:
        sys.exit("Prova fallita.")
    print("Tutto a posto:", len(percorsi), "file.")

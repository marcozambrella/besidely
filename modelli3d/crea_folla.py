# Besidely: i pezzi della gente che si vede da lontano nei luoghi all'aperto.
#
# Uso:
#   python crea_folla.py CARTELLA        salva folla.glb, pronto per il sito
#
# È un manichino smontato: una testa, un busto, una coscia... Il sito (Folla.tsx) ripete ogni pezzo tante volte, con un
# altro colore, e monta tutta la folla. Stanno sempre lontani: pochi triangoli, e sulla faccia solo due punti opachi.
# Ogni pezzo parte dal suo snodo: la testa dal collo, il braccio dalla spalla. Lo snodo è l'origine.
# Metri, z in alto, il davanti verso -y, come in crea_modelli.py. Le misure sono quelle dei nostri personaggi.

import os
import subprocess
import sys
import tempfile

import bpy    # noqa: F401 (mathutils c'è solo dopo questo)
from mathutils import Matrix, Vector

from crea_modelli import (CENTRO_TESTA, crea_oggetto, direzione_da_gradi, ellissoide, esporta, facce_a_anelli, fondi,
                          guscio, materiale, palla_di_ricci, punto_testa, scatola_morbida, sposta, svuota_scena, tornio,
                          tubo)
from crea_oggetti import colora, in_un_materiale, materiali

BIANCO = "#FFFFFF"    # il colore vero lo dà il sito, uno per persona
OCCHI = "#4A3A36"


def in_testa(forma):
    """Dal centro della testa, dove si disegnano i capelli, al collo."""
    return sposta(forma, Matrix.Translation((0, 0, CENTRO_TESTA)))


def testa():
    spicchi = 16
    anelli = 10
    vertici = [tuple(punto_testa((0, 0, 1)))]
    for anello in range(1, anelli):
        altezza = 90 - 180 * anello / anelli
        for spicchio in range(spicchi):
            vertici.append(tuple(punto_testa(direzione_da_gradi(360 * spicchio / spicchi - 180, altezza))))
    vertici.append(tuple(punto_testa((0, 0, -1))))
    pezzi = [colora(in_testa((vertici, facce_a_anelli(anelli - 1, spicchi))), BIANCO)]
    for lato in (-1, 1):
        orecchio = ellissoide((lato * 0.35, 0.01, -0.03), (0.045, 0.045, 0.06), 6, 4)
        pezzi.append(colora(in_testa(orecchio), BIANCO))
        posto = punto_testa(direzione_da_gradi(lato * 22, -6), -0.004)
        occhio = ellissoide(posto, (0.026, 0.012, 0.03), 6, 4)
        pezzi.append(colora(in_testa(occhio), OCCHI))
    return pezzi


def corti():
    return [colora(in_testa(fondi([guscio(0.045, davanti=40, tempia=24, orecchio=8, dietro=-36)], 170)), BIANCO)]


def lunghi():
    forme = [guscio(0.045, davanti=42, tempia=20, orecchio=-20, dietro=-60),
             scatola_morbida((0, 0.12, -0.15), (0.36, 0.22, 0.34), 0.93, 4)]
    return [colora(in_testa(fondi(forme, 210, lisciate=8)), BIANCO)]


def raccolti():
    forme = [guscio(0.04, davanti=42, tempia=26, orecchio=8, dietro=-34),
             ellissoide((0, 0.1, 0.42), (0.15, 0.15, 0.13), 20, 12)]
    return [colora(in_testa(fondi(forme, 220, lisciate=4)), BIANCO)]


def ricci():
    forme = [guscio(0.09, davanti=36, tempia=22, orecchio=4, dietro=-34)]
    forme += palla_di_ricci((0, 0.06, 0.1), 0.37, 26, 0.1)
    return [colora(in_testa(fondi(forme, 260, lisciate=5)), BIANCO)]


def velo():
    forme = [guscio(0.05, foro=46), ellissoide((0, 0, -0.34), (0.27, 0.245, 0.13), 20, 12)]
    return [colora(in_testa(fondi(forme, 230, lisciate=8)), BIANCO)]


def cappello():
    """Di paglia, a tesa larga."""
    profilo = [(0, 0.49), (0.24, 0.47), (0.36, 0.38), (0.42, 0.19), (0.62, 0.12), (0.62, 0.1), (0, 0.13)]
    return [colora(in_testa(tornio(profilo, 14, 1, 2)), BIANCO)]


def busto():
    profilo = [(0, 0.51), (0.13, 0.48), (0.198, 0.38), (0.235, 0.22), (0.24, 0.08), (0.2, -0.03), (0, -0.05)]
    return [colora(tornio(profilo, 12, 1, 2.3, 0.84), BIANCO)]


def gonna():
    return [colora(tornio([(0, 0.1), (0.225, 0.1), (0.33, -0.2), (0.3, -0.21), (0, -0.12)], 12, 1, 2.2, 0.9), BIANCO)]


def zaino():
    return [colora(scatola_morbida((0, 0.27, 0.25), (0.17, 0.1, 0.19), 0.6, 1), BIANCO)]


# Il braccio è un pezzo solo, piegato appena in avanti. Il destro e il sinistro sono uguali: li allarga il sito.
GOMITO = Vector((0, 0.01, -0.13))
POLSO = Vector((0, -0.035, -0.27))


def manica():
    return [colora(tubo([(0, 0, 0.01), GOMITO], [0.082, 0.084], 8, 1), BIANCO)]


def mano():
    pezzi = [colora(tubo([GOMITO, POLSO], [0.055, 0.05], 7, 1), BIANCO)]
    pezzi.append(colora(ellissoide(POLSO + Vector((0, -0.012, -0.05)), (0.058, 0.066, 0.072), 8, 5), BIANCO))
    return pezzi


def telefono():
    return [colora(scatola_morbida(POLSO + Vector((-0.1, -0.02, -0.12)), (0.1, 0.055, 0.014), 0.2, 1), BIANCO)]


def coscia():
    return [colora(tubo([(0, 0, 0.02), (0, 0, -0.19)], [0.108, 0.098], 9, 1), BIANCO)]


def stinco():
    return [colora(tubo([(0, 0, 0.02), (0, 0, -0.13)], [0.097, 0.092], 9, 1), BIANCO)]


def scarpa():
    return [colora(ellissoide((0, -0.045, -0.148), (0.095, 0.145, 0.072), 10, 6), BIANCO)]


PEZZI = {"testa": testa, "corti": corti, "lunghi": lunghi, "raccolti": raccolti, "ricci": ricci, "velo": velo,
         "cappello": cappello, "busto": busto, "gonna": gonna, "zaino": zaino, "manica": manica, "mano": mano,
         "telefono": telefono, "coscia": coscia, "stinco": stinco, "scarpa": scarpa}


def crea(cartella):
    svuota_scena()
    materiali.clear()
    solo_testa = materiale("folla", BIANCO)
    for nome in PEZZI:
        pezzi = PEZZI[nome]()
        if nome == "testa":    # l'unico pezzo di due colori: la pelle e gli occhi
            in_un_materiale(nome, pezzi)
            continue
        bianchi = []
        for forma, _ in pezzi:
            bianchi.append((forma, solo_testa))
        crea_oggetto(nome, bianchi)
    with tempfile.TemporaryDirectory() as grezzi:
        esporta(os.path.join(grezzi, "folla.glb"))
        # -vpf: le posizioni restano in metri. Il sito ripete la forma e basta, senza rimetterla in scala
        comprimi = os.path.join(os.path.dirname(os.path.abspath(__file__)), "comprimi.sh")
        subprocess.run([comprimi, grezzi, cartella, "-vpf", "-vn", "6", "-vc", "6"], check=True)
    print("folla.glb", os.path.getsize(os.path.join(cartella, "folla.glb")), "byte")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Uso: python crea_folla.py CARTELLA")
    else:
        crea(sys.argv[1])

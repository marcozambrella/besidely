# Besidely: il palazzo di mattoni dove sta tutta l'app. È un mondo solo: ogni pagina è un suo angolo, e per andarci
# si sposta la telecamera. Le misure e i nomi dei nodi li ha scelti `sito` (nota "Agente Design e sito.md").
#
# Uso:
#   python crea_palazzo.py CARTELLA           salva palazzo.glb, pronto per il sito
#   python crea_palazzo.py CARTELLA bozza     lo stesso, con la luce più grossolana
#
# Metri, z in alto, il davanti (la strada) verso -y. Nel sito diventa: x uguale, y = z di qui, z = -y di qui.

import math
import random
import sys

import bpy
from mathutils import Vector

import prepara_luogo
from crea_citta import (BUIO, FERRO, FIORI, LAMPIONE, LEGNO, LEGNO_CHIARO, LUCE_CALDA, PIETRA, VERDE_FOGLIA, albero,
                        cassetta_di_fiori, cespuglio, cielo_intorno, citta, dadi, dischetto, lampada_di_strada, morbida,
                        palo, strada, tra, vaso_con_pianta, vicini)
from crea_luoghi import (TRAMONTO, costruisci, fiamma, fila_di_libri, lampada_vera, lastra, letto, metti,
                         mondo, prepara_finestre, scatola, stendi_in_altezza, tappeto_tondo, tinta_sfumata)
from crea_modelli import (aggiungi_alla_scena, ciambella, colore_lineare, ellissoide, materiale, svuota_scena, tornio,
                          tubo)
from crea_oggetti import colora, disco, gira, materiali, porta
from prepara_luogo import SEMPRE

MATTONE = "#B47763"
MATTONI_DIVERSI = ["#C28670", "#A56854", "#BD7E68", "#9B604F"]
MATTONE_SCURO = "#895748"
PIETRA_SCURA = "#B79A86"
TETTO = 16.5

# le finestre della facciata: tre file di sei. x del centro e z del davanzale
COLONNE = [-6.6, -3.96, -1.32, 1.32, 3.96, 6.6]
FILE = [5.6, 9.0, 12.4]
VETRO = "vetro"
NICCHIA = 0.9    # quanto è profondo il vano dietro il vetro: ci si affacciano gli amici

# I pezzi che il sito può muovere o nascondere da soli, con il loro perno e il nodo che li tiene
GRUPPI = [
    ("finestre", (0, 0, 0), None),                    # in Study Rooms si nascondono: il sito disegna le sue
    ("porta_ingresso", (-2.8, -0.1, 1.5), None),      # gira attorno al cardine
    ("anta_sinistra", (-10.35, 4.1, 4.8), None),      # l'armadio della camera
    ("anta_destra", (-8.95, 4.1, 4.8), None),
    ("papera", (18.4, -0.4, 0.1), None),              # nuota: la muove il sito
    ("mongolfiera", (-24, 38, 33), None),             # vola piano sopra i tetti
    ("automobile", (62, -11.2, -0.18), None),         # passa ogni tanto
]
# il numero di ogni gruppo è il suo posto nell'elenco, contando da 1
FINESTRE = 1
PORTONE = 2
ANTA_SINISTRA = 3
ANTA_DESTRA = 4
PAPERA = 5
MONGOLFIERA = 6
AUTOMOBILE = 7
PRIMO_VETRO = 8
# ogni vetro è un pezzo a parte, con il perno nel suo centro: vetro_<fila dal basso>_<colonna da sinistra>
for numero_fila in range(3):
    for numero_colonna in range(6):
        centro_del_vetro = (COLONNE[numero_colonna], -0.045, FILE[numero_fila] + 1.1)
        GRUPPI.append(("vetro_%d_%d" % (numero_fila, numero_colonna), centro_del_vetro, "finestre"))
GRUPPI.append(("muro_pieno", (0, 0, 0), None))    # copre i vani in Study Rooms, dove il sito disegna le sue finestre
MURO_PIENO = len(GRUPPI)


# ------------------------------------------------------------------ aiuti

def mattoni_sparsi(x1, x2, z1, z2, quanti):
    """Qualche mattone di un altro rosso che sporge appena dalla facciata."""
    pezzi = []
    messi = set()    # due mattoni nello stesso punto si farebbero ombra a vicenda
    for _ in range(quanti):
        x = round(dadi.uniform(x1 + 0.3, x2 - 0.3) / 0.36) * 0.36
        z = round(dadi.uniform(z1 + 0.1, z2 - 0.1) / 0.16) * 0.16
        if (x, z) in messi:
            continue
        messi.add((x, z))
        pezzi.append(tra(x - 0.165, x + 0.165, -0.018, 0.01, z - 0.065, z + 0.065, dadi.choice(MATTONI_DIVERSI)))
    return pezzi


# ------------------------------------------------------------------ la facciata

def muri():
    pezzi = [
        tra(-8, 8, NICCHIA, 10, 4.4, 16, MATTONE),        # il muro in fondo alle nicchie
        tra(-8, 8, 0, NICCHIA, 4.4, FILE[0] + 0.1, MATTONE),
        tra(-8, 8, 0, NICCHIA, FILE[2] + 2.1, 16, MATTONE),
        tra(-8, -4, 0, 10, 0, 4.4, MATTONE),              # a sinistra dell'atrio
        tra(0, 2.6, 0, 10, 0, 4.4, MATTONE),              # tra l'atrio e la bottega
        tra(-4, -2.8, 0, 0.12, 1.42, 4.4, MATTONE),       # ai lati della porta
        tra(-1.2, 0, 0, 0.12, 1.42, 4.4, MATTONE),
        tra(-2.8, -1.2, 0, 0.12, 4.0, 4.4, MATTONE),
        tra(-4, 0, 0, 10, 0, 1.42, MATTONE),
        tra(7.6, 8, 0, 10, 0, 4.4, MATTONE),
        tra(-8.12, 8.12, -0.14, 0.1, 4.42, 4.72, PIETRA),
        tra(-8.05, -4.9, -0.08, 0, 0, 0.9, PIETRA_SCURA),
        tra(0.9, 2.6, -0.08, 0, 0, 0.9, PIETRA_SCURA),
        tra(-8.4, 8.4, -0.42, 10.3, 15.95, TETTO, MATTONE_SCURO),
        tra(-8.55, 8.55, -0.55, 0.1, TETTO - 0.12, TETTO + 0.06, PIETRA),
        tra(-8.2, 8.2, -0.16, 0.1, 15.35, 15.55, PIETRA),
    ]
    for z in FILE[1:]:    # tra una fila di finestre e l'altra: il muro, e una fascia di pietra
        pezzi.append(tra(-8, 8, 0, NICCHIA, z - 1.3, z + 0.1, MATTONE))
        pezzi.append(tra(-8.02, 8.02, -0.06, 0, z - 0.72, z - 0.56, PIETRA_SCURA))
    bordi = [-8]
    for x in COLONNE:
        bordi += [x - 0.62, x + 0.62]
    bordi.append(8)
    for z in FILE:    # tra una finestra e l'altra
        for numero in range(0, len(bordi), 2):
            pezzi.append(tra(bordi[numero], bordi[numero + 1], 0, NICCHIA, z + 0.1, z + 2.1, MATTONE))
    for numero in range(20):    # le mensole sotto il cornicione
        x = -7.8 + 15.6 * numero / 19
        pezzi.append(tra(x - 0.11, x + 0.11, -0.34, 0, 15.55, 15.95, PIETRA))
    for x in (-7.93, 7.93):    # gli spigoli di pietra
        for riga in range(14):
            largo = 0.34 + 0.16 * (riga % 2)
            z = 4.85 + 0.75 * riga
            pezzi.append(tra(x - largo / 2, x + largo / 2, -0.05, 0.1, z, z + 0.68, PIETRA))
    for da, a in ((4.9, 5.45), (8.45, 8.85), (11.85, 12.25), (14.9, 15.3)):    # sopra e sotto le finestre
        pezzi += mattoni_sparsi(-7.6, 7.6, da, a, 62)
    for z in FILE:
        for numero in range(0, len(bordi), 2):
            da = max(bordi[numero], -7.6)
            a = min(bordi[numero + 1], 7.6)
            pezzi += mattoni_sparsi(da + 0.1, a - 0.1, z + 0.1, z + 2.1, 9)
    pezzi += mattoni_sparsi(-7.8, -3.5, 1.0, 4.3, 45)
    pezzi += mattoni_sparsi(-0.5, 2.5, 1.0, 4.3, 30)
    costruisci("muri", pezzi)


def muro_pieno():
    """La facciata senza finestre. Si cuoce davanti alla scala antincendio, dove niente le fa ombra: poi il sito
    la appoggia al muro."""
    pezzi = [tra(-8.1, 8.1, 0, 0.05, 4.72, 15.35, MATTONE)]
    pezzi += mattoni_sparsi(-8, 8, 4.8, 15.3, 200)
    metti(pezzi, 0, -1.15, gruppo=MURO_PIENO)


def vetro_di_facciata(x, z):
    """Il vetro e la sua croce: il sito li toglie insieme, quando c'è qualcuno affacciato."""
    return [
        tra(x - 0.62, x + 0.62, -0.05, -0.04, z + 0.1, z + 2.1, VETRO, 1.0),
        tra(x - 0.035, x + 0.035, -0.08, 0, z + 0.1, z + 2.1, "#F0E2CC"),
        tra(x - 0.62, x + 0.62, -0.08, 0, z + 1.08, z + 1.16, "#F0E2CC"),
    ]


def finestra_di_facciata(x, z):
    bianco = "#F0E2CC"
    pezzi = [
        tra(x - 0.78, x + 0.78, -0.12, 0, z + 2.08, z + 2.32, PIETRA),
        tra(x - 0.82, x + 0.82, -0.22, 0, z - 0.08, z + 0.1, PIETRA),
        tra(x - 0.12, x + 0.12, -0.17, 0, z + 2.06, z + 2.42, PIETRA),    # la chiave in mezzo all'architrave
        # il vano: chiaro dentro, così una lampada lo riempie
        tra(x - 0.62, x + 0.62, NICCHIA - 0.02, NICCHIA, z + 0.1, z + 2.1, "#E9CFA2"),
        tra(x - 0.62, x - 0.6, 0.02, NICCHIA, z + 0.1, z + 2.1, "#DDBD8C"),
        tra(x + 0.6, x + 0.62, 0.02, NICCHIA, z + 0.1, z + 2.1, "#DDBD8C"),
        tra(x - 0.62, x + 0.62, 0.02, NICCHIA, z + 0.08, z + 0.12, LEGNO_CHIARO),
        tra(x - 0.62, x + 0.62, 0.02, NICCHIA, z + 2.08, z + 2.1, "#F1E3CC"),
    ]
    for lato in (-1, 1):
        pezzi.append(tra(x + lato * 0.66 - 0.07, x + lato * 0.66 + 0.07, -0.09, 0, z + 0.1, z + 2.1, bianco))
    return pezzi


def finestre():
    """Le cornici, i vani e i vetri. La scala antincendio va con loro: passa davanti ai vetri."""
    pezzi = []
    numero = 0
    for z in FILE:
        for x in COLONNE:
            pezzi += finestra_di_facciata(x, z)
            if numero % 3 == 1:
                pezzi += cassetta_di_fiori(x, 0, z - 0.2, 1.2)
            metti(vetro_di_facciata(x, z), 0, 0, gruppo=PRIMO_VETRO + numero)
            numero += 1
    pezzi += scala_antincendio(COLONNE[0])
    metti(pezzi, 0, 0, gruppo=FINESTRE)


def gatto(x, y, z):
    """Seduto a guardare la strada."""
    return [
        colora(ellissoide((x, y, z + 0.2), (0.16, 0.14, 0.24), 12, 8), FERRO),
        colora(ellissoide((x, y - 0.03, z + 0.5), (0.13, 0.11, 0.12), 12, 8), FERRO),
        colora(ellissoide((x - 0.08, y - 0.03, z + 0.61), (0.03, 0.02, 0.05), 6, 5), FERRO),
        colora(ellissoide((x + 0.08, y - 0.03, z + 0.61), (0.03, 0.02, 0.05), 6, 5), FERRO),
        colora(tubo([(x + 0.12, y + 0.02, z + 0.05), (x + 0.2, y - 0.12, z - 0.12), (x + 0.16, y - 0.14, z - 0.34)],
                    [0.035, 0.03, 0.025], 6), FERRO),
    ]


def scala_antincendio(x):
    """Tre balconcini di ferro e le scale che li uniscono."""
    pezzi = []
    for fila in range(3):
        z = 5.35 + 3.4 * fila
        pezzi.append(tra(x - 1.15, x + 1.15, -1.0, -0.02, z - 0.06, z, FERRO))
        for alto in (0.45, 0.85):
            pezzi.append(tra(x - 1.15, x + 1.15, -1.0, -0.96, z + alto, z + alto + 0.04, FERRO))
            for palo in (x - 1.13, x + 1.13):
                pezzi.append(tra(palo - 0.02, palo + 0.02, -1.0, 0, z + alto, z + alto + 0.04, FERRO))
        for numero in range(9):
            palo = x - 1.13 + 2.26 * numero / 8
            pezzi.append(tra(palo - 0.015, palo + 0.015, -1.0, -0.97, z, z + 0.87, FERRO))
        if fila == 2:
            continue
        for y in (-0.78, -0.42):
            pezzi.append(colora(tubo([(x - 0.75, y, z), (x + 0.75, y, z + 3.4)], [0.025, 0.025], 6, 1), FERRO))
        for gradino in range(1, 12):
            quota = gradino / 12
            gradino_x = x - 0.75 + 1.5 * quota
            gradino_z = z + 3.4 * quota
            asse = tubo([(gradino_x, -0.78, gradino_z), (gradino_x, -0.42, gradino_z)], [0.018, 0.018], 6, 1)
            pezzi.append(colora(asse, FERRO))
    return pezzi


def edera():
    """L'edera che sale dallo spigolo destro: foglie piccole, più fitte in basso."""
    pezzi = []
    for _ in range(180):
        su = dadi.random() ** 1.6
        z = 4.8 + 9.2 * su
        x = 7.95 - abs(dadi.gauss(0, 0.62 * (1.15 - su)))
        foglia = ellissoide((x, -0.07 - dadi.uniform(0, 0.09), z), (0.15, 0.06, 0.17), 6, 3)
        pezzi.append(colora(foglia, dadi.choice(VERDE_FOGLIA)))
    costruisci("edera", pezzi)


def dettagli():
    """Le cose piccole della facciata: il pluviale, le lampade sopra la bottega, il gatto."""
    pezzi = [palo((2.64, -0.12, 4.75), (2.64, -0.12, 15.4), 0.07, "#6E5560")]
    for numero in range(5):
        pezzi.append(tra(2.52, 2.76, -0.2, 0, 5.2 + 2.4 * numero, 5.28 + 2.4 * numero, "#6E5560"))
    for x in (3.4, 5.1, 6.8):    # il collo di cigno e il paralume, sopra l'insegna della bottega
        pezzi.append(colora(tubo([(x, 0, 4.85), (x, -0.35, 5.05), (x, -0.6, 4.85)], [0.025] * 3, 6), FERRO))
        paralume = tornio([(0, 0.2), (0.05, 0.19), (0.19, 0), (0, 0.02)], 14, 1, quadrato=2)
        pezzi.append(colora(porta(paralume, x, -0.6, 4.68), "#2F5F4E"))
        pezzi.append(colora(ellissoide((x, -0.6, 4.67), (0.08, 0.08, 0.06), 10, 6), LAMPIONE, luce=1.0))
        lampada_di_strada(x, -0.75, 4.6, 26, 0.12)
    pezzi += gatto(-8.9, -0.2, 9.76)    # sul tetto dell'ala
    costruisci("dettagli", pezzi)


def atrio():
    """Quello che si vede dietro la porta d'ingresso: la scala che sale, le cassette della posta, una lampada."""
    parete = "#E9B872"
    basso = 1.5
    pezzi = [
        tra(-4, 0, 4.1, 4.3, 1.42, 4.4, parete),
        tra(-4.05, -3.98, 0.12, 4.1, 1.42, 4.4, parete),
        tra(-0.02, 0.05, 0.12, 4.1, 1.42, 4.4, parete),
        tra(-4, 0, 0.12, 4.1, 4.33, 4.42, "#F1E3CC"),
        tra(-4, 0, 0, 4.1, 1.4, basso - 0.01, "#C98A5A"),
        tra(-4, 0, 4.07, 4.1, basso, basso + 1.0, "#5E8C7C"),
        tra(-3.98, -3.95, 0.12, 4.1, basso, basso + 1.0, "#5E8C7C"),
        tra(-4, 0, 4.04, 4.1, basso + 1.0, basso + 1.07, "#F1E3CC"),
        tra(-3.98, -3.92, 0.12, 4.1, basso + 1.0, basso + 1.07, "#F1E3CC"),
    ]
    for colonna in range(8):    # il pavimento a scacchi
        for riga in range(8):
            if (colonna + riga) % 2 == 0:
                x = -4 + 0.5 * colonna
                y = 0.1 + 0.5 * riga
                pezzi.append(tra(x, x + 0.5, y, y + 0.5, basso - 0.012, basso, "#F3E2C2"))
    for numero in range(9):    # la scala, lungo la parete di destra
        y = 1.3 + 0.3 * numero
        alto = basso + 0.27 * (numero + 1)
        pezzi.append(tra(-1.35, 0, y, 4.1, alto - 0.27, alto - 0.04, "#F1E3CC"))
        pezzi.append(tra(-1.4, 0, y - 0.04, 4.1, alto - 0.05, alto, LEGNO))
        pezzi.append(tra(-1.36, -1.32, y + 0.1, y + 0.14, alto, alto + 0.75, "#F1E3CC"))
    pezzi.append(palo((-1.34, 1.3, basso + 1.02), (-1.34, 3.8, basso + 3.2), 0.045, LEGNO))
    pezzi.append(tra(-1.45, -1.25, 1.12, 1.3, basso, basso + 1.15, LEGNO))
    for riga in range(3):    # le cassette della posta
        for colonna in range(4):
            x = -3.35 + 0.36 * colonna
            z = basso + 1.25 + 0.3 * riga
            pezzi.append(morbida(x, x + 0.33, 3.95, 4.08, z, z + 0.27, "#C9A15A", tondo=0.08))
            pezzi.append(tra(x + 0.07, x + 0.26, 3.93, 3.96, z + 0.17, z + 0.2, "#6B4A2C"))
    pezzi.append(palo((-2.3, 2.2, 4.35), (-2.3, 2.2, 3.95), 0.015, FERRO))
    pezzi.append(colora(ellissoide((-2.3, 2.2, 3.85), (0.22, 0.22, 0.17), 16, 10), "#FFE7B8", luce=1.0))
    pezzi += vaso_con_pianta(-3.55, 3.5, basso, 0.24, "#4C7A8C")
    costruisci("atrio", pezzi)
    metti(tappeto_tondo(1.0, 0.75, ["#C9573F", "#F0D9B8", "#3F7480"], 0.012), -2.3, 1.7, basso + 0.002)
    lampada_vera(-2.3, 2.0, 3.6, 110, "#FFDDB0", 0.3, SEMPRE)


# ------------------------------------------------------------------ portone e gradini (Friends, porta)

def gradini():
    pezzi = []
    for numero in range(5):
        alto = 1.5 - 0.3 * numero
        davanti = -(1.2 + 0.6 * numero)
        pezzi.append(tra(-4.6, 0.6, davanti, 0, 0, alto - 0.07, PIETRA_SCURA))
        pezzi.append(morbida(-4.62, 0.62, davanti - 0.05, 0, alto - 0.08, alto, "#CDB29B", tondo=0.05))
    for x in (-4.78, 0.78):    # i muretti di lato, con i pilastrini
        for numero in range(5):
            alto = 1.78 - 0.3 * numero
            davanti = -(1.25 + 0.6 * numero)
            pezzi.append(tra(x - 0.14, x + 0.14, davanti, 0, 0, alto, MATTONE_SCURO))
            pezzi.append(tra(x - 0.18, x + 0.18, davanti - 0.03, davanti + 0.63, alto, alto + 0.07, PIETRA))
        pezzi.append(tra(x - 0.24, x + 0.24, -4.15, -3.65, 0, 1.0, MATTONE_SCURO))
        pezzi.append(tra(x - 0.3, x + 0.3, -4.21, -3.59, 1.0, 1.1, PIETRA))
        # la ringhiera segue i gradini
        pezzi.append(colora(tubo([(x, 0, 2.55), (x, -1.2, 2.55), (x, -3.8, 1.72)], [0.035] * 3, 8, 1), FERRO))
        for numero in range(7):
            y = -0.4 - 0.52 * numero
            cima = min(2.55, 2.55 - 0.32 * (-y - 1.2))
            pezzi.append(tra(x - 0.018, x + 0.018, y - 0.018, y + 0.018, 0.9, cima, FERRO))
    costruisci("gradini", pezzi)
    vasi = []
    for x in (-4.78, 0.78):
        vasi += vaso_con_pianta(x, -3.9, 1.1, 0.24, "#C9705A")
    for x in (-4.15, 0.15):
        vasi += vaso_con_pianta(x, -0.45, 1.5, 0.27, "#4C7A8C")
    costruisci("vasi", vasi)


def portone():
    cornice = [
        tra(-3.15, -2.8, -0.16, 0.05, 1.5, 4.35, PIETRA),
        tra(-1.2, -0.85, -0.16, 0.05, 1.5, 4.35, PIETRA),
        tra(-3.35, -0.65, -0.3, 0.05, 4.3, 4.55, PIETRA),
        tra(-2.8, -1.2, -0.06, 0.02, 3.55, 4.0, LUCE_CALDA, 1.0),                 # il vetro sopra la porta
        tra(-2.8, -1.2, -0.12, 0.05, 3.48, 3.57, "#234B50"),
        tra(-0.62, -0.38, -0.04, 0, 2.5, 3.0, "#C9A15A"),                         # i campanelli
        scatola((-2.0, -0.62, 1.515), (1.3, 0.7, 0.03), "#6B7F5A", tondo=0.1),    # lo zerbino
    ]
    for riga in range(4):
        cornice.append(colora(ellissoide((-0.5, -0.05, 2.6 + 0.1 * riga), (0.025, 0.015, 0.025), 8, 6), "#F6ECD8"))
    for x in (-3.42, -0.14):    # le due lampade ai lati
        cornice.append(tra(x - 0.05, x + 0.05, -0.16, 0, 3.25, 3.33, FERRO))
        cornice.append(colora(ellissoide((x, -0.24, 3.42), (0.12, 0.12, 0.16), 14, 9), LAMPIONE, luce=1.0))
        lampada_di_strada(x, -0.45, 3.4, 30, 0.12)
    costruisci("cornice", cornice)
    # disegnato chiuso, nel suo posto: il sito lo gira attorno al cardine di sinistra
    battente = [morbida(-2.79, -1.21, -0.12, -0.04, 1.51, 3.48, "#2F6166", tondo=0.03)]
    for basso, alto in ((1.7, 2.35), (2.5, 3.3)):
        for sinistra, destra in ((-2.65, -2.08), (-1.92, -1.35)):
            battente.append(morbida(sinistra, destra, -0.15, -0.1, basso, alto, "#3F7A7E", tondo=0.06))
    battente.append(colora(ellissoide((-1.32, -0.19, 2.42), (0.05, 0.05, 0.05), 12, 8), "#E0B04A"))
    metti(battente, 0, 0, gruppo=PORTONE)


# ------------------------------------------------------------------ la bottega (Shop)

def bottega():
    parete = "#5E9A82"
    pezzi = [
        tra(2.6, 7.6, 4.3, 4.5, 0.1, 4.0, parete),
        tra(2.55, 2.62, 0.03, 4.4, 0.1, 4.0, parete),
        tra(7.58, 7.65, 0.03, 4.4, 0.1, 4.0, parete),
        tra(2.6, 7.6, 0, 4.4, 3.95, 4.05, "#EBD9B8"),
        tra(2.6, 7.6, 0, 4.4, 0, 0.09, "#6E4A35"),
        tra(2.45, 7.75, -0.12, 0.05, 4.0, 4.42, "#2F5F4E"),    # la fascia dell'insegna
        tra(2.6, 7.6, -0.16, 0.05, 0.0, 0.12, PIETRA_SCURA),
    ]
    for colonna in range(10):    # il pavimento a scacchi
        for riga in range(9):
            if (colonna + riga) % 2 == 0:
                x = 2.6 + 0.5 * colonna
                y = 0.49 * riga
                pezzi.append(tra(x, x + 0.5, y, y + 0.49, 0.09, 0.1, "#E8D3AE"))
    costruisci("bottega", pezzi)
    scaffali()
    bancone()
    tenda_a_strisce()
    for x in (3.7, 5.1, 6.5):
        paralume = tornio([(0, 0.2), (0.07, 0.19), (0.24, 0), (0, 0.02)], 16, 1, quadrato=2)
        lampadario = [
            tra(x - 0.01, x + 0.01, 1.99, 2.01, 3.3, 4.0, FERRO),
            colora(porta(paralume, x, 2, 3.2), "#E2574C"),
            colora(ellissoide((x, 2, 3.17), (0.09, 0.09, 0.09), 12, 8), "#FFE7B8", luce=1.0),
        ]
        costruisci("lampadario", lampadario)
        lampada_vera(x, 1.7, 2.95, 55, "#FFD6A0", 0.2, SEMPRE)
    insegna = [
        tra(7.75, 7.83, -1.05, 0, 3.98, 4.06, FERRO),
        colora(porta(gira(disco(0.42, 0.08), y=90), 7.75, -0.72, 3.45), "#FDC84B"),
        colora(porta(gira(dischetto(0.34, 0.03), y=90), 7.725, -0.72, 3.45), "#E2574C"),
    ]
    costruisci("insegna", insegna)


COLORI_BOTTEGA = ["#E2574C", "#FDC84B", "#4C93CC", "#F3E7D3", "#5FB58C", "#E08A4B", "#9A6BB0", "#F2A7B5"]


def cosa_da_scaffale(x, z, largo, alto):
    """Una cosa a caso, appoggiata allo scaffale: scatola, barattolo, palla o qualche libro."""
    colore = dadi.choice(COLORI_BOTTEGA)
    centro = x + largo / 2
    tipo = dadi.choice(["scatola", "barattolo", "palla", "libri"])
    if tipo == "scatola":
        nastro = tra(centro - 0.02, centro + 0.02, 3.74, 4.11, z, z + alto + 0.005, dadi.choice(COLORI_BOTTEGA))
        return [morbida(x, x + largo, 3.75, 4.1, z, z + alto, colore, tondo=0.1), nastro]
    if tipo == "barattolo":
        profilo = [(0, alto), (largo * 0.32, alto), (largo * 0.34, alto * 0.85), (largo * 0.5, alto * 0.75),
                   (largo * 0.5, 0.02), (0, 0)]
        return [colora(porta(tornio(profilo, 14, 1, quadrato=2), centro, 3.9, z), colore)]
    if tipo == "palla":
        raggio = largo / 2
        return [colora(ellissoide((centro, 3.9, z + raggio), (raggio, raggio, raggio), 11, 7), colore)]
    pezzi = []
    for forma, tinta in fila_di_libri(largo, 0.5, COLORI_BOTTEGA, dadi):
        pezzi.append((porta(forma, centro, 3.92, z), tinta))
    return pezzi


def scaffali():
    """Gli scaffali pieni in fondo, disordinati e colorati."""
    pezzi = []
    for x in (2.75, 4.32, 5.88, 7.45):
        pezzi.append(tra(x - 0.05, x + 0.05, 3.65, 4.3, 0.1, 3.75, LEGNO))
    for z in (0.35, 1.25, 2.1, 2.95, 3.75):
        pezzi.append(tra(2.75, 7.45, 3.62, 4.3, z - 0.05, z, LEGNO_CHIARO))
    for z in (0.35, 1.25, 2.1, 2.95):
        x = 2.95
        while x < 7.1:
            largo = dadi.uniform(0.18, 0.36)
            pezzi += cosa_da_scaffale(x, z, largo, dadi.uniform(0.25, 0.62))
            x += largo + dadi.uniform(0.03, 0.1)
    costruisci("scaffali", pezzi)


def bancone():
    pezzi = [
        morbida(2.85, 5.15, 1.55, 2.25, 0.1, 1.02, "#B0673A", tondo=0.06),
        morbida(2.78, 5.22, 1.48, 2.32, 1.02, 1.12, "#E3BE86", tondo=0.1),
        # la cassa vecchia
        morbida(3.1, 3.7, 1.65, 2.15, 1.12, 1.36, "#C0453C", tondo=0.12),
        morbida(3.16, 3.64, 1.85, 2.13, 1.32, 1.62, "#C0453C", tondo=0.2),
        morbida(3.24, 3.56, 1.82, 1.88, 1.42, 1.56, "#FFF3DC", tondo=0.1),
    ]
    for numero in range(4):    # i cassetti
        x = 3.0 + 0.53 * numero
        pezzi.append(morbida(x, x + 0.46, 1.51, 1.56, 0.25, 0.88, "#C98A4B", tondo=0.06))
    for riga in range(3):
        for colonna in range(4):
            centro = (3.22 + 0.12 * colonna, 1.68 + 0.05 * riga, 1.37 + 0.03 * riga)
            tasto = ellissoide(centro, (0.035, 0.03, 0.02), 8, 5)
            pezzi.append(colora(tasto, "#FFF3DC"))
    caramelle = tornio([(0, 0.34), (0.12, 0.33), (0.16, 0.24), (0.16, 0.03), (0, 0)], 16, 1, quadrato=2)
    pezzi.append(colora(porta(caramelle, 4.5, 1.85, 1.12), "#F2A7B5"))
    pezzi.append(colora(porta(dischetto(0.13, 0.05), 4.5, 1.85, 1.45), "#E2574C"))
    for x, y, colore in ((6.4, 2.6, "#FDC84B"), (7.05, 2.1, "#5FB58C")):    # due cesti pieni di palle
        cesto = tornio([(0, 0.42), (0.3, 0.42), (0.32, 0.36), (0.24, 0), (0, 0)], 18, 1, quadrato=2)
        pezzi.append(colora(porta(cesto, x, y, 0.1), LEGNO_CHIARO))
        for numero in range(6):
            giro = math.radians(60 * numero)
            palla = ellissoide((x + 0.15 * math.cos(giro), y + 0.15 * math.sin(giro), 0.56), (0.11, 0.11, 0.11), 8, 5)
            pezzi.append(colora(palla, dadi.choice([colore, "#E2574C", "#4C93CC"])))
    costruisci("bancone", pezzi)


def tenda_a_strisce():
    pezzi = []
    strisce = 13
    larga = 5.5 / strisce
    # il profilo visto di lato: scende verso la strada e ricade, poi torna indietro da sotto
    profilo = [(0.0, 4.35), (-1.45, 3.72), (-1.47, 3.45), (-1.44, 3.45), (-1.42, 3.68), (0.0, 4.3)]
    for numero in range(strisce):
        x = 2.35 + larga * numero
        colore = "#E2574C"
        if numero % 2 == 1:
            colore = "#FFF3DC"
        vertici = []
        for y, z in profilo:
            vertici.append((x, y, z))
            vertici.append((x + larga, y, z))
        facce = []
        for lato in range(0, 10, 2):
            facce.append((lato, lato + 1, lato + 3, lato + 2))
        pezzi.append(colora((vertici, facce), colore))
        pezzi.append(colora(porta(gira(dischetto(larga / 2, 0.03), x=90), x + larga / 2, -1.44, 3.46), colore))
    costruisci("tenda", pezzi)


# ------------------------------------------------------------------ il tetto (Groups)

def tenda_da_campo(x, y, colore, colore_bandiera):
    """Una tenda a punta, aperta davanti, con una luce dentro e la bandiera in cima."""
    alto = 2.1
    raggio = 1.3
    lati = 8
    vertici = [(0, 0, alto)]
    for lato in range(lati):
        giro = 2 * math.pi * (lato + 0.5) / lati
        vertici.append((raggio * math.cos(giro), raggio * math.sin(giro), 0))
    facce = []
    for lato in range(lati):
        if lato != 5:    # lo spicchio davanti resta aperto
            facce.append((0, 1 + lato, 1 + (lato + 1) % lati))
    pezzi = [colora((vertici, facce), colore)]
    for gradi in (247.5, 292.5):    # i lembi, arrotolati ai lati dell'apertura
        giro = math.radians(gradi)
        lembo = [(0, 0, alto * 0.98), (raggio * 1.02 * math.cos(giro), raggio * 1.02 * math.sin(giro), 0.03)]
        pezzi.append(colora(tubo(lembo, [0.04, 0.09], 8, 1), colore))
    pezzi.append(colora(ellissoide((0, 0.35, 0.2), (0.5, 0.4, 0.62), 14, 9), "#F2A04E", luce=0.85))
    pezzi.append(colora(tubo([(0, 0, alto - 0.05), (0, 0, alto + 0.75)], [0.03, 0.02], 8, 1), LEGNO))
    bandiera = [(0.02, 0, alto + 0.72), (0.62, 0, alto + 0.55), (0.02, 0, alto + 0.36)]
    pezzi.append(colora((bandiera, [(0, 2, 1)]), colore_bandiera))
    metti(pezzi, x, y, TETTO + 0.09)
    lampada_di_strada(x, y - 0.9, TETTO + 0.7, 16, 0.2)


def tetto():
    pezzi = [
        tra(-8.2, 8.2, 0, 10.2, TETTO, TETTO + 0.05, "#6D5866"),
        tra(-8.4, 8.4, 9.95, 10.3, TETTO, TETTO + 0.75, MATTONE_SCURO),
        tra(-8.5, 8.5, 9.9, 10.35, TETTO + 0.75, TETTO + 0.85, PIETRA),
    ]
    for x in (-8.25, 8.25):
        pezzi.append(tra(x - 0.17, x + 0.17, 0, 10.2, TETTO, TETTO + 0.75, MATTONE_SCURO))
        pezzi.append(tra(x - 0.22, x + 0.22, 0, 10.3, TETTO + 0.75, TETTO + 0.85, PIETRA))
    for riga in range(5):    # le assi della terrazza
        for colonna in range(14):
            x = -7.6 + 1.09 * colonna
            y = 1.0 + 1.5 * riga
            colore = dadi.choice(["#A5744A", "#9A6A43", "#AF7D51"])
            pezzi.append(tra(x, x + 1.06, y, y + 1.47, TETTO + 0.04, TETTO + 0.09, colore))
    costruisci("tetto", pezzi)
    tenda_da_campo(-5.4, 6.3, "#E2A33A", "#C8553D")
    tenda_da_campo(-1.8, 6.3, "#C8553D", "#FDC84B")
    tenda_da_campo(1.8, 6.3, "#3F7A8C", "#F3E7D3")
    tenda_da_campo(5.4, 6.3, "#7A4E87", "#5FB58C")
    conca = tornio([(0, 0.3), (0.42, 0.42), (0.5, 0.38), (0.3, 0.08), (0, 0.04)], 20, 2, quadrato=2)
    braciere = [
        colora(porta(conca, 0, 3.0, TETTO + 0.12), FERRO),
        colora(porta(fiamma(0.2, 0.75), -0.16, 3.1, TETTO + 0.4), "#F2803A", luce=1.0),
        colora(porta(fiamma(0.2, 0.62), 0.2, 3.1, TETTO + 0.4), "#F2803A", luce=1.0),
        colora(porta(fiamma(0.22, 0.95), 0.03, 3.0, TETTO + 0.4), "#F79A3C", luce=1.0),
        colora(porta(fiamma(0.13, 0.5), 0.0, 2.9, TETTO + 0.4), "#FFD76A", luce=1.0),
    ]
    costruisci("braciere", braciere)
    lampada_vera(0, 2.9, TETTO + 1.0, 60, "#FFA04D", 0.3, SEMPRE)
    serbatoio(-6.3, 8.6)
    camino = [
        tra(5.6, 6.8, 8.6, 9.6, TETTO, TETTO + 1.7, MATTONE),
        tra(5.5, 6.9, 8.5, 9.7, TETTO + 1.7, TETTO + 1.88, PIETRA),
        colora(porta(dischetto(0.2, 0.4), 6.2, 9.1, TETTO + 1.88), "#C9705A"),
    ]
    costruisci("camino", camino)
    piante = []
    for x in (-7.3, -6.2, -5.1, 5.1, 6.2, 7.3):    # le fioriere sul bordo. In mezzo no: Groups ha lì il suo titolo
        piante.append(tra(x - 0.5, x + 0.5, 0.35, 0.8, TETTO, TETTO + 0.35, LEGNO))
        for numero in range(5):
            centro = (x - 0.4 + 0.2 * numero, 0.57, TETTO + 0.45 + dadi.uniform(0, 0.12))
            forma = ellissoide(centro, (0.16, 0.16, 0.2), 7, 4)
            piante.append(colora(forma, dadi.choice(VERDE_FOGLIA + FIORI)))
    costruisci("fioriere", piante)
    fili_di_lampadine()


def tetto_dell_ala():
    """Il terrazzino sopra la camera: il bucato steso, una sdraio, qualche pianta."""
    z = 9.7
    pezzi = [
        palo((-13.5, 2.2, z), (-13.5, 2.2, z + 1.7), 0.04, FERRO),
        palo((-9.2, 2.2, z), (-9.2, 2.2, z + 1.7), 0.04, FERRO),
        palo((-13.5, 2.2, z + 1.62), (-9.2, 2.2, z + 1.62), 0.012, "#F1E3CC"),
    ]
    panni = ["#E2574C", "#F3E7D3", "#4C93CC", "#FDC84B", "#F3E7D3", "#5FB58C", "#E57F8E"]
    for numero in range(len(panni)):
        x = -13.2 + 0.56 * numero
        lungo = 0.55 + 0.25 * (numero % 3)
        pezzi.append(tra(x, x + 0.44, 2.18, 2.22, z + 1.62 - lungo, z + 1.62, panni[numero]))
    pezzi += vaso_con_pianta(-13.4, 0.7, z, 0.26, "#C9705A") + vaso_con_pianta(-8.6, 1.4, z, 0.24, "#4C7A8C")
    pezzi += cespuglio(-12.4, 0.8, z + 0.35, 0.42, 5)
    costruisci("terrazzino", pezzi)


def serbatoio(x, y):
    """Il serbatoio dell'acqua, come sui tetti di Brooklyn."""
    pezzi = [tra(x - 1.1, x + 1.1, y - 1.1, y + 1.1, TETTO + 1.65, TETTO + 1.78, LEGNO)]
    for palo_x in (x - 0.8, x + 0.8):
        for palo_y in (y - 0.8, y + 0.8):
            pezzi.append(tra(palo_x - 0.07, palo_x + 0.07, palo_y - 0.07, palo_y + 0.07, TETTO, TETTO + 1.7, FERRO))
    for numero in range(16):    # le doghe
        forma, colore = lastra((0, -1.14, 1.0), (0.44, 0.08, 2.0), dadi.choice(["#8A5A3A", "#7C5238", "#96643F"]))
        pezzi.append((porta(gira(forma, z=22.5 * numero), x, y, TETTO + 1.78), colore))
    for alto in (0.3, 1.0, 1.7):
        pezzi.append(colora(porta(ciambella((0, 0, 0), 1.17, 1.17, 0.03, 24, 6), x, y, TETTO + 1.78 + alto), FERRO))
    cappello = tornio([(0, 1.0), (0.05, 0.98), (1.35, 0.02), (1.3, -0.04), (0, 0)], 24, 1, quadrato=2)
    pezzi.append(colora(porta(cappello, x, y, TETTO + 3.8), "#5B4A5E"))
    costruisci("serbatoio", pezzi)


def fili_di_lampadine():
    """I fili tesi sopra le tende: la notte si accendono con i lampioni."""
    pali = []
    for x in (-7.9, -2.9, 2.9, 7.9):    # nessuno in mezzo: lì la pagina ha il titolo
        pali.append(colora(tubo([(x, 4.6, TETTO), (x, 4.6, TETTO + 3.5)], [0.05, 0.04], 8, 1), FERRO))
    costruisci("pali", pali)
    pezzi = []
    for da, a in ((-7.9, -2.9), (-2.9, 2.9), (2.9, 7.9)):
        filo = []
        passi = 9
        for numero in range(passi):
            quota = numero / (passi - 1)
            calo = 0.55 * (1 - (2 * quota - 1) ** 2)
            filo.append((da + (a - da) * quota, 4.6, TETTO + 3.45 - calo))
        pezzi.append(colora(tubo(filo, [0.015] * passi, 6, 1), FERRO))
        for x, y, z in filo[1:-1]:
            pezzi.append(colora(ellissoide((x, y, z - 0.11), (0.09, 0.09, 0.11), 7, 4), LAMPIONE, luce=1.0))
        lampada_di_strada((da + a) / 2, 4.3, TETTO + 2.8, 90, 1.0)
    costruisci("lampadine", pezzi)


# ------------------------------------------------------------------ l'ala a sinistra: aula e camera

def stanza_aperta(z1, z2, pareti, assi, zoccolo):
    """Una stanza senza la parete davanti, come in una casa delle bambole."""
    x1, x2, fondo = -13.8, -8.5, 5.2
    pezzi = [
        tra(x1, x2, fondo, fondo + 0.2, z1, z2, pareti),
        tra(x1 - 0.05, x1 + 0.03, 0.03, fondo, z1, z2, pareti),
        tra(x2 - 0.03, x2 + 0.05, 0.03, fondo, z1, z2, pareti),
        tra(x1, x2, 0, fondo, z1 - 0.1, z1 - 0.02, "#5A3825"),
        tra(x1, x2, 0, fondo, z2, z2 + 0.1, "#F1E3CC"),
        tra(x1, x2, fondo - 0.03, fondo, z1, z1 + 0.9, zoccolo),
        tra(x1, x2, fondo - 0.05, fondo, z1, z1 + 0.16, "#F1E3CC"),
    ]
    larga = (x2 - x1) / 12
    for numero in range(12):
        x = x1 + larga * numero
        pezzi.append(tra(x + 0.01, x + larga - 0.01, 0, fondo, z1 - 0.02, z1 + 0.005, dadi.choice(assi)))
    costruisci("stanza", pezzi)


def ala():
    pezzi = [
        tra(-14, -13.8, 0, 7.4, 0, 9.4, MATTONE),
        tra(-8.5, -8.0, 0, 7.4, 0, 9.4, MATTONE),
        tra(-14, -8.0, 0, 7.4, 4.35, 4.75, MATTONE),
        tra(-14, -8.0, 0, 7.4, 9.05, 9.4, MATTONE),
        tra(-14, -8.0, 0, 7.4, 0, 0.08, PIETRA_SCURA),
        tra(-14, -8.0, 5.4, 7.4, 0, 9.4, MATTONE),
        tra(-14.25, -8.0, -0.3, 7.6, 9.4, 9.7, MATTONE_SCURO),
        tra(-14.35, -8.0, -0.4, 0.1, 9.62, 9.76, PIETRA),
        tra(-14.1, -8.0, -0.1, 0.02, 4.42, 4.68, PIETRA),
    ]
    for numero in range(7):
        x = -13.8 + 0.93 * numero
        pezzi.append(tra(x - 0.1, x + 0.1, -0.24, 0, 9.05, 9.4, PIETRA))
    costruisci("ala", pezzi)
    aula()
    camera()
    tetto_dell_ala()


def aula():
    """La sala dove si preparano i materiali: una libreria larga quanto la parete. I ripiani li riempie il sito."""
    stanza_aperta(0.1, 4.3, "#A07A90", ["#8A5A3A", "#93613F", "#815235"], "#5E3F50")
    pezzi = [
        tra(-13.45, -8.85, 5.1, 5.16, 0.2, 3.75, "#8C6042"),
        morbida(-13.6, -8.7, 4.42, 5.2, 3.75, 3.92, "#A0653A", tondo=0.1),
    ]
    for x in (-13.45, -11.92, -10.38, -8.85):
        pezzi.append(tra(x - 0.05, x + 0.05, 4.5, 5.16, 0.1, 3.75, "#A0653A"))
    for z in (0.8, 1.7, 2.6, 3.5):
        pezzi.append(tra(-13.45, -8.85, 4.48, 5.16, z, z + 0.08, "#B57743"))
    costruisci("libreria", pezzi)
    paralume = tornio([(0, 0.24), (0.1, 0.23), (0.27, 0), (0, 0.02)], 18, 1, quadrato=2)
    stelo = [(-13.1, 3.5, 0.1), (-13.1, 3.5, 2.6), (-12.85, 3.3, 3.0), (-12.5, 3.2, 2.85)]
    lume = [
        colora(porta(dischetto(0.22, 0.06), -13.1, 3.5, 0.1), FERRO),
        colora(tubo(stelo, [0.03] * 4, 8), "#C9A15A"),
        colora(porta(paralume, -12.45, 3.2, 2.6), "#2F7D5F"),
        colora(ellissoide((-12.45, 3.2, 2.6), (0.12, 0.12, 0.08), 12, 8), "#FFE7B8", luce=1.0),
    ]
    costruisci("lume", lume)
    lampada_vera(-12.4, 3.1, 2.4, 60, "#FFC47A", 0.4, SEMPRE)
    lampada_vera(-10.8, 1.2, 3.6, 260, "#FFDDB0", 0.9, SEMPRE)
    metti(tappeto_tondo(1.9, 1.1, ["#C9573F", "#F0D9B8", "#C9573F"], 0.014), -11.15, 2.3, 0.105)
    costruisci("piante", vaso_con_pianta(-8.95, 3.6, 0.1, 0.28, "#4C7A8C"))


def camera():
    """La mia camera: letto, armadio aperto, specchio, la parete per il poster, la mensola delle statistiche."""
    z = 4.8
    bianco = "#F6EBD6"
    stanza_aperta(z, 9.0, "#D9BE93", ["#A06C45", "#AB764D", "#966340"], "#C4A477")
    metti(letto(1.35, 2.6, "#5C7FA3", LEGNO), -12.9, 3.7, z)
    finestra = [
        tra(-12.0, -11.9, 5.08, 5.2, z + 1.6, z + 3.3, bianco),
        tra(-10.6, -10.5, 5.08, 5.2, z + 1.6, z + 3.3, bianco),
        tra(-12.0, -10.5, 5.08, 5.2, z + 3.2, z + 3.32, bianco),
        tra(-12.0, -10.5, 5.08, 5.2, z + 2.4, z + 2.46, bianco),
        tra(-11.28, -11.22, 5.08, 5.2, z + 1.6, z + 3.2, bianco),
        morbida(-12.15, -10.35, 4.7, 5.2, z + 1.5, z + 1.6, LEGNO_CHIARO, tondo=0.15),    # la mensola
    ]
    costruisci("finestra", finestra)
    vertici = [(-11.9, 5.17, z + 1.6), (-10.6, 5.17, z + 1.6), (-10.6, 5.17, z + 3.2), (-11.9, 5.17, z + 3.2)]
    cielo = costruisci("cielo", [((vertici, [(0, 1, 2, 3)]), tinta_sfumata("cielo_camera", TRAMONTO))])
    stendi_in_altezza(cielo, z + 1.6, z + 3.2)
    armadio(z)
    specchio(z)
    metti(tappeto_tondo(1.5, 1.0, ["#E08A4B", "#F6E7CF", "#E08A4B"], 0.014), -11.0, 2.0, z + 0.005)
    lampada_vera(-11.2, 1.6, z + 3.6, 150, "#FFDDB0", 0.6, SEMPRE)


def specchio(z):
    """Uno specchio ovale appoggiato alla parete di sinistra."""
    ovale = []
    cornice = gira(disco(0.52, 0.05), x=90)
    vetro = porta(gira(disco(0.44, 0.02), x=90), 0, -0.04, 0)
    for forma, colore, luce in ((cornice, "#E0B04A", 0.0), (vetro, "#CFE3EE", 0.35)):
        vertici = []
        for x, y, alto in forma[0]:
            vertici.append((x, y, alto * 1.7))
        ovale.append(colora((vertici, forma[1]), colore, luce))
    metti(ovale, -13.72, 1.9, z + 1.7, giro=90)


def armadio(z):
    x1, x2, y1, y2 = -10.35, -8.95, 4.1, 5.1
    alto = 3.1
    pezzi = [
        tra(x1, x2, y2 - 0.05, y2, z, z + alto, "#5E3B26"),
        tra(x1, x1 + 0.07, y1, y2, z, z + alto, LEGNO),
        tra(x2 - 0.07, x2, y1, y2, z, z + alto, LEGNO),
        tra(x1, x2, y1, y2, z, z + 0.2, LEGNO),
        morbida(x1 - 0.06, x2 + 0.06, y1 - 0.05, y2, z + alto, z + alto + 0.14, LEGNO),
        colora(tubo([(x1, 4.6, z + 2.7), (x2, 4.6, z + 2.7)], [0.025, 0.025], 8, 1), "#C9A15A"),
    ]
    colori = ["#C9573F", "#F3E7D3", "#2F6166", "#E0B04A", "#7A4E77", "#5C7FA3"]
    for numero in range(6):    # le felpe appese
        x = x1 + 0.22 + 0.19 * numero
        pezzi.append(morbida(x - 0.07, x + 0.07, 4.32, 4.9, z + 1.55, z + 2.62, colori[numero], tondo=0.35))
    for numero in range(3):    # quelle piegate in basso
        x = x1 + 0.15 + 0.4 * numero
        cima = z + 0.5 + 0.1 * numero
        pezzi.append(morbida(x, x + 0.33, 4.3, 4.85, z + 0.2, cima, colori[numero * 2 + 1], tondo=0.2))
    costruisci("armadio", pezzi)
    for lato, cardine, gruppo in ((1, x1, ANTA_SINISTRA), (-1, x2, ANTA_DESTRA)):
        # disegnata chiusa, dal cardine verso il centro, e poi aperta: il sito può richiuderla
        x = 0.345 * lato
        anta = [
            scatola((x, -0.025, alto / 2 + 0.09), (0.69, 0.05, alto - 0.18), LEGNO_CHIARO, tondo=0.03),
            scatola((x, -0.055, 0.95), (0.49, 0.04, 1.1), LEGNO, tondo=0.05),
            scatola((x, -0.055, 2.3), (0.49, 0.04, 1.2), LEGNO, tondo=0.05),
            colora(ellissoide((lato * 0.62, -0.09, 1.6), (0.03, 0.03, 0.03), 8, 6), "#E0B04A"),
        ]
        metti(anta, cardine, y1, z, giro=-105 * lato, gruppo=gruppo)


# ------------------------------------------------------------------ il laghetto (Fishing)

def macchia(x, y, z, raggio_x, raggio_y, spessore, colore, punte, quanto):
    """Un disco con il bordo ondulato: prato, sabbia, acqua."""
    vertici = []
    contorno = disco(1, spessore)
    for punto_x, punto_y, alto in contorno[0]:
        onda = 1 + quanto * math.sin(punte * math.atan2(punto_y, punto_x) + 1)
        vertici.append((x + punto_x * raggio_x * onda, y + punto_y * raggio_y * onda, z + alto))
    return colora((vertici, contorno[1]), colore)


def laghetto():
    acqua = [
        macchia(17.5, 0.5, -0.02, 7.6, 8.2, 0.1, "#7FB572", 5, 0.05),
        macchia(17.5, 0.9, 0.05, 5.2, 5.0, 0.04, "#C7AE86", 3, 0.07),
        macchia(17.5, 0.9, 0.07, 4.9, 4.7, 0.03, "#5FA3B8", 3, 0.07),
        macchia(17.5, 0.9, 0.08, 3.6, 3.5, 0.03, "#4C8FA8", 3, 0.07),
    ]
    costruisci("acqua", acqua)
    pontile = []
    for numero in range(12):
        y = -6.1 + 0.4 * numero
        pontile.append(tra(15.3, 16.9, y, y + 0.37, 0.32, 0.4, dadi.choice(["#A0653A", "#AB7145", "#945C34"])))
    for x in (15.35, 16.85):
        for y in (-5.6, -3.6, -1.6):
            pontile.append(colora(tubo([(x, y, 0), (x, y, 0.75)], [0.08, 0.08], 10, 1), "#7A4A2C"))
        pontile.append(tra(x - 0.05, x + 0.05, -6.1, -1.3, 0.22, 0.32, "#7A4A2C"))
    costruisci("pontile", pontile)
    verde = []
    for x, y in ((19.4, 1.6), (18.6, 2.6), (20.3, 0.2), (14.2, 2.4)):    # le ninfee
        verde.append(colora(porta(dischetto(0.38, 0.03), x, y, 0.1), "#5F9A5B"))
        if x > 19:
            verde.append(colora(ellissoide((x + 0.1, y, 0.2), (0.12, 0.12, 0.09), 10, 7), "#F2A7B5"))
    for x, y in ((12.9, 1.8), (13.1, 2.5), (21.9, 2.6), (21.6, 3.3), (21.3, -1.7)):    # le canne
        for numero in range(6):
            piede = (x + dadi.uniform(-0.3, 0.3), y + dadi.uniform(-0.25, 0.25), 0)
            cima = (piede[0] + dadi.uniform(-0.12, 0.12), piede[1], dadi.uniform(0.9, 1.5))
            verde.append(colora(tubo([piede, cima], [0.03, 0.012], 6, 1), "#6E8F4F"))
            if numero % 2 == 0:
                verde.append(colora(ellissoide(cima, (0.045, 0.045, 0.14), 6, 4), "#7A4A2C"))
    costruisci("canne", verde)
    alberi = []
    misure = [(12.2, 6.4, 3.4, 1.7), (22.9, 5.4, 3.7, 1.9), (24.4, -2.6, 3.2, 1.5), (17.0, 9.6, 4.0, 2.0),
              (20.2, 8.8, 3.3, 1.6)]
    for x, y, alto, raggio in misure:
        alberi += albero(x, y, alto, raggio)
    costruisci("alberi", alberi)
    steccato = []
    for numero in range(27):
        x = 10.6 + 0.55 * numero
        steccato.append(tra(x - 0.09, x + 0.09, 10.4, 10.46, 0, 1.25, "#8E6A55"))
    for z in (0.35, 0.95):
        steccato.append(tra(10.4, 25.1, 10.46, 10.52, z, z + 0.1, "#7A5A48"))
    costruisci("steccato", steccato)
    papera = [    # guarda verso destra
        colora(ellissoide((0, 0, 0.1), (0.3, 0.2, 0.17), 14, 9), "#FBF3E2"),
        colora(ellissoide((-0.27, 0, 0.2), (0.12, 0.09, 0.07), 10, 7), "#FBF3E2"),
        colora(ellissoide((0.2, 0, 0.36), (0.13, 0.12, 0.13), 12, 8), "#FBF3E2"),
        colora(ellissoide((0.35, 0, 0.34), (0.08, 0.06, 0.03), 8, 6), "#F0963C"),
        colora(ellissoide((0.26, -0.1, 0.4), (0.022, 0.016, 0.022), 6, 4), FERRO),
        colora(ellissoide((0.26, 0.1, 0.4), (0.022, 0.016, 0.022), 6, 4), FERRO),
        colora(ellissoide((-0.03, -0.17, 0.15), (0.19, 0.06, 0.1), 10, 7), "#EBDCBE"),
        colora(ellissoide((-0.03, 0.17, 0.15), (0.19, 0.06, 0.1), 10, 7), "#EBDCBE"),
    ]
    metti(papera, 18.4, -0.4, 0.1, gruppo=PAPERA)
    lanterna = [
        colora(tubo([(17.15, -5.9, 0.3), (17.15, -5.9, 1.9)], [0.05, 0.04], 8, 1), FERRO),
        colora(ellissoide((17.15, -5.9, 2.03), (0.14, 0.14, 0.17), 12, 8), LAMPIONE, luce=1.0),
    ]
    costruisci("lanterna", lanterna)
    lampada_di_strada(17.15, -5.7, 1.95, 40, 0.15)


# ------------------------------------------------------------------ da dove si guarda

# Nelle coordinate del sito: x, y in alto, z verso chi guarda. "larga" = i metri che si devono vedere anche sul telefono
VISTE = {
    "home": ((3, 7.6, 42), (0.9, 10.8, 0), 18),    # il tetto resta sotto la barra in alto
    "rooms": ((0, 11, 14), (0, 11, 0), 7),
    "aula": ((-11.15, 2.4, 6.6), (-11.15, 2.1, -4), 4.2),
    "friends": ((-2, 3.15, 0.1), (-2, 2.55, -4), 2.6),    # dentro l'atrio
    "groups": ((0, 19.6, 6.5), (0, 17.6, -5), 7),
    "shop": ((5.1, 2.45, 2.3), (5.1, 1.75, -3.8), 3.6),    # dentro la bottega
    "fishing": ((16.1, 3.4, 13), (16.4, 0.6, 0), 8),
    "profile": ((-11.15, 7.0, 4.6), (-11.15, 6.5, -3), 4.4),
    "porta": ((-2, 3.2, 8.5), (-2, 3, 0), 4),
}
# dove sta la punta del cartello di ogni posto, nella home
ETICHETTE = {"rooms": (0, 12.4, 0), "friends": (-2, 1.6, 3.6), "groups": (1.8, 17.3, 0), "shop": (5.1, 4.2, 1.4),
             "fishing": (17.4, 1.2, 2), "profile": (-11.15, 9.7, 0)}


def dal_sito(punto):
    """Da coordinate del sito a coordinate di Blender."""
    return (punto[0], -punto[2], punto[1])


def aggiungi_viste(misure):
    for nome in VISTE:
        dove, verso, larga = VISTE[nome]
        vista = prepara_luogo.aggiungi_punto("vista_" + nome, dal_sito(dove))
        vista["larga"] = larga
        prepara_luogo.aggiungi_punto("guarda_" + nome, dal_sito(verso))
    bpy.data.objects["vista_rooms"]["scende"] = 3.2    # scorrendo la pagina delle stanze, fin dove c'è il muro
    for nome in ETICHETTE:
        prepara_luogo.aggiungi_punto("etichetta_" + nome, dal_sito(ETICHETTE[nome]))
    sole = prepara_luogo.aggiungi_punto("sole", misure["sole"])
    for nome in misure["luci"]:
        sole[nome] = misure["luci"][nome]
    prepara_luogo.aggiungi_punto("centro", misure["centro"])


def quanto_fitto(centro):
    """Dove si guarda da vicino serve più dettaglio nella luce; per la strada e i lati bastano pochi punti."""
    x, y, z = centro
    if y < -22 or y > 11 or abs(x) > 26:
        return 0.04
    if y < -6.5 or z < 0:
        return 0.3
    if y < -1.05 and z > 4.7 and abs(x) < 8.2:    # il muro pieno: non ha ombre
        return 0.2
    if 2.4 < x < 7.8 and z < 4.2 and y > -1.5:    # la bottega
        return 1.5
    if x < -8.4 and y > -0.5 and z < 9.1:    # aula e camera
        return 1.5
    if -5.2 < x < 1.2 and z < 4.6 and y < 1:    # i gradini
        return 1.5
    return 0.8


def mongolfiera():
    """Riempie il cielo, che sul telefono è mezzo schermo."""
    pezzi = []
    spicchi = 12
    profilo = [(0.5, -2.6), (1.5, -1.5), (2.35, 0.1), (2.3, 1.2), (1.5, 2.2), (0.05, 2.65)]
    colori = ["#E2574C", "#FFF3DC", "#F2B632"]
    for spicchio in range(spicchi):
        da = 2 * math.pi * spicchio / spicchi
        a = 2 * math.pi * (spicchio + 1) / spicchi
        for numero in range(len(profilo) - 1):
            r1, z1 = profilo[numero]
            r2, z2 = profilo[numero + 1]
            vertici = [(r1 * math.cos(da), r1 * math.sin(da), z1), (r1 * math.cos(a), r1 * math.sin(a), z1),
                       (r2 * math.cos(a), r2 * math.sin(a), z2), (r2 * math.cos(da), r2 * math.sin(da), z2)]
            pezzi.append(colora((vertici, [(0, 1, 2, 3)]), colori[spicchio % 3]))
    pezzi.append(morbida(-0.42, 0.42, -0.42, 0.42, -4.3, -3.6, LEGNO_CHIARO, tondo=0.15))
    for x in (-0.36, 0.36):
        for y in (-0.36, 0.36):
            pezzi.append(palo((x, y, -3.65), (x * 1.3, y * 1.3, -2.6), 0.025, FERRO))
    metti(pezzi, -24, 38, 33, gruppo=MONGOLFIERA)


def palazzo():
    prepara_finestre(BUIO)
    # i vetri della facciata sono trasparenti: quanto, e che luce c'è dietro, lo decide il sito
    materiali[VETRO] = materiale(VETRO, BUIO, 1.0)
    strada(AUTOMOBILE)
    cielo_intorno()
    citta()
    vicini()
    mongolfiera()
    muri()
    finestre()
    edera()
    gradini()
    portone()
    atrio()
    dettagli()
    bottega()
    tetto()
    ala()
    laghetto()
    muro_pieno()
    # il sole di giorno, dalla strada a sinistra. Alba, tramonto e notte li fa il sito, cambiando colore alle sue luci
    verso_il_sole = Vector((-22, -30, 30))
    dati = bpy.data.lights.new("sole", "SUN")
    dati.energy = 2.8
    dati.angle = math.radians(5)
    dati.color = colore_lineare("#FFEBCB")[:3]
    luce = aggiungi_alla_scena("sole_vero", dati, (0, 0, 0), None)
    luce.rotation_euler = verso_il_sole.to_track_quat("Z", "Y").to_euler()
    mondo("#D3E0EC", 0.55)
    camere = [(0, -14, 7.5)]    # la vista delle stanze scende fin qui
    for nome in VISTE:
        camere.append(dal_sito(VISTE[nome][0]))
    return {
        "camere": camere, "camera": dal_sito(VISTE["home"][0]), "centro": (0, 0, 0), "sole": tuple(verso_il_sole),
        "luci": {"sfondo": "#C4E3F4", "cielo": "#EFF6FF", "terra": "#CDBFA6", "forza_cielo": 2.3, "colore": "#FFF0D8",
                 "forza": 2.6},
        "gruppi": GRUPPI, "interi": [PORTONE, PAPERA, AUTOMOBILE], "togli": [],
        "senza_ombra": (PRIMO_VETRO, MURO_PIENO),
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python crea_palazzo.py CARTELLA [bozza]")
    else:
        if len(sys.argv) > 2:
            prepara_luogo.CAMPIONI = 12
            prepara_luogo.LATO_LUCE = 1024
        prepara_luogo.MASSIMO_PESO = 1_400_000    # è la prima cosa che si scarica entrando nel sito
        prepara_luogo.QUALITA_IMMAGINI = 65
        svuota_scena()
        materiali.clear()
        misure_palazzo = palazzo()
        prepara_luogo.finisci("palazzo", misure_palazzo, sys.argv[1], aggiungi_viste, quanto_fitto)

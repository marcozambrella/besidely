# Besidely: i regali di compleanno, uno all'anno. Otto si indossano e si disegnano qui; i due poster sono in Poster.css.
#
# Uso:
#   python crea_compleanno.py --glb CARTELLA        un modello .glb per oggetto, da rimpicciolire con comprimi.sh
#   python crea_compleanno.py --negozio CARTELLA    le foto .webp per la bottega
#
# I nomi sono gli id di web/src/catalogo.json. Davanti è -y, la sinistra della persona è +x. L'origine è la stessa degli
# altri accessori (crea_modelli.py): il centro della testa, il perno del busto, oppure il palmo della mano.

import math
import os
import sys

import crea_modelli    # per primo: apre Blender, e mathutils arriva insieme a lui
from mathutils import Matrix, Vector

from crea_modelli import (ciambella, ellissoide, esporta, foglio, fondi, fotografa_accessorio, mantello_da_seduti,
                          orlo_da_seduti, palla_di_ricci, punto_torace, scatola_morbida, siedi, sposta, stella, svuota_scena, tornio, tubo)
from crea_oggetti import (ARANCIO, AZZURRO, CREMA, GIALLO, MENTA, ROSA, ROSSO, VIOLA, colora, gira, in_un_materiale,
                          materiali, porta)

LAMPONE = "#B8416F"
FIAMMA = "#FFB347"
FESTA = [ROSA, GIALLO, AZZURRO, ROSSO, MENTA, VIOLA, ARANCIO]

# da che parte si guardano nella foto; gli altri un po' di lato
crea_modelli.GIRATI.update({"mantello_festa": 160, "palloncini_festa": 158, "cupcake": -20, "farfallone": 14,
                            "fascia_festa": 18})


def giro_di_perle(centro, raggio, quante, grossa):
    """Un anello che si gonfia e si stringe: il bordo di pon pon."""
    punti = []
    grosse = []
    for passo in range(quante * 2 + 1):
        giro = math.pi * passo / quante
        punti.append((centro[0] + raggio * math.cos(giro), centro[1] + raggio * math.sin(giro), centro[2]))
        if passo % 2 == 0:
            grosse.append(grossa)
        else:
            grosse.append(grossa * 0.62)
    return tubo(punti, grosse, 8, 1)


def candelina(x, y, z, alta, grossa, colore):
    """Una candela accesa. La fiamma ha una luce sua."""
    pezzi = [colora(tubo([(x, y, z), (x, y, z + alta)], [grossa, grossa], 8, 1), colore)]
    fiamma = tubo([(x, y, z + alta + grossa * 1.6), (x, y, z + alta + grossa * 3.2), (x, y, z + alta + grossa * 5.4)],
                  [grossa * 0.9, grossa * 1.25, grossa * 0.25], 8, 2)
    pezzi.append(colora(fiamma, FIAMMA, luce=1.6))
    return pezzi


def nella_misura(pezzi, matrice):
    """Tutti i pezzi spostati insieme."""
    spostati = []
    for forma, colore in pezzi:
        spostati.append((sposta(forma, matrice), colore))
    return spostati


# ------------------------------------------------------------------ in testa

def cappello_festa():
    alto = 0.42
    largo = 0.2
    cono = tornio([(0, alto), (0.012, alto - 0.02), (largo * 0.5, alto * 0.5), (largo, 0), (largo * 0.96, -0.012),
                   (0, -0.012)], 28, 1, 2.0)
    pezzi = [colora(cono, ROSA)]
    # cinque strisce che salgono girando
    for numero in range(5):
        righe = []
        for passo in range(9):
            quota = 0.97 * passo / 8
            raggio = largo * (1 - quota) + 0.005
            riga = []
            for colonna in range(4):
                giro = math.radians(72 * numero + 150 * quota + 12 * colonna)
                riga.append((raggio * math.cos(giro), raggio * math.sin(giro), alto * quota))
            righe.append(riga)
        pezzi.append(colora(foglio(righe, 0.008), CREMA))
    pezzi.append(colora(giro_di_perle((0, 0, 0), largo, 15, 0.032), GIALLO))
    pezzi.append(colora(fondi(palla_di_ricci((0, 0, alto + 0.01), 0.055, 16, 0.028), 560, lisciate=3), GIALLO))
    storto = Matrix.Translation((0.03, -0.01, 0.315)) @ Matrix.Rotation(math.radians(9), 4, "Y")
    return nella_misura(pezzi, storto @ Matrix.Rotation(math.radians(-4), 4, "X"))


def corona_di_carta():
    """Carta ritagliata e adesivi: più larga e più leggera della corona d'oro."""
    punte = 8
    in_basso = []
    in_mezzo = []
    in_alto = []
    for passo in range(punte * 4 + 1):
        giro = 2 * math.pi * passo / (punte * 4) + math.pi / 2
        onda = passo / 4 % 1
        alto = 0.1 + 0.13 * (1 - abs(2 * onda - 1))
        for riga, z in ((in_basso, 0.0), (in_mezzo, 0.07), (in_alto, alto)):
            raggio = 0.262 + 0.12 * z
            riga.append((raggio * math.cos(giro), raggio * 0.96 * math.sin(giro), z))
    pezzi = [colora(foglio([in_basso, in_mezzo, in_alto], 0.014), AZZURRO)]
    fascia = []
    for z in (0.012, 0.05):
        riga = []
        for passo in range(33):
            giro = 2 * math.pi * passo / 32
            riga.append((0.274 * math.cos(giro), 0.274 * 0.96 * math.sin(giro), z))
        fascia.append(riga)
    pezzi.append(colora(foglio(fascia, 0.01), ROSA))
    # un adesivo per punta: una stella, un bollo, una stella...
    for punta in range(punte):
        giro = 360 * (punta + 0.5) / punte + 180
        if punta % 2 == 0:
            adesivo = colora(stella(0.042, 0.014), GIALLO)
        else:
            adesivo = colora(ellissoide((0, 0, 0), (0.028, 0.012, 0.028), 12, 6), [ROSSO, VIOLA][punta // 2 % 2])
        su = porta(adesivo[0], 0, -0.279, 0.115)
        pezzi.append((gira(sposta(su, Matrix.Scale(0.96, 4, (0, 1, 0))), z=giro), adesivo[1]))
    return nella_misura(pezzi, Matrix.Translation((0, 0.01, 0.3)) @ Matrix.Rotation(math.radians(-7), 4, "X"))


# ------------------------------------------------------------------ sul viso

def occhiali_festa():
    """Due dolcetti: sotto il pirottino, sopra la glassa, e in cima una candelina. Dentro si vedono gli occhi."""
    pezzi = []
    for lato in (1, -1):
        lente = []
        # il pirottino: spicchi di due colori
        for spicchio in range(8):
            arco = []
            for passo in range(3):
                gradi = math.radians(192 + 19.5 * (spicchio + passo / 2))
                arco.append((0.087 * math.cos(gradi), 0, 0.087 * math.sin(gradi)))
            lente.append(colora(tubo(arco, [0.017] * 3, 8, 1), [GIALLO, CREMA][spicchio % 2]))
        # la glassa: un salsicciotto a onde
        glassa = []
        grossa = []
        for passo in range(15):
            gradi = math.radians(200 - 220 * passo / 14)
            glassa.append((0.092 * math.cos(gradi), 0, 0.092 * math.sin(gradi)))
            grossa.append([0.021, 0.029][passo % 2])
        lente.append(colora(tubo(glassa, grossa, 10, 1), ROSA))
        for numero, gradi in enumerate((158, 122, 62, 24)):
            a = math.radians(gradi)
            zucchero = ellissoide((0.098 * math.cos(a), -0.026, 0.098 * math.sin(a)), (0.011, 0.007, 0.006), 6, 4)
            lente.append(colora(zucchero, [AZZURRO, CREMA, MENTA, ROSSO][numero]))
        lente.extend(candelina(0, 0, 0.112, 0.05, 0.0115, [AZZURRO, MENTA][(lato + 1) // 2]))
        posto = Matrix.Translation((lato * 0.142, -0.356, crea_modelli.ALTEZZA_OCCHI))
        pezzi.extend(nella_misura(lente, posto @ Matrix.Rotation(lato * math.radians(13), 4, "Z")))
        stanghetta = [(lato * 0.236, -0.326, -0.012), (lato * 0.325, -0.24, -0.012), (lato * 0.385, -0.02, -0.02)]
        pezzi.append(colora(tubo(stanghetta, [0.013, 0.012, 0.011], 8, 2), ROSA))
    ponte = [(-0.055, -0.374, -0.02), (0, -0.382, -0.01), (0.055, -0.374, -0.02)]
    pezzi.append(colora(tubo(ponte, [0.013] * 3, 8, 2), ROSA))
    return pezzi


# ------------------------------------------------------------------ sul corpo

def farfallone():
    """Un papillon molto più grande del necessario."""
    pezzi = []
    for lato in (1, -1):
        ala = tubo([(0, 0, 0), (lato * 0.06, 0, 0), (lato * 0.13, 0, 0), (lato * 0.185, 0, 0)],
                   [0.034, 0.062, 0.098, 0.1], 18, 3)
        ala = sposta(ala, Matrix.Scale(0.42, 4, (0, 1, 0)))
        dietro = Matrix.Rotation(lato * math.radians(14), 4, "Z")    # le ali seguono il petto
        pezzi.append(colora(sposta(ala, dietro), VIOLA))
        # la piega che parte dal nodo
        for z in (0.028, -0.028):
            piega = [(lato * 0.03, -0.024, z * 0.5), (lato * 0.075, -0.034, z), (lato * 0.115, -0.043, z * 1.3)]
            pezzi.append(colora(sposta(tubo(piega, [0.006, 0.007, 0.002], 6, 2), dietro), LAMPONE))
        for x, z in ((0.108, 0.0), (0.165, 0.055), (0.17, -0.05), (0.21, 0.005), (0.115, 0.062), (0.118, -0.062)):
            bollo = ellissoide((lato * x, -0.036, z), (0.015, 0.009, 0.015), 10, 6)
            pezzi.append(colora(sposta(bollo, dietro), GIALLO))
    pezzi.append(colora(scatola_morbida((0, -0.012, 0), (0.034, 0.04, 0.042), 0.75, 2), GIALLO))
    return nella_misura(pezzi, Matrix.Translation((0, -0.268, 0.375)) @ Matrix.Rotation(math.radians(-8), 4, "X"))


def sul_torace(giro, altezza, fuori):
    """Un punto staccato dalla maglia, e la direzione in cui guarda la stoffa lì."""
    qui = Vector(punto_torace(giro, altezza))
    di_lato = Vector(punto_torace(giro + 2, altezza)) - qui
    in_su = Vector(punto_torace(giro, altezza + 0.006)) - qui
    verso = di_lato.cross(in_su).normalized()
    return qui + verso * fuori, verso


def fascia_festa():
    """Dalla spalla destra al fianco sinistro, e sul petto una coccarda."""
    passi = 44
    centri = []
    versi = []
    for passo in range(passi):
        giro = 360 * passo / passi - 90
        altezza = 0.265 + 0.215 * math.cos(math.radians(giro + 90))
        centro, verso = sul_torace(giro, altezza, 0)
        centri.append(centro)
        versi.append(verso)
    righe = []
    bordi = [[], []]
    for passo in range(passi + 1):
        qui = passo % passi
        avanti = (centri[(qui + 1) % passi] - centri[qui - 1]).normalized()
        traverso = versi[qui].cross(avanti).normalized()
        riga = []
        # gonfia in mezzo e chiusa sui bordi: sta sopra ai vestiti più spessi senza sembrare staccata da quelli sottili
        for largo, fuori in ((-0.056, 0.0), (-0.046, 0.04), (0, 0.047), (0.046, 0.04), (0.056, 0.0)):
            riga.append(tuple(centri[qui] + traverso * largo + versi[qui] * fuori))
        righe.append(riga)
        bordi[0].append(tuple(centri[qui] - traverso * 0.04 + versi[qui] * 0.044))
        bordi[1].append(tuple(centri[qui] + traverso * 0.04 + versi[qui] * 0.044))
    pezzi = [colora(foglio(righe, 0.012), LAMPONE)]
    for bordo in bordi:
        pezzi.append(colora(tubo(bordo, [0.0085] * len(bordo), 6, 1), GIALLO))

    # la coccarda: due code, un disco di petali, un disco liscio, una stella
    coccarda = []
    for lato in (1, -1):
        coda = [[(-0.022, 0.006, -0.03), (0.022, 0.006, -0.03)], [(-0.027, 0.002, -0.09), (0.027, 0.002, -0.09)],
                [(-0.03, 0.004, -0.15), (0.03, 0.004, -0.125)]]
        coccarda.append(colora(gira(foglio(coda, 0.012), y=lato * -20), [ROSA, AZZURRO][(lato + 1) // 2]))
    for petalo in range(12):
        giro = math.radians(30 * petalo)
        centro = (0.062 * math.sin(giro), 0, 0.062 * math.cos(giro))
        coccarda.append(colora(ellissoide(centro, (0.023, 0.014, 0.023), 8, 5), GIALLO))
    coccarda.append(colora(ellissoide((0, -0.004, 0), (0.062, 0.02, 0.062), 20, 8), CREMA))
    coccarda.append(colora(porta(stella(0.045, 0.016), 0, -0.02, 0), LAMPONE))
    centro, _ = sul_torace(16, 0.265 + 0.215 * math.cos(math.radians(106)), 0.062)
    pezzi.extend(nella_misura(coccarda, Matrix.Translation(centro) @ Matrix.Rotation(math.radians(14), 4, "Z")))
    return pezzi


# ------------------------------------------------------------------ sulla schiena

def stella_filante(gradi, larga, lunga, raggio_in_piu, onda):
    """Una striscia di carta che scende dal collo, con la coda a due punte."""
    righe = []
    for passo in range(9):
        quota = passo / 8
        raggio = 0.235 + 0.15 * (quota * lunga / 0.68) ** 0.8 + raggio_in_piu
        raggio += 0.02 * quota * math.sin(7 * quota + onda)
        riga = []
        for colonna in range(3):
            di_lato = colonna - 1
            a = math.radians(gradi + di_lato * larga * (1 - 0.14 * quota) / 2)
            z = 0.455 - lunga * quota
            if passo == 8 and colonna == 1:
                z += 0.05    # il taglio in mezzo alla coda
            riga.append((raggio * 1.05 * math.sin(a), 0.03 + raggio * math.cos(a), z))
        righe.append(riga)
    return foglio(righe, 0.014)


def mantello_festa():
    """Come il mantello: stesso collo e stessa lunghezza, così da seduti si raccoglie uguale."""
    pezzi = []
    for numero in range(9):
        lunga = 0.68 - 0.07 * (numero * 2 % 3) / 2
        striscia = stella_filante(-60 + 15 * numero, 15.5, lunga, 0, numero * 1.9)
        pezzi.append(colora(striscia, FESTA[numero % 7]))
    for numero in range(8):
        striscia = stella_filante(-52.5 + 15 * numero, 13, 0.27, 0.022, numero * 2.3)
        pezzi.append(colora(striscia, FESTA[(numero + 4) % 7]))
    pezzi.append(colora(ciambella((0, 0.012, 0.462), 0.198, 0.18, 0.046, 32, 8, inclina=0.03), CREMA))
    for numero in range(9):
        giro = 2 * math.pi * numero / 9
        bollo = (0.224 * math.cos(giro), 0.012 + 0.206 * math.sin(giro), 0.492 + 0.03 * math.sin(giro))
        pezzi.append(colora(ellissoide(bollo, (0.02, 0.02, 0.016), 8, 5), FESTA[numero * 2 % 7]))
    pezzi.append(colora(porta(stella(0.066, 0.03), 0, -0.226, 0.425), GIALLO))
    return pezzi


def palloncini_festa():
    """Un pacco regalo portato come uno zaino, e cinque palloncini che lo tirano su."""
    pezzi = [colora(scatola_morbida((0, 0.27, 0.19), (0.135, 0.095, 0.125), 0.12, 1), ROSA)]
    pezzi.append(colora(scatola_morbida((0, 0.27, 0.3), (0.146, 0.106, 0.028), 0.12, 1), LAMPONE))
    pezzi.append(colora(scatola_morbida((0, 0.27, 0.197), (0.026, 0.111, 0.136), 0.12, 1), GIALLO))
    for lato in (1, -1):
        cappio = tubo([(0, 0, 0), (lato * 0.045, 0, 0.026), (lato * 0.085, 0, 0.03)], [0.014, 0.028, 0.03], 10, 2)
        pezzi.append(colora(porta(sposta(cappio, Matrix.Scale(0.6, 4, (0, 1, 0))), 0, 0.27, 0.335), GIALLO))
        bretella = [(lato * 0.1, 0.2, 0.31), (lato * 0.135, 0.17, 0.45), (lato * 0.15, 0.06, 0.515),
                    (lato * 0.15, -0.09, 0.47)]
        for giro, z in ((46, 0.36), (50, 0.27), (62, 0.18), (90, 0.12), (130, 0.09)):
            punto, _ = sul_torace(lato * giro, z, 0.024)
            bretella.append(tuple(punto))
        pezzi.append(colora(tubo(bretella, [0.024] * len(bretella), 8, 2), VIOLA))
    palle = [(-0.5, 0.3, 0.84, AZZURRO), (0.52, 0.32, 0.92, GIALLO), (-0.36, 0.42, 1.14, ROSSO),
             (0.33, 0.44, 1.21, MENTA), (0.0, 0.48, 1.3, VIOLA)]
    for x, y, z, colore in palle:
        pezzi.append(colora(ellissoide((x, y, z), (0.125, 0.125, 0.148), 16, 11), colore))
        pezzi.append(colora(ellissoide((x, y, z - 0.152), (0.022, 0.022, 0.016), 7, 4), colore))
        filo = [(x, y, z - 0.16), (x * 0.62, y * 0.96, z * 0.62), (0, 0.27, 0.34)]
        pezzi.append(colora(tubo(filo, [0.006] * 3, 5, 3), CREMA))
    return pezzi


# ------------------------------------------------------------------ in mano

def cupcake():
    """Nell'origine c'è il palmo, come per la tazza."""
    pezzi = []
    # il pirottino a pieghe
    vertici = []
    facce = []
    spicchi = 36
    for z, raggio in ((-0.07, 0.046), (0.012, 0.066)):
        for spicchio in range(spicchi):
            giro = 2 * math.pi * spicchio / spicchi
            piega = raggio + 0.0035 * (1 - 2 * (spicchio % 2))
            vertici.append((piega * math.cos(giro), piega * math.sin(giro), z))
    for spicchio in range(spicchi):
        dopo = (spicchio + 1) % spicchi
        facce.append((spicchio, dopo, spicchi + dopo, spicchi + spicchio))
    facce.append(tuple(reversed(range(spicchi))))
    facce.append(tuple(range(spicchi, spicchi * 2)))
    pezzi.append(colora((vertici, facce), AZZURRO))
    # la glassa: un giro solo che sale stringendosi
    linea = []
    grossa = []
    for passo in range(29):
        quota = passo / 28
        giro = 2 * math.pi * 2.6 * quota
        raggio = 0.046 * (1 - quota)
        linea.append((raggio * math.cos(giro), raggio * math.sin(giro), 0.026 + 0.07 * quota))
        grossa.append(0.031 - 0.014 * quota)
    pezzi.append(colora(tubo(linea, grossa, 10, 1), ROSA))
    for numero in range(9):
        giro = 2 * math.pi * numero / 9 + 0.3
        quota = numero % 3 / 3
        raggio = 0.075 - 0.03 * quota
        posto = (raggio * math.cos(giro), raggio * math.sin(giro), 0.034 + 0.036 * quota)
        pezzi.append(colora(ellissoide(posto, (0.0075, 0.0075, 0.0075), 6, 4), [CREMA, GIALLO, MENTA][numero % 3]))
    pezzi.extend(candelina(0, 0, 0.1, 0.07, 0.011, GIALLO))
    return nella_misura(pezzi, Matrix.Translation((0, -0.085, 0.03)))


REGALI = {
    "cappello_festa": cappello_festa,
    "corona_di_carta": corona_di_carta,
    "occhiali_festa": occhiali_festa,
    "farfallone": farfallone,
    "fascia_festa": fascia_festa,
    "mantello_festa": mantello_festa,
    "palloncini_festa": palloncini_festa,
    "cupcake": cupcake,
}


def esporta_regali(cartella):
    os.makedirs(cartella, exist_ok=True)
    for nome in REGALI:
        svuota_scena()
        materiali.clear()
        oggetto = in_un_materiale(nome, REGALI[nome]())
        if nome == "fascia_festa":
            siedi(oggetto, orlo_da_seduti)
        elif nome == "mantello_festa":
            siedi(oggetto, mantello_da_seduti)
        esporta(os.path.join(cartella, nome + ".glb"))


def fotografa_regali(cartella):
    os.makedirs(cartella, exist_ok=True)
    for nome in REGALI:
        materiali.clear()
        fotografa_accessorio(nome, REGALI[nome], os.path.join(cartella, nome + ".webp"))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Uso: python crea_compleanno.py --glb CARTELLA oppure --negozio CARTELLA")
    elif sys.argv[1] == "--glb":
        esporta_regali(sys.argv[2])
    elif sys.argv[1] == "--negozio":
        fotografa_regali(sys.argv[2])

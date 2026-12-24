"""Controllo delle foto caricate: i nudi si fermano prima di salvarli.

Ogni foto passa da un modello piccolo e veloce. Può sbagliare: chi viene fermato può chiedere subito un secondo
controllo, una volta per foto, e allora decide un modello più pesante. Le foto non escono da questo server, e quelle
fermate non si salvano da nessuna parte. Da dove vengono i modelli: modelli_foto/LICENZE.txt
"""

import base64
import hashlib
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

from database import Database
from limiti import conta_richiesta, errore

CARTELLA = Path(__file__).parent / "modelli_foto"

# da 0 a 1: da quanto in su una foto si ferma. Con questi numeri, su 1.100 foto innocue il primo controllo ne ferma
# 35, e dopo il secondo ne restano fermate 8
SOGLIA_PICCOLO = 0.5
SOGLIA_GRANDE = 0.5

# quante al giorno per persona, tra banner e foto dei gruppi: ogni controllo occupa il server per quasi un secondo,
# un ricorso per sei
FOTO_AL_GIORNO = 10
RICORSI_AL_GIORNO = 3

# punti per lato: il sito manda foto da 1000 al massimo. Una enorme riempirebbe la memoria del server
LATO_MASSIMO = 2000

# il modello piccolo si apre alla prima foto e poi resta in memoria
modello_piccolo = None

# una foto alla volta, perché su Render abbiamo un decimo di processore e 512 MB. Sempre nello stesso thread: ognuno
# si tiene un po' della memoria dei modelli, e con dieci foto insieme il server arrivava a 359 MB invece che a 189
CONTROLLORE = ThreadPoolExecutor(max_workers=1)

# le foto già respinte due volte, come (id della persona, impronta della foto). Solo in memoria: serve a non rifare
# il controllo pesante per la stessa foto
respinte = set()
RESPINTE_MASSIME = 10_000


def apri_modello(nome: str):
    # si importa solo qui: è una libreria pesante, e rallenterebbe l'accensione del server
    import onnxruntime

    opzioni = onnxruntime.SessionOptions()
    opzioni.intra_op_num_threads = 1
    opzioni.enable_cpu_mem_arena = False  # la memoria torna libera dopo ogni foto
    return onnxruntime.InferenceSession(CARTELLA / nome, opzioni, providers=["CPUExecutionProvider"])


def in_numeri(foto: Image.Image, lato: int, metodo: Image.Resampling) -> np.ndarray:
    """La foto come la vogliono i modelli: quadrata, prima i colori e poi le righe, dentro una lista di una foto."""
    numeri = np.asarray(foto.resize((lato, lato), metodo), dtype=np.float32)
    return numeri.transpose(2, 0, 1)[np.newaxis]


def voto_piccolo(foto: Image.Image) -> float:
    """Quanto è probabile che sia un nudo, da 0 a 1."""
    global modello_piccolo
    if modello_piccolo is None:
        modello_piccolo = apri_modello("safety.onnx")
    risposte = modello_piccolo.run(None, {"image": in_numeri(foto, 224, Image.Resampling.BILINEAR)})
    # le tre probabilità sono: violenza, nudo, niente di strano
    return float(risposte[0][0][1])


def voto_grande(foto: Image.Image) -> float:
    """Come voto_piccolo. Questo modello serve di rado: si apre ogni volta e poi si butta, per non tenere la memoria."""
    modello = apri_modello("marqo.onnx")
    # vuole i colori da -1 a 1
    numeri = in_numeri(foto, 384, Image.Resampling.BICUBIC) / 127.5 - 1
    nudo, normale = modello.run(None, {"input": numeri})[0][0]
    # dà due punteggi: così diventano una probabilità
    return float(1 / (1 + np.exp(normale - nudo)))


def apri_foto(immagine: str) -> Image.Image:
    """Solo JPEG, come li manda il sito: non hanno parti trasparenti né animazioni che il controllo non vedrebbe."""
    tipo, _, contenuto = immagine.partition(",")
    if tipo != "data:image/jpeg;base64":
        raise errore(400, "immagine_non_valida", "Use a JPG picture.")
    try:
        foto = Image.open(BytesIO(base64.b64decode(contenuto, validate=True)), formats=["JPEG"])
        if max(foto.size) > LATO_MASSIMO:
            raise errore(400, "immagine_non_valida", "This picture is too large. Try a smaller one.")
        return foto.convert("RGB")
    except (ValueError, OSError, Image.DecompressionBombError):
        raise errore(400, "immagine_non_valida", "This picture looks broken. Try another one.")


def esamina(id_utente: str, immagine: str, ricorso: bool) -> None:
    impronta = (id_utente, hashlib.sha256(immagine.encode()).hexdigest())
    if impronta not in respinte:
        foto = apri_foto(immagine)
        if voto_piccolo(foto) < SOGLIA_PICCOLO:
            return
        if not ricorso:
            messaggio = "We couldn't accept this photo. You can ask for a second check, or try another one."
            raise errore(400, "foto_fermata", messaggio)
        if voto_grande(foto) < SOGLIA_GRANDE:
            return
        if len(respinte) >= RESPINTE_MASSIME:
            respinte.clear()
        respinte.add(impronta)
    messaggio = "We checked again, and we still can't accept this photo. Please try another one."
    raise errore(400, "foto_rifiutata", messaggio)


def controlla_foto(id_utente: str, immagine: str, ricorso: bool) -> None:
    """Da chiamare prima di salvare una foto, e prima di aprire il database: può farsi aspettare qualche secondo.

    "ricorso" è vero quando la persona chiede il secondo controllo. Se non lancia errori, la foto si può salvare.
    """
    with Database() as db:
        if ricorso:
            contata = conta_richiesta(db, id_utente, "ricorso_foto", RICORSI_AL_GIORNO)
            messaggio = f"You can ask for {RICORSI_AL_GIORNO} second checks a day. Try again tomorrow."
        else:
            contata = conta_richiesta(db, id_utente, "foto", FOTO_AL_GIORNO)
            messaggio = f"You can upload {FOTO_AL_GIORNO} photos a day. Try again tomorrow."
    if not contata:
        raise errore(429, "troppe_foto", messaggio)
    CONTROLLORE.submit(esamina, id_utente, immagine, ricorso).result()

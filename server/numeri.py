"""Monete, prezzi, probabilità e missioni: tutti i numeri del gioco da bilanciare insieme si cambiano solo qui.

I prezzi dei singoli oggetti stanno in web/src/catalogo.json. Il sito non ha numeri suoi: li riceve dal server.
"""

# --- Iscriversi ---

# a ogni account nuovo, una volta sola: bastano per una pescata, o per uno degli oggetti meno cari
MONETE_BENVENUTO = 300

# --- Studiare ---

# studiati in tutto in un giorno perché valga, in ogni modalità e anche in più volte
SECONDI_GIORNATA = 10 * 60

# una moneta al minuto, uguale per tutte le modalità, per il moltiplicatore. Sale ogni mezz'ora studiata nella
# giornata, non nella sessione: una pausa o un cambio di modalità non lo azzera
MINUTI_SCATTO = 30
MOLTIPLICATORI = [1, 1.25, 1.5, 1.75, 2]  # l'ultimo resta fino ai minuti pagati
MINUTI_PAGATI = 180  # al giorno: oltre si studia lo stesso, senza monete
PERCENTO_GRUPPO = 10  # monete in più per chi studia insieme

# --- Spendere ---

PREZZO_LUOGO = 500  # per cambiare il luogo del gruppo. La prima scelta è gratis

# dalla meno alla più rara. "compleanno" non c'è: quegli oggetti non si pescano mai, vedi negozio.py
RARITA = ["comune", "non_comune", "raro", "epico", "leggendario", "segreto"]

PREZZO_PESCATA = 300

# quante volte su 100 esce ogni cosa: sono i numeri che il sito mostra a tutti
PROBABILITA = {
    "monete": 20,
    "comune": 60,
    "non_comune": 12,
    "raro": 5.5,
    "epico": 2,
    "leggendario": 0.45,
    "segreto": 0.05,
}

# dopo 9 pescate senza un raro o meglio, la decima ne dà uno per forza
PESCATE_PER_GARANZIA = 10

# quando escono monete: quante, e quante volte su 100. In media sono 63
MONETE_PESCATE = {
    25: 50,
    50: 35,
    150: 12,
    500: 3,
}

# un oggetto che hai già torna in monete. Devono restare basse: chi ha già tutto non deve poter aprire all'infinito
MONETE_DOPPIONE = {
    "comune": 40,
    "non_comune": 80,
    "raro": 200,
    "epico": 400,
    "leggendario": 800,
    "segreto": 1500,
}

# "probabilita" vale per ogni carta. Con "garantito", se le prime carte non arrivano a quella rarità ci pensa l'ultima.
# "probabilita_scelta": quante volte su 100 dentro c'è anche un pacchetto "scelta".
# Senza prezzo non si comprano: "missione" arriva dalle ore di studio, "scelta" anche dagli altri pacchetti
PACCHETTI = [
    {
        "tipo": "piccolo",
        "prezzo": 400,
        "quanti": 3,
        "si_sceglie": False,
        "garantito": None,
        "probabilita_scelta": 3,
        "probabilita": PROBABILITA,
    },
    {
        "tipo": "grande",
        "prezzo": 900,
        "quanti": 5,
        "si_sceglie": False,
        "garantito": "raro",
        "probabilita_scelta": 8,
        "probabilita": {
            "monete": 15,
            "comune": 50,
            "non_comune": 22,
            "raro": 10,
            "epico": 2.5,
            "leggendario": 0.45,
            "segreto": 0.05,
        },
    },
    {
        "tipo": "raro",
        "prezzo": 1200,
        "quanti": 3,
        "si_sceglie": False,
        "garantito": "raro",
        "probabilita_scelta": 15,
        "probabilita": {
            "monete": 0,
            "comune": 0,
            "non_comune": 45,
            "raro": 36,
            "epico": 15,
            "leggendario": 3.5,
            "segreto": 0.5,
        },
    },
    {
        "tipo": "missione",
        "prezzo": None,
        "quanti": 4,
        "si_sceglie": False,
        "garantito": "raro",
        "probabilita_scelta": 10,
        "probabilita": {
            "monete": 10,
            "comune": 25,
            "non_comune": 40,
            "raro": 17,
            "epico": 6.3,
            "leggendario": 1.5,
            "segreto": 0.2,
        },
    },
    {
        "tipo": "scelta",
        "prezzo": None,
        "quanti": 3,
        "si_sceglie": True,
        "garantito": None,
        "probabilita_scelta": 0,
        "probabilita": {
            "monete": 0,
            "comune": 0,
            "non_comune": 40,
            "raro": 42,
            "epico": 14.5,
            "leggendario": 3,
            "segreto": 0.5,
        },
    },
]

# a quante ore di studio in tutto si apre ogni missione, e che pacchetto dà. Non scadono mai
MISSIONI = {
    2: "missione",
    5: "scelta",
    10: "missione",
    20: "scelta",
    35: "missione",
    50: "scelta",
    75: "missione",
    100: "scelta",
    150: "missione",
    200: "scelta",
}

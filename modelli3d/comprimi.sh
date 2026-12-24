#!/bin/bash
# Rimpicciolisce di circa tre volte i modelli fatti da crea_modelli.py, senza differenze visibili.
# Uso: comprimi.sh CARTELLA_DI_PARTENZA CARTELLA_DI_ARRIVO
# -kn, -km e -ke tengono i nomi dei nodi e dei materiali e i dati aggiunti: il sito trova i pezzi da quelli.
for modello in "$1"/*.glb; do
  npx --yes gltfpack@1.3.0 -i "$modello" -o "$2/$(basename "$modello")" -cc -kn -km -ke
done

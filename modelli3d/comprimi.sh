#!/bin/bash
# Rimpicciolisce di circa tre volte i modelli fatti da crea_modelli.py, senza differenze visibili.
# Uso: comprimi.sh CARTELLA_DI_PARTENZA CARTELLA_DI_ARRIVO [altre opzioni di gltfpack]
# Le persone sono piccole, bastano numeri più corti: comprimi.sh DA A -vp 12 -vn 6 -vc 6 -si 0.75
# -kn, -km e -ke tengono i nomi dei nodi e dei materiali e i dati aggiunti: il sito trova i pezzi da quelli.
for modello in "$1"/*.glb; do
  npx --yes gltfpack@1.3.0 -i "$modello" -o "$2/$(basename "$modello")" -cc -kn -km -ke "${@:3}"
done

// Quello che si muove da solo nelle stanze al chiuso: il gatto che dorme, il disco che gira, il fuoco, i pesci, le luci.
// Sono pezzi del luogo con un nome loro (vedi "gruppi" in modelli3d/crea_luoghi.py).
import { useEffect, useMemo } from 'react'
import { useFrame } from '@react-three/fiber'
import { BoxGeometry, Color, InstancedMesh, MeshBasicMaterial, Object3D } from 'three'
import type { Mesh, MeshStandardMaterial, Vector3 } from 'three'
import { liberaCopie } from './modelli.ts'
import { useCalma } from './schermo.ts'

const UN_GIRO = Math.PI * 2

// ---------- I pezzi che si muovono ----------

/** "posto" è dove sta il pezzo da fermo, "tempo" sono i secondi. */
type Moto = (pezzo: Object3D, posto: Vector3, tempo: number) => void

/** Il gatto dorme. Ogni tanto si stira: si allunga e si appiattisce, poi torna acciambellato. */
function dorme(pezzo: Object3D, _: Vector3, tempo: number) {
  const passati = (tempo + 30) % 45
  let stirato = 0
  if (passati < 5) {
    stirato = Math.sin((passati / 5) * Math.PI) ** 2
  }
  pezzo.scale.x = 1 + 0.2 * stirato
  pezzo.scale.y = 1 + 0.04 * Math.sin(tempo * 1.6) - 0.16 * stirato
}

function giraIlDisco(pezzo: Object3D, _: Vector3, tempo: number) {
  pezzo.rotation.y = -tempo * 3.4 // 33 giri al minuto
}

/** Le tre fiamme, una per colore, si allungano e si piegano ognuna per conto suo. */
function brucia(pezzo: Object3D, _: Vector3, tempo: number) {
  const lingue: Object3D[] = pezzo.userData.lingue
  for (let numero = 0; numero < lingue.length; numero++) {
    const lingua = lingue[numero]
    const fase = numero * 2.1
    lingua.scale.y = 0.95 + 0.13 * Math.sin(tempo * 7 + fase) + 0.09 * Math.sin(tempo * 11.3 + fase * 2)
    lingua.rotation.z = 0.07 * Math.sin(tempo * 4.1 + fase)
  }
}

/** Nuota in tondo per il lungo della vasca, che sta contro la parete di sinistra. */
function nuota(pezzo: Object3D, posto: Vector3, tempo: number) {
  const giro = tempo * 0.45 + posto.y * 30 // l'altezza è diversa per ognuno: così non vanno insieme
  pezzo.position.x = posto.x + 0.05 * Math.sin(giro)
  pezzo.position.y = posto.y + 0.03 * Math.sin(tempo * 0.7 + posto.y * 9)
  pezzo.position.z = posto.z + 0.33 * Math.cos(giro)
  pezzo.rotation.y = Math.atan2(0.33 * Math.sin(giro), 0.05 * Math.cos(giro))
}

/** Le bolle della lampada di lava salgono, si fermano in cima e tornano giù. */
function sale(pezzo: Object3D, posto: Vector3, tempo: number) {
  const giro = tempo * 0.4 + posto.x * 90
  pezzo.position.y = posto.y + 0.14 * (1 - Math.cos(giro))
  pezzo.scale.y = 1 + 0.25 * Math.sin(giro)
}

function dondola(pezzo: Object3D, _: Vector3, tempo: number) {
  pezzo.rotation.z = 0.3 * Math.sin(tempo * Math.PI)
}

/** L'orologio del salotto segna l'ora vera di chi guarda. */
function segnaLeOre(pezzo: Object3D) {
  const adesso = new Date()
  pezzo.rotation.z = (-(adesso.getHours() + adesso.getMinutes() / 60) / 12) * UN_GIRO
}

function segnaIMinuti(pezzo: Object3D) {
  pezzo.rotation.z = (-new Date().getMinutes() / 60) * UN_GIRO
}

const MOTI: Record<string, Moto> = {
  gatto: dorme,
  disco: giraIlDisco,
  fuoco: brucia,
  pendolo: dondola,
  lancetta_delle_ore: segnaLeOre,
  lancetta_dei_minuti: segnaIMinuti,
  pesce_1: nuota,
  pesce_2: nuota,
  pesce_3: nuota,
  bolla_1: sale,
  bolla_2: sale,
  bolla_3: sale,
}

// ---------- Le luci che respirano ----------

// i materiali accesi si chiamano come il loro colore. Il numero è in che momento brilla ognuno
const LUCI: Record<string, number> = {
  '#FFE3AE': 0, // le lucine della camera, tre gruppi
  '#FFE0A6': 2.1,
  '#FFE6B6': 4.2,
  '#C9A6FF': 0, // i neon della sala giochi
  '#FF9AD8': 1.6,
  '#7FE9FF': 3.1,
  '#A98BFF': 4.7,
}

type Vivi = { pezzi: { pezzo: Object3D; posto: Vector3; muovi: Moto }[]; luci: MeshStandardMaterial[] }

/** Nel file le fiamme sono un pezzo solo. Qui ognuna prende un perno, in basso in mezzo al fuoco: da lì si allunga. */
function separaLingue(fuoco: Object3D) {
  const fiamme: Object3D[] = []
  fuoco.traverse((nodo) => {
    if ((nodo as Mesh).isMesh) {
      fiamme.push(nodo)
    }
  })
  const lingue: Object3D[] = []
  for (const fiamma of fiamme) {
    const perno = new Object3D()
    fuoco.add(perno)
    perno.attach(fiamma)
    lingue.push(perno)
  }
  fuoco.userData.lingue = lingue
}

/** Il resto del luogo sta fermo e three.js non ne ricalcola le posizioni (preparaLuogo): per questi va riacceso. */
function sciogli(pezzo: Object3D) {
  pezzo.traverse((nodo) => {
    nodo.matrixAutoUpdate = true
    nodo.matrixWorldAutoUpdate = true
  })
}

function trovaVivi(scena: Object3D): Vivi {
  const vivi: Vivi = { pezzi: [], luci: [] }
  scena.traverse((nodo) => {
    if (nodo.name in MOTI) {
      // il modello resta in memoria e si ritrova spostato: il posto di partenza vale solo la prima volta
      if (nodo.userData.posto === undefined) {
        nodo.userData.posto = nodo.position.clone()
      }
      vivi.pezzi.push({ pezzo: nodo, posto: nodo.userData.posto, muovi: MOTI[nodo.name] })
    }
    const materiale = (nodo as Mesh).material as MeshStandardMaterial | undefined
    if (materiale !== undefined && materiale.name in LUCI && !vivi.luci.includes(materiale)) {
      vivi.luci.push(materiale)
    }
  })
  for (const { pezzo } of vivi.pezzi) {
    if (pezzo.name === 'fuoco' && pezzo.userData.lingue === undefined) {
      separaLingue(pezzo)
    }
    sciogli(pezzo)
  }
  return vivi
}

// ---------- Le barre della musica, in alto nella sala giochi ----------

const BARRE = { quante: 48, da: -4.05, a: 4.05, basso: 3.36, z: -2.15 }
const DAL_VIOLA_AL_ROSA = ['#8E6BFF', '#6FDBFF', '#FF8FD0']

function creaBarre(): InstancedMesh {
  const barre = new InstancedMesh(new BoxGeometry(0.1, 1, 0.03), new MeshBasicMaterial(), BARRE.quante)
  barre.frustumCulled = false
  const colore = new Color()
  for (let numero = 0; numero < BARRE.quante; numero++) {
    const posto = (numero / BARRE.quante) * (DAL_VIOLA_AL_ROSA.length - 1)
    const prima = Math.floor(posto)
    colore.set(DAL_VIOLA_AL_ROSA[prima]).lerp(new Color(DAL_VIOLA_AL_ROSA[prima + 1]), posto - prima)
    barre.setColorAt(numero, colore)
  }
  return barre
}

const barra = new Object3D() // una sola: prende il posto di ognuna, e si segna

function Barre() {
  const fermo = useCalma()
  const barre = useMemo(() => creaBarre(), [])
  useEffect(() => () => liberaCopie(barre), [barre])

  useFrame((stato) => {
    const tempo = fermo ? 2 : stato.clock.elapsedTime
    for (let numero = 0; numero < BARRE.quante; numero++) {
      const onda = Math.sin(tempo * 1.7 + numero * 0.45) + Math.sin(tempo * 2.9 - numero * 0.83)
      const alta = 0.16 + 0.07 * onda
      const quota = numero / (BARRE.quante - 1)
      barra.position.set(BARRE.da + (BARRE.a - BARRE.da) * quota, BARRE.basso + alta / 2, BARRE.z)
      barra.scale.y = alta
      barra.updateMatrix()
      barre.setMatrixAt(numero, barra.matrix)
    }
    barre.instanceMatrix.needsUpdate = true
  })

  return <primitive object={barre} />
}

export function Arredi({ scena, quale }: { scena: Object3D; quale: string }) {
  const fermo = useCalma()
  const vivi = useMemo(() => trovaVivi(scena), [scena])

  useFrame((stato) => {
    const tempo = fermo ? 2 : stato.clock.elapsedTime
    for (const { pezzo, posto, muovi } of vivi.pezzi) {
      muovi(pezzo, posto, tempo)
    }
    for (const luce of vivi.luci) {
      luce.emissiveIntensity = 0.85 + 0.25 * Math.sin(tempo * 1.1 + LUCI[luce.name])
    }
  })

  return quale === 'gaming' ? <Barre /> : null
}

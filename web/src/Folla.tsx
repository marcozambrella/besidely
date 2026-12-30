// La gente sullo sfondo dei luoghi all'aperto e i passanti della home. Un manichino smontato (modelli3d/crea_folla.py) ripetuto tante volte:
// la scheda grafica disegna tutte le teste insieme, poi tutte le maglie... Dove stanno è in folle.ts, cosa fanno in comparse.ts.
import { Suspense, useEffect, useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import { useGLTF } from '@react-three/drei'
import {
  CircleGeometry,
  Color,
  InstancedMesh,
  MathUtils,
  MeshBasicMaterial,
  MeshLambertMaterial,
  Object3D,
} from 'three'
import type { Material, Mesh } from 'three'
import { aspettoDi, figuraDi } from './comparse.ts'
import type { Aspetto, Figura } from './comparse.ts'
import { useExtra } from './fatica.ts'
import { FOLLE } from './folle.ts'
import type { Comparsa } from './folle.ts'
import { indirizzoModello } from './modelli.ts'
import { Riparo } from './Pezzi.tsx'
import { useCalma, usePiccolo } from './schermo.ts'

// gli snodi, in metri: gli stessi di un nostro personaggio
const ANCA = 0.36
const GINOCCHIO = 0.15
const MEZZE_ANCHE = 0.105
const SPALLA = 0.4 // dalle anche
const MEZZE_SPALLE = 0.19
const COLLO = 0.48
const SEDUTA = ANCA - 0.1 // da seduti il bacino sta appena sopra il gradino

const SUL_TELEFONO = 32 // quanti, dei primi: in folle.ts vengono prima quelli in mezzo
const PRONTEZZA = 9 // più è alto, prima se ne vanno
const LONTANANZA = 0.12 // quanto i colori vanno verso quello del cielo: chi studia resta il più acceso

// ---------- Il manichino ----------

type Manichino = Record<
  | 'radice'
  | 'bacino'
  | 'collo'
  | 'spalla_sx'
  | 'spalla_dx'
  | 'anca_sx'
  | 'anca_dx'
  | 'ginocchio_sx'
  | 'ginocchio_dx',
  Object3D
>
type Snodo = keyof Manichino

function snodo(genitore: Object3D, x: number, y: number): Object3D {
  const nuovo = new Object3D()
  nuovo.position.set(x, y, 0)
  genitore.add(nuovo)
  return nuovo
}

/** Uno solo per tutti: prende la posa di uno, si segnano le posizioni dei pezzi, e passa al prossimo. */
function creaManichino(): Manichino {
  const radice = new Object3D()
  radice.rotation.order = 'YXZ' // prima si gira, poi si inclina: se no chi sta di spalle dondolerebbe storto
  const bacino = snodo(radice, 0, ANCA)
  const ancaSinistra = snodo(bacino, MEZZE_ANCHE, 0)
  const ancaDestra = snodo(bacino, -MEZZE_ANCHE, 0)
  return {
    radice,
    bacino,
    collo: snodo(bacino, 0, COLLO),
    spalla_sx: snodo(bacino, MEZZE_SPALLE, SPALLA),
    spalla_dx: snodo(bacino, -MEZZE_SPALLE, SPALLA),
    anca_sx: ancaSinistra,
    anca_dx: ancaDestra,
    ginocchio_sx: snodo(ancaSinistra, 0, -GINOCCHIO),
    ginocchio_dx: snodo(ancaDestra, 0, -GINOCCHIO),
  }
}

function gradi(quanti: number): number {
  return MathUtils.degToRad(quanti)
}

/** "quanto" va da 1 a 0 quando la folla se ne va: rimpiccioliscono tutti. */
function mettiInPosa(manichino: Manichino, comparsa: Comparsa, figura: Figura, quanto: number) {
  const { radice, collo } = manichino
  const seduto = comparsa.posa === 'seduto' || comparsa.posa === 'prato'
  radice.position.set(figura.x, figura.su - (seduto ? SEDUTA * comparsa.alto : 0), figura.z)
  radice.rotation.set(gradi(figura.dondola[0]), gradi(figura.verso), gradi(figura.dondola[1]))
  radice.scale.setScalar(comparsa.alto * quanto)
  collo.rotation.set(gradi(-figura.testa[1]), gradi(figura.testa[0]), 0)
  manichino.spalla_sx.rotation.set(gradi(-figura.braccia[0]), 0, gradi(figura.largo[0]))
  manichino.spalla_dx.rotation.set(gradi(-figura.braccia[1]), 0, gradi(-figura.largo[1]))
  manichino.anca_sx.rotation.x = gradi(-figura.cosce[0])
  manichino.anca_dx.rotation.x = gradi(-figura.cosce[1])
  manichino.ginocchio_sx.rotation.x = gradi(figura.ginocchia[0])
  manichino.ginocchio_dx.rotation.x = gradi(figura.ginocchia[1])
  radice.updateMatrixWorld()
}

// ---------- I pezzi da ripetere ----------

type Pezzo = { forma: string; snodo: Snodo; colore: string }

/** Di cosa è fatta una persona: quale forma, attaccata dove, di che colore. */
function pezziDi(comparsa: Comparsa, aspetto: Aspetto): Pezzo[] {
  const pezzi: Pezzo[] = [
    { forma: 'testa', snodo: 'collo', colore: aspetto.pelle },
    { forma: aspetto.acconciatura, snodo: 'collo', colore: aspetto.capelli },
    { forma: 'busto', snodo: 'bacino', colore: aspetto.maglia },
  ]
  if (aspetto.cappello) {
    pezzi.push({ forma: 'cappello', snodo: 'collo', colore: '#D9BE8C' })
  }
  if (aspetto.zaino !== null) {
    pezzi.push({ forma: 'zaino', snodo: 'bacino', colore: aspetto.zaino })
  }
  // la gonna è rigida: da seduti starebbe dritta attraverso le gambe
  if (aspetto.gonna && comparsa.posa !== 'seduto' && comparsa.posa !== 'prato') {
    pezzi.push({ forma: 'gonna', snodo: 'bacino', colore: aspetto.sotto })
  }
  if (comparsa.posa === 'foto') {
    pezzi.push({ forma: 'telefono', snodo: 'spalla_dx', colore: '#4A4648' })
  }
  for (const lato of ['sx', 'dx'] as const) {
    pezzi.push({ forma: 'manica', snodo: `spalla_${lato}`, colore: aspetto.maglia })
    pezzi.push({ forma: 'mano', snodo: `spalla_${lato}`, colore: aspetto.pelle })
    pezzi.push({ forma: 'coscia', snodo: `anca_${lato}`, colore: aspetto.sotto })
    pezzi.push({ forma: 'stinco', snodo: `ginocchio_${lato}`, colore: aspetto.sotto })
    pezzi.push({ forma: 'scarpa', snodo: `ginocchio_${lato}`, colore: aspetto.scarpe })
  }
  return pezzi
}

/** Un pezzo di una persona: quale copia è, di quale maglia, e lo snodo che segue. */
type Copia = { maglia: InstancedMesh; numero: number; snodo: Snodo }
type Montata = { maglie: InstancedMesh[]; persone: Copia[][] }

/** Una maglia per forma, con tutte le sue copie già colorate; e per ogni persona l'elenco delle sue. */
function monta(modello: Object3D, comparse: Comparsa[], cielo: string): Montata {
  const tutti: Pezzo[][] = []
  const quante: Record<string, number> = {}
  for (let chi = 0; chi < comparse.length; chi++) {
    const pezzi = pezziDi(comparse[chi], aspettoDi(chi))
    tutti.push(pezzi)
    for (const { forma } of pezzi) {
      quante[forma] = (quante[forma] ?? 0) + 1
    }
  }

  const maglie: Record<string, InstancedMesh> = {}
  for (const forma of Object.keys(quante)) {
    const originale = modello.getObjectByName(forma) as Mesh
    const materiale = new MeshLambertMaterial({ vertexColors: forma === 'testa' }) // lì ci sono anche gli occhi
    maglie[forma] = new InstancedMesh(originale.geometry, materiale, quante[forma])
    maglie[forma].frustumCulled = false // la gente è sparsa dappertutto: qualcuno si vede sempre
    maglie[forma].count = 0
  }

  const velo = new Color(cielo)
  const tinta = new Color()
  const persone: Copia[][] = []
  for (const pezzi of tutti) {
    const copie: Copia[] = []
    for (const { forma, snodo, colore } of pezzi) {
      const maglia = maglie[forma]
      maglia.setColorAt(maglia.count, tinta.set(colore).lerp(velo, LONTANANZA))
      copie.push({ maglia, numero: maglia.count, snodo })
      maglia.count++
    }
    persone.push(copie)
  }
  return { maglie: Object.values(maglie), persone }
}

/** L'ombra per terra: un ovale scuro a testa. Quelle vere arrivano solo attorno a chi studia. */
function creaOmbre(quante: number): InstancedMesh {
  const forma = new CircleGeometry(0.3, 16)
  forma.rotateX(-Math.PI / 2)
  forma.scale(1.15, 1, 0.8)
  forma.translate(0.08, 0.03, -0.05) // il sole viene da davanti, a sinistra
  const materiale = new MeshBasicMaterial({
    color: '#4A2E22',
    transparent: true,
    opacity: 0.4,
    depthWrite: false,
  })
  const ombre = new InstancedMesh(forma, materiale, quante)
  ombre.frustumCulled = false
  return ombre
}

/** Cambiando luogo questa gente non serve più: via dalla scheda grafica. Le forme restano, sono le stesse per tutti. */
function libera(maglie: InstancedMesh[], ombre: InstancedMesh) {
  for (const maglia of [ombre, ...maglie]) {
    maglia.dispose()
    const materiale = maglia.material as Material
    materiale.dispose()
  }
  ombre.geometry.dispose()
}

// ---------- La folla ----------

function Comparse({ comparse, cielo, via }: { comparse: Comparsa[]; cielo: string; via: boolean }) {
  const modello = useGLTF(indirizzoModello('folla'), false)
  const fermo = useCalma()
  const manichino = useRef<Manichino | null>(null)
  const quanto = useRef(via ? 0 : 1)
  const { maglie, persone } = useMemo(() => monta(modello.scene, comparse, cielo), [modello, comparse, cielo])
  const ombre = useMemo(() => creaOmbre(comparse.length), [comparse])
  useEffect(() => () => libera(maglie, ombre), [maglie, ombre])

  useFrame((stato, passato) => {
    quanto.current = MathUtils.damp(quanto.current, via ? 0 : 1, PRONTEZZA, Math.min(passato, 0.05))
    const nessuno = quanto.current < 0.01
    for (const maglia of [ombre, ...maglie]) {
      maglia.visible = !nessuno
    }
    if (nessuno) {
      return
    }
    const ora = fermo ? 0 : stato.clock.elapsedTime
    manichino.current ??= creaManichino()
    const { radice } = manichino.current
    for (let chi = 0; chi < comparse.length; chi++) {
      const figura = figuraDi(comparse[chi], chi, ora)
      mettiInPosa(manichino.current, comparse[chi], figura, quanto.current)
      for (const { maglia, numero, snodo } of persone[chi]) {
        maglia.setMatrixAt(numero, manichino.current[snodo].matrixWorld)
      }
      radice.position.y = figura.su
      radice.rotation.set(0, 0, 0) // l'ombra non gira e non si inclina con chi la fa
      radice.updateMatrixWorld()
      ombre.setMatrixAt(chi, radice.matrixWorld)
    }
    for (const maglia of [ombre, ...maglie]) {
      maglia.instanceMatrix.needsUpdate = true
    }
  })

  return (
    <>
      <primitive object={ombre} />
      {maglie.map((maglia) => (
        <primitive object={maglia} key={maglia.uuid} />
      ))}
    </>
  )
}

/** Nei luoghi al chiuso non c'è nessuno. Il luogo non aspetta la folla, e se il file non arriva ne fa a meno. */
export function Folla({ quale, via = false }: { quale: string; via?: boolean }) {
  const piccolo = usePiccolo()
  const extra = useExtra()
  const folla = FOLLE[quale]
  const comparse = useMemo(() => folla?.gente.slice(0, piccolo ? SUL_TELEFONO : undefined), [folla, piccolo])
  if (folla === undefined) {
    return null
  }
  return (
    <Riparo>
      <Suspense fallback={null}>
        <Comparse comparse={comparse} cielo={folla.cielo} via={via || !extra} />
      </Suspense>
    </Riparo>
  )
}

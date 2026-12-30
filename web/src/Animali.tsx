// Gli animali dei luoghi: farfalle sui fiori, uccelli in cielo, piccioni in piazza, e di notte le lucciole.
// Fatti di pochi triangoli e ripetuti come la folla. Stanno sullo sfondo e vanno piano: qui si studia.
import { useEffect, useMemo, useRef } from 'react'
import type { RefObject } from 'react'
import { useFrame } from '@react-three/fiber'
import {
  AdditiveBlending,
  BufferGeometry,
  Color,
  DataTexture,
  DoubleSide,
  Float32BufferAttribute,
  InstancedMesh,
  MathUtils,
  MeshLambertMaterial,
  Object3D,
  RGBAFormat,
  Shape,
  ShapeGeometry,
  Vector2,
} from 'three'
import type { PointsMaterial } from 'three'
import { useExtra } from './fatica.ts'
import { useCalma, usePiccolo } from './schermo.ts'

type Punto = [number, number] // x e z, in metri

type Posti = {
  farfalle: Punto[] // il fiore attorno a cui gira ognuna
  stormo: { alto: number; lontano: number } | null // attraversa il cielo ogni tanto
  inTondo: { x: number; z: number; alto: number; raggio: number } | null // girano sopra il monumento
}

// Sul telefono solo le prime farfalle: qui vengono prima quelle in mezzo.
const POSTI: Record<string, Posti> = {
  casa: {
    farfalle: [
      [11.6, 2.6],
      [22, 1.4],
      [9, 2.4],
      [13.4, -4.6],
      [23, 4],
      [-17, 5],
      [20.4, -5.4],
      [12.6, 5],
      [15, -6],
      [-7, 5],
    ],
    stormo: { alto: 27, lontano: -34 },
    inTondo: { x: 7, z: -16, alto: 24.5, raggio: 7 },
  },
  colosseo: {
    farfalle: [
      [-1, -3.6],
      [-4.4, 2.6],
      [4.6, 2.6],
      [0.9, -4],
      [-6.2, 0],
      [6.4, -1],
      [-6.4, -8.2],
      [8.6, -8.6],
      [-8.8, -7.4],
      [4.8, -3.4],
    ],
    stormo: { alto: 9.6, lontano: -46 },
    inTondo: { x: 3, z: -32, alto: 8.6, raggio: 5.5 },
  },
  parigi: {
    farfalle: [
      [-1.2, -3.8],
      [-4.4, 3],
      [4.5, 3],
      [1, -4.2],
      [-7, -3.6],
      [7.2, -3.2],
      [-6, 1],
      [6.1, 1],
      [-5.4, -12.6],
      [5.4, -13],
    ],
    stormo: { alto: 9.4, lontano: -46 },
    inTondo: { x: 0.3, z: -25, alto: 8.4, raggio: 5 },
  },
  spagna: {
    farfalle: [
      [-2.6, -9.6],
      [2.6, -9.6],
      [-4.5, -3.4],
      [4.5, -3.4],
      [-7.6, -1.4],
      [7.8, -1.6],
    ],
    stormo: { alto: 10.4, lontano: -46 },
    inTondo: { x: 0, z: -23, alto: 9.6, raggio: 4.5 },
  },
  washington: {
    farfalle: [
      [-4.6, -6],
      [4.6, -6],
      [-6.2, -3.2],
      [6.2, -3.2],
      [-7.2, -6.2],
      [7.2, -6.2],
      [-9.6, -6.4],
      [9.6, -6.4],
    ],
    stormo: { alto: 9.2, lontano: -46 },
    inTondo: { x: 0, z: -32, alto: 8.2, raggio: 5 },
  },
}
const FARFALLE_SUL_TELEFONO = 4
const TINTE = ['#F4B942', '#FFF3DC', '#EE8A5F', '#8FB6E8', '#F2A7B8']

const IN_STORMO = 7
const TRAVERSATA = 55 // secondi per passare da una parte all'altra
const OGNI_QUANTO = 80 // secondi tra un passaggio e l'altro
const IN_TONDO = 4
const LUCCIOLE = 16

// ---------- Le ali ----------

/** L'ala sinistra, attaccata lungo z = la direzione in cui si vola. La destra è la stessa, specchiata. */
function creaAla(contorno: Punto[]): BufferGeometry {
  const punti = []
  for (const [x, z] of contorno) {
    punti.push(new Vector2(x, z))
  }
  return new ShapeGeometry(new Shape(punti)).rotateX(Math.PI / 2)
}

const ALA_DI_FARFALLA: Punto[] = [
  [0, 0],
  [0.05, 0.075],
  [0.095, 0.07],
  [0.085, 0.012],
  [0.062, -0.004],
  [0.066, -0.05],
  [0.028, -0.068],
]
// con mezzo corpo attaccato: la coda, il becco
const ALA_DI_UCCELLO: Punto[] = [
  [0, -0.3],
  [0, 0.26],
  [0.05, 0.17],
  [0.26, 0.15],
  [0.6, -0.08],
  [0.27, 0],
  [0.07, -0.08],
  [0.08, -0.3],
]

/** Tante coppie di ali con una maglia sola. "tinte" le colora a turno. */
function creaAli(contorno: Punto[], quante: number, tinte: string[]): InstancedMesh {
  const materiale = new MeshLambertMaterial({ side: DoubleSide })
  const ali = new InstancedMesh(creaAla(contorno), materiale, quante * 2)
  ali.frustumCulled = false
  const tinta = new Color()
  for (let numero = 0; numero < quante * 2; numero++) {
    ali.setColorAt(numero, tinta.set(tinte[Math.floor(numero / 2) % tinte.length]))
  }
  return ali
}

function libera(maglia: InstancedMesh) {
  maglia.geometry.dispose()
  const materiale = maglia.material as MeshLambertMaterial
  materiale.dispose()
  maglia.dispose()
}

/** Un animale in volo: dov'è, da che parte va, e quanto tiene su le ali (in radianti). */
type Volo = { x: number; y: number; z: number; verso: number; ali: number; grande: number }

const corpo = new Object3D() // uno solo per tutti: prende il posto di uno, si segnano le ali, e passa al prossimo
const ala = new Object3D()
corpo.rotation.order = 'YXZ'
corpo.add(ala)

function segnaAli(maglia: InstancedMesh, numero: number, volo: Volo) {
  corpo.position.set(volo.x, volo.y, volo.z)
  corpo.rotation.y = volo.verso
  corpo.scale.setScalar(volo.grande)
  for (const lato of [1, -1]) {
    ala.scale.x = lato
    ala.rotation.z = lato * volo.ali
    corpo.updateMatrixWorld()
    maglia.setMatrixAt(numero * 2 + (lato === 1 ? 0 : 1), ala.matrixWorld)
  }
}

// ---------- Come volano ----------

/** Dove sta una farfalla all'istante "ora": gira attorno al suo fiore, ogni tanto ci si posa sopra. */
function puntoDellaFarfalla([x, z]: Punto, numero: number, ora: number): [number, number, number] {
  const tempo = ora + numero * 17
  const inVolo = MathUtils.smoothstep(Math.sin(tempo * 0.13), -0.7, -0.2)
  const largo = 0.75 * inVolo
  return [
    x + largo * (Math.sin(tempo * 0.31) + 0.4 * Math.sin(tempo * 0.83 + 1)),
    0.3 + inVolo * (0.3 + 0.16 * Math.sin(tempo * 1.1)),
    z + 0.6 * largo * (Math.cos(tempo * 0.27) + 0.4 * Math.sin(tempo * 0.71)),
  ]
}

function voloDellaFarfalla(fiore: Punto, numero: number, ora: number, grande: number): Volo {
  const [x, y, z] = puntoDellaFarfalla(fiore, numero, ora)
  const [dopoX, , dopoZ] = puntoDellaFarfalla(fiore, numero, ora + 0.2)
  const battito = ora * 11 + numero * 2
  return { x, y, z, verso: Math.atan2(dopoX - x, dopoZ - z), ali: 0.55 + 0.75 * Math.sin(battito), grande }
}

/** Battono le ali per un po', poi planano. */
function battitoDiUccello(ora: number, numero: number): number {
  const plana = MathUtils.smoothstep(Math.sin(ora * 0.5 + numero * 1.7), 0.2, 0.7)
  return 0.16 + (1 - plana) * 0.55 * Math.sin(ora * 6 + numero * 1.3)
}

/** In formazione, a punta di freccia, da sinistra a destra. */
function voloNelloStormo(stormo: NonNullable<Posti['stormo']>, numero: number, ora: number): Volo {
  const quota = (ora % OGNI_QUANTO) / TRAVERSATA
  const fila = Math.ceil(numero / 2)
  const lato = numero % 2 === 0 ? 1 : -1
  return {
    x: -48 + 96 * quota - fila * 1.5,
    y: stormo.alto + 1.2 * Math.sin(quota * 4) + 0.12 * Math.sin(ora * 0.8 + numero),
    z: stormo.lontano + lato * fila * 1.1,
    verso: Math.PI / 2,
    ali: battitoDiUccello(ora, numero),
    grande: 1.5,
  }
}

function voloInTondo(tondo: NonNullable<Posti['inTondo']>, numero: number, ora: number): Volo {
  const giro = ora * 0.17 + numero * 1.45
  const raggio = tondo.raggio + 0.8 * Math.sin(ora * 0.11 + numero * 2)
  return {
    x: tondo.x + raggio * Math.sin(giro),
    y: tondo.alto + 0.5 * Math.sin(ora * 0.23 + numero * 1.9),
    z: tondo.z + 0.5 * raggio * Math.cos(giro),
    verso: Math.atan2(Math.cos(giro), -0.5 * Math.sin(giro)),
    ali: battitoDiUccello(ora, numero + 9),
    grande: 1.05,
  }
}

// ---------- Le lucciole ----------

/** Un puntino tondo che sfuma verso il bordo. */
function creaAlone(): DataTexture {
  const lato = 32
  const punti = new Uint8Array(lato * lato * 4).fill(255)
  for (let numero = 0; numero < lato * lato; numero++) {
    const x = (numero % lato) - (lato - 1) / 2
    const y = Math.floor(numero / lato) - (lato - 1) / 2
    const vicino = Math.max(0, 1 - Math.hypot(x, y) / (lato / 2))
    punti[numero * 4 + 3] = 255 * Math.min(1, 2 * vicino * vicino)
  }
  const alone = new DataTexture(punti, lato, lato, RGBAFormat)
  alone.needsUpdate = true
  return alone
}

function creaLucciole(): BufferGeometry {
  const forma = new BufferGeometry()
  forma.setAttribute('position', new Float32BufferAttribute(new Float32Array(LUCCIOLE * 3), 3))
  forma.setAttribute('color', new Float32BufferAttribute(new Float32Array(LUCCIOLE * 3), 3))
  return forma
}

/** Vanno dove di giorno vanno le farfalle, e si accendono e si spengono piano, ognuna per conto suo. */
function muoviLucciole(forma: BufferGeometry, fiori: Punto[], ora: number) {
  const punti = forma.getAttribute('position')
  const colori = forma.getAttribute('color')
  for (let numero = 0; numero < LUCCIOLE; numero++) {
    const [x, y, z] = puntoDellaFarfalla(fiori[numero % fiori.length], numero * 3 + 1, ora * 0.7)
    const luce = Math.max(0, Math.sin(ora * 0.9 + numero * 2.4)) ** 2
    punti.setXYZ(numero, x, y, z)
    colori.setXYZ(numero, luce, 0.86 * luce, 0.4 * luce)
  }
  punti.needsUpdate = true
  colori.needsUpdate = true
}

// ---------- Tutti insieme ----------

function Volanti({ posti, lampade }: { posti: Posti; lampade: RefObject<number> }) {
  const fermo = useCalma()
  const piccolo = usePiccolo()
  const lucciole = useRef<PointsMaterial>(null)
  const { stormo, inTondo } = posti
  const fiori = useMemo(
    () => posti.farfalle.slice(0, piccolo ? FARFALLE_SUL_TELEFONO : undefined),
    [posti, piccolo],
  )
  const farfalle = useMemo(() => creaAli(ALA_DI_FARFALLA, fiori.length, TINTE), [fiori])
  const uccelli = useMemo(() => creaAli(ALA_DI_UCCELLO, IN_STORMO + IN_TONDO, ['#5E5268', '#7A6C84']), [])
  const puntini = useMemo(() => creaLucciole(), [])
  const alone = useMemo(() => creaAlone(), [])
  useEffect(() => () => libera(farfalle), [farfalle])
  useEffect(() => () => libera(uccelli), [uccelli])
  useEffect(() => () => puntini.dispose(), [puntini])
  useEffect(() => () => alone.dispose(), [alone])

  useFrame((stato) => {
    const tempo = fermo ? 20 : stato.clock.elapsedTime
    const buio = MathUtils.smoothstep(lampade.current, 0.4, 0.8)
    // di notte le farfalle e gli uccelli vanno a dormire: rimpiccioliscono fino a sparire
    for (let numero = 0; numero < fiori.length; numero++) {
      segnaAli(farfalle, numero, voloDellaFarfalla(fiori[numero], numero, tempo, 1 - buio))
    }
    for (let numero = 0; numero < IN_STORMO; numero++) {
      if (stormo !== null) {
        const volo = voloNelloStormo(stormo, numero, tempo)
        volo.grande *= 1 - buio
        segnaAli(uccelli, numero, volo)
      }
    }
    for (let numero = 0; numero < IN_TONDO; numero++) {
      if (inTondo !== null) {
        const volo = voloInTondo(inTondo, numero, tempo)
        volo.grande *= 1 - buio
        segnaAli(uccelli, IN_STORMO + numero, volo)
      }
    }
    for (const maglia of [farfalle, uccelli]) {
      maglia.visible = buio < 1
      maglia.instanceMatrix.needsUpdate = true
    }
    lucciole.current!.opacity = buio
    if (buio > 0) {
      muoviLucciole(puntini, fiori, tempo)
    }
  })

  return (
    <>
      <primitive object={farfalle} />
      <primitive object={uccelli} />
      <points geometry={puntini} frustumCulled={false} dispose={null}>
        <pointsMaterial
          ref={lucciole}
          vertexColors
          map={alone}
          size={0.16}
          transparent
          opacity={0}
          depthWrite={false}
          blending={AdditiveBlending}
        />
      </points>
    </>
  )
}

export function Animali({ quale, lampade }: { quale: string; lampade: RefObject<number> }) {
  const posti = POSTI[quale]
  const extra = useExtra()
  if (posti === undefined || !extra) {
    return null
  }
  return <Volanti posti={posti} lampade={lampade} />
}

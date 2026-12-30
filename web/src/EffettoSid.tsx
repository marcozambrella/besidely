// Quello che si muove intorno a Sid: scintille, stelle, nastri di luce. Si sbloccano con i giorni di streak.
import { useEffect, useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import {
  BufferGeometry,
  Color,
  DoubleSide,
  ExtrudeGeometry,
  Float32BufferAttribute,
  MeshBasicMaterial,
  Object3D,
  Shape,
  SphereGeometry,
} from 'three'
import type { Group, InstancedMesh } from 'three'
import { ingrigia } from './fiamma.ts'

interface Proprieta {
  quale: string // id del catalogo
  spento: boolean // grigio come lui
  fermo: boolean
}

export function EffettoSid({ quale, spento, fermo }: Proprieta) {
  const tutto = useRef<Group>(null)
  useEffect(() => {
    if (spento) {
      return ingrigia(tutto.current!)
    }
  }, [quale, spento])
  const scintille = SCINTILLE[quale]
  return (
    <group ref={tutto}>
      {quale === 'nastri_di_luce' && <Nastri fermo={fermo} />}
      {scintille !== undefined && <Scintille key={quale} {...scintille} fermo={fermo} />}
    </group>
  )
}

const MOMENTO = 3.4 // quello della foto

// ---------- Le scintille ----------

interface TipoDiScintille {
  forma: BufferGeometry
  colori: string[]
  quante: number
  grandi: number // metri
  vita: number // secondi, da terra fino in alto
  gira: boolean
}

const LUCE = new MeshBasicMaterial() // uno per tutti
const PALLINA = new SphereGeometry(1, 12, 8)

function formaStella(): BufferGeometry {
  const contorno = new Shape()
  for (let punta = 0; punta < 10; punta++) {
    const raggio = punta % 2 === 0 ? 1 : 0.46
    const angolo = (punta * Math.PI) / 5
    const x = Math.sin(angolo) * raggio
    const y = Math.cos(angolo) * raggio
    if (punta === 0) {
      contorno.moveTo(x, y)
    } else {
      contorno.lineTo(x, y)
    }
  }
  return new ExtrudeGeometry(contorno, {
    depth: 0.2,
    bevelThickness: 0.12,
    bevelSize: 0.12,
    bevelSegments: 2,
  }).center()
}

const SCINTILLE: Record<string, TipoDiScintille> = {
  prime_scintille: {
    forma: PALLINA,
    colori: ['#FF8A1F', '#FFC83A', '#FFF1B0'],
    quante: 24,
    grandi: 0.024,
    vita: 3.2,
    gira: false,
  },
  scintille_stella: {
    forma: formaStella(),
    colori: ['#FFC21F', '#FFDF6B', '#FFF3C4'],
    quante: 18,
    grandi: 0.062,
    vita: 4.6,
    gira: true,
  },
}

const ALTE = 1.5 // metri
const segnaposto = new Object3D()

/** Salgono girandogli intorno, ognuna per conto suo: nascono piccole, crescono e svaniscono. */
function Scintille(props: TipoDiScintille & { fermo: boolean }) {
  const { forma, colori, quante, grandi, vita, gira, fermo } = props
  const tutte = useRef<InstancedMesh>(null)

  useEffect(() => {
    for (let numero = 0; numero < quante; numero++) {
      tutte.current!.setColorAt(numero, new Color(colori[numero % colori.length]))
    }
    tutte.current!.instanceColor!.needsUpdate = true
  }, [colori, quante])

  useFrame(({ clock }) => {
    const tempo = fermo ? MOMENTO : clock.elapsedTime
    for (let numero = 0; numero < quante; numero++) {
      // angoli e tempi vanno con due passi diversi: con lo stesso si metterebbero in fila
      const quota = (tempo / vita + numero * 0.618) % 1
      const angolo = numero * 1.9 + quota * 1.3
      const raggio = 0.42 + 0.12 * Math.sin(numero * 5.1) + 0.05 * Math.sin(tempo * 2 + numero)
      segnaposto.position.set(Math.sin(angolo) * raggio, 0.08 + quota * ALTE, Math.cos(angolo) * raggio)
      segnaposto.rotation.set(0, gira ? tempo * 1.5 + numero : 0, gira ? Math.sin(tempo + numero) * 0.4 : 0)
      segnaposto.scale.setScalar(grandi * Math.sin(quota * Math.PI) * (0.7 + 0.5 * ((numero * 0.37) % 1)))
      segnaposto.updateMatrix()
      tutte.current!.setMatrixAt(numero, segnaposto.matrix)
    }
    tutte.current!.instanceMatrix.needsUpdate = true
  })

  return <instancedMesh ref={tutte} args={[forma, LUCE, quante]} frustumCulled={false} dispose={null} />
}

// ---------- I nastri ----------

const NASTRI = [
  { colori: ['#FFF3B8', '#FFC23D'], giro: 0, alto: 0.12 },
  { colori: ['#FFE3D6', '#FF7F62'], giro: Math.PI, alto: 0.3 },
]
const SETA = new MeshBasicMaterial({
  vertexColors: true,
  transparent: true,
  side: DoubleSide,
  depthWrite: false,
})
const PUNTI = 48

/** Una striscia che gira intorno a lui salendo: alle punte si assottiglia e svanisce. */
function formaNastro([chiaro, scuro]: string[]): BufferGeometry {
  const posti: number[] = []
  const tinte: number[] = []
  const facce: number[] = []
  const colore = new Color()
  for (let punto = 0; punto <= PUNTI; punto++) {
    const quota = punto / PUNTI
    const angolo = quota * Math.PI * 1.8
    const raggio = 0.52 + 0.05 * Math.sin(quota * Math.PI)
    const alto = Math.sin(quota * Math.PI * 2) * 0.05 + quota * 0.42
    const largo = 0.045 * Math.sin(quota * Math.PI)
    colore.set(scuro).lerp(new Color(chiaro), quota)
    for (const lato of [-1, 1]) {
      posti.push(Math.sin(angolo) * raggio, alto + largo * lato, Math.cos(angolo) * raggio)
      tinte.push(colore.r, colore.g, colore.b, Math.sin(quota * Math.PI))
    }
    if (punto < PUNTI) {
      const primo = punto * 2
      facce.push(primo, primo + 1, primo + 2, primo + 1, primo + 3, primo + 2)
    }
  }
  const forma = new BufferGeometry()
  forma.setAttribute('position', new Float32BufferAttribute(posti, 3))
  forma.setAttribute('color', new Float32BufferAttribute(tinte, 4)) // il quarto numero è quanto si vede
  forma.setIndex(facce)
  return forma
}

function Nastri({ fermo }: { fermo: boolean }) {
  const tutti = useRef<Group>(null)
  const forme = useMemo(() => {
    const fatte = []
    for (const nastro of NASTRI) {
      fatte.push(formaNastro(nastro.colori))
    }
    return fatte
  }, [])

  useEffect(() => {
    return () => {
      for (const forma of forme) {
        forma.dispose()
      }
    }
  }, [forme])

  useFrame(({ clock }) => {
    const tempo = fermo ? MOMENTO : clock.elapsedTime
    tutti.current!.children.forEach((nastro, numero) => {
      nastro.rotation.y = NASTRI[numero].giro + tempo * 1.1
      nastro.position.y = NASTRI[numero].alto + Math.sin(tempo * 1.3 + numero * 2) * 0.05
    })
  })

  return (
    <group ref={tutti}>
      {forme.map((forma, numero) => (
        <mesh key={numero} geometry={forma} material={SETA} frustumCulled={false} />
      ))}
    </group>
  )
}

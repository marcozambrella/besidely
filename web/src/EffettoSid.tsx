// Quello che si muove intorno a Sid. Scintille, stelle e nastri si sbloccano con i giorni di streak; bolle, foglie,
// lucciole e cometa si comprano o si pescano.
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
  ShapeGeometry,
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
      {quale === 'cometa' && <Cometa fermo={fermo} />}
      {scintille !== undefined && <Scintille key={quale} {...scintille} fermo={fermo} />}
    </group>
  )
}

const MOMENTO = 3.4 // quello della foto

// ---------- Le scintille ----------

interface TipoDiScintille {
  forma: BufferGeometry
  materiale: MeshBasicMaterial
  colori: string[]
  quante: number
  grandi: number // metri
  vita: number // secondi, da quando nasce a quando svanisce
  muove: (tempo: number, numero: number, quota: number) => void // `quota`: a che punto della vita è, da 0 a 1
}

const LUCE = new MeshBasicMaterial() // uno per tutti
const FOGLIO = new MeshBasicMaterial({ side: DoubleSide })
const PALLINA = new SphereGeometry(1, 12, 8)
const PALLA = new SphereGeometry(1, 24, 16)

/** Palle che non sembrano piene. `vedi` dice quanto si vede un punto: `dritto` è 1 al centro e 0 sul bordo. */
function velata(nome: string, vedi: string): MeshBasicMaterial {
  const materiale = new MeshBasicMaterial({ transparent: true, depthWrite: false })
  materiale.onBeforeCompile = (programma) => {
    programma.vertexShader = programma.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vVerso;')
      .replace('#include <project_vertex>', '#include <project_vertex>\nvVerso = normalMatrix * normal;')
    programma.fragmentShader = programma.fragmentShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vVerso;')
      .replace(
        '#include <color_fragment>',
        '#include <color_fragment>\nvec3 verso = normalize(vVerso);\nfloat dritto = abs(verso.z);\n' + vedi,
      )
  }
  materiale.customProgramCacheKey = () => nome
  return materiale
}
// la bolla ha il bordo e un riflesso in alto a sinistra; la lucciola è un punto con intorno il suo alone
const BOLLA = velata(
  'bolla',
  `float riflesso = smoothstep(0.93, 0.97, dot(verso, normalize(vec3(-0.45, 0.5, 0.75))));
  diffuseColor.a = max(0.14 + 0.8 * pow(1.0 - dritto, 1.6), riflesso);
  diffuseColor.rgb = mix(diffuseColor.rgb, vec3(1.0), riflesso);`,
)
const LUCCIOLA = velata(
  'lucciola',
  `float cuore = smoothstep(0.88, 0.96, dritto);
  diffuseColor.a = max(cuore, 0.55 * pow(dritto, 3.0));
  diffuseColor.rgb = mix(diffuseColor.rgb, vec3(1.0, 1.0, 0.85), cuore);`,
)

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

function formaFoglia(): BufferGeometry {
  const contorno = new Shape()
  contorno.moveTo(0, -1)
  contorno.quadraticCurveTo(0.85, -0.1, 0, 1)
  contorno.quadraticCurveTo(-0.85, -0.1, 0, -1)
  return new ShapeGeometry(contorno, 8)
}

// ---------- Come si muovono ----------

const ALTE = 1.5 // metri
const segnaposto = new Object3D()

/** Salgono girandogli intorno. Angoli e tempi vanno con due passi diversi: con lo stesso si metterebbero in fila. */
function sale(tempo: number, numero: number, quota: number) {
  const angolo = numero * 1.9 + quota * 1.3
  const raggio = 0.42 + 0.12 * Math.sin(numero * 5.1) + 0.05 * Math.sin(tempo * 2 + numero)
  segnaposto.position.set(Math.sin(angolo) * raggio, 0.08 + quota * ALTE, Math.cos(angolo) * raggio)
  segnaposto.rotation.set(0, 0, 0)
}

function saleGirando(tempo: number, numero: number, quota: number) {
  sale(tempo, numero, quota)
  segnaposto.rotation.set(0, tempo * 1.5 + numero, Math.sin(tempo + numero) * 0.4)
}

/** Le foglie scendono ondeggiando, un po' di qua e un po' di là. */
function scende(tempo: number, numero: number, quota: number) {
  const onda = Math.sin(tempo * 1.7 + numero * 2.3)
  const angolo = numero * 1.9 + onda * 0.35
  const raggio = 0.46 + 0.14 * Math.sin(numero * 5.1)
  segnaposto.position.set(Math.sin(angolo) * raggio, ALTE * (1 - quota), Math.cos(angolo) * raggio)
  segnaposto.rotation.set(0.3 + onda * 0.5, onda * 0.8, numero * 1.3 + onda * 0.6)
}

/** Le lucciole girano senza fretta, ognuna intorno al suo posto. */
function vaga(tempo: number, numero: number) {
  const angolo = numero * 1.9 + Math.sin(tempo * 0.4 + numero) * 0.5
  const raggio = 0.52 + 0.1 * Math.sin(tempo * 0.6 + numero * 3)
  const alta = 0.25 + ((numero * 0.618) % 1) * 1.1 + Math.sin(tempo * 0.9 + numero * 2) * 0.08
  segnaposto.position.set(Math.sin(angolo) * raggio, alta, Math.cos(angolo) * raggio)
  segnaposto.rotation.set(0, 0, 0)
}

const SCINTILLE: Record<string, TipoDiScintille> = {
  prime_scintille: {
    forma: PALLINA,
    materiale: LUCE,
    colori: ['#FF8A1F', '#FFC83A', '#FFF1B0'],
    quante: 24,
    grandi: 0.024,
    vita: 3.2,
    muove: sale,
  },
  scintille_stella: {
    forma: formaStella(),
    materiale: LUCE,
    colori: ['#FFC21F', '#FFDF6B', '#FFF3C4'],
    quante: 18,
    grandi: 0.062,
    vita: 4.6,
    muove: saleGirando,
  },
  bolle: {
    forma: PALLA,
    materiale: BOLLA,
    colori: ['#4FB8EE', '#A98BF0', '#5FD6C4', '#F08FC0'],
    quante: 14,
    grandi: 0.095,
    vita: 6,
    muove: sale,
  },
  foglie: {
    forma: formaFoglia(),
    materiale: FOGLIO,
    colori: ['#D9541E', '#E89A1C', '#A8321C', '#8A9A2E'],
    quante: 16,
    grandi: 0.095,
    vita: 5.5,
    muove: scende,
  },
  lucciole: {
    forma: PALLA,
    materiale: LUCCIOLA,
    colori: ['#C9E82A', '#FFD23C'],
    quante: 13,
    grandi: 0.085,
    vita: 3.4,
    muove: vaga,
  },
}

/** Tante piccole cose intorno a lui, ognuna per conto suo: nascono piccole, crescono e svaniscono. */
function Scintille(props: TipoDiScintille & { fermo: boolean }) {
  const { forma, materiale, colori, quante, grandi, vita, muove, fermo } = props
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
      const quota = (tempo / vita + numero * 0.618) % 1
      muove(tempo, numero, quota)
      segnaposto.scale.setScalar(grandi * Math.sin(quota * Math.PI) * (0.7 + 0.5 * ((numero * 0.37) % 1)))
      segnaposto.updateMatrix()
      tutte.current!.setMatrixAt(numero, segnaposto.matrix)
    }
    tutte.current!.instanceMatrix.needsUpdate = true
  })

  return <instancedMesh ref={tutte} args={[forma, materiale, quante]} frustumCulled={false} dispose={null} />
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

// ---------- La cometa ----------

const CODA = 40 // tratti
const LATI = 8
const LUNGA = 2.1 // radianti
const GIRO = 0.56 // metri

/** Un tubo lungo il giro che dietro si assottiglia e svanisce. La testa della cometa è nell'angolo zero. */
function formaCoda(): BufferGeometry {
  const posti: number[] = []
  const tinte: number[] = []
  const facce: number[] = []
  const colore = new Color()
  for (let tratto = 0; tratto <= CODA; tratto++) {
    const quota = tratto / CODA
    const angolo = -quota * LUNGA
    const largo = 0.06 * (1 - quota) ** 1.3
    colore.set('#FFC93C').lerp(new Color('#FF4A1C'), quota)
    for (let lato = 0; lato <= LATI; lato++) {
      const intorno = (lato / LATI) * Math.PI * 2
      const raggio = GIRO + Math.cos(intorno) * largo
      posti.push(Math.sin(angolo) * raggio, Math.sin(intorno) * largo, Math.cos(angolo) * raggio)
      tinte.push(colore.r, colore.g, colore.b, 0.9 * (1 - quota))
    }
    if (tratto < CODA) {
      for (let lato = 0; lato < LATI; lato++) {
        const primo = tratto * (LATI + 1) + lato
        const dietro = primo + LATI + 1
        facce.push(primo, primo + 1, dietro, primo + 1, dietro + 1, dietro)
      }
    }
  }
  const forma = new BufferGeometry()
  forma.setAttribute('position', new Float32BufferAttribute(posti, 3))
  forma.setAttribute('color', new Float32BufferAttribute(tinte, 4))
  forma.setIndex(facce)
  return forma
}
const FORMA_CODA = formaCoda()
const SCIA = new MeshBasicMaterial({ vertexColors: true, transparent: true, depthWrite: false })
const TESTA = new MeshBasicMaterial({ color: '#FFC21F' })

/** Una sola, che gli gira intorno in un cerchio storto. */
function Cometa({ fermo }: { fermo: boolean }) {
  const giro = useRef<Group>(null)
  const testa = useRef<Group>(null)
  useFrame(({ clock }) => {
    const tempo = fermo ? 0.7 : clock.elapsedTime
    giro.current!.rotation.y = tempo * 1.7
    testa.current!.rotation.z = tempo * 2.4
  })
  return (
    <group position={[0, 0.82, 0]} rotation={[0.24, 0, 0.32]}>
      <group ref={giro}>
        <mesh geometry={FORMA_CODA} material={SCIA} dispose={null} />
        <group ref={testa} position={[0, 0, GIRO]} scale={0.115}>
          <mesh geometry={SCINTILLE.scintille_stella.forma} material={TESTA} dispose={null} />
        </group>
      </group>
    </group>
  )
}

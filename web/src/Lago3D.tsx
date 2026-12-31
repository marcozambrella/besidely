// Il laghetto in 3D: la propria persona sul molo, e le quattro scene di una pescata, una dopo l'altra.
// Il molo, le colline e la bottiglia li fa modelli3d/crea_lago.py; l'acqua, gli schizzi e i raggi sono fatti qui.
import { Suspense, useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode, RefObject } from 'react'
import { useFrame, useThree } from '@react-three/fiber'
import { Environment, Lightformer, useGLTF } from '@react-three/drei'
import {
  Box3,
  BufferAttribute,
  BufferGeometry,
  Color,
  DoubleSide,
  MathUtils,
  Matrix4,
  MeshStandardMaterial,
  Quaternion,
  ShaderMaterial,
  Vector2,
  Vector3,
} from 'three'
import type { Fog, Group, InstancedMesh, Mesh, MeshBasicMaterial, Object3D, PerspectiveCamera } from 'three'
import type { Avatar, Pescata, Rarita } from './api.ts'
import { usePrecarica } from './Avatar3D.tsx'
import { TONO_VIVIDO } from './colore.ts'
import { indirizzoModello, salta } from './modelli.ts'
import { Arrivata, AvatarInProva } from './Scene3D.tsx'
import { Prepara, TelaDiPagina } from './TelaDiPagina.tsx'
import { useCalma } from './schermo.ts'
import { metteSid, soloDiSid } from './sid.ts'
import { Sid3D } from './Sid3D.tsx'

export type Stato = 'pronti' | 'pesca' | 'risultato' // a che punto è la pagina
export type Momento = 'pronti' | 'calma' | 'strattone' | 'esplosione' | 'bottiglia' | 'risultato'

// Secondi dal lancio in cui comincia ogni scena. Se il server non ha ancora risposto la calma dura di più.
// Non si può saltare, quindi l'attesa è corta; alla bottiglia che si apre resta tutto il suo tempo
const INIZIO = { calma: 0, strattone: 1.4, esplosione: 2.5, bottiglia: 3.5, fine: 5.8 }

/** Il mondo prende questo colore. Le monete non hanno rarità: argento, così non sembrano un leggendario. */
const TINTE: Record<Rarita | 'monete', string> = {
  comune: '#c9a878',
  non_comune: '#46c08a',
  raro: '#4c9bff',
  epico: '#b56be8',
  leggendario: '#ffc23d',
  segreto: '#3a2c86',
  compleanno: '#ff9ec2', // questo e i premi non si pescano mai: servono solo a completare l'elenco
  premio: '#ff9ec2',
  monete: '#c9dce6',
}

// Come in crea_lago.py: il molo è alto così, e chi pesca sta nell'origine rivolto verso di noi (+z)
const MOLO = 0.42
const MANI = new Vector3(0, MOLO + 0.7, 0.4) // dove si impugna la canna
const PUNTO = new Vector3(-0.85, 0, 2.2) // dove cade il galleggiante
const IN_ARIA = new Vector3(0, 2.72, 2.5) // dove arriva la bottiglia

/** Il tempo della pescata: lo fa avanzare la regia, lo guardano tutti gli altri pezzi. */
interface Orologio {
  da: number // secondi dal lancio
  momento: Momento
}
type RefOrologio = RefObject<Orologio>

// Come sta la persona: con la canna in mano, poi con il naso in su a guardare la bottiglia
const POSA: Record<Momento, 'tiene' | 'tira' | 'ammira' | undefined> = {
  pronti: 'tiene',
  calma: 'tiene',
  strattone: 'tira',
  esplosione: 'tira',
  bottiglia: 'ammira',
  risultato: undefined,
}

export default function Lago(props: {
  avatar: Avatar
  stato: Stato
  pescata: Pescata | null
  momento: Momento
  suMomento: (momento: Momento) => void
  finita: () => void
}) {
  const orologio = useRef<Orologio>({ da: 0, momento: 'pronti' })
  const [preparata, setPreparata] = useState(false)
  const [arrivata, setArrivata] = useState(false) // prima si vede l'immagine ferma del laghetto
  usePrecarica(props.avatar)
  const { momento, pescata } = props
  const tinta = TINTE[pescata?.rarita ?? 'monete']
  const colorato = momento !== 'pronti' && momento !== 'calma'

  return (
    <TelaDiPagina
      preparata={preparata}
      className={arrivata ? 'arrivata' : 'in-arrivo'}
      shadows="percentage"
      dpr={[1, 2]}
      gl={{ toneMapping: TONO_VIVIDO }}
      aria-hidden="true"
    >
      <fog attach="fog" args={['#f3b48a', 9, 34]} />
      <Regia
        orologio={orologio}
        stato={props.stato}
        pronta={pescata !== null}
        suMomento={props.suMomento}
        finita={props.finita}
      />
      <LuciLago tinta={colorato ? tinta : null} />
      <Acqua tinta={colorato ? tinta : null} />
      <Suspense fallback={null}>
        <Paesaggio />
        <Arrivata avvisa={() => setArrivata(true)} />
        <group position={[0, MOLO, 0]}>
          <AvatarInProva
            avatar={props.avatar}
            gesto={momento === 'risultato' ? 'festeggia' : null}
            posa={POSA[momento]}
          />
        </group>
        <CannaELenza orologio={orologio} />
        <Anelli orologio={orologio} />
        <Prepara suPreparata={() => setPreparata(true)} />
        {pescata !== null && (
          <>
            <Schizzi orologio={orologio} tinta={tinta} />
            <Colonna orologio={orologio} />
            <Raggi orologio={orologio} tinta={tinta} />
            {/* mentre arriva il modello dell'oggetto, il resto della scena non deve sparire */}
            <Suspense fallback={null}>
              <Bottiglia orologio={orologio} tinta={tinta}>
                <Dentro pescata={pescata} tinta={tinta} />
              </Bottiglia>
            </Suspense>
          </>
        )}
      </Suspense>
    </TelaDiPagina>
  )
}

// ---------- La regia: il tempo e la cinepresa ----------

const APERTURA = 34 // gradi

// Per ogni scena: da dove si guarda, e verso dove
const RIPRESE: Record<Momento, { da: [number, number, number]; verso: [number, number, number] }> = {
  pronti: { da: [0, 1.75, 6.9], verso: [0, 1.25, 0] },
  calma: { da: [0, 1.75, 6.9], verso: [-0.1, 1.15, 0] },
  strattone: { da: [1.1, 0.95, 5.8], verso: [-0.35, 0.95, 0.8] },
  esplosione: { da: [0.5, 0.9, 7.2], verso: [-0.3, 1.5, 1] },
  bottiglia: { da: [0, 2.2, 8], verso: [0, 2.3, 1] },
  risultato: { da: [0, 1.5, 5.6], verso: [0, 1.35, 0] },
}

function momentoDi(da: number): Momento {
  if (da < INIZIO.strattone) return 'calma'
  if (da < INIZIO.esplosione) return 'strattone'
  if (da < INIZIO.bottiglia) return 'esplosione'
  return 'bottiglia'
}

/** Manda avanti il tempo, e dice se è cominciata una scena nuova. `pronta`: il server ha detto cosa esce. */
function avanza(ora: Orologio, secondi: number, stato: Stato, pronta: boolean): boolean {
  const prima = ora.momento
  if (stato !== 'pesca') {
    ora.da = 0
    ora.momento = stato
    return ora.momento !== prima
  }
  ora.da += secondi
  if (!pronta) {
    ora.da = Math.min(ora.da, INIZIO.strattone - 0.01)
  }
  ora.momento = momentoDi(ora.da)
  return ora.momento !== prima
}

function Regia(props: {
  orologio: RefOrologio
  stato: Stato
  pronta: boolean
  suMomento: (momento: Momento) => void
  finita: () => void
}) {
  const fermo = useCalma()
  const sguardo = useRef(new Vector3(0, 1.25, 0))
  const spazio = useRef(1) // quanto la scena si sposta per far posto al cartellino: 1 = tutta

  useFrame(({ camera, size }, passati) => {
    const secondi = Math.min(passati, 0.1)
    const cambiato = avanza(props.orologio.current, secondi, props.stato, props.pronta)
    const { da, momento } = props.orologio.current
    if (cambiato) {
      props.suMomento(momento)
    }
    if (props.stato === 'pesca' && da >= INIZIO.fine) {
      props.finita()
    }

    const ripresa = RIPRESE[momento]
    let rapidita = 3.2
    if (momento === 'esplosione') {
      rapidita = 12
    }
    if (fermo) {
      rapidita = 1000 // ci arriva subito
    }
    const forma = size.width / size.height
    // su uno schermo stretto ci si allontana finché la persona ci sta tutta
    const lontano = Math.max(1, 1.25 / forma) ** 0.5
    const inquadra = camera as PerspectiveCamera
    inquadra.position.x = MathUtils.damp(inquadra.position.x, ripresa.da[0], rapidita, secondi)
    inquadra.position.y = MathUtils.damp(inquadra.position.y, ripresa.da[1], rapidita, secondi)
    inquadra.position.z = MathUtils.damp(inquadra.position.z, ripresa.da[2] * lontano, rapidita, secondi)
    const guarda = sguardo.current
    guarda.x = MathUtils.damp(guarda.x, ripresa.verso[0], rapidita, secondi)
    guarda.y = MathUtils.damp(guarda.y, ripresa.verso[1], rapidita, secondi)
    guarda.z = MathUtils.damp(guarda.z, ripresa.verso[2], rapidita, secondi)
    inquadra.lookAt(guarda)

    // il cartellino sta di fianco o in basso (Pesca.css): la scena si centra nello spazio che resta
    const cartellino = props.stato === 'pesca' ? 0 : 1
    spazio.current = MathUtils.damp(spazio.current, cartellino, fermo ? 1000 : 4, secondi)
    let spostaX = 0
    let spostaY = 0
    if (forma > 1.15) {
      spostaX = Math.min(size.width * 0.23, 230) * spazio.current
    } else {
      spostaY = size.height * 0.21 * spazio.current
    }
    inquadra.fov = APERTURA
    inquadra.setViewOffset(size.width, size.height, spostaX, spostaY, size.width, size.height)
  })
  return null
}

// ---------- Quello che sta fermo ----------

/** Tramonto caldo; quando qualcosa abbocca si aggiunge la luce del colore della rarità. */
function LuciLago({ tinta }: { tinta: string | null }) {
  const fermo = useCalma()
  const { scene } = useThree()
  const luce = useRef<Group>(null)
  const forza = useRef(0)
  const orizzonte = useMemo(() => new Color(), [])
  useFrame((_, passati) => {
    const arrivo = tinta === null ? 0 : 1
    forza.current = fermo ? arrivo : MathUtils.damp(forza.current, arrivo, 2.5, Math.min(passati, 0.1))
    luce.current!.children.forEach((nodo) => {
      const lampada = nodo as Object3D & { intensity: number; color: Color }
      lampada.intensity = forza.current * 2.4
      if (tinta !== null) {
        lampada.color.set(tinta)
      }
    })
    orizzonte.set('#f3b48a')
    if (tinta !== null) {
      orizzonte.lerp(new Color(tinta), 0.6 * forza.current)
    }
    ;(scene.fog as Fog).color.copy(orizzonte)
  })
  return (
    <>
      <Environment resolution={64} environmentIntensity={0.5}>
        <color attach="background" args={['#cfc3bd']} />
        <Lightformer intensity={2} position={[0, 4, 4]} scale={10} />
      </Environment>
      <directionalLight
        position={[-4, 6, 6]}
        intensity={2}
        color="#ffe2bd"
        castShadow
        shadow-mapSize={[1024, 1024]}
        shadow-camera-left={-4}
        shadow-camera-right={4}
        shadow-camera-top={4}
        shadow-camera-bottom={-3}
        shadow-normalBias={0.03}
      />
      <group ref={luce}>
        <directionalLight position={[3, 2, 3]} intensity={0} />
        <directionalLight position={[-3, 3, -4]} intensity={0} />
      </group>
      {/* il sole basso dietro le colline */}
      <mesh position={[-3.4, 3.7, -21]}>
        <circleGeometry args={[2.1, 48]} />
        <meshBasicMaterial color="#ffe9c4" fog={false} toneMapped={false} />
      </mesh>
    </>
  )
}

function Paesaggio() {
  const { nodes } = useGLTF(indirizzoModello('lago'), false)
  const lago = useMemo(() => {
    const copiato = nodes.lago.clone(true)
    copiato.traverse((nodo) => {
      nodo.receiveShadow = true
      nodo.castShadow = true
    })
    return copiato
  }, [nodes])
  return <primitive object={lago} dispose={null} />
}

const VERTICI = `
varying vec3 posto;
void main() {
  vec4 nel_mondo = modelMatrix * vec4(position, 1.0);
  posto = nel_mondo.xyz;
  gl_Position = projectionMatrix * viewMatrix * nel_mondo;
}`

// macchie chiare che si muovono piano, più fitte lontano, e l'orizzonte che sfuma nel cielo
const PUNTI = `
uniform float tempo;
uniform vec3 fondo;
uniform vec3 chiaro;
uniform vec3 orizzonte;
varying vec3 posto;
void main() {
  vec2 p = posto.xz;
  float onde = sin(p.x * 1.3 + sin(p.y * 0.9 + tempo * 0.5) * 1.6 + tempo * 0.35)
    * sin(p.y * 2.3 - tempo * 0.6 + sin(p.x * 0.7 + tempo * 0.2) * 1.4);
  float riflesso = smoothstep(0.72, 0.8, onde) * 0.55 + smoothstep(-0.2, 0.9, onde) * 0.22;
  float lontano = smoothstep(7.0, -5.0, posto.z);
  vec3 colore = mix(fondo, chiaro, riflesso);
  colore = mix(colore, orizzonte, lontano * 0.45);
  gl_FragColor = vec4(colore, 1.0);
  #include <colorspace_fragment>
}`

const RIFLESSO = '#7cc4bd'

function Acqua({ tinta }: { tinta: string | null }) {
  const fermo = useCalma()
  const valori = useMemo(
    () => ({
      tempo: { value: 0 },
      fondo: { value: new Color('#14647c') },
      chiaro: { value: new Color(RIFLESSO) },
      orizzonte: { value: new Color('#8fb9c4') },
    }),
    [],
  )
  // l'acqua resta blu: del colore della rarità si accendono i riflessi
  const arrivo = useMemo(() => new Color(tinta ?? RIFLESSO), [tinta])
  const materiale = useRef<{ uniforms: typeof valori }>(null)
  useFrame((_, passati) => {
    const secondi = Math.min(passati, 0.1)
    const uniformi = materiale.current!.uniforms
    uniformi.chiaro.value.lerp(arrivo, fermo ? 1 : 1 - Math.exp(-2.5 * secondi))
    if (!fermo) {
      uniformi.tempo.value += secondi
    }
  })
  return (
    <mesh rotation={[-Math.PI / 2, 0, 0]}>
      <planeGeometry args={[70, 34]} />
      <shaderMaterial
        ref={materiale as never}
        uniforms={valori}
        vertexShader={VERTICI}
        fragmentShader={PUNTI}
      />
    </mesh>
  )
}

// ---------- Canna, filo e galleggiante ----------

const TRATTI = 6 // la canna è fatta di pezzi: ognuno si piega un po'
const LUNGO = 0.33
const IN_SU = new Vector3(0, 1, 0)

/** Quanto è inclinata (0 = dritta in su, in radianti) e quanto si piega la punta. */
function canna(ora: Orologio, vivo: number): { inclina: number; piega: number } {
  if (ora.momento === 'pronti') {
    return { inclina: 0.75 + Math.sin(vivo * 1.3) * 0.02, piega: 0.12 }
  }
  if (ora.momento === 'calma') {
    if (ora.da < 0.45) {
      return { inclina: MathUtils.lerp(0.75, -0.45, ora.da / 0.45), piega: -0.2 }
    }
    const avanti = MathUtils.clamp((ora.da - 0.45) / 0.25, 0, 1)
    return {
      inclina: MathUtils.lerp(-0.45, 1.05, avanti) + Math.sin(vivo * 1.3) * 0.02,
      piega: 0.25 * avanti,
    }
  }
  if (ora.momento === 'strattone') {
    return { inclina: 0.55 + Math.sin(vivo * 23) * 0.03, piega: 1.35 + Math.sin(vivo * 17) * 0.12 }
  }
  return { inclina: 0.45, piega: -0.3 } // il filo si è allentato di colpo
}

/** Dove sta il galleggiante. `punta` è la cima della canna. */
function galleggia(ora: Orologio, vivo: number, punta: Vector3, posto: Vector3) {
  posto.set(punta.x, punta.y - 0.6, punta.z)
  if (ora.momento === 'pronti') {
    return
  }
  const volo = MathUtils.clamp((ora.da - 0.55) / 0.55, 0, 1)
  posto.lerp(PUNTO, volo)
  posto.y += Math.sin(volo * Math.PI) * 0.9
  if (volo === 1) {
    posto.y = Math.sin(vivo * 2.1) * 0.025
  }
  if (ora.momento === 'strattone') {
    posto.y = -0.1 - Math.abs(Math.sin(vivo * 8)) * 0.16
    posto.x += Math.sin(vivo * 13) * 0.05
  }
}

/** Un pezzo di canna, con in cima quello dopo. I nomi servono a ritrovarli per muoverli. */
function Tratto({ numero }: { numero: number }) {
  if (numero === TRATTI) {
    return <group name="cima" position={[0, LUNGO, 0]} />
  }
  const spesso = 0.026 - numero * 0.0032
  return (
    <group name={'tratto' + numero} position={numero === 0 ? [0, 0, 0] : [0, LUNGO, 0]}>
      <mesh position={[0, LUNGO / 2, 0]} castShadow>
        <cylinderGeometry args={[spesso * 0.88, spesso, LUNGO, 10]} />
        <meshStandardMaterial color={numero % 2 === 0 ? '#a5552f' : '#b9683b'} roughness={0.45} />
      </mesh>
      {numero === 0 && (
        <mesh position={[0, -0.05, 0]} castShadow>
          <cylinderGeometry args={[0.036, 0.04, 0.34, 14]} />
          <meshStandardMaterial color="#d9b07c" roughness={0.8} />
        </mesh>
      )}
      <Tratto numero={numero + 1} />
    </group>
  )
}

function CannaELenza({ orologio }: { orologio: RefOrologio }) {
  const { nodes } = useGLTF(indirizzoModello('lago'), false)
  const tutto = useRef<Group>(null)
  const filo = useRef<Mesh>(null)
  const galleggiante = useRef<Group>(null)

  useFrame(({ clock }) => {
    const ora = orologio.current
    tutto.current!.visible = ora.momento !== 'bottiglia' && ora.momento !== 'risultato'
    const { inclina, piega } = canna(ora, clock.elapsedTime)
    for (let numero = 0; numero < TRATTI; numero++) {
      const tratto = tutto.current!.getObjectByName('tratto' + numero)!
      tratto.rotation.x = numero === 0 ? inclina : piega / TRATTI
    }
    const appeso = galleggiante.current!
    const punta = tutto.current!.getObjectByName('cima')!.getWorldPosition(new Vector3())
    galleggia(ora, clock.elapsedTime, punta, appeso.position)
    appeso.visible = ora.momento !== 'esplosione'

    // il filo è un bastoncino sottile teso tra la punta e il galleggiante
    const teso = filo.current!
    teso.visible = appeso.visible
    const verso = appeso.position.clone().sub(punta)
    teso.scale.y = Math.max(verso.length(), 0.01)
    teso.position.copy(punta).addScaledVector(verso, 0.5)
    teso.quaternion.setFromUnitVectors(IN_SU, verso.normalize())
  })

  return (
    <group ref={tutto}>
      {/* un po' di lato, così non passa davanti al viso */}
      <group position={MANI} rotation={[0, -0.25, 0.42]}>
        <Tratto numero={0} />
      </group>
      <mesh ref={filo}>
        <cylinderGeometry args={[0.005, 0.005, 1, 5]} />
        <meshBasicMaterial color="#fdf6e4" transparent opacity={0.8} />
      </mesh>
      <group ref={galleggiante}>
        <primitive object={nodes.galleggiante} dispose={null} />
      </group>
    </group>
  )
}

/** Cerchi che si allargano sull'acqua attorno al galleggiante. */
function Anelli({ orologio }: { orologio: RefOrologio }) {
  const gruppo = useRef<Group>(null)
  useFrame(({ clock }) => {
    const ora = orologio.current
    const inAcqua = ora.da > 1.1 && ora.momento !== 'risultato' && ora.momento !== 'pronti'
    gruppo.current!.visible = inAcqua
    let durata = 2.4
    let grande = 0.7
    if (ora.momento !== 'calma') {
      durata = 0.9
      grande = 1.5
    }
    gruppo.current!.children.forEach((nodo, numero) => {
      const anello = nodo as Mesh
      const quota = (clock.elapsedTime / durata + numero / 3) % 1
      anello.scale.setScalar(0.12 + quota * grande)
      const materiale = anello.material as MeshBasicMaterial
      materiale.opacity = 0.6 * (1 - quota)
    })
  })
  return (
    <group ref={gruppo} position={[PUNTO.x, 0.012, PUNTO.z]} rotation={[-Math.PI / 2, 0, 0]}>
      {[0, 1, 2].map((numero) => (
        <mesh key={numero}>
          <ringGeometry args={[0.9, 1, 48]} />
          <meshBasicMaterial color="#f2fffb" transparent depthWrite={false} />
        </mesh>
      ))}
    </group>
  )
}

// ---------- L'esplosione d'acqua ----------

const GOCCE = 520
const SPUMA = '#b9e8ee'
const PESO = 9 // quanto in fretta ricadono

/** Una goccia ha sempre lo stesso lancio: angolo, spinta e misura vengono dal suo numero. */
function lancioDi(numero: number) {
  const caso = (Math.sin(numero * 127.1) * 43758.5) % 1
  const altro = (Math.sin(numero * 311.7) * 24634.6) % 1
  const giro = numero * 2.4
  const fuori = 0.2 + Math.abs(caso) * 2.6
  return {
    x: Math.cos(giro) * fuori,
    y: 4 + Math.abs(altro) * 3 - fuori * 0.3,
    z: Math.sin(giro) * fuori,
    misura: 0.012 + Math.abs((caso * 7.3) % 1) ** 2 * 0.04,
    dopo: Math.abs(caso) * 0.18, // non partono tutte insieme
  }
}

// di profilo: larga alla base e tonda in cima, come lo spruzzo di una fontana
const PROFILO = [
  [0.55, 0],
  [0.32, 0.08],
  [0.2, 0.3],
  [0.17, 0.65],
  [0.15, 0.86],
  [0.09, 0.97],
  [0, 1],
]

function Colonna({ orologio }: { orologio: RefOrologio }) {
  const maglia = useRef<Mesh>(null)
  const punti = useMemo(() => PROFILO.map(([largo, alto]) => new Vector2(largo, alto)), [])
  useFrame(() => {
    const da = orologio.current.da - INIZIO.esplosione
    const colonna = maglia.current!
    colonna.visible = da > 0 && da < 1.15
    const su = MathUtils.smoothstep(da, 0, 0.3)
    const giu = MathUtils.smoothstep(da, 0.45, 1.1)
    colonna.scale.set(
      0.5 + 0.5 * su + 0.5 * giu,
      Math.max(0.01, 1.7 * su * (1 - giu)),
      0.5 + 0.5 * su + 0.5 * giu,
    )
    const materiale = colonna.material as MeshStandardMaterial
    materiale.opacity = 0.8 * (1 - giu)
  })
  return (
    <mesh ref={maglia} position={PUNTO} visible={false}>
      <latheGeometry args={[punti, 28]} />
      <meshStandardMaterial color={SPUMA} transparent roughness={0.2} depthWrite={false} />
    </mesh>
  )
}

function Schizzi({ orologio, tinta }: { orologio: RefOrologio; tinta: string }) {
  const gocce = useRef<InstancedMesh>(null)
  // una goccia su due è del colore della rarità
  useEffect(() => {
    const colore = new Color()
    for (let numero = 0; numero < GOCCE; numero++) {
      colore.set(numero % 2 === 0 ? SPUMA : tinta)
      gocce.current!.setColorAt(numero, colore)
    }
    gocce.current!.instanceColor!.needsUpdate = true
  }, [tinta])
  useFrame(() => {
    const da = orologio.current.da - INIZIO.esplosione
    const maglia = gocce.current!
    maglia.visible = da > 0 && orologio.current.momento !== 'risultato'
    if (!maglia.visible) {
      return
    }
    const matrice = new Matrix4()
    const verso = new Quaternion()
    const velocita = new Vector3()
    const misure = new Vector3()
    const posto = new Vector3()
    for (let numero = 0; numero < GOCCE; numero++) {
      const lancio = lancioDi(numero)
      const t = Math.max(0, da - lancio.dopo)
      const alto = lancio.y * t - (PESO * t * t) / 2
      const misura = alto < -0.05 ? 0 : lancio.misura
      // la goccia si allunga nel verso in cui vola, e più va veloce più è lunga
      velocita.set(lancio.x, lancio.y - PESO * t, lancio.z)
      misure.set(misura, misura * (1 + velocita.length() * 0.22), misura)
      verso.setFromUnitVectors(IN_SU, velocita.normalize())
      posto.set(PUNTO.x + lancio.x * t, alto, PUNTO.z + lancio.z * t)
      matrice.compose(posto, verso, misure)
      maglia.setMatrixAt(numero, matrice)
    }
    maglia.instanceMatrix.needsUpdate = true
  })
  return (
    <instancedMesh ref={gocce} args={[undefined, undefined, GOCCE]} frustumCulled={false}>
      <sphereGeometry args={[1, 12, 9]} />
      <meshStandardMaterial roughness={0.15} />
    </instancedMesh>
  )
}

// ---------- I raggi e la bottiglia ----------

const SPICCHI = 14

/** Una raggiera piatta, trasparente verso fuori. */
function raggiera(): BufferGeometry {
  const punti = []
  const colori = []
  for (let numero = 0; numero < SPICCHI; numero++) {
    const da = (numero / SPICCHI) * Math.PI * 2
    const a = da + (Math.PI / SPICCHI) * (numero % 2 === 0 ? 1.15 : 0.75)
    punti.push(0, 0, 0, Math.cos(da), Math.sin(da), 0, Math.cos(a), Math.sin(a), 0)
    colori.push(1, 1, 1, 0.95, 1, 1, 1, 0, 1, 1, 1, 0)
  }
  const forma = new BufferGeometry()
  forma.setAttribute('position', new BufferAttribute(new Float32Array(punti), 3))
  forma.setAttribute('color', new BufferAttribute(new Float32Array(colori), 4))
  return forma
}

function Raggi({ orologio, tinta }: { orologio: RefOrologio; tinta: string }) {
  const fermo = useCalma()
  const maglia = useRef<Mesh>(null)
  const forma = useMemo(() => raggiera(), [])
  const chiara = useMemo(() => new Color(tinta).lerp(new Color('#ffffff'), 0.25), [tinta])
  useFrame(({ clock }) => {
    const ora = orologio.current
    const raggi = maglia.current!
    const da = ora.da - INIZIO.bottiglia
    raggi.visible = ora.momento === 'risultato' || da > 0
    raggi.rotation.z = fermo ? 0.1 : clock.elapsedTime * 0.12
    if (ora.momento === 'risultato') {
      raggi.scale.setScalar(12)
    } else {
      raggi.scale.setScalar(8 * MathUtils.smoothstep(da, 0.2, 0.9) + 4 * MathUtils.smoothstep(da, 1.35, 1.8))
    }
  })
  return (
    <mesh ref={maglia} geometry={forma} position={[0, 2.3, -6.6]}>
      <meshBasicMaterial
        color={chiara}
        vertexColors
        transparent
        depthWrite={false}
        side={DoubleSide}
        fog={false}
        toneMapped={false}
      />
    </mesh>
  )
}

// il vetro si vede sui bordi, dove è più spesso, e ha una striscia di luce
const VERTICI_VETRO = `
varying vec3 normale;
varying vec3 occhio;
void main() {
  vec4 visto = modelViewMatrix * vec4(position, 1.0);
  normale = normalMatrix * normal;
  occhio = -visto.xyz;
  gl_Position = projectionMatrix * visto;
}`
const PUNTI_VETRO = `
uniform vec3 colore;
varying vec3 normale;
varying vec3 occhio;
void main() {
  vec3 n = normalize(normale);
  float bordo = 1.0 - abs(dot(n, normalize(occhio)));
  float luce = smoothstep(0.93, 0.97, dot(n, normalize(vec3(-0.62, 0.25, 0.75))));
  float pieno = 0.16 + 0.75 * bordo * bordo;
  gl_FragColor = vec4(mix(colore, vec3(1.0), luce), max(pieno, luce * 0.85));
  #include <colorspace_fragment>
}`

const STAPPA = 1.35 // secondi da quando la bottiglia esce

function Bottiglia(props: { orologio: RefOrologio; tinta: string; children: ReactNode }) {
  const { nodes } = useGLTF(indirizzoModello('lago'), false)
  const tutta = useRef<Group>(null)
  const dentro = useRef<Group>(null)
  const { bottiglia, tappo } = useMemo(() => {
    const intera = nodes.bottiglia.clone(true)
    const suo = intera.getObjectByName('tappo')!
    intera.traverse((nodo) => {
      const maglia = nodo as Mesh
      if (maglia.isMesh && (maglia.material as MeshStandardMaterial).name === 'vetro') {
        maglia.material = new ShaderMaterial({
          uniforms: { colore: { value: new Color(props.tinta).lerp(new Color('#ffffff'), 0.65) } },
          vertexShader: VERTICI_VETRO,
          fragmentShader: PUNTI_VETRO,
          transparent: true,
          depthWrite: false,
        })
        maglia.renderOrder = 3
      }
    })
    return { bottiglia: intera, tappo: suo }
  }, [nodes, props.tinta])
  const chiuso = useMemo(() => tappo.position.y, [tappo])

  useFrame(({ clock }) => {
    const ora = props.orologio.current
    const da = ora.da - INIZIO.bottiglia
    const gruppo = tutta.current!
    gruppo.visible = da > 0 && ora.momento === 'bottiglia'
    if (!gruppo.visible) {
      return
    }
    const quota = salta(da / 0.75)
    // il tappo salta e quello che c'è dentro esce dal collo, mentre la bottiglia scende
    const via = Math.max(0, da - STAPPA)
    const esce = MathUtils.smoothstep(via, 0.05, 0.75)
    gruppo.position.set(
      MathUtils.lerp(PUNTO.x, IN_ARIA.x, quota),
      MathUtils.lerp(-0.9, IN_ARIA.y, quota) + Math.sin(clock.elapsedTime * 2.4) * 0.02 - esce * 0.42,
      IN_ARIA.z,
    )
    gruppo.rotation.y = (1 - Math.min(da / 1.1, 1)) ** 2 * -9
    gruppo.rotation.z = 0.14 + Math.sin(clock.elapsedTime * 1.7) * 0.05
    alzaTappo(tappo, chiuso + 3.6 * via - 2 * via * via, via * 7)
    dentro.current!.position.y = -0.1 + esce * 1.2
    dentro.current!.scale.setScalar(0.42 + esce * 0.36)
    dentro.current!.rotation.y = clock.elapsedTime * 1.2
  })
  return (
    <group ref={tutta} visible={false}>
      <primitive object={bottiglia} dispose={null} />
      <group ref={dentro}>{props.children}</group>
    </group>
  )
}

function alzaTappo(tappo: Object3D, altezza: number, giro: number) {
  tappo.position.y = altezza
  tappo.rotation.z = giro
}

/** Quello che c'è nella bottiglia, largo circa 1 e con il centro nell'origine. */
function Dentro({ pescata, tinta }: { pescata: Pescata; tinta: string }) {
  if (pescata.oggetto === null) {
    return <Monetine quante={pescata.monete >= 250 ? 9 : 5} />
  }
  if (pescata.oggetto.posto === 'banner') {
    return <Arrotolato tinta={tinta} />
  }
  if (soloDiSid(pescata.oggetto.posto)) {
    // le sue cose da sole non si vedrebbero: nella bottiglia c'è un piccolo Sid che le porta
    return (
      <group position={[0, -0.5, 0]} scale={0.6}>
        <Sid3D livello={4} vestiti={metteSid({}, pescata.oggetto, true)} />
      </group>
    )
  }
  return <Accessorio id={pescata.oggetto.id} />
}

function Accessorio({ id }: { id: string }) {
  const { scene } = useGLTF(indirizzoModello(id), false)
  const { copiato, grande, centro } = useMemo(() => {
    const suo = scene.clone(true)
    const scatola = new Box3().setFromObject(suo)
    const misure = scatola.getSize(new Vector3())
    const largo = Math.max(misure.x, misure.y, misure.z)
    return {
      copiato: suo,
      grande: 1 / largo,
      centro: scatola.getCenter(new Vector3()).multiplyScalar(-1 / largo),
    }
  }, [scene])
  return <primitive object={copiato} position={centro} scale={grande} dispose={null} />
}

/** Un poster arrotolato, con il nastro del colore della rarità. */
function Arrotolato({ tinta }: { tinta: string }) {
  return (
    <group rotation={[0, 0, 0.12]}>
      <mesh castShadow>
        <cylinderGeometry args={[0.17, 0.17, 1.05, 24]} />
        <meshStandardMaterial color="#fff3dc" roughness={0.8} />
      </mesh>
      <mesh>
        <cylinderGeometry args={[0.182, 0.182, 0.16, 24]} />
        <meshStandardMaterial color={tinta} roughness={0.5} />
      </mesh>
    </group>
  )
}

function Monetine({ quante }: { quante: number }) {
  const monete = []
  for (let numero = 0; numero < quante; numero++) {
    const giro = numero * 2.4
    const fuori = numero === 0 ? 0 : 0.27
    monete.push(
      <mesh
        key={numero}
        position={[Math.cos(giro) * fuori, -0.35 + numero * 0.1, Math.sin(giro) * fuori]}
        rotation={[0.9 + numero, numero * 1.3, 0]}
        castShadow
      >
        <cylinderGeometry args={[0.2, 0.2, 0.06, 24]} />
        <meshStandardMaterial color="#ffc94d" roughness={0.3} metalness={0.25} />
      </mesh>,
    )
  }
  return monete
}

useGLTF.preload(indirizzoModello('lago'), false)

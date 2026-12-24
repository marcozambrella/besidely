// Un luogo dove si studia: carica il suo file, fa sedere le persone, accende lavagna e schermo, mette le luci.
//
// Ogni luogo è un file solo, luogo_<id>.glb, e si scarica quando serve. Le misure stanno dentro il file: il sito
// cerca questi nodi per nome, e davanti è sempre +z.
//   posto_1 ... posto_6    il punto della seduta (o del pavimento, con la proprietà in_piedi) dove sta una persona
//   posto_lavagna          dove sta in piedi chi spiega
//   lavagna, schermo       due rettangoli piatti: dicono dove va l'immagine e quanto è grande, ma non si vedono
//   tappeto_1, terra_1 ... _6, piano_1 ... _6, parete_1 ... _5, appeso_1, _2
//                          dove vanno gli oggetti guadagnati studiando: ognuno in un punto del suo tipo
//   camera, centro         da dove si guarda, e verso dove
//   sole                   da dove viene la luce, sempre puntata sul centro
// Sul nodo `sole` ci sono i colori: sfondo, cielo, terra, forza_cielo, colore, forza.
import { Suspense, useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode, RefObject } from 'react'
import { useFrame } from '@react-three/fiber'
import type { Size } from '@react-three/fiber'
import { useGLTF } from '@react-three/drei'
import { Box3, MathUtils, Vector3 } from 'three'
import type { Camera, DirectionalLight, Group, Mesh, Object3D, PerspectiveCamera, Texture } from 'three'
import { Avatar3D, Riquadro } from './Avatar3D.tsx'
import type { ProprietaAvatar } from './Avatar3D.tsx'
import { indirizzoModello, salta, useVideo } from './modelli.ts'
import { mettiAPosto } from './oggetti.ts'
import { useCalma } from './schermo.ts'

const ALTEZZA_SEDUTA = 0.26 // da terra a sotto le cosce: chi si siede scende di tanto
const APERTURA = 36 // gradi in verticale, sugli schermi larghi
const PROPORZIONI = 1.6 // per queste sono composti i luoghi: 1440x900
const PROPORZIONI_STRETTE = 1.2 // sotto, il luogo intero lascerebbe le persone troppo piccole
const APERTURA_STRETTA = 30 // lì ci si avvicina alle persone, ma non più di così
const MEZZA_PERSONA = 0.62 // metri: quanto spazio lasciare di lato, con le braccia alzate
const LATO_OMBRE = 1024
const DURATA_SALTO = 0.7 // secondi: un oggetto appena guadagnato
const STACCO = 6 // pixel tra una scritta e l'altra

// ---------- Leggere il file ----------

interface Luci {
  sfondo: string
  cielo: string
  terra: string
  forza_cielo: number
  colore: string
  forza: number
}

const LUCI_NORMALI: Luci = {
  sfondo: '#cdd6da',
  cielo: '#ffffff',
  terra: '#b8a78f',
  forza_cielo: 1.6,
  colore: '#fff6ea',
  forza: 2.2,
}

function trova(scena: Object3D, nome: string): Object3D {
  const nodo = scena.getObjectByName(nome)
  if (nodo === undefined) {
    throw new Error('nel luogo manca il nodo ' + nome)
  }
  return nodo
}

function preparaLuogo(scena: Object3D): Object3D {
  scena.updateMatrixWorld(true)
  trova(scena, 'lavagna').visible = false
  trova(scena, 'schermo').visible = false
  scena.traverse((nodo) => {
    // niente si muove: three.js non deve ricalcolare le posizioni a ogni fotogramma
    nodo.matrixAutoUpdate = false
    nodo.matrixWorldAutoUpdate = false
    // le ombre del luogo sono già dipinte nei colori: qui si vedono solo quelle delle persone
    nodo.receiveShadow = true
  })
  return scena
}

// ---------- I pezzi della scena ----------

/** Mette qualcosa nel punto e nella direzione di un nodo del file. */
function Presso({ nodo, scendi = 0, children }: { nodo: Object3D; scendi?: number; children: ReactNode }) {
  return (
    <group
      position={[nodo.position.x, nodo.position.y - scendi, nodo.position.z]}
      quaternion={[nodo.quaternion.x, nodo.quaternion.y, nodo.quaternion.z, nodo.quaternion.w]}
    >
      {children}
    </group>
  )
}

/** Quanto è largo e alto un nodo, misurato dritto. Nei file compressi la forma sta in un nodo più interno. */
function misureDi(nodo: Object3D): Vector3 {
  const scatola = new Box3()
  const raddrizza = nodo.matrixWorld.clone().invert()
  nodo.traverse((pezzo) => {
    const maglia = pezzo as Mesh
    if (!maglia.isMesh) {
      return
    }
    maglia.geometry.computeBoundingBox()
    const sua = maglia.geometry.boundingBox!.clone()
    scatola.union(sua.applyMatrix4(raddrizza.clone().multiply(maglia.matrixWorld)))
  })
  return scatola.getSize(new Vector3())
}

function Superficie({ nodo, immagine }: { nodo: Object3D; immagine: Texture | null }) {
  const misure = useMemo(() => misureDi(nodo), [nodo])
  if (immagine === null) {
    return null
  }
  return (
    <Presso nodo={nodo}>
      <Riquadro immagine={immagine} larghezza={misure.x} altezza={misure.y} />
    </Presso>
  )
}

/** La parte della tela, in pixel, che non è coperta da testata, pannello e comandi: le persone vanno lì. */
export interface Libero {
  x: number
  y: number
  largo: number
  alto: number
}

/**
 * Da che parte si gira la camera, in radianti, e quanto si apre: la tangente di mezza altezza.
 * Su uno schermo largo si vede tutto il luogo, com'è stato composto. Su uno stretto si inquadrano i posti da far
 * vedere: con poche persone le figure sono grandi.
 */
function scegliInquadratura(scena: Object3D, posti: Object3D[], libero: Libero): [number, number] {
  const proporzioni = libero.largo / libero.alto
  if (proporzioni >= PROPORZIONI_STRETTE || posti.length === 0) {
    return [0, Math.tan(MathUtils.degToRad(APERTURA / 2)) * Math.max(1, PROPORZIONI / proporzioni)]
  }
  const camera = trova(scena, 'camera').position
  const centro = trova(scena, 'centro').position
  const dritto = Math.atan2(centro.x - camera.x, camera.z - centro.z)
  let sinistra = Infinity
  let destra = -Infinity
  for (const { position } of posti) {
    const verso = Math.atan2(position.x - camera.x, camera.z - position.z) - dritto
    const margine = Math.atan(MEZZA_PERSONA / Math.hypot(position.x - camera.x, position.z - camera.z))
    sinistra = Math.min(sinistra, verso - margine)
    destra = Math.max(destra, verso + margine)
  }
  const apertura = Math.max(
    Math.tan(MathUtils.degToRad(APERTURA_STRETTA / 2)),
    Math.tan((destra - sinistra) / 2) / proporzioni,
  )
  return [(sinistra + destra) / 2, apertura]
}

const SU = new Vector3(0, 1, 0)

function Inquadratura({ scena, posti, libero }: { scena: Object3D; posti: Object3D[]; libero: Libero }) {
  const fermo = useCalma()
  const attuale = useRef<[number, number] | null>(null)

  useFrame((stato, passati) => {
    const [giro, apertura] = scegliInquadratura(scena, posti, libero)
    if (attuale.current === null || fermo) {
      attuale.current = [giro, apertura]
    }
    // quando arriva qualcuno l'inquadratura si allarga piano
    const secondi = Math.min(passati, 0.1)
    attuale.current[0] = MathUtils.damp(attuale.current[0], giro, 4, secondi)
    attuale.current[1] = MathUtils.damp(attuale.current[1], apertura, 4, secondi)

    const camera = stato.camera as PerspectiveCamera
    camera.position.copy(trova(scena, 'camera').position)
    const verso = trova(scena, 'centro').position.clone().sub(camera.position)
    camera.lookAt(verso.applyAxisAngle(SU, -attuale.current[0]).add(camera.position))
    camera.fov = MathUtils.radToDeg(2 * Math.atan(attuale.current[1]))
    // la tela è più grande della parte libera: il luogo continua anche sotto la testata e sotto il pannello
    const { width, height } = stato.size
    camera.setViewOffset(libero.largo, libero.alto, -libero.x, -libero.y, width, height)
    camera.updateMatrixWorld() // le scritte si posano adesso, prima del disegno
  })
  return null
}

function LuciDelLuogo({ scena }: { scena: Object3D }) {
  const sole = trova(scena, 'sole')
  const centro = trova(scena, 'centro').position
  const luci: Luci = { ...LUCI_NORMALI, ...sole.userData }

  function punta(luce: DirectionalLight | null) {
    if (luce !== null) {
      luce.target.position.copy(centro)
      luce.target.updateMatrixWorld()
    }
  }

  return (
    <>
      <color attach="background" args={[luci.sfondo]} />
      <hemisphereLight args={[luci.cielo, luci.terra, luci.forza_cielo]} />
      <directionalLight
        ref={punta}
        position={sole.position}
        color={luci.colore}
        intensity={luci.forza}
        castShadow
        shadow-mapSize={[LATO_OMBRE, LATO_OMBRE]}
        shadow-camera-left={-5}
        shadow-camera-right={5}
        shadow-camera-top={5}
        shadow-camera-bottom={-5}
        shadow-normalBias={0.03}
      />
    </>
  )
}

/** Un oggetto guadagnato. Quello appena arrivato salta fuori dal punto dove si appoggia. */
function Oggetto({ nome, nuovo }: { nome: string; nuovo: boolean }) {
  const modello = useGLTF(indirizzoModello('oggetto_' + nome), false)
  const fermo = useCalma()
  const gruppo = useRef<Group>(null)
  const passato = useRef(nuovo ? 0 : DURATA_SALTO)

  useEffect(() => {
    modello.scene.traverse((nodo) => {
      nodo.castShadow = true
      nodo.receiveShadow = true
    })
  }, [modello])

  useFrame((_, passati) => {
    passato.current = fermo ? DURATA_SALTO : passato.current + Math.min(passati, 0.1)
    gruppo.current!.scale.setScalar(Math.max(0.001, salta(passato.current / DURATA_SALTO)))
  })
  return (
    <group ref={gruppo}>
      <primitive object={modello.scene} dispose={null} />
    </group>
  )
}

interface Punto {
  posto: number
  dove: Vector3
}

/** Metri sopra il punto da cui parte la persona. Lo striscione si tiene sopra la testa: il nome va ancora più su. */
function altezzaScritta(persona: ProprietaAvatar | null): number {
  if (persona === null) {
    return 0.6
  }
  if (persona.inMano?.cosa === 'cartello') {
    return 2.45
  }
  return 1.72
}

/**
 * Tiene ogni scritta della pagina sopra il suo punto della scena, dentro la parte libera. Se due si coprirebbero,
 * quella di chi sta dietro sale. `scritte` ha un figlio per posto.
 */
function posaScritte(punti: Punto[], scritte: HTMLElement, libero: Libero, camera: Camera, tela: Size) {
  const daDavanti = [...punti]
  daDavanti.sort(
    (uno, altro) => camera.position.distanceTo(uno.dove) - camera.position.distanceTo(altro.dove),
  )
  const posate: { centro: number; largo: number; sopra: number; sotto: number }[] = []
  for (const { posto, dove } of daDavanti) {
    const elemento = scritte.children[posto] as HTMLElement
    const largo = elemento.offsetWidth + STACCO
    const alto = elemento.offsetHeight + STACCO
    const { x, y } = dove.clone().project(camera)
    const aSinistra = libero.x + largo / 2
    const centro = MathUtils.clamp(((x + 1) / 2) * tela.width, aSinistra, aSinistra + libero.largo - largo)
    let sotto = ((1 - y) / 2) * tela.height
    let coperta = true
    while (coperta) {
      coperta = false
      for (const altra of posate) {
        const siToccano = Math.abs(altra.centro - centro) < (altra.largo + largo) / 2
        if (siToccano && sotto > altra.sopra && sotto - alto < altra.sotto) {
          sotto = altra.sopra
          coperta = true
        }
      }
    }
    posate.push({ centro, largo, sopra: sotto - alto, sotto })
    elemento.style.transform =
      'translate(-50%, -100%) translate(' + Math.round(centro) + 'px, ' + Math.round(sotto) + 'px)'
    elemento.style.visibility = 'visible'
  }
}

function Scritte(props: { punti: Punto[]; scritte: RefObject<HTMLElement | null>; libero: Libero }) {
  useFrame(({ camera, size }) => {
    if (props.scritte.current !== null) {
      posaScritte(props.punti, props.scritte.current, props.libero, camera, size)
    }
  })
  return null
}

// ---------- Il luogo ----------

// resta in memoria: andando alla lavagna e tornando non si riscarica. Ce n'è sempre uno solo
let ultimo: string | null = null

interface Proprieta {
  quale: string // id del luogo
  persone: (ProprietaAvatar | null)[] // una per posto; null = posto vuoto
  segnati: number[] // i posti vuoti che hanno una scritta: chi sta squillando, e quello per invitare
  scritte: RefObject<HTMLElement | null> // grande come la tela: il figlio numero 0 è la scritta del primo posto
  libero: Libero
  spiega: number | null // l'indice di chi è in piedi alla lavagna
  lavagna: Texture | null
  schermo: MediaStream | null
  oggetti: string[] // gli id di quelli guadagnati, in qualunque ordine
}

/** Va dentro un <Canvas>, sotto un <Suspense>: finché il file non è arrivato si vede quello che c'è nel fallback. */
export function Luogo3D(props: Proprieta) {
  const { quale, persone, spiega, oggetti } = props
  const indirizzo = indirizzoModello('luogo_' + quale)
  const modello = useGLTF(indirizzo, false)
  const scena = useMemo(() => preparaLuogo(modello.scene), [modello])
  const video = useVideo(props.schermo)
  const [giaQui] = useState(oggetti) // entrando non saltano fuori tutti: solo quelli che arrivano dopo

  useEffect(() => {
    if (ultimo !== null && ultimo !== indirizzo) {
      useGLTF.clear(ultimo)
    }
    ultimo = indirizzo
  }, [indirizzo])

  const daVedere: Object3D[] = []
  const punti: Punto[] = []
  const seduti = []
  for (let posto = 0; posto < persone.length; posto++) {
    const persona = persone[posto]
    if (persona === null && !props.segnati.includes(posto)) {
      continue
    }
    let nodo = trova(scena, 'posto_' + (posto + 1))
    if (posto === spiega) {
      nodo = trova(scena, 'posto_lavagna')
    }
    daVedere.push(nodo)
    const seduto = posto !== spiega && nodo.userData.in_piedi !== true
    const scendi = seduto ? ALTEZZA_SEDUTA : 0
    const dove = nodo.position.clone()
    dove.y += altezzaScritta(persona) - scendi
    punti.push({ posto, dove })
    if (persona === null) {
      continue
    }
    // ognuno compare quando ha i suoi pezzi: intanto il luogo e gli altri restano
    seduti.push(
      <Presso nodo={nodo} scendi={scendi} key={'posto ' + posto}>
        <Suspense fallback={null}>
          <Avatar3D {...persona} seduto={seduto} />
        </Suspense>
      </Presso>,
    )
  }

  const appoggiati = []
  for (const { oggetto, punto } of mettiAPosto(oggetti)) {
    appoggiati.push(
      <Presso nodo={trova(scena, punto)} key={oggetto}>
        <Suspense fallback={null}>
          <Oggetto nome={oggetto} nuovo={!giaQui.includes(oggetto)} />
        </Suspense>
      </Presso>,
    )
  }

  return (
    <>
      <primitive object={scena} dispose={null} />
      <Inquadratura scena={scena} posti={daVedere} libero={props.libero} />
      <Scritte punti={punti} scritte={props.scritte} libero={props.libero} />
      <LuciDelLuogo scena={scena} />
      <Superficie nodo={trova(scena, 'lavagna')} immagine={props.lavagna} />
      <Superficie nodo={trova(scena, 'schermo')} immagine={video} />
      {seduti}
      {appoggiati}
    </>
  )
}

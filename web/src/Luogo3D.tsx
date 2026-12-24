// Un luogo dove si studia: carica il suo file, fa sedere le persone, accende lavagna e schermo, mette le luci.
//
// Ogni luogo è un file solo, luogo_<id>.glb, e si scarica quando serve. Le misure stanno dentro il file: il sito
// cerca questi nodi per nome, e davanti è sempre +z.
//   posto_1 ... posto_6    il punto della seduta (o del pavimento, con la proprietà in_piedi) dove sta una persona
//   posto_lavagna          dove sta in piedi chi spiega
//   lavagna, schermo       due rettangoli piatti, su cui il sito mette la sua immagine
//   oggetto_1 ... _12      dove si appoggiano gli oggetti guadagnati studiando
//   camera, centro         da dove si guarda, e verso dove
//   sole                   da dove viene la luce, sempre puntata sul centro
// Sul nodo `sole` ci sono i colori: sfondo, cielo, terra, forza_cielo, colore, forza.
import { useEffect, useMemo } from 'react'
import type { ReactNode } from 'react'
import { useThree } from '@react-three/fiber'
import { PerspectiveCamera, useGLTF } from '@react-three/drei'
import { Box3, MathUtils, Vector3 } from 'three'
import type { DirectionalLight, Material, Mesh, Object3D, Texture } from 'three'
import { Avatar3D, Riquadro } from './Avatar3D.tsx'
import type { ProprietaAvatar } from './Avatar3D.tsx'
import { indirizzoModello, useVideo } from './modelli.ts'

const ALTEZZA_SEDUTA = 0.26 // da terra a sotto le cosce: chi si siede scende di tanto
const APERTURA = 36 // gradi in verticale, sugli schermi larghi
const PROPORZIONI = 1.6 // per queste sono composti i luoghi: 1440x900
const QUOTA_MINIMA = 0.62 // su uno schermo stretto si vede almeno questa parte della larghezza
const LATO_OMBRE = 1024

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
  scena.traverse((nodo) => {
    // niente si muove: three.js non deve ricalcolare le posizioni a ogni fotogramma
    nodo.matrixAutoUpdate = false
    nodo.matrixWorldAutoUpdate = false
    // le ombre del luogo sono già dipinte nei colori: qui si vedono solo quelle delle persone
    nodo.receiveShadow = true
  })
  return scena
}

/** Toglie il luogo dalla memoria della scheda grafica: ce n'è sempre uno solo. */
function liberaLuogo(scena: Object3D) {
  scena.traverse((nodo) => {
    const maglia = nodo as Mesh
    if (!maglia.isMesh) {
      return
    }
    maglia.geometry.dispose()
    const materiale = maglia.material as Material & { map?: Texture | null }
    materiale.map?.dispose()
    materiale.dispose()
  })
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

function Inquadratura({ scena }: { scena: Object3D }) {
  const misure = useThree((stato) => stato.size)
  // su uno schermo stretto si apre l'obiettivo, ma non fino a far diventare minuscole le persone
  const apri = Math.max(1, (PROPORZIONI * QUOTA_MINIMA) / (misure.width / misure.height))
  const apertura = 2 * Math.atan(Math.tan(MathUtils.degToRad(APERTURA / 2)) * apri)

  return (
    <PerspectiveCamera
      makeDefault
      position={trova(scena, 'camera').position}
      fov={MathUtils.radToDeg(apertura)}
      onUpdate={(camera) => camera.lookAt(trova(scena, 'centro').position)}
    />
  )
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
        shadow-camera-left={-3.5}
        shadow-camera-right={3.5}
        shadow-camera-top={3.5}
        shadow-camera-bottom={-3.5}
        shadow-normalBias={0.03}
      />
    </>
  )
}

// ---------- Il luogo ----------

interface Proprieta {
  quale: string // id del luogo
  persone: (ProprietaAvatar | null)[] // una per posto; null = posto vuoto
  spiega?: number | null // l'indice di chi è in piedi alla lavagna
  lavagna?: Texture | null
  schermo?: MediaStream | null
  // il posto di un oggetto è il suo numero nell'elenco dei 12, non l'ordine in cui è arrivato: null = manca ancora
  oggetti?: (ReactNode | null)[]
}

/** Va dentro un <Canvas>, sotto un <Suspense>: finché il file non è arrivato si vede quello che c'è nel fallback. */
export function Luogo3D({ quale, persone, spiega, lavagna, schermo, oggetti }: Proprieta) {
  const indirizzo = indirizzoModello('luogo_' + quale)
  const modello = useGLTF(indirizzo, false)
  const scena = useMemo(() => preparaLuogo(modello.scene), [modello])
  const video = useVideo(schermo ?? null)

  useEffect(() => {
    return () => {
      useGLTF.clear(indirizzo)
      liberaLuogo(scena)
    }
  }, [indirizzo, scena])

  const seduti = []
  for (let posto = 0; posto < persone.length; posto++) {
    const persona = persone[posto]
    if (persona === null) {
      continue
    }
    let nodo = trova(scena, 'posto_' + (posto + 1))
    if (posto === spiega) {
      nodo = trova(scena, 'posto_lavagna')
    }
    const seduto = posto !== spiega && nodo.userData.in_piedi !== true
    seduti.push(
      <Presso nodo={nodo} scendi={seduto ? ALTEZZA_SEDUTA : 0} key={'posto ' + posto}>
        <Avatar3D {...persona} seduto={seduto} />
      </Presso>,
    )
  }

  const appoggiati = []
  for (let numero = 0; numero < (oggetti ?? []).length; numero++) {
    appoggiati.push(
      <Presso nodo={trova(scena, 'oggetto_' + (numero + 1))} key={'oggetto ' + numero}>
        {oggetti![numero]}
      </Presso>,
    )
  }

  return (
    <>
      <primitive object={scena} dispose={null} />
      <Inquadratura scena={scena} />
      <LuciDelLuogo scena={scena} />
      <Superficie nodo={trova(scena, 'lavagna')} immagine={lavagna ?? null} />
      <Superficie nodo={trova(scena, 'schermo')} immagine={video} />
      {seduti}
      {appoggiati}
    </>
  )
}

// Un luogo dove si studia: carica il suo file, fa sedere le persone, accende lavagna e schermo, mette le luci.
//
// Ogni luogo è un file solo, luogo_<id>.glb, e si scarica quando serve. Le misure stanno dentro il file: il sito
// cerca questi nodi per nome, e davanti è sempre +z.
//   posto_1 ... posto_6    il punto della seduta (o del pavimento, con la proprietà in_piedi) dove sta una persona
//   posto_lavagna          dove sta in piedi chi spiega
//   ingresso               da dove si entra
//   sosta_1, sosta_2 ...   dove si va a fare due passi
//   ingombro_1, _2 ...     un mobile da non attraversare: il centro, con le proprietà largo e fondo in metri
//   lavagna, schermo       due rettangoli piatti: dicono dove va l'immagine e quanto è grande, ma non si vedono
//   tappeto_1, terra_1 ... _6, piano_1 ... _6, parete_1 ... _5, appeso_1, _2
//                          dove vanno gli oggetti guadagnati studiando: ognuno in un punto del suo tipo
//   camera, centro         da dove si guarda, e verso dove
//   sole                   da dove viene la luce, sempre puntata sul centro
import { Suspense, useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode, RefObject } from 'react'
import { useFrame } from '@react-three/fiber'
import type { Size } from '@react-three/fiber'
import { useGLTF } from '@react-three/drei'
import { Box3, MathUtils, Vector3 } from 'three'
import type { Camera, Group, Mesh, Object3D, PerspectiveCamera, Texture } from 'three'
import { staturaDi } from './aspetto.ts'
import { Avatar3D, Riquadro } from './Avatar3D.tsx'
import type { ProprietaAvatar } from './Avatar3D.tsx'
import { Ambiente } from './Ambiente.tsx'
import { Arredi } from './Arredi.tsx'
import { DURATA_ALZARSI, DURATA_SEDERSI } from './animazioni.ts'
import type { Gesto } from './animazioni.ts'
import { SEDUTA_NORMALE } from './corpo.ts'
import { Compagnia } from './Compagnia.tsx'
import { Folla } from './Folla.tsx'
import { FOLLE } from './folle.ts'
import type { SidDi } from './foto.ts'
import { indirizzoModello, salta, useVideo } from './modelli.ts'
import { mettiAPosto } from './oggetti.ts'
import { Neve } from './Neve.tsx'
import { oraDelGioco } from './ore.ts'
import { davantiA, dentro, occupato, trovaStrada } from './percorsi.ts'
import type { Ostacolo, Punto } from './percorsi.ts'
import { Riparo } from './Pezzi.tsx'
import { useCalma } from './schermo.ts'
import { Sid3D } from './Sid3D.tsx'
import { mettiVento } from './vento.ts'

const APERTURA = 36 // gradi in verticale, sugli schermi larghi
const PROPORZIONI = 1.6 // per queste sono composti i luoghi: 1440x900
const PROPORZIONI_STRETTE = 1.3 // sotto, il luogo intero lascerebbe le persone troppo piccole
const APERTURA_STRETTA = 30 // lì ci si avvicina alle persone, ma non più di così
const MEZZA_PERSONA = 0.68 // metri: quanto spazio lasciare di lato, anche a un robusto che si dondola con il cartello
const INDIETRO = 1.6 // metri: sul telefono in piedi, da più lontano chi è in fondo è grande quasi come chi è davanti
const PIU_GIU = 0.04 // e la scena scende di tanto: meno pavimento vuoto, più finestra e lavagna
// il telefono girato: in alto ci sono le linguette del pannello, e i nomi impilati ci finirebbero sotto
const BASSO = 300 // pixel liberi in altezza
const PIU_GIU_SE_BASSO = 0.1
const SCARTO = 16 // pixel: prima di salire, un nome prova a scostarsi di tanto
// quanto si vede al massimo dal centro a un bordo della tela: la tangente di 28 e di 20 gradi. Più in là il luogo è vuoto
const LATO_MASSIMO = Math.tan(MathUtils.degToRad(28))
const ALTO_MASSIMO = Math.tan(MathUtils.degToRad(20))
const VIA_AL_MASSIMO = 14 // metri che la camera può fare all'indietro, all'aperto
const DURATA_SALTO = 0.7 // secondi: un oggetto appena guadagnato
const STACCO = 6 // pixel tra una scritta e l'altra
const STACCO_SE_BASSO = 3

const VELOCITA = 0.9 // metri al secondo
const PIEDE = 0.1 // metri: quanto prima del bordo della pedana si alza il piede
const DISTANZA = 0.75 // metri: chi cammina si ferma se davanti ha un altro che cammina
const LARGO_SEDUTA = 0.7 // metri: un pouf, da girarci attorno
const ALTEZZA_FACCIA = 1 // metri dai piedi
const ACCANTO = 0.9 // metri: dove si mette chi va a chiacchierare
const OGNI = 60_000 // millisecondi: ogni quanto qualcuno può andare a fare due passi
const A_SPASSO = 35_000 // e dopo quanti torna a sedersi

// ---------- Leggere il file ----------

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
    // three.js non deve ricalcolare le posizioni a ogni fotogramma. Quel poco che si muove lo riaccende Arredi.tsx
    nodo.matrixAutoUpdate = false
    nodo.matrixWorldAutoUpdate = false
    // le ombre del luogo sono già dipinte nei colori: qui si vedono solo quelle delle persone
    nodo.receiveShadow = true
  })
  mettiVento(scena)
  return scena
}

/** Le forme di un luogo lasciato: le immagini il browser le butta da solo, queste no. */
function libera(scena: Object3D) {
  scena.traverse((nodo) => {
    const maglia = nodo as Mesh
    if (maglia.isMesh) {
      maglia.geometry.dispose()
    }
  })
}

// ---------- I pezzi della scena ----------

/** Mette qualcosa nel punto e nella direzione di un nodo del file. */
function Presso({ nodo, children }: { nodo: Object3D; children: ReactNode }) {
  return (
    <group
      position={[nodo.position.x, nodo.position.y, nodo.position.z]}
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
function scegliInquadratura(
  scena: Object3D,
  camera: Vector3,
  posti: Vector3[],
  libero: Libero,
): [number, number] {
  const proporzioni = libero.largo / libero.alto
  if (proporzioni >= PROPORZIONI_STRETTE || posti.length === 0) {
    return [0, Math.tan(MathUtils.degToRad(APERTURA / 2)) * Math.max(1, PROPORZIONI / proporzioni)]
  }
  const centro = trova(scena, 'centro').position
  const dritto = Math.atan2(centro.x - camera.x, camera.z - centro.z)
  let sinistra = Infinity
  let destra = -Infinity
  for (const posto of posti) {
    const verso = Math.atan2(posto.x - camera.x, camera.z - posto.z) - dritto
    const margine = Math.atan(MEZZA_PERSONA / Math.hypot(posto.x - camera.x, posto.z - camera.z))
    sinistra = Math.min(sinistra, verso - margine)
    destra = Math.max(destra, verso + margine)
  }
  const apertura = Math.max(
    Math.tan(MathUtils.degToRad(APERTURA_STRETTA / 2)),
    Math.tan((destra - sinistra) / 2) / proporzioni,
  )
  return [(sinistra + destra) / 2, apertura]
}

/**
 * Se si vedrebbe troppo, la camera si allontana e stringe della stessa misura: le persone restano grandi uguali, e quello
 * che hanno dietro riempie lo schermo. "resta" sono i metri liberi alle spalle della camera. Restituisce quante volte più
 * lontano va: 1 se va bene così.
 */
function quantoPiuLontano(apertura: number, distanza: number, resta: number, libero: Libero, tela: Size) {
  const perPixel = apertura / (libero.alto / 2)
  const centroX = libero.x + libero.largo / 2
  const centroY = libero.y + libero.alto / 2
  const aiLati = Math.max(centroX, tela.width - centroX) * perPixel
  const inAlto = Math.max(centroY, tela.height - centroY) * perPixel
  const volte = Math.max(1, aiLati / LATO_MASSIMO, inAlto / ALTO_MASSIMO)
  return Math.min(volte, 1 + resta / distanza)
}

/** Di quanta parte dell'altezza libera scende la scena. */
function quantoGiu(libero: Libero): number {
  if (libero.alto > libero.largo) {
    return PIU_GIU
  }
  if (libero.alto < BASSO) {
    return PIU_GIU_SE_BASSO
  }
  return 0
}

const SU = new Vector3(0, 1, 0)

interface ProprietaInquadratura {
  scena: Object3D
  posti: Vector3[]
  libero: Libero
  aperto: boolean // all'aperto, senza soffitto
}

function Inquadratura({ scena, posti, libero, aperto }: ProprietaInquadratura) {
  const fermo = useCalma()
  const attuale = useRef<[number, number, number] | null>(null)

  useFrame((stato, passati) => {
    const inPiedi = libero.alto > libero.largo
    const centro = trova(scena, 'centro').position
    const daDove = trova(scena, 'camera').position.clone()
    const indietro = inPiedi ? INDIETRO : 0
    daDove.z += indietro // senza alzarsi: sopra c'è il soffitto
    const [giro, apertura] = scegliInquadratura(scena, daDove, posti, libero)
    const resta = (aperto ? VIA_AL_MASSIMO : INDIETRO) - indietro // al chiuso ci sono i muri
    const volte = quantoPiuLontano(apertura, daDove.distanceTo(centro), resta, libero, stato.size)
    if (attuale.current === null || fermo) {
      attuale.current = [giro, apertura, volte]
    }
    // quando arriva qualcuno l'inquadratura si allarga piano
    const secondi = Math.min(passati, 0.1)
    attuale.current[0] = MathUtils.damp(attuale.current[0], giro, 4, secondi)
    attuale.current[1] = MathUtils.damp(attuale.current[1], apertura, 4, secondi)
    attuale.current[2] = MathUtils.damp(attuale.current[2], volte, 4, secondi)

    const camera = stato.camera as PerspectiveCamera
    const lontano = attuale.current[2]
    // all'aperto si allontana salendo un po', così chi sta davanti non copre chi sta dietro
    camera.position.lerpVectors(centro, daDove, lontano)
    if (!aperto) {
      camera.position.y = daDove.y
    }
    const verso = centro.clone().sub(camera.position)
    camera.lookAt(verso.applyAxisAngle(SU, -attuale.current[0]).add(camera.position))
    camera.fov = MathUtils.radToDeg(2 * Math.atan(attuale.current[1] / lontano))
    // la tela è più grande della parte libera: il luogo continua anche sotto la testata e sotto il pannello
    const { width, height } = stato.size
    const alto = libero.y + libero.alto * quantoGiu(libero)
    camera.setViewOffset(libero.largo, libero.alto, -libero.x, -alto, width, height)
    camera.updateMatrixWorld() // le scritte si posano adesso, prima del disegno
  })
  return null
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

// ---------- Le persone che si muovono ----------

export interface InScena extends ProprietaAvatar {
  chi: string // id della persona
}

/** Chi se n'è appena andato: si alza dal suo posto ed esce, senza niente in mano. */
interface Uscente extends InScena {
  posto: number
}

/** Un punto dove qualcuno va: ci arriva in piedi, e se c'è una seduta si siede. */
interface Meta {
  nodo: string
  piedi: Vector3
  giro: number // radianti, da che parte si guarda
  seduta: number | null // metri da terra
  dietro: number // metri tra i piedi e il centro della seduta
  amico?: string // il nodo dove è seduto l'amico che si va a trovare
}

function giroDi(nodo: Object3D): number {
  const davanti = new Vector3(0, 0, 1).applyQuaternion(nodo.quaternion)
  return Math.atan2(davanti.x, davanti.z)
}

/** I mobili e le sedute: non si muovono, e sono uguali per tutti. */
function ostacoliDi(scena: Object3D): Ostacolo[] {
  const trovati: Ostacolo[] = []
  const chiSpiega = trova(scena, 'posto_lavagna').position
  scena.traverse((nodo) => {
    const { x, z } = nodo.position
    if (nodo.name.startsWith('ingombro_')) {
      const ingombro = {
        x,
        z,
        giro: giroDi(nodo),
        largo: nodo.userData.largo,
        fondo: nodo.userData.fondo,
        alto: 0,
      }
      if (occupato(chiSpiega, [ingombro])) {
        ingombro.alto = chiSpiega.y
      }
      trovati.push(ingombro)
    } else if (/^posto_\d$/.test(nodo.name) && nodo.userData.in_piedi !== true) {
      trovati.push({ x, z, giro: giroDi(nodo), largo: LARGO_SEDUTA, fondo: LARGO_SEDUTA })
    }
  })
  return trovati
}

/** Quanto è alto il pavimento sotto i piedi di chi cammina. */
function altezzaSotto(punto: Punto, ostacoli: Ostacolo[]): number {
  for (const ostacolo of ostacoli) {
    if (ostacolo.alto !== undefined && ostacolo.alto > 0 && dentro(punto, ostacolo, PIEDE)) {
      return ostacolo.alto
    }
  }
  return 0
}

function metaDi(scena: Object3D, nome: string, ostacoli: Ostacolo[]): Meta {
  const nodo = trova(scena, nome)
  const giro = giroDi(nodo)
  const piedi = nodo.position.clone()
  if (!/^posto_\d$/.test(nome) || nodo.userData.in_piedi === true) {
    return { nodo: nome, piedi, giro, seduta: null, dietro: 0 }
  }
  // i piedi stanno davanti alla seduta: tanto avanti da uscire dal letto o dal divano
  let dietro = 0.34
  while (dietro < 0.8 && occupato({ x: piedi.x, z: piedi.z }, ostacoli)) {
    dietro += 0.02
    piedi.set(nodo.position.x + Math.sin(giro) * dietro, 0, nodo.position.z + Math.cos(giro) * dietro)
  }
  return { nodo: nome, piedi, giro, seduta: nodo.position.y, dietro }
}

/** Accanto a chi è seduto, dalla parte di fuori, girati verso di lui: per andare a fare due chiacchiere. */
function accantoA(posto: Meta, ostacoli: Ostacolo[]): Meta | null {
  const fuori = posto.piedi.x < 0 ? -ACCANTO : ACCANTO
  const piedi = posto.piedi.clone()
  piedi.x += Math.cos(posto.giro) * fuori - Math.sin(posto.giro) * posto.dietro
  piedi.z += -Math.sin(posto.giro) * fuori - Math.cos(posto.giro) * posto.dietro
  if (occupato({ x: piedi.x, z: piedi.z }, ostacoli)) {
    return null
  }
  // un po' verso l'altro e un po' verso chi guarda: la faccia si deve vedere
  const verso = posto.giro - Math.sign(fuori) * 0.9
  return { nodo: 'accanto a ' + posto.nodo, piedi, giro: verso, seduta: null, dietro: 0, amico: posto.nodo }
}

/** Dov'è una persona in questo momento e cosa sta facendo. Cambia a ogni fotogramma. */
interface Cammino {
  dove: Vector3
  giro: number
  strada: Punto[] // i punti ancora da raggiungere
  verso: string | null // il nodo dove porta la strada
  arrivato: string | null // il nodo dove si è fermata
  seduto: boolean
  aspetta: number // secondi: finisce di sedersi o di alzarsi
  alzata: number // da 0 in piedi a 1 seduta
  base: Vector3 // i piedi di chi è in piedi. Da seduti è spostata quanto il corpo: la testa è sempre lì sopra
  partito: boolean // chi aspetta il suo turno per entrare non si vede ancora
}

function giraVerso(cammino: Cammino, giro: number, secondi: number): number {
  let manca = giro - cammino.giro
  manca -= Math.round(manca / (2 * Math.PI)) * 2 * Math.PI // dalla parte più corta
  cammino.giro += MathUtils.damp(0, manca, 7, secondi)
  return Math.abs(manca)
}

/** Chi c'è da più tempo passa per primo: gli altri che camminano, se sono vicini, aspettano. */
function devoAspettare(cammino: Cammino, cammini: Map<string, Cammino>): boolean {
  for (const altro of cammini.values()) {
    if (altro === cammino) {
      return false
    }
    if (altro.strada.length > 0 && altro.dove.distanceTo(cammino.dove) < DISTANZA) {
      return true
    }
  }
  return false
}

/** Un fotogramma di vita: si alza, cammina, si gira, si siede. */
function avanza(
  cammino: Cammino,
  meta: Meta,
  ostacoli: Ostacolo[],
  fasce: Ostacolo[],
  cammini: Map<string, Cammino>,
  secondi: number,
) {
  cammino.alzata = MathUtils.damp(cammino.alzata, cammino.seduto ? 1 : 0, 5, secondi)
  cammino.dove.y = MathUtils.damp(cammino.dove.y, altezzaSotto(cammino.dove, ostacoli), 20, secondi)
  if (cammino.aspetta > 0) {
    cammino.aspetta -= secondi
    return
  }
  if (cammino.arrivato === meta.nodo) {
    return
  }
  if (cammino.seduto) {
    cammino.seduto = false
    cammino.arrivato = null
    cammino.aspetta = DURATA_ALZARSI
    return
  }
  if (cammino.verso !== meta.nodo) {
    cammino.arrivato = null
    cammino.strada = trovaStrada(cammino.dove, meta.piedi, ostacoli, fasce)
    cammino.verso = meta.nodo
  }
  if (cammino.strada.length === 0) {
    if (giraVerso(cammino, meta.giro, secondi) < 0.05) {
      cammino.arrivato = meta.nodo
      cammino.verso = null
      cammino.seduto = meta.seduta !== null
      cammino.aspetta = cammino.seduto ? DURATA_SEDERSI : 0
    }
    return
  }
  if (devoAspettare(cammino, cammini)) {
    return
  }
  const [prossimo] = cammino.strada
  const dx = prossimo.x - cammino.dove.x
  const dz = prossimo.z - cammino.dove.z
  const lontano = Math.hypot(dx, dz)
  const storto = giraVerso(cammino, Math.atan2(dx, dz), secondi)
  // prima si gira, poi va: girato dalla parte sbagliata camminerebbe all'indietro
  const passo = Math.min(lontano, VELOCITA * secondi * Math.max(0, Math.cos(storto)))
  if (lontano < 0.02) {
    cammino.strada.shift()
    return
  }
  cammino.partito = true
  cammino.dove.x += (dx / lontano) * passo
  cammino.dove.z += (dz / lontano) * passo
}

function spostaBase(cammino: Cammino, posto: Meta) {
  cammino.base.copy(cammino.dove)
  if (posto.seduta !== null) {
    cammino.base.y += (posto.seduta - SEDUTA_NORMALE) * cammino.alzata
    cammino.base.x -= Math.sin(cammino.giro) * posto.dietro * cammino.alzata
    cammino.base.z -= Math.cos(cammino.giro) * posto.dietro * cammino.alzata
  }
}

/** Con "Less motion" nessuno cammina: si è già dove si deve stare. */
function vaiSubito(cammino: Cammino, meta: Meta) {
  cammino.dove.copy(meta.piedi)
  cammino.giro = meta.giro
  cammino.strada = []
  cammino.verso = null
  cammino.arrivato = meta.nodo
  cammino.seduto = meta.seduta !== null
  cammino.alzata = cammino.seduto ? 1 : 0
  cammino.aspetta = 0
}

interface ProprietaPersona {
  persona: InScena
  meta: Meta // dove deve stare adesso
  posto: Meta // dove si siede di solito
  da: Meta | null // da dove arriva, null se c'era già. Conta solo la prima volta
  ostacoli: Ostacolo[]
  fasce: Ostacolo[] // davanti alle facce degli altri: non ci si passa
  cammini: RefObject<Map<string, Cammino>> // quelli di tutti, per id della persona
  suArrivo?: () => void
}

function Persona({ persona, meta, posto, da, ostacoli, fasce, cammini, suArrivo }: ProprietaPersona) {
  const fermo = useCalma()
  const gruppo = useRef<Group>(null)
  // insieme alla partenza, non al primo fotogramma: se tarda, `da` può essere già cambiata e si resta invisibili
  const [giaQui] = useState(da === null)
  const [partenza] = useState(da ?? meta)
  const [seduto, setSeduto] = useState(partenza.seduta !== null)
  const cammino = useRef<Cammino>(null)

  useFrame((_, passati) => {
    if (cammino.current === null) {
      cammino.current = {
        dove: new Vector3(),
        giro: 0,
        strada: [],
        verso: null,
        arrivato: null,
        seduto: false,
        aspetta: 0,
        alzata: 0,
        base: new Vector3(),
        partito: giaQui,
      }
      vaiSubito(cammino.current, partenza)
    }
    const mio = cammino.current
    cammini.current.set(persona.chi, mio)
    if (fermo) {
      vaiSubito(mio, meta)
    } else {
      avanza(mio, meta, ostacoli, fasce, cammini.current, Math.min(passati, 0.1))
    }
    spostaBase(mio, posto)
    if (mio.seduto !== seduto) {
      setSeduto(mio.seduto)
    }
    gruppo.current!.visible = mio.partito || fermo
    gruppo.current!.position.copy(mio.dove)
    gruppo.current!.rotation.y = mio.giro
    if (mio.arrivato === meta.nodo && suArrivo !== undefined) {
      suArrivo()
    }
  })
  useEffect(() => {
    const tutti = cammini.current
    return () => {
      tutti.delete(persona.chi)
    }
  }, [cammini, persona.chi])

  // ognuno compare quando ha i suoi pezzi: intanto il luogo e gli altri restano
  return (
    <group ref={gruppo}>
      <Suspense fallback={null}>
        <Avatar3D {...persona} seduto={seduto} seduta={posto.seduta ?? undefined} dietro={posto.dietro} />
      </Suspense>
    </group>
  )
}

function trovaSeduto(nodo: string | undefined, persone: (InScena | null)[]): InScena | null {
  for (let posto = 0; posto < persone.length; posto++) {
    if (nodo === 'posto_' + (posto + 1)) {
      return persone[posto]
    }
  }
  return null
}

function facciaDi(cammini: Map<string, Cammino>, chi: string): Vector3 | null {
  const cammino = cammini.get(chi)
  if (cammino === undefined) {
    return null
  }
  return cammino.base.clone().add(new Vector3(0, ALTEZZA_FACCIA, 0))
}

function contaSoste(scena: Object3D): number {
  let quante = 0
  while (scena.getObjectByName('sosta_' + (quante + 1)) !== undefined) {
    quante++
  }
  return quante
}

/** Un numero che sembra a caso, ma è lo stesso in tutti i browser. */
function sorte(testo: string): number {
  let numero = 2166136261
  for (let i = 0; i < testo.length; i++) {
    numero = Math.imul(numero ^ testo.charCodeAt(i), 16777619)
  }
  return (numero ^ (numero >>> 13)) >>> 0
}

interface Giretto {
  chi: string
  caso: number // decide dove
}

/**
 * Ogni minuto, se va bene, uno si alza: va a trovare un altro, o a fare due passi. Si ricava tutto dall'ora del
 * server: ognuno vede la stessa scena senza dirsi niente. Da soli capita un minuto su tre.
 */
function useGiretto(stanza: string, scarto: number, chi: string[]): Giretto | null {
  const fermo = useCalma()
  const [adesso, setAdesso] = useState(() => Date.now() + scarto)
  useEffect(() => {
    const giro = setInterval(() => setAdesso(Date.now() + scarto), 2000)
    return () => clearInterval(giro)
  }, [scarto])

  if (fermo || adesso % OGNI > A_SPASSO) {
    return null
  }
  const caso = sorte(stanza + Math.floor(adesso / OGNI))
  const inOrdine = [...chi].sort()
  const scelto = caso % Math.max(3, inOrdine.length)
  if (scelto >= inOrdine.length) {
    return null
  }
  return { chi: inOrdine[scelto], caso: caso >>> 8 }
}

/** La fascia davanti alla faccia di chi sta in un punto. Vale la camera del telefono: da più lontano si copre di più. */
function fasciaDi(scena: Object3D, punto: Vector3): Ostacolo {
  const occhio = trova(scena, 'camera').position.clone()
  occhio.z += INDIETRO
  return davantiA(punto, occhio)
}

/** Quelle di chi sta fermo, tranne la propria. */
function fasceDi(scena: Object3D, fermi: Meta[], mio: string): Ostacolo[] {
  const fasce = []
  for (const { nodo } of fermi) {
    if (nodo !== mio) {
      fasce.push(fasciaDi(scena, trova(scena, nodo).position))
    }
  }
  return fasce
}

/** Vero se lì in piedi non si copre nessuno, nessuno ti copre, e non si finisce al bordo dello schermo. */
function siVede(scena: Object3D, punto: Vector3, fermi: Meta[]): boolean {
  if (occupato(punto, fasceDi(scena, fermi, ''))) {
    return false
  }
  const mia = fasciaDi(scena, punto)
  for (const { nodo } of fermi) {
    if (occupato(trova(scena, nodo).position, [mia])) {
      return false
    }
  }
  const camera = trova(scena, 'camera').position
  return Math.abs(Math.atan2(punto.x - camera.x, camera.z - punto.z)) < 0.45
}

/** Con qualcuno in stanza una volta su due si va da lui, altrimenti a una sosta. null se non c'è dove andare. */
function doveVa(
  scena: Object3D,
  giretto: Giretto,
  seduti: Meta[],
  spiegano: Meta[], // quello alla lavagna, se c'è: non lo si va a trovare e non lo si copre
  ostacoli: Ostacolo[],
): Meta | null {
  const fermi = [...seduti, ...spiegano]
  const visite = []
  for (const posto of seduti) {
    const accanto = accantoA(posto, ostacoli)
    if (accanto !== null && siVede(scena, accanto.piedi, fermi)) {
      visite.push(accanto)
    }
  }
  const soste = []
  for (let numero = 1; numero <= contaSoste(scena); numero++) {
    const sosta = metaDi(scena, 'sosta_' + numero, ostacoli)
    if (siVede(scena, sosta.piedi, fermi)) {
      soste.push(sosta)
    }
  }
  const daUnAmico = soste.length === 0 || giretto.caso % 2 === 0
  const scelte = visite.length > 0 && daUnAmico ? visite : soste
  return scelte.length === 0 ? null : scelte[(giretto.caso >>> 1) % scelte.length]
}

// ---------- Le scritte ----------

interface Sopra {
  posto: number
  dove: Vector3
}

/** Metri. Chi sta sui due posti di mezzo tiene il cartello più su: davanti può avere una persona alta, col suo. */
function rialzoCartello(persona: ProprietaAvatar, posto: number): number {
  const bassa = Math.max(0, 1 - staturaDi(persona.avatar))
  const ciuffi = 0.07 + 0.6 * bassa // niente ciuffi davanti alla scritta: chi è basso guarda in su, e gli salgono
  // 0.6: tutto sopra al cartello di chi sta sulla panca lì accanto
  return posto === 2 || posto === 3 ? 0.6 : ciuffi
}

/** Metri dai piedi. Lo striscione si tiene sopra la testa: il nome va ancora più su. */
function altezzaScritta(persona: ProprietaAvatar, posto: number): number {
  let alta = 1.72
  if (persona.mano) {
    alta = 1.85 // e il cartello, se c'è, è abbassato
  } else if (persona.inMano?.cosa === 'cartello') {
    alta = 2.45 + rialzoCartello(persona, posto)
  }
  return alta * Math.max(0.9, staturaDi(persona.avatar)) // da seduti i bassi lo sono meno: la sedia è la stessa
}

interface Posata {
  centro: number
  largo: number
  sopra: number
  sotto: number
}

function siCoprono(una: Posata, altra: Posata): boolean {
  const vicine = Math.abs(altra.centro - una.centro) < (altra.largo + una.largo) / 2
  return vicine && una.sotto > altra.sopra && una.sopra < altra.sotto
}

/** Il centro della scritta spostata appena accanto a quella che copre, se basta poco e lì è libero. Se no null. */
function accantoDiPoco(una: Posata, altra: Posata, testa: number, posate: Posata[]): number | null {
  const lontano = (altra.largo + una.largo) / 2 + 1
  const centro = altra.centro + (una.centro < altra.centro ? -lontano : lontano)
  if (Math.abs(centro - testa) > SCARTO) {
    return null
  }
  for (const posata of posate) {
    if (siCoprono({ ...una, centro }, posata)) {
      return null
    }
  }
  return centro
}

/**
 * Tiene ogni scritta della pagina sopra il suo punto della scena, dentro la parte libera. Se due si coprirebbero,
 * quella di chi sta dietro sale, e se in alto non c'è posto si sposta di lato. `scritte` ha un figlio per posto.
 */
function posaScritte(punti: Sopra[], scritte: HTMLElement, libero: Libero, camera: Camera, tela: Size) {
  const daDavanti = [...punti]
  daDavanti.sort(
    (uno, altro) => camera.position.distanceTo(uno.dove) - camera.position.distanceTo(altro.dove),
  )
  const stacco = libero.alto < BASSO ? STACCO_SE_BASSO : STACCO
  const posate: Posata[] = []
  for (const { posto, dove } of daDavanti) {
    const elemento = scritte.children[posto] as HTMLElement
    const largo = elemento.offsetWidth + stacco
    const alto = elemento.offsetHeight + stacco
    const { x, y } = dove.clone().project(camera)
    const testa = ((x + 1) / 2) * tela.width
    const inizio = libero.x + largo / 2 // il centro sta tra questi due: più in là la scritta uscirebbe
    const fine = libero.x + libero.largo - largo / 2
    let centro = MathUtils.clamp(testa, inizio, fine)
    let sotto = Math.max(((1 - y) / 2) * tela.height, libero.y + alto) // mai sotto la testata
    let verso = 0 // -1 se si sposta a sinistra, 1 a destra
    let coperta = true
    for (let giro = 0; coperta && giro < 10; giro++) {
      coperta = false
      for (const altra of posate) {
        const questa = { centro, largo, sopra: sotto - alto, sotto }
        if (siCoprono(questa, altra)) {
          coperta = true
          const scostata = libero.alto < BASSO ? accantoDiPoco(questa, altra, testa, posate) : null
          if (scostata !== null) {
            centro = scostata
          } else if (altra.sopra - alto >= libero.y) {
            sotto = altra.sopra
          } else {
            if (verso === 0) {
              verso = centro < altra.centro ? -1 : 1
            }
            const lontano = (altra.largo + largo) / 2
            const accanto = altra.centro + verso * lontano
            if (accanto < inizio || accanto > fine) {
              verso = -verso // da quella parte non ci sta: si prova dall'altra
            }
            centro = MathUtils.clamp(altra.centro + verso * lontano, inizio, fine)
          }
        }
      }
    }
    posate.push({ centro, largo, sopra: sotto - alto, sotto })
    elemento.style.transform =
      'translate(-50%, -100%) translate(' + Math.round(centro) + 'px, ' + Math.round(sotto) + 'px)'
    elemento.style.visibility = 'visible'
    elemento.style.setProperty('--punta', Math.round(testa - centro) + 'px') // il fumetto indica chi parla
  }
}

interface ProprietaScritte {
  presenti: { posto: number; persona: InScena }[]
  vuoti: Sopra[]
  cammini: RefObject<Map<string, Cammino>>
  scritte: RefObject<HTMLElement | null>
  libero: Libero
}

function Scritte({ presenti, vuoti, cammini, scritte, libero }: ProprietaScritte) {
  useFrame(({ camera, size }) => {
    if (scritte.current === null) {
      return
    }
    const punti = [...vuoti]
    for (const { posto, persona } of presenti) {
      const cammino = cammini.current.get(persona.chi)
      if (cammino !== undefined) {
        const dove = cammino.base.clone()
        dove.y += altezzaScritta(persona, posto)
        punti.push({ posto, dove })
      }
    }
    posaScritte(punti, scritte.current, libero, camera, size)
  })
  return null
}

// ---------- Il luogo ----------

// resta in memoria: andando alla lavagna e tornando non si riscarica. Ce n'è sempre uno solo
let ultimo: { indirizzo: string; scena: Object3D } | null = null
let ultimaStanza: string | null = null // la prima volta io entro a piedi, tornando dalla lavagna sono già seduto

interface Proprieta {
  quale: string // id del luogo
  stanza: string // il codice
  io: string
  scarto: number // l'ora del server meno la nostra, in millisecondi
  persone: (InScena | null)[] // una per posto; null = posto vuoto
  segnati: number[] // i posti vuoti che hanno una scritta: chi sta squillando, e quello per invitare
  scritte: RefObject<HTMLElement | null> // grande come la tela: il figlio numero 0 è la scritta del primo posto
  libero: Libero
  spiega: number | null // l'indice di chi è in piedi alla lavagna
  lavagna: Texture | null
  schermo: MediaStream | null
  oggetti: string[] // gli id di quelli guadagnati, in qualunque ordine
  sid?: SidAccanto // il Sid di chi guarda: gli altri non lo vedono
}

export interface SidAccanto extends SidDi {
  gesto: Gesto | null
}
// a sinistra davanti al tavolo, in ogni luogo. È più piccolo che altrove, se no copre chi gli sta dietro
const POSTO_DI_SID: [number, number, number] = [-1.1, 0, 1.45] // metri
const GRANDE_SID = 0.75
const GIRO_SID = 0.35 // radianti
const SID_PER_TERRA: Ostacolo = {
  x: POSTO_DI_SID[0],
  z: POSTO_DI_SID[2],
  giro: GIRO_SID,
  largo: LARGO_SEDUTA,
  fondo: LARGO_SEDUTA,
}

/** Va dentro un <Canvas>, sotto un <Suspense>: finché il file non è arrivato si vede quello che c'è nel fallback. */
export function Luogo3D(props: Proprieta) {
  const { quale, stanza, io, scarto, persone, spiega, oggetti } = props
  const indirizzo = indirizzoModello('luogo_' + quale)
  const modello = useGLTF(indirizzo, false)
  const scena = useMemo(() => preparaLuogo(modello.scene), [modello])
  const video = useVideo(props.schermo)
  const [giaQui] = useState(oggetti) // entrando non saltano fuori tutti: solo quelli che arrivano dopo

  useEffect(() => {
    if (ultimo !== null && ultimo.indirizzo !== indirizzo) {
      useGLTF.clear(ultimo.indirizzo)
      libera(ultimo.scena)
    }
    ultimo = { indirizzo, scena }
  }, [indirizzo, scena])

  const ostacoli = useMemo(() => ostacoliDi(scena), [scena])
  const cammini = useRef(new Map<string, Cammino>())
  const [entroAdesso] = useState(() => ultimaStanza !== stanza)
  const [appenaAperta, setAppenaAperta] = useState(true)
  useEffect(() => {
    ultimaStanza = stanza
    // chi c'è nel primo secondo c'era già, chi arriva dopo entra a piedi
    const attesa = setTimeout(() => setAppenaAperta(false), 1000)
    return () => clearTimeout(attesa)
  }, [stanza])

  const chi: string[] = []
  const dentro: Uscente[] = []
  for (let posto = 0; posto < persone.length; posto++) {
    const persona = persone[posto]
    if (persona !== null) {
      chi.push(persona.chi)
      dentro.push({ chi: persona.chi, avatar: persona.avatar, posto })
    }
  }
  // chi se ne va non sparisce: esce a piedi
  const [prima, setPrima] = useState(dentro)
  const [uscenti, setUscenti] = useState<Uscente[]>([])
  const cambiati = prima.length !== chi.length || prima.some((persona) => !chi.includes(persona.chi))
  if (cambiati) {
    setPrima(dentro)
    setUscenti([...uscenti, ...prima].filter((persona) => !chi.includes(persona.chi)))
  }
  const giretto = useGiretto(stanza, scarto, chi)

  // chi si alza per andare in giro, e i posti di chi resta seduto
  let ospite: InScena | null = null
  const occupati: Meta[] = []
  const spiegano = spiega === null ? [] : [metaDi(scena, 'posto_lavagna', ostacoli)]
  for (let posto = 0; posto < persone.length; posto++) {
    const persona = persone[posto]
    if (persona === null || posto === spiega) {
      continue
    }
    if (persona.chi === giretto?.chi && !persona.inMano && !persona.mano) {
      ospite = persona
    } else {
      occupati.push(metaDi(scena, 'posto_' + (posto + 1), ostacoli))
    }
  }
  // chi cammina gira attorno a Sid. Dove va si decide senza di lui: gli altri non lo vedono, e devono vedere tutti
  // lo stesso arrivo
  const daSchivare = props.sid === undefined ? ostacoli : [...ostacoli, SID_PER_TERRA]
  const inGiro = ospite === null ? null : doveVa(scena, giretto!, occupati, spiegano, ostacoli)
  const fermi = [...occupati, ...spiegano]

  const daVedere: Vector3[] = []
  const vuoti: Sopra[] = []
  const presenti = []
  const seduti = []
  for (let posto = 0; posto < persone.length; posto++) {
    const persona = persone[posto]
    const seduta = metaDi(scena, 'posto_' + (posto + 1), ostacoli)
    if (persona === null) {
      if (props.segnati.includes(posto)) {
        const { position } = trova(scena, seduta.nodo)
        daVedere.push(position)
        vuoti.push({ posto, dove: position.clone().add(new Vector3(0, 0.34, 0)) })
      }
      continue
    }
    let meta = seduta
    let guarda // di solito decide da solo
    if (posto === spiega) {
      meta = metaDi(scena, 'posto_lavagna', ostacoli)
    } else if (persona === ospite && inGiro !== null) {
      meta = inGiro
      daVedere.push(seduta.piedi)
      const amico = trovaSeduto(inGiro.amico, persone)
      guarda = amico === null ? undefined : () => facciaDi(cammini.current, amico.chi)
    } else if (ospite !== null && inGiro?.amico === seduta.nodo) {
      const chiArriva = ospite.chi
      guarda = () => facciaDi(cammini.current, chiArriva)
    }
    daVedere.push(meta.piedi)
    presenti.push({ posto, persona })
    const arriva = appenaAperta ? persona.chi === io && entroAdesso : true
    seduti.push(
      <Persona
        key={persona.chi}
        persona={{ ...persona, guarda, rialzo: rialzoCartello(persona, posto) }}
        meta={meta}
        posto={seduta}
        da={arriva ? metaDi(scena, 'ingresso', ostacoli) : null}
        ostacoli={daSchivare}
        fasce={fasceDi(scena, fermi, seduta.nodo)}
        cammini={cammini}
      />,
    )
  }

  for (const persona of uscenti) {
    const porta = metaDi(scena, 'ingresso', ostacoli)
    seduti.push(
      <Persona
        key={persona.chi}
        persona={persona}
        meta={porta}
        posto={metaDi(scena, 'posto_' + (persona.posto + 1), ostacoli)}
        da={porta}
        ostacoli={daSchivare}
        fasce={fasceDi(scena, fermi, '')}
        cammini={cammini}
        suArrivo={() => setUscenti((altri) => altri.filter((altro) => altro.chi !== persona.chi))}
      />,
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
      <Folla quale={quale} />
      <Compagnia quale={quale} />
      <Neve quale={quale} scarto={scarto} />
      <Inquadratura scena={scena} posti={daVedere} libero={props.libero} aperto={quale in FOLLE} />
      <Ambiente
        scena={scena}
        cheOra={() => oraDelGioco(scarto)}
        sole={trova(scena, 'sole').position}
        centro={trova(scena, 'centro').position}
        quale={quale}
      />
      <Arredi scena={scena} quale={quale} />
      <Superficie nodo={trova(scena, 'lavagna')} immagine={props.lavagna} />
      <Superficie nodo={trova(scena, 'schermo')} immagine={video} />
      {seduti}
      {appoggiati}
      {props.sid !== undefined && (
        <group position={POSTO_DI_SID} rotation={[0, GIRO_SID, 0]} scale={GRANDE_SID}>
          <Riparo>
            <Suspense fallback={null}>
              <Sid3D
                livello={props.sid.sid}
                vestiti={props.sid.vestiti}
                spento={props.sid.spento}
                gesto={props.sid.gesto}
                studia
              />
            </Suspense>
          </Riparo>
        </group>
      )}
      <Scritte
        presenti={presenti}
        vuoti={vuoti}
        cammini={cammini}
        scritte={props.scritte}
        libero={props.libero}
      />
    </>
  )
}

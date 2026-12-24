// Gli avatar e la mascotte in 3D: caricano i pezzi, li colorano, li montano e li animano.
// I modelli li crea modelli3d/crea_modelli.py: i nomi dei nodi e dei materiali sono gli stessi.
// Cosa fa una persona lo decide regia.ts, come sono fatti i movimenti sta in animazioni.ts e attese.ts.
import { Suspense, useEffect, useMemo, useRef, useState } from 'react'
import { createPortal, useFrame } from '@react-three/fiber'
import { RoundedBox, useGLTF } from '@react-three/drei'
import { CanvasTexture, Group, MathUtils, SRGBColorSpace, Vector3 } from 'three'
import type { Mesh, MeshStandardMaterial, Object3D, Texture } from 'three'
import type { Avatar } from './api.ts'
import { ADDORMENTATO, avvicina, camminando, IN_PIEDI, mescola, PASSO, SEDUTO } from './animazioni.ts'
import type { Figura } from './animazioni.ts'
import { CAPELLI, coloreFelpa, COLORI_CAPELLI, indossati, PELLI } from './aspetto.ts'
import { FERME } from './attese.ts'
import type { NomeAttesa } from './attese.ts'
import { dritto, FACCIA_FERMA, misuraManica, misuraTesta, posaPersona, SEDUTA_NORMALE } from './corpo.ts'
import type { Pezzi } from './corpo.ts'
import { Cose } from './Cose3D.tsx'
import { indirizzoModello, salta, useImmagine, useVideo } from './modelli.ts'
import { chiParla, cosaFa, entra, esce, nuovaPersona } from './regia.ts'
import type { Persona } from './regia.ts'
import { useCalma } from './schermo.ts'

// ---------- Colori ----------

const PANTALONI = '#3F5573' // se il profilo non ha un colore
const CAMICE = '#FBFAF5' // le sue maniche sono quelle della felpa, tinte di bianco

function coloreDi(
  tavola: Record<string, { colore: string }>,
  scelta: string | undefined,
  predefinito: string,
): string {
  if (scelta !== undefined && scelta.startsWith('#')) {
    return scelta
  }
  if (scelta !== undefined && tavola[scelta] !== undefined) {
    return tavola[scelta].colore
  }
  return predefinito
}

// ---------- Montaggio ----------

/** I nomi dei file che servono per vestire questo avatar: il corpo per primo, poi i capelli, poi gli accessori. */
function modelliDi(avatar: Avatar): string[] {
  let capelli = 'corti'
  if (avatar.capelli !== undefined && CAPELLI[avatar.capelli] !== undefined) {
    capelli = avatar.capelli
  }
  const indirizzi = [indirizzoModello('avatar_base'), indirizzoModello('capelli_' + capelli)]
  for (const accessorio of indossati(avatar)) {
    indirizzi.push(indirizzoModello(accessorio.id))
  }
  return indirizzi
}

// A quale pezzo del corpo si attacca ogni oggetto
const AGGANCI = {
  testa: 'aggancio_testa',
  viso: 'aggancio_testa',
  corpo: 'busto',
  schiena: 'busto',
  mano: 'mano_sx', // con la destra saluta e alza la mano
}

// Quelli calzati fino alla fronte schiacciano i capelli; un fiocco o una corona ci stanno sopra
const CALZATI = ['berretto', 'cappellino', 'cilindro', 'cappello_da_laurea', 'cappello_da_mago']

// Il fiocco è appoggiato sui capelli lisci: su quelli più gonfi sale di qualche centimetro, o ci affonda
const RIALZO_FIOCCO: Record<string, number> = { ciuffo: 0.06, lunghi: 0.055, ricci: 0.05 }
const VERSO_FIOCCO = new Vector3(0.36, 0.77, 0.53) // dal centro della testa a dove sta il fiocco

/** Una copia dei pezzi: il file è caricato una volta sola, ma ogni avatar ha i suoi angoli e i suoi colori. */
function copia(modello: Object3D, colori: Record<string, string>): Object3D {
  const copiato = modello.clone(true)
  copiato.traverse((nodo) => {
    const maglia = nodo as Mesh
    if (!maglia.isMesh) {
      return
    }
    maglia.castShadow = true
    maglia.receiveShadow = true
    const materiale = maglia.material as MeshStandardMaterial
    if (colori[materiale.name] !== undefined) {
      const mio = materiale.clone()
      mio.color.set(colori[materiale.name])
      maglia.material = mio
    }
  })
  return copiato
}

function trovaPezzi(radice: Object3D): Pezzi {
  const pezzi: Pezzi = {}
  radice.traverse((nodo) => {
    pezzi[nodo.name] = nodo
    nodo.userData.altezza = nodo.position.y // da ferma: le animazioni partono da qui
    nodo.userData.riposo = nodo.position.clone()
    // Blender e three.js hanno gli assi in ordine diverso: così gli angoli delle pose valgono uguali
    nodo.rotation.order = 'YZX'
  })
  return pezzi
}

/** Mette da parte la stoffa di un pezzo del braccio: si allunga lei sola, non quello che ci è attaccato (`dopo`). */
function separaManica(pezzi: Pezzi, nome: string, dopo: string) {
  const manica = new Group()
  manica.matrixAutoUpdate = false
  for (const figlio of [...pezzi[nome].children]) {
    if (figlio.name !== dopo) {
      manica.add(figlio)
    }
  }
  misuraManica(manica, pezzi[dopo].userData.riposo)
  pezzi[nome].add(manica)
  pezzi['manica_' + nome] = manica
}

function monta(modelli: Object3D[], avatar: Avatar): Pezzi {
  let capelliColore = coloreDi(COLORI_CAPELLI, avatar.colore_capelli, COLORI_CAPELLI.castano.colore)
  if (avatar.capelli === 'velo' && avatar.colore_capelli === undefined) {
    capelliColore = '#C78C84'
  }
  const felpa = coloreFelpa(avatar)
  let maniche = coloreDi({}, avatar.maniche, felpa)
  if (avatar.corpo === 'camice') {
    maniche = CAMICE
  }
  const colori = {
    pelle: coloreDi(PELLI, avatar.pelle, PELLI.rosata.colore),
    capelli: capelliColore,
    maglia: felpa,
    maniche,
    pantaloni: coloreDi({}, avatar.pantaloni, PANTALONI),
  }

  const corpo = copia(modelli[0], colori)
  const pezzi = trovaPezzi(corpo)
  pezzi.corpo = corpo
  for (const lato of ['sx', 'dx']) {
    separaManica(pezzi, 'braccio_' + lato, 'avambraccio_' + lato)
    separaManica(pezzi, 'avambraccio_' + lato, 'mano_' + lato)
  }

  const capelli = copia(modelli[1], colori)
  pezzi.aggancio_testa.add(capelli)
  if (avatar.testa !== undefined && CALZATI.includes(avatar.testa)) {
    capelli.traverse((nodo) => {
      const maglia = nodo as Mesh
      if (maglia.morphTargetInfluences !== undefined) {
        maglia.morphTargetInfluences[0] = 1
      }
    })
  }

  // i modelli degli oggetti vengono dopo corpo e capelli, nello stesso ordine
  indossati(avatar).forEach((accessorio, numero) => {
    const aggiunta = copia(modelli[numero + 2], colori)
    pezzi[AGGANCI[accessorio.posto]].add(aggiunta)
    if (accessorio.posto === 'mano') {
      aggiunta.position.set(0, -0.06, 0.012) // nel palmo
      pezzi.tazza = aggiunta
    }
    if (accessorio.id === 'mantello') {
      pezzi.mantello = aggiunta
    }
    if (accessorio.id === 'fiocco') {
      aggiunta.position.copy(VERSO_FIOCCO).multiplyScalar(RIALZO_FIOCCO[avatar.capelli ?? ''] ?? 0)
    }
  })
  misuraTesta(pezzi)
  return pezzi
}

const MANTELLO = { alto: 0.455, sotto: 0.225 } // metri sopra e sotto il bacino, come in crea_modelli.py

/** Da seduti il mantello si raccoglie sulla seduta; per terra non va mai sotto il pavimento. */
function raccogliMantello(pezzi: Pezzi, seduto: number) {
  const pavimento = pezzi.corpo.position.y + pezzi.busto.position.y - 0.03
  const sotto = Math.min(pavimento, MathUtils.lerp(MANTELLO.sotto, 0.02, seduto))
  const quanto = MathUtils.clamp((MANTELLO.alto + sotto) / (MANTELLO.alto + MANTELLO.sotto), 0.5, 1)
  pezzi.mantello.scale.y = quanto
  pezzi.mantello.position.y = MANTELLO.alto * (1 - quanto) // il collo resta dov'è
}

// ---------- Le pose della mascotte ----------
// Sid e le mascotte dei gruppi hanno braccia di un pezzo solo e fanno poche cose: a loro bastano questi angoli.

type Giuntura = 'busto' | 'testa' | 'braccio_sx' | 'braccio_dx' | 'gamba_sx' | 'gamba_dx'

// Gradi come in Blender: x negativo porta in avanti, y alza di fianco, z gira. "sx" è la sua sinistra
interface Angoli {
  x?: number
  y?: number
  z?: number
  allunga?: number // le braccia sono corte: alzandole si allungano, come nei cartoni
}

type Posa = Partial<Record<Giuntura, Angoli>>

const GIUNTURE: Giuntura[] = ['busto', 'testa', 'braccio_sx', 'braccio_dx', 'gamba_sx', 'gamba_dx']

const POSE = {
  in_piedi: { braccio_sx: { x: -6 }, braccio_dx: { x: -6 } },
  saluta: { braccio_dx: { x: -12, y: 112, allunga: 1.2 }, testa: { y: 7 } },
  spiega: {
    braccio_dx: { x: -12, y: 88, allunga: 1.15 },
    braccio_sx: { x: -48, z: -10 },
    testa: { y: 4, z: -6 },
  },
  festeggia: {
    braccio_dx: { x: -12, y: 116, allunga: 1.25 },
    braccio_sx: { x: -12, y: -116, allunga: 1.25 },
    testa: { x: -6 },
  },
} satisfies Record<string, Posa>

export type Gesto = 'saluta' | 'spiega' | 'festeggia'

// ---------- Le cose in mano ----------

export type InMano =
  | { cosa: 'foto'; immagine: string; dal_vivo: boolean }
  | { cosa: 'video'; flusso: MediaStream; dal_vivo: boolean }
  | { cosa: 'cartello'; testo: string }

// Secondi dall'inizio
const COMPARE = 0.4 // prima la mano va a prenderla
const FINE_SCOSSA = 1.5 // una foto appena scattata si scuote per asciugarla

/** Le misure per far stare un'immagine intera dentro uno spazio, senza deformarla. */
function adatta(immagine: Texture | null, larghezza: number, altezza: number): [number, number] {
  if (immagine === null) {
    return [larghezza, altezza]
  }
  const originale = immagine.image as {
    width: number
    height: number
    videoWidth?: number
    videoHeight?: number
  }
  const proporzioni = (originale.videoWidth ?? originale.width) / (originale.videoHeight ?? originale.height)
  if (proporzioni > larghezza / altezza) {
    return [larghezza, larghezza / proporzioni]
  }
  return [altezza * proporzioni, altezza]
}

export function Riquadro({
  immagine,
  larghezza,
  altezza,
}: {
  immagine: Texture | null
  larghezza: number
  altezza: number
}) {
  const [largo, alto] = adatta(immagine, larghezza, altezza)
  return (
    <mesh position={[0, 0, 0.013]} key={immagine === null ? 'spento' : 'acceso'}>
      <planeGeometry args={[largo, alto]} />
      {/* senza luci né toni: la foto deve avere i colori della foto */}
      <meshBasicMaterial
        map={immagine}
        color={immagine === null ? '#2b2f36' : '#ffffff'}
        toneMapped={false}
      />
    </mesh>
  )
}

function Polaroid({ indirizzo }: { indirizzo: string }) {
  const immagine = useImmagine(indirizzo)
  return (
    <>
      <RoundedBox args={[0.38, 0.45, 0.02]} radius={0.01} castShadow>
        <meshStandardMaterial color="#FFFDF8" roughness={0.6} />
      </RoundedBox>
      <group position={[0, 0.03, 0]}>
        <Riquadro immagine={immagine} larghezza={0.33} altezza={0.33} />
      </group>
    </>
  )
}

function Schermo({ flusso, dalVivo }: { flusso: MediaStream; dalVivo: boolean }) {
  const immagine = useVideo(flusso)
  return (
    <>
      <RoundedBox args={[0.7, 0.42, 0.022]} radius={0.01} castShadow>
        <meshStandardMaterial color="#33302E" roughness={0.4} />
      </RoundedBox>
      <Riquadro immagine={immagine} larghezza={0.65} altezza={0.37} />
      {dalVivo && (
        <mesh position={[0.32, 0.23, 0.01]}>
          <sphereGeometry args={[0.016, 16, 12]} />
          <meshBasicMaterial color="#E5484D" />
        </mesh>
      )}
    </>
  )
}

/** Scrive la frase più grande possibile su una tela con le proporzioni dello striscione. */
function disegnaScritta(testo: string): CanvasTexture {
  const tela = document.createElement('canvas')
  tela.width = 1024
  tela.height = 448
  const pennello = tela.getContext('2d')!
  pennello.fillStyle = '#FFFDF8'
  pennello.fillRect(0, 0, tela.width, tela.height)
  pennello.fillStyle = '#1B1B1F'
  pennello.textAlign = 'center'
  pennello.textBaseline = 'middle'
  const carattere = getComputedStyle(document.body).fontFamily

  let misura = 150
  let righe: string[] = []
  while (misura > 30) {
    pennello.font = '700 ' + misura + 'px ' + carattere
    righe = ['']
    let entra = true
    for (const parola of testo.split(/\s+/)) {
      const prova = (righe[righe.length - 1] + ' ' + parola).trim()
      if (pennello.measureText(prova).width <= tela.width - 80) {
        righe[righe.length - 1] = prova
      } else {
        righe.push(parola)
        entra = entra && pennello.measureText(parola).width <= tela.width - 80
      }
    }
    if (entra && righe.length * misura * 1.15 <= tela.height - 50) {
      break
    }
    misura = misura - 6
  }
  for (let i = 0; i < righe.length; i++) {
    const y = tela.height / 2 + (i - (righe.length - 1) / 2) * misura * 1.15
    pennello.fillText(righe[i], tela.width / 2, y, tela.width - 40)
  }
  const immagine = new CanvasTexture(tela)
  immagine.colorSpace = SRGBColorSpace
  return immagine
}

/** Uno striscione tra due pali: sta sopra la testa, così non copre mai il viso. */
function Striscione({ testo }: { testo: string }) {
  const immagine = useMemo(() => disegnaScritta(testo), [testo])
  useEffect(() => () => immagine.dispose(), [immagine])
  return (
    <>
      <group name="pali">
        {[-0.44, 0.44].map((x) => (
          <mesh key={x} position={[x, -0.38, 0]} castShadow>
            <cylinderGeometry args={[0.016, 0.016, 1.17, 12]} />
            <meshStandardMaterial color="#A8754A" roughness={0.7} />
          </mesh>
        ))}
      </group>
      <RoundedBox args={[0.94, 0.41, 0.022]} radius={0.01} castShadow>
        <meshStandardMaterial color="#FFFDF8" roughness={0.7} />
      </RoundedBox>
      <Riquadro immagine={immagine} larghezza={0.9} altezza={0.39} />
    </>
  )
}

// ---------- Movimento ----------

/** Porta le giunture della mascotte verso la posa, un po' a ogni fotogramma. */
function giraVerso(pezzi: Pezzi, posa: Posa, secondi: number, calma: boolean) {
  const rapidita = calma ? 1000 : 11
  for (const nome of GIUNTURE) {
    const nodo = pezzi[nome]
    if (nodo === undefined) {
      continue // non tutte le mascotte dei gruppi hanno braccia e gambe
    }
    const angoli: Angoli = posa[nome] ?? {}
    const giri = nodo.rotation
    giri.x = MathUtils.damp(giri.x, MathUtils.degToRad(angoli.x ?? 0), rapidita, secondi)
    giri.y = MathUtils.damp(giri.y, MathUtils.degToRad(angoli.z ?? 0), rapidita, secondi)
    giri.z = MathUtils.damp(giri.z, MathUtils.degToRad(-(angoli.y ?? 0)), rapidita, secondi)
    if (nome === 'braccio_sx' || nome === 'braccio_dx') {
      nodo.scale.y = MathUtils.damp(nodo.scale.y, angoli.allunga ?? 1, rapidita, secondi)
      pezzi[nome.replace('braccio', 'mano')].scale.y = 1 / nodo.scale.y // la mano resta della sua misura
    }
  }
}

function muoviBocca(pezzi: Pezzi, apertura: number) {
  const aperta = apertura > 0.08
  pezzi.bocca_chiusa.visible = !aperta
  pezzi.bocca_aperta.visible = aperta
  pezzi.bocca_aperta.scale.set(0.75 + 0.25 * apertura, Math.max(0.15, apertura), 1)
}

/** Quello che si muove sempre: ciglia, respiro, testa e sopracciglia che accompagnano la voce, salti di festa. */
function vivi(pezzi: Pezzi, tempo: number, respiro: number, voce: number, salta: boolean) {
  const momento = (tempo + Math.sin(tempo * 0.37) * 0.8) % 4.3 // le ciglia si chiudono ogni quattro secondi circa
  pezzi.occhi.scale.y = momento < 0.13 ? 0.1 : 1
  pezzi.busto.scale.y = 1 + respiro
  pezzi.testa.position.y = pezzi.testa.userData.altezza + voce * 0.012
  if (pezzi.sopracciglia !== undefined) {
    pezzi.sopracciglia.position.y = pezzi.sopracciglia.userData.altezza + voce * 0.014
  }
  pezzi.corpo.position.y = salta ? Math.abs(Math.sin(tempo * 6)) * 0.09 : 0
}

/** Chi non deve muoversi resta in piedi con gli occhi aperti, anche se stava saltando un attimo prima. */
function fermati(pezzi: Pezzi) {
  vivi(pezzi, 1, 0, 0, false)
}

function chiudiOcchi(pezzi: Pezzi) {
  pezzi.occhi.scale.y = 0.1
}

/** La stessa posa con una giuntura girata di qualche grado in più. */
function dondola(posa: Posa, nome: Giuntura, gradi: number): Posa {
  const angoli = posa[nome] ?? {}
  return { ...posa, [nome]: { ...angoli, y: (angoli.y ?? 0) + gradi } }
}

// ---------- I gesti ----------
// Quello che si chiede da fuori: vince sulle animazioni di attesa. Le misure sono spiegate in animazioni.ts.

const GESTI: Record<Gesto, Partial<Figura>> = {
  saluta: { mano_dx: [0.54, 0.94, 0.2], testa: [0, 8, 0], viso: 'felice' },
  spiega: { mano_dx: [0.62, 0.56, 0.16], mano_sx: [0.24, 0.26, 0.32], testa: [0, 4, -8] },
  festeggia: { mano_dx: [0.48, 1.04, 0.14], mano_sx: [0.48, 1.04, 0.14], testa: [-6, 0, 0], viso: 'felice' },
}

// con la canna da pesca, che la disegna Lago3D.tsx
const CON_LA_CANNA: Record<'tiene' | 'tira' | 'ammira', Partial<Figura>> = {
  tiene: { mano_dx: [0.15, 0.4, 0.34], mano_sx: [0.15, 0.4, 0.34] },
  tira: {
    mano_dx: [0.15, 0.44, 0.34],
    mano_sx: [0.15, 0.44, 0.34],
    busto: [10, 0, 0],
    testa: [-5, 0, 0],
    viso: 'strizzato',
  },
  ammira: { mano_dx: [0.45, 0.32, 0.24], mano_sx: [0.45, 0.32, 0.24], testa: [-20, 0, 0], viso: 'sorpreso' },
}

const TIENE_DAVANTI: Partial<Figura> = { mano_dx: [0.16, 0.4, 0.36], mano_sx: [0.16, 0.4, 0.36] }
const SI_CHINA: Partial<Figura> = {
  mano_dx: [0.24, 0.18, 0.28],
  mano_sx: [0.24, 0.18, 0.28],
  busto: [18, 0, 0],
}
const CERCA_DIETRO: Partial<Figura> = { mano_dx: [0.35, 0.18, -0.21], testa: [6, 0, 16], busto: [0, 0, 8] }
const SCUOTE: Partial<Figura> = { mano_dx: [0.27, 0.49, 0.36], testa: [4, 0, 8] }
const CARTELLO_SU: Partial<Figura> = { mano_dx: [0.46, 0.66, 0.13], mano_sx: [0.46, 0.66, 0.13] }
const CARTELLO_GIU: Partial<Figura> = { mano_dx: [0.36, 0.2, 0.4], mano_sx: [0.36, 0.2, 0.4] }
const MANO_ALZATA: Partial<Figura> = {
  mano_dx: [0.5, 1.22, 0.12],
  busto: [0, 6, 0],
  testa: [0, 5, 0],
  schiaccia: 1.05,
  viso: 'curioso',
}

function con(figura: Figura, parti: Partial<Figura>, quanto = 1): Figura {
  return mescola(figura, { ...figura, ...parti }, quanto)
}

/** Chi mostra qualcosa muove poco il busto: una scritta che dondola non si legge. */
function tieniFermoIlBusto(figura: Figura): Figura {
  return con(figura, { busto: [0, 0, 0], schiaccia: 1, corpo: [0, 0, 0] }, 0.75)
}

/** Le mani con quello che si mostra. `da` sono i secondi da quando l'ha tirato fuori, `su` quanto è alzato. */
function mostra(figura: Figura, inMano: InMano, da: number, su: number): Figura {
  if (inMano.cosa === 'foto') {
    if (da < COMPARE) return con(figura, CERCA_DIETRO) // la polaroid era dietro la schiena
    if (inMano.dal_vivo && da < FINE_SCOSSA) return con(figura, SCUOTE)
    return con(figura, TIENE_DAVANTI)
  }
  if (da < COMPARE) return con(figura, SI_CHINA) // schermo e cartello li tira su da terra
  if (inMano.cosa === 'video') return con(figura, TIENE_DAVANTI)
  return con(con(figura, CARTELLO_GIU), CARTELLO_SU, su)
}

// ---------- Guardare ----------

const GIRO_TESTA = 62 // gradi: oltre, ci si dovrebbe voltare tutti

/** Gira la testa, e un po' il busto, verso un punto del mondo. */
function guardaVerso(figura: Figura, radice: Object3D, punto: Vector3, quanto: number): Figura {
  const qui = radice.worldToLocal(punto.clone())
  qui.y -= 1.14 // l'altezza della testa di chi è in piedi: seduti la differenza è poca
  const lontano = Math.max(0.3, Math.hypot(qui.x, qui.z))
  const giro = MathUtils.clamp(MathUtils.radToDeg(Math.atan2(qui.x, qui.z)), -GIRO_TESTA, GIRO_TESTA)
  const inBasso = MathUtils.clamp(MathUtils.radToDeg(-Math.atan2(qui.y, lontano)), -22, 26)
  const girato: Partial<Figura> = {
    testa: [inBasso, figura.testa[1], giro * 0.72],
    busto: [figura.busto[0], figura.busto[1], giro * 0.28],
    sguardo: [MathUtils.clamp(giro / 40, -1, 1), 0],
  }
  return con(figura, girato, quanto)
}

// ---------- L'avatar ----------

const RAPIDITA = 15 // quanto in fretta si passa da una posa all'altra
const ALZARE = 0.42 // secondi: il cartello, o la mano, da giù a su
const PIU_VELOCE = 4 // metri al secondo: oltre, non ha camminato, è stato messo lì

export interface ProprietaAvatar {
  avatar: Avatar
  seduto?: boolean // cambiandolo si siede o si alza da solo
  seduta?: number // metri da terra a dove ci si siede
  dietro?: number // metri: quanto la seduta sta dietro ai piedi di chi è in piedi
  dorme?: boolean
  mano?: boolean // mano alzata
  gesto?: Gesto | null
  inMano?: InMano | null
  posa?: 'tiene' | 'tira' | 'ammira' // con la canna da pesca
  volume?: () => number // quanto forte parla adesso, da 0 a 1
  guarda?: () => Vector3 | null // un punto del mondo da guardare; senza, guarda da solo chi parla
  attesa?: NomeAttesa | null // null le spegne, un nome ne ripete una sola; di solito non si mette
  calma?: boolean // fermo e nella posa più semplice: serve per le foto
}

/** Quello che un avatar si ricorda da un fotogramma all'altro. */
interface Memoria {
  figura: Figura
  faccia: typeof FACCIA_FERMA
  inizio: number | null // quando ha cominciato a tirare fuori quello che ha in mano
  alzata: number // la mano, da 0 a 1
  su: number // il cartello, da 0 a 1
  apertura: number // della bocca
  dove: Vector3 | null
  verso: number // da che parte era girato, in radianti
  fase: number // del passo
  quanto: number // cammina: da 0 a 1
  attento: number // da 0 a 1: quanto è girato verso chi parla
  cambiaAttenzione: number // a che ora smette, o ricomincia, di guardarlo
  guardaChiParla: boolean
}

function nuovaMemoria(figura: Figura): Memoria {
  return {
    figura,
    faccia: { ...FACCIA_FERMA, sopracciglia: [0, 0, 0] },
    inizio: null,
    alzata: 0,
    su: 1,
    apertura: 0,
    dove: null,
    verso: 0,
    fase: 0,
    quanto: 0,
    attento: 0,
    cambiaAttenzione: 0,
    guardaChiParla: false,
  }
}

/** Misura quanto si è spostato chi lo contiene: chi cammina non deve dirlo a nessuno. */
function senteIPassi(memoria: Memoria, radice: Object3D, secondi: number) {
  const dove = radice.getWorldPosition(new Vector3())
  const verso = Math.atan2(radice.matrixWorld.elements[8], radice.matrixWorld.elements[10])
  if (memoria.dove === null || secondi === 0) {
    memoria.dove = dove
    memoria.verso = verso
    return
  }
  const metri = Math.hypot(dove.x - memoria.dove.x, dove.z - memoria.dove.z)
  let giro = Math.abs(verso - memoria.verso)
  if (giro > Math.PI) {
    giro = 2 * Math.PI - giro
  }
  memoria.dove = dove
  memoria.verso = verso
  const velocita = metri / secondi
  let quanto = 0
  if (velocita < PIU_VELOCE) {
    quanto = Math.min(1, velocita / 0.6 + (giro / secondi) * 0.3)
    memoria.fase += (metri / PASSO) * Math.PI + giro * 2.4
  }
  if (quanto < 0.04) {
    quanto = 0
  }
  memoria.quanto = MathUtils.damp(memoria.quanto, quanto, 10, secondi)
}

/** Cartello e mano si danno il cambio: prima scende uno, poi sale l'altra. */
function alzaOAbbassa(memoria: Memoria, mano: boolean, cartello: boolean, secondi: number, fermo: boolean) {
  const manoSu = mano && (!cartello || memoria.su < 0.15)
  const cartelloSu = !mano && memoria.alzata < 0.3
  const passo = fermo ? 1 : secondi / ALZARE
  memoria.alzata = MathUtils.clamp(memoria.alzata + (manoSu || (fermo && mano) ? passo : -passo), 0, 1)
  memoria.su = MathUtils.clamp(memoria.su + (cartelloSu || (fermo && !mano) ? passo : -passo), 0, 1)
}

/** Ogni tanto si gira verso chi sta parlando, poi torna a quello che faceva. */
function ascolta(memoria: Memoria, persona: Persona, ora: number, secondi: number): Vector3 | null {
  const altra = chiParla(persona)
  if (ora > memoria.cambiaAttenzione) {
    memoria.guardaChiParla = !memoria.guardaChiParla
    const durata = memoria.guardaChiParla ? 3 : 1.6
    memoria.cambiaAttenzione = ora + durata * (0.7 + Math.random())
  }
  const attento = altra !== null && memoria.guardaChiParla
  memoria.attento = MathUtils.damp(memoria.attento, attento ? 1 : 0, 6, secondi)
  if (altra === null) {
    return null
  }
  return new Vector3(altra.testa[0], altra.testa[1], altra.testa[2])
}

export function Avatar3D(props: ProprietaAvatar) {
  const { avatar, seduto, mano, gesto, inMano, volume, calma } = props
  const modelli = useGLTF(modelliDi(avatar), false)
  const descrizione = JSON.stringify(avatar)
  const pezzi = useMemo(() => {
    const scene = []
    for (const modello of modelli) {
      scene.push(modello.scene)
    }
    return monta(scene, JSON.parse(descrizione))
  }, [modelli, descrizione])

  const perFoto = calma === true
  const fermo = useCalma() || perFoto
  const [anticipo] = useState(() => Math.random() * 10) // così non respirano tutti insieme
  const [persona] = useState(() => nuovaPersona(seduto === true, props.dorme === true))
  const memoria = useRef<Memoria>(nuovaMemoria(persona.dorme ? ADDORMENTATO : persona.adesso))
  const radice = useRef<Group>(null)
  const tenuto = useRef<Group>(null)

  useEffect(() => {
    if (perFoto) {
      return
    }
    entra(persona)
    return () => esce(persona)
  }, [persona, perFoto])

  let chiave = 'niente' // cambia quando cambia la cosa in mano: l'animazione riparte
  if (inMano?.cosa === 'foto') {
    chiave = inMano.immagine
  } else if (inMano?.cosa === 'video') {
    chiave = inMano.flusso.id
  } else if (inMano?.cosa === 'cartello') {
    chiave = inMano.testo
  }
  useEffect(() => {
    memoria.current.inizio = null
  }, [chiave])

  useFrame(({ clock }, passati) => {
    const ricorda = memoria.current
    const secondi = Math.min(passati, 0.1) // dopo una pausa della scheda si riparte senza scatti
    const ora = clock.elapsedTime
    const tempo = ora + anticipo

    let da = 0
    if (inMano) {
      if (ricorda.inizio === null) {
        ricorda.inizio = ora
        ricorda.su = 0 // un cartello nuovo parte da terra
      }
      da = fermo ? 100 : ora - ricorda.inizio // fermo: subito alla fine
    }

    // la bocca si apre in fretta e si chiude piano: segue la voce senza tremare
    const voce = volume === undefined ? 0 : Math.min(1, volume() * 2.2)
    ricorda.apertura = MathUtils.damp(ricorda.apertura, voce, voce > ricorda.apertura ? 30 : 12, secondi)
    persona.voce = ricorda.apertura
    if (persona.voce > 0.1) {
      persona.parlatoA = ora
    }
    persona.occhiali = avatar.viso !== undefined
    persona.postoDavanti = (props.dietro ?? 0) > 0.2

    senteIPassi(ricorda, radice.current!, secondi)
    if (inMano?.cosa !== 'cartello' || da >= COMPARE) {
      alzaOAbbassa(ricorda, mano === true, inMano?.cosa === 'cartello', secondi, fermo)
    }

    // la figura: ogni riga vince sulle precedenti
    const maniOccupate = Boolean(inMano) || Boolean(props.posa) || mano === true
    let figura: Figura
    if (perFoto) {
      figura = seduto ? SEDUTO : IN_PIEDI
    } else if (fermo) {
      persona.seduto = seduto === true
      persona.fa = null
      figura = (seduto ? FERME.seduti : FERME.in_piedi)[persona.ferma]
      if (props.dorme) figura = ADDORMENTATO
    } else {
      const cammina = ricorda.quanto > 0.05
      figura = cosaFa(
        persona,
        {
          seduto: seduto === true,
          dorme: props.dorme === true,
          occupato: cammina || Boolean(gesto) || Boolean(props.posa) || mano === true,
          maniOccupate,
          attesa: props.attesa,
        },
        ora,
      )
      if (cammina && !persona.seduto) {
        figura = mescola(figura, camminando(ricorda.fase, ricorda.quanto), Math.min(1, ricorda.quanto * 2))
      }
    }
    if (pezzi.tazza !== undefined && persona.fa === null && !persona.dorme) {
      figura = con(figura, { mano_sx: [0.24, 0.3, 0.34] }) // la tazza davanti a sé
    }
    if (props.posa) figura = con(figura, CON_LA_CANNA[props.posa])
    if (gesto) figura = con(figura, GESTI[gesto])
    if (inMano) figura = mostra(tieniFermoIlBusto(figura), inMano, da, MathUtils.smoothstep(ricorda.su, 0, 1))
    if (maniOccupate || gesto) figura = con(figura, { cose: [] })
    if (!fermo && !props.dorme) {
      if (gesto === 'saluta') figura.mano_dx[0] += Math.sin(tempo * 11) * 0.12
      if (gesto === 'festeggia') figura.corpo[1] += Math.abs(Math.sin(tempo * 6)) * 0.09
      const diSuo = props.guarda?.()
      const altra = ascolta(ricorda, persona, ora, secondi)
      if (diSuo) {
        figura = guardaVerso(figura, radice.current!, diSuo, 1)
      } else if (altra !== null) {
        figura = guardaVerso(figura, radice.current!, altra, ricorda.attento)
      }
    }
    if (ricorda.alzata > 0) {
      figura = con(figura, MANO_ALZATA, MathUtils.smoothstep(ricorda.alzata, 0, 1))
      if (!fermo) figura.mano_dx[0] += Math.sin(tempo * 5) * 0.03 * ricorda.alzata
    }

    if (fermo) {
      ricorda.figura = figura
    } else {
      ricorda.figura = avvicina(ricorda.figura, figura, RAPIDITA, secondi)
    }
    persona.adesso = ricorda.figura
    ricorda.figura.giro = figura.giro === 0 ? 0 : ricorda.figura.giro

    const profondo = persona.dorme ? 0.028 : 0.008
    const momento = (tempo + Math.sin(tempo * 0.37) * 0.8) % 4.3 // le ciglia si chiudono ogni quattro secondi circa
    const vita = {
      respiro: fermo ? 0 : Math.sin(tempo * (persona.dorme ? 1.3 : 1.9)) * profondo,
      battito: !fermo && momento < 0.13,
      voce: ricorda.apertura,
      quota: fermo ? 1 : 1 - Math.exp(-18 * secondi),
    }
    // chi si è addormentato in piedi si è seduto per terra, non su una sedia
    const alta = persona.perTerra ? 0 : (props.seduta ?? SEDUTA_NORMALE)
    const lontana = persona.perTerra ? 0 : (props.dietro ?? 0)
    posaPersona(pezzi, ricorda.figura, ricorda.faccia, vita, alta, lontana)
    if (pezzi.mantello !== undefined) {
      raccogliMantello(pezzi, ricorda.figura.seduto)
    }

    if (pezzi.tazza !== undefined) {
      pezzi.tazza.quaternion.copy(dritto(pezzi, 'sx')) // il braccio si muove, la tazza no: il caffè non cade
      pezzi.tazza.visible = !inMano && !props.posa // per tenere un cartello servono due mani
    }
    if (inMano && tenuto.current !== null) {
      sistemaOggetto(tenuto.current, inMano, da, MathUtils.smoothstep(ricorda.su, 0, 1))
    }
    const testa = pezzi.occhi.getWorldPosition(new Vector3())
    persona.testa = [testa.x, testa.y, testa.z]
  })

  return (
    <group ref={radice}>
      <primitive object={pezzi.corpo} dispose={null} />
      {!perFoto && (
        <Suspense fallback={null}>
          <Cose pezzi={pezzi} persona={persona} />
        </Suspense>
      )}
      {inMano &&
        createPortal(
          <group ref={tenuto} scale={0} key={chiave}>
            {inMano.cosa === 'foto' && <Polaroid indirizzo={inMano.immagine} />}
            {inMano.cosa === 'video' && <Schermo flusso={inMano.flusso} dalVivo={inMano.dal_vivo} />}
            {inMano.cosa === 'cartello' && <Striscione testo={inMano.testo} />}
          </group>,
          pezzi.busto,
        )}
    </group>
  )
}

/**
 * Dove sta, e quanto è grande, la cosa in mano. Le posizioni partono dalle anche; z è verso chi guarda.
 * `su` vale per il cartello: 1 sopra la testa, 0 davanti alle gambe, con la faccia libera e la scritta leggibile.
 */
function sistemaOggetto(oggetto: Group, inMano: InMano, da: number, su: number) {
  const quota = salta((da - COMPARE) / 0.35)
  oggetto.visible = da >= COMPARE
  oggetto.rotation.set(MathUtils.degToRad(-8), 0, 0)

  if (inMano.cosa === 'foto') {
    oggetto.scale.setScalar(quota)
    oggetto.position.set(0, 0.33, 0.44)
    if (inMano.dal_vivo && da < FINE_SCOSSA + 0.3) {
      // finché si asciuga sta in una mano sola, poi scivola al centro
      const verso = MathUtils.smoothstep(da, FINE_SCOSSA, FINE_SCOSSA + 0.3)
      oggetto.position.x = -0.24 * (1 - verso)
      oggetto.position.y = 0.42 - 0.09 * verso
      oggetto.rotation.z = Math.sin(da * 24) * 0.22 * (1 - verso)
    }
  } else if (inMano.cosa === 'video') {
    oggetto.position.set(0, 0.29, 0.45)
    if (inMano.dal_vivo) {
      oggetto.scale.set(quota, Math.max(0.02, salta((da - COMPARE - 0.2) / 0.35)), quota) // una riga che si apre
    } else {
      oggetto.scale.set(Math.max(0.02, quota), 1, 1) // si srotola di lato
    }
  } else {
    // scendendo passa davanti alla faccia, non dentro: prima viene avanti, poi giù
    const avanti = MathUtils.smoothstep(1 - su, 0, 0.35)
    oggetto.scale.setScalar(quota)
    oggetto.rotation.x = MathUtils.degToRad(-14 * (1 - su))
    oggetto.position.set(0, 0.12 + 1.4 * su, 0.12 + 0.38 * avanti)
    const pali = oggetto.getObjectByName('pali')!
    pali.scale.y = 0.3 + 0.7 * su // abbassandolo i pali rientrano, come un ombrello
  }
}

/** Carica i modelli di un avatar senza disegnarlo, e avvisa quando ci sono. Va dentro Suspense. */
export function PreparaAvatar({ avatar, pronto }: { avatar: Avatar; pronto: () => void }) {
  useGLTF(modelliDi(avatar), false)
  useEffect(() => {
    pronto()
  }, [pronto])
  return null
}

// ---------- La mascotte ----------

function modelloMascotte(livello: number): string {
  if (livello === 0) return indirizzoModello('mascotte_assonnato')
  if (livello <= 3) return indirizzoModello('mascotte_allegro')
  return indirizzoModello('mascotte_sgargiante')
}

interface ProprietaMascotte {
  livello: number // da 0 a 5, da GET /progressi
  gesto?: Gesto | null
  calma?: boolean
}

function usePezzi(indirizzo: string): Pezzi {
  const { scene } = useGLTF(indirizzo, false)
  return useMemo(() => {
    const corpo = copia(scene, {})
    return { ...trovaPezzi(corpo), corpo } as Pezzi
  }, [scene])
}

export function Mascotte3D({ livello, gesto, calma }: ProprietaMascotte) {
  const pezzi = usePezzi(modelloMascotte(livello))
  const fermo = useCalma() || calma === true
  const dorme = livello === 0

  useFrame(({ clock }, passati) => {
    const secondi = Math.min(passati, 0.1)
    const tempo = clock.elapsedTime
    let posa: Posa = POSE.in_piedi
    if (dorme) {
      posa = {
        gamba_sx: { x: -86, z: 16 },
        gamba_dx: { x: -86, z: -16 },
        braccio_sx: { x: -46, z: -30 },
        braccio_dx: { x: -46, z: 30 },
        testa: { x: 8, y: 9 },
      }
    } else if (gesto) {
      posa = { ...posa, ...POSE[gesto] }
    }
    if (!fermo && !dorme) {
      // più la streak è alta, più è vivace
      const quanto = 1.5 + livello * 0.7
      posa = dondola(posa, 'busto', Math.sin(tempo * 2.2) * quanto)
      posa = dondola(posa, 'testa', Math.sin(tempo * 2.2 + 0.8) * quanto * 1.6)
    }
    giraVerso(pezzi, posa, secondi, fermo)
    muoviBocca(pezzi, !dorme && (livello > 3 || gesto) ? 0.7 : 0)
    if (pezzi.fiamma !== undefined) {
      // due onde che non vanno mai a tempo: guizza, non dondola
      const quanto = fermo ? 0 : 1
      pezzi.fiamma.rotation.z = (Math.sin(tempo * 3.1) * 0.05 + Math.sin(tempo * 5.3) * 0.03) * quanto
      pezzi.fiamma.scale.y = 1 + Math.sin(tempo * 6.7) * 0.04 * quanto
    }
    if (fermo) {
      fermati(pezzi)
    } else {
      const respiro = dorme ? Math.sin(tempo * 1.1) * 0.02 : Math.sin(tempo * 1.9) * 0.008
      vivi(pezzi, tempo, respiro, 0, gesto === 'festeggia')
    }
  })

  return (
    <>
      <primitive object={pezzi.corpo} dispose={null} />
      {dorme && (
        <mesh position={[0, 0.09, 0]} scale={[0.36, 0.09, 0.33]} castShadow receiveShadow>
          <sphereGeometry args={[1, 40, 24]} />
          <meshStandardMaterial color="#EBDCC2" roughness={0.8} />
        </mesh>
      )}
    </>
  )
}

interface ProprietaMascotteGruppo {
  quale: string // id in mascotte_gruppi.json
  livello?: number // l'umore, da 0 a 5: a 0 dorme, dal 4 in su festeggia
  gesto?: Gesto | null
  calma?: boolean
}

/** I due tentacoli alti del polpo: su quando è sveglio, giù quando dorme, a grandi onde quando è contento. */
function ondeggia(pezzi: Pezzi, tempo: number, dorme: boolean, contento: boolean) {
  let giu = 0
  let largo = 0.1
  let svelto = 1.8
  if (dorme) {
    giu = 0.75
    largo = 0.02
  } else if (contento) {
    largo = 0.28
    svelto = 5
  }
  const onda = Math.sin(tempo * svelto) * largo
  pezzi.tentacolo_sx.rotation.z = -giu + onda
  pezzi.tentacolo_dx.rotation.z = giu + onda
}

/** La mascotte scelta da un gruppo: stessi nomi dei pezzi di Sid, quindi stesse pose. */
export function MascotteGruppo3D({ quale, livello, gesto, calma }: ProprietaMascotteGruppo) {
  const pezzi = usePezzi(indirizzoModello('gruppo_' + quale))
  const fermo = useCalma() || calma === true
  const dorme = livello === 0

  useFrame(({ clock }, passati) => {
    const tempo = clock.elapsedTime
    let posa: Posa = POSE.in_piedi
    if (dorme) {
      posa = { ...posa, testa: { x: 10, y: 8 } }
    } else if (gesto) {
      posa = { ...posa, ...POSE[gesto] }
    } else if (livello !== undefined && livello >= 4) {
      posa = { ...posa, ...POSE.festeggia }
    }
    if (!fermo) {
      posa = dondola(posa, 'busto', Math.sin(tempo * 2) * 1.6)
      posa = dondola(posa, 'testa', Math.sin(tempo * 2 + 0.8) * 3)
    }
    giraVerso(pezzi, posa, Math.min(passati, 0.1), fermo)
    muoviBocca(pezzi, gesto ? 0.7 : 0)
    if (fermo) {
      fermati(pezzi)
    } else {
      vivi(pezzi, tempo, Math.sin(tempo * 1.9) * 0.008, 0, gesto === 'festeggia')
    }
    if (dorme) {
      chiudiOcchi(pezzi)
    }
    if (pezzi.tentacolo_sx !== undefined) {
      const contento = Boolean(gesto) || (livello !== undefined && livello >= 4)
      ondeggia(pezzi, fermo ? 0 : tempo, dorme, contento)
    }
    if (quale === 'fantasmino' && !fermo) {
      pezzi.corpo.position.y += Math.sin(tempo * 1.4) * 0.03 // vola: non tocca mai terra
    }
  })

  return <primitive object={pezzi.corpo} dispose={null} />
}

useGLTF.preload(indirizzoModello('avatar_base'), false)

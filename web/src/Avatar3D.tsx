// Gli avatar e la mascotte in 3D: caricano i pezzi, li colorano, li montano e li animano.
// I modelli li crea modelli3d/crea_modelli.py: nomi dei nodi, dei materiali e angoli delle pose sono gli stessi.
import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal, useFrame } from '@react-three/fiber'
import { RoundedBox, useGLTF } from '@react-three/drei'
import { CanvasTexture, MathUtils, SRGBColorSpace, TextureLoader, VideoTexture } from 'three'
import type { Group, Mesh, MeshStandardMaterial, Object3D, Texture } from 'three'
import type { Avatar } from './api.ts'
import { CAPELLI, COLORI_CAPELLI, PELLI } from './aspetto.ts'

// ---------- Colori ----------

// Gli oggetti del catalogo che hanno già il modello; gli altri per ora non si vedono addosso
const ACCESSORI_PRONTI = ['berretto', 'cappello_da_laurea', 'cappello_da_mago', 'occhiali_tondi']

const FELPA = '#4F7390' // se il profilo non ha un colore
const PANTALONI = '#3F5573'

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

type Pezzi = Record<string, Object3D>

function indirizzoModello(nome: string): string {
  return '/modelli/' + nome + '.glb'
}

/** I nomi dei file che servono per vestire questo avatar: il corpo per primo, poi i capelli, poi gli accessori. */
function modelliDi(avatar: Avatar): string[] {
  let capelli = 'corti'
  if (avatar.capelli !== undefined && CAPELLI[avatar.capelli] !== undefined) {
    capelli = avatar.capelli
  }
  const indirizzi = [indirizzoModello('avatar_base'), indirizzoModello('capelli_' + capelli)]
  for (const accessorio of [avatar.testa, avatar.viso]) {
    if (accessorio !== undefined && ACCESSORI_PRONTI.includes(accessorio)) {
      indirizzi.push(indirizzoModello(accessorio))
    }
  }
  return indirizzi
}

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
    // Blender e three.js hanno gli assi in ordine diverso: così gli angoli delle pose valgono uguali
    nodo.rotation.order = 'YZX'
  })
  return pezzi
}

function monta(modelli: Object3D[], avatar: Avatar): Pezzi {
  let capelliColore = coloreDi(COLORI_CAPELLI, avatar.colore_capelli, COLORI_CAPELLI.castano.colore)
  if (avatar.capelli === 'velo' && avatar.colore_capelli === undefined) {
    capelliColore = '#C78C84'
  }
  const felpa = coloreDi({}, avatar.corpo, FELPA)
  const colori = {
    pelle: coloreDi(PELLI, avatar.pelle, PELLI.rosata.colore),
    capelli: capelliColore,
    maglia: felpa,
    maniche: coloreDi({}, avatar.maniche, felpa),
    pantaloni: coloreDi({}, avatar.pantaloni, PANTALONI),
  }

  const corpo = copia(modelli[0], colori)
  const pezzi = trovaPezzi(corpo)
  pezzi.corpo = corpo
  for (const modello of modelli.slice(1)) {
    const aggiunta = copia(modello, colori)
    pezzi.aggancio_testa.add(aggiunta)
    aggiunta.traverse((nodo) => {
      const maglia = nodo as Mesh
      if (maglia.morphTargetInfluences !== undefined && avatar.testa !== undefined) {
        maglia.morphTargetInfluences[0] = 1 // con un cappello i capelli si schiacciano
      }
    })
  }
  return pezzi
}

// ---------- Pose ----------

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
  seduto: {
    gamba_sx: { x: -84, z: 4 },
    gamba_dx: { x: -84, z: -4 },
    braccio_sx: { x: -52, z: -14 },
    braccio_dx: { x: -52, z: 14 },
  },
  mano_alzata: { braccio_dx: { x: -12, y: 122, allunga: 1.4 }, testa: { y: 4 } },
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
  tiene: { braccio_dx: { x: -82, z: 24 }, braccio_sx: { x: -82, z: -24 } }, // con due mani, davanti a sé
  cerca: { braccio_dx: { x: 48, y: 14 }, testa: { x: 6, z: 16 }, busto: { z: 8 } }, // una mano dietro la schiena
  si_china: { braccio_dx: { x: -40, z: 10 }, braccio_sx: { x: -40, z: -10 }, busto: { x: -13 } },
  scuote: { braccio_dx: { x: -98, z: 4, allunga: 1.1 }, testa: { x: 4, z: 8 } },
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

/** Da 0 a 1 passando un po' oltre: le cose sembrano saltare fuori. */
function salta(quota: number): number {
  const t = Math.min(Math.max(quota, 0), 1) - 1
  return 1 + 2.7 * t * t * t + 1.7 * t * t
}

function useImmagine(indirizzo: string): Texture | null {
  const [immagine, setImmagine] = useState<Texture | null>(null)
  useEffect(() => {
    let attuale = true
    const nuova = new TextureLoader().load(indirizzo, () => {
      nuova.colorSpace = SRGBColorSpace
      if (attuale) {
        setImmagine(nuova)
      }
    })
    return () => {
      attuale = false
      nuova.dispose()
    }
  }, [indirizzo])
  return immagine
}

function useVideo(flusso: MediaStream): VideoTexture | null {
  const [immagine, setImmagine] = useState<VideoTexture | null>(null)
  useEffect(() => {
    const video = document.createElement('video')
    video.srcObject = flusso
    video.muted = true
    video.playsInline = true
    const nuova = new VideoTexture(video)
    nuova.colorSpace = SRGBColorSpace
    video.onloadeddata = () => setImmagine(nuova)
    video.play().catch(() => {
      // il video si è già fermato: resta lo schermo spento
    })
    return () => {
      video.srcObject = null
      nuova.dispose()
    }
  }, [flusso])
  return immagine
}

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

function Riquadro({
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
      {[-0.44, 0.44].map((x) => (
        <mesh key={x} position={[x, -0.38, 0]} castShadow>
          <cylinderGeometry args={[0.016, 0.016, 1.17, 12]} />
          <meshStandardMaterial color="#A8754A" roughness={0.7} />
        </mesh>
      ))}
      <RoundedBox args={[0.94, 0.41, 0.022]} radius={0.01} castShadow>
        <meshStandardMaterial color="#FFFDF8" roughness={0.7} />
      </RoundedBox>
      <Riquadro immagine={immagine} larghezza={0.9} altezza={0.39} />
    </>
  )
}

// ---------- Movimento ----------

/** true se la persona ha chiesto meno animazioni, nel sistema o nelle nostre impostazioni. */
function vuoleCalma(calma: boolean | undefined): boolean {
  return calma === true || window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

/** Porta le giunture verso la posa, un po' a ogni fotogramma. */
function avvicina(pezzi: Pezzi, posa: Posa, secondi: number, calma: boolean) {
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

/** La stessa posa con una giuntura girata di qualche grado in più. */
function dondola(posa: Posa, nome: Giuntura, gradi: number): Posa {
  const angoli = posa[nome] ?? {}
  return { ...posa, [nome]: { ...angoli, y: (angoli.y ?? 0) + gradi } }
}

// ---------- L'avatar ----------

interface ProprietaAvatar {
  avatar: Avatar
  seduto?: boolean
  mano?: boolean // mano alzata
  gesto?: Gesto | null
  inMano?: InMano | null
  volume?: () => number // quanto forte parla adesso, da 0 a 1
  calma?: boolean // meno animazioni
}

export function Avatar3D({ avatar, seduto, mano, gesto, inMano, volume, calma }: ProprietaAvatar) {
  const modelli = useGLTF(modelliDi(avatar), false)
  const descrizione = JSON.stringify(avatar)
  const pezzi = useMemo(() => {
    const scene = []
    for (const modello of modelli) {
      scene.push(modello.scene)
    }
    return monta(scene, JSON.parse(descrizione))
  }, [modelli, descrizione])

  const [fermo] = useState(() => vuoleCalma(calma))
  const [anticipo] = useState(() => Math.random() * 10) // così non respirano tutti insieme
  const tenuto = useRef<Group>(null)
  const inizio = useRef<number | null>(null) // quando ha cominciato a tirare fuori quello che ha in mano
  const apertura = useRef(0)

  let chiave = 'niente' // cambia quando cambia la cosa in mano: l'animazione riparte
  if (inMano?.cosa === 'foto') {
    chiave = inMano.immagine
  } else if (inMano?.cosa === 'video') {
    chiave = inMano.flusso.id
  } else if (inMano?.cosa === 'cartello') {
    chiave = inMano.testo
  }
  useEffect(() => {
    inizio.current = null
  }, [chiave])

  useFrame(({ clock }, passati) => {
    const secondi = Math.min(passati, 0.1) // dopo una pausa della scheda si riparte senza scatti
    const tempo = clock.elapsedTime + anticipo

    let da = 0
    if (inMano) {
      if (inizio.current === null) {
        inizio.current = clock.elapsedTime
      }
      da = clock.elapsedTime - inizio.current
      if (fermo) {
        da = 100 // subito alla fine
      }
    }

    // la posa: ogni riga vince sulle precedenti
    let posa: Posa = POSE.in_piedi
    if (seduto) posa = { ...posa, ...POSE.seduto }
    if (gesto) posa = { ...posa, ...POSE[gesto] }
    if (inMano) posa = { ...posa, ...posaPerMostrare(inMano, da) }
    if (mano) posa = { ...posa, ...POSE.mano_alzata }
    if (!fermo) {
      posa = dondola(posa, 'testa', Math.sin(tempo * 0.7) * 1.6)
      if (gesto === 'saluta') {
        posa = dondola(posa, 'braccio_dx', Math.sin(tempo * 11) * 16)
      }
    }
    avvicina(pezzi, posa, secondi, fermo)

    // la bocca si apre in fretta e si chiude piano: segue la voce senza tremare
    const voce = volume === undefined ? 0 : Math.min(1, volume() * 2.2)
    apertura.current = MathUtils.damp(apertura.current, voce, voce > apertura.current ? 30 : 12, secondi)
    muoviBocca(pezzi, apertura.current)

    if (!fermo) {
      vivi(pezzi, tempo, Math.sin(tempo * 1.9) * 0.008, apertura.current, gesto === 'festeggia')
    }

    if (inMano && tenuto.current !== null) {
      sistemaOggetto(tenuto.current, inMano, da)
    }
  })

  return (
    <>
      <primitive object={pezzi.corpo} dispose={null} />
      {inMano &&
        createPortal(
          <group ref={tenuto} scale={0} key={chiave}>
            {inMano.cosa === 'foto' && <Polaroid indirizzo={inMano.immagine} />}
            {inMano.cosa === 'video' && <Schermo flusso={inMano.flusso} dalVivo={inMano.dal_vivo} />}
            {inMano.cosa === 'cartello' && <Striscione testo={inMano.testo} />}
          </group>,
          pezzi.busto,
        )}
    </>
  )
}

function posaPerMostrare(inMano: InMano, da: number): Posa {
  if (inMano.cosa === 'foto') {
    if (da < COMPARE) return POSE.cerca // la polaroid era dietro la schiena
    if (inMano.dal_vivo && da < FINE_SCOSSA) return POSE.scuote
    return POSE.tiene
  }
  if (inMano.cosa === 'video') {
    if (da < COMPARE) return POSE.si_china // lo schermo lo tira su da terra
    return POSE.tiene
  }
  if (da < COMPARE) return POSE.si_china
  return POSE.festeggia // i due pali dello striscione
}

/** Dove sta, e quanto è grande, la cosa in mano. Le posizioni partono dalle anche; z è verso chi guarda. */
function sistemaOggetto(oggetto: Group, inMano: InMano, da: number) {
  const quota = salta((da - COMPARE) / 0.35)
  oggetto.visible = da >= COMPARE
  oggetto.rotation.set(MathUtils.degToRad(-8), 0, 0)

  if (inMano.cosa === 'foto') {
    oggetto.scale.setScalar(quota)
    oggetto.position.set(0, 0.33, 0.42)
    if (inMano.dal_vivo && da < FINE_SCOSSA + 0.3) {
      // finché si asciuga sta in una mano sola, poi scivola al centro
      const verso = MathUtils.smoothstep(da, FINE_SCOSSA, FINE_SCOSSA + 0.3)
      oggetto.position.x = -0.24 * (1 - verso)
      oggetto.position.y = 0.42 - 0.09 * verso
      oggetto.rotation.z = Math.sin(da * 24) * 0.22 * (1 - verso)
    }
  } else if (inMano.cosa === 'video') {
    oggetto.position.set(0, 0.29, 0.43)
    if (inMano.dal_vivo) {
      oggetto.scale.set(quota, Math.max(0.02, salta((da - COMPARE - 0.2) / 0.35)), quota) // una riga che si apre
    } else {
      oggetto.scale.set(Math.max(0.02, quota), 1, 1) // si srotola di lato
    }
  } else {
    oggetto.rotation.x = 0
    oggetto.scale.set(quota, quota, quota)
    oggetto.position.set(0, 0.7 + 0.82 * quota, 0.12)
  }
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
  const [fermo] = useState(() => vuoleCalma(calma))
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
    avvicina(pezzi, posa, secondi, fermo)
    muoviBocca(pezzi, !dorme && (livello > 3 || gesto) ? 0.7 : 0)
    if (!fermo) {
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
  gesto?: Gesto | null
  calma?: boolean
}

/** La mascotte scelta da un gruppo: stessi nomi dei pezzi di Sid, quindi stesse pose. */
export function MascotteGruppo3D({ quale, gesto, calma }: ProprietaMascotteGruppo) {
  const pezzi = usePezzi(indirizzoModello('gruppo_' + quale))
  const [fermo] = useState(() => vuoleCalma(calma))

  useFrame(({ clock }, passati) => {
    const tempo = clock.elapsedTime
    let posa: Posa = POSE.in_piedi
    if (gesto) {
      posa = { ...posa, ...POSE[gesto] }
    }
    if (!fermo) {
      posa = dondola(posa, 'busto', Math.sin(tempo * 2) * 1.6)
      posa = dondola(posa, 'testa', Math.sin(tempo * 2 + 0.8) * 3)
    }
    avvicina(pezzi, posa, Math.min(passati, 0.1), fermo)
    muoviBocca(pezzi, gesto ? 0.7 : 0)
    if (!fermo) {
      vivi(pezzi, tempo, Math.sin(tempo * 1.9) * 0.008, 0, gesto === 'festeggia')
    }
  })

  return <primitive object={pezzi.corpo} dispose={null} />
}

useGLTF.preload(indirizzoModello('avatar_base'), false)

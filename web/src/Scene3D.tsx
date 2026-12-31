// Le scene 3D piccole che stanno dentro le pagine: luci, inquadratura e personaggi.
// Si caricano a parte: three.js pesa, e la pagina deve comparire prima di lui.
import { Suspense, useCallback, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { useFrame, useThree } from '@react-three/fiber'
import { Environment, Lightformer, PerspectiveCamera } from '@react-three/drei'
import { MathUtils } from 'three'
import type { Group, PerspectiveCamera as PerspectiveCameraDiThree } from 'three'
import { Avatar3D, PreparaAvatar, usePrecarica } from './Avatar3D.tsx'
import type { Gesto, ProprietaAvatar } from './Avatar3D.tsx'
import type { Avatar } from './api.ts'
import { staturaDi } from './aspetto.ts'
import { TONO_VIVIDO } from './colore.ts'
import type { SidDi } from './foto.ts'
import { useCalma, useStretto } from './schermo.ts'
import { Sid3D } from './Sid3D.tsx'
import { Prepara, TelaDiPagina } from './TelaDiPagina.tsx'

/** La luce morbida da studio fotografico, uguale per tutti i personaggi. */
export function Luci() {
  return (
    <>
      <Environment resolution={64} environmentIntensity={0.65}>
        <color attach="background" args={['#d9d4cc']} />
        <Lightformer intensity={2} position={[0, 4, 4]} scale={10} />
      </Environment>
      <directionalLight
        position={[-3, 6, 6]}
        intensity={2.2}
        color="#fff6ea"
        castShadow
        shadow-mapSize={[1024, 1024]}
        shadow-camera-left={-3}
        shadow-camera-right={3}
        shadow-camera-top={3}
        shadow-camera-bottom={-2}
        shadow-normalBias={0.03}
      />
    </>
  )
}

const LONTANANZA = 9

const VOLTO = 1 // metri di scena: una testa con i suoi capelli
// sul telefono la parte alta della tela scorre via: la testa è più piccola e più in basso
const VOLTO_STRETTO = { alto: 1.3, su: 0.19 }
const COLLO = 0.88 // da terra, per chi ha la statura di mezzo

/** Porta la telecamera di Inquadra davanti a una faccia, e poi la riporta indietro. `volto` è il centro della testa. */
function DaVicino({ largo, alto, vicino, volto }: ProprietaVicino) {
  const quanto = useRef(vicino ? 1 : 0)
  const fermo = useCalma()
  const stretto = useStretto()
  useFrame(({ camera, size }, passati) => {
    const arrivo = vicino ? 1 : 0
    quanto.current = fermo ? arrivo : MathUtils.damp(quanto.current, arrivo, 6, Math.min(passati, 0.1))
    const intero = Math.max(alto, (largo * size.height) / size.width)
    const vista = camera as PerspectiveCameraDiThree
    const daVicino = stretto ? VOLTO_STRETTO : { alto: VOLTO, su: 0 }
    const visibile = MathUtils.lerp(intero, daVicino.alto, quanto.current)
    camera.position.x = volto[0] * quanto.current
    camera.position.y = MathUtils.lerp(intero / 2 + 0.55, volto[1] + daVicino.su + 0.67, quanto.current)
    vista.fov = MathUtils.radToDeg(Math.atan(visibile / 2 / LONTANANZA) * 2)
    vista.updateProjectionMatrix()
  })
  return null
}

interface ProprietaVicino {
  largo: number
  alto: number
  vicino: boolean
  volto: [number, number]
}

/** Fa entrare nella tela lo spazio chiesto, con i piedi sempre vicino al bordo in basso. */
export function Inquadra({ largo, alto }: { largo: number; alto: number }) {
  const misure = useThree((stato) => stato.size)
  const visibile = Math.max(alto, (largo * misure.height) / misure.width)
  return (
    <PerspectiveCamera
      makeDefault
      fov={(Math.atan(visibile / 2 / LONTANANZA) * 360) / Math.PI}
      position={[0, visibile / 2 + 0.55, LONTANANZA]}
      rotation={[-Math.atan(0.67 / LONTANANZA), 0, 0]}
    />
  )
}

/** Va dentro Suspense, accanto ai modelli: avvisa quando la prima immagine con loro è stata disegnata. */
export function Arrivata({ avvisa }: { avvisa: () => void }) {
  const giri = useRef(0)
  useFrame(({ gl }) => {
    if (giri.current === 2 || gl.getContext().isContextLost()) {
      return // scheda grafica guasta: la tela è tutta bianca, meglio l'immagine ferma
    }
    giri.current += 1
    if (giri.current === 2) {
      avvisa()
    }
  })
  return null
}

/** Una tela trasparente con dentro i personaggi. `largo` e `alto` sono in metri di scena: un avatar è alto 1,6. */
export function Vetrina({ largo, alto, children }: { largo: number; alto: number; children: ReactNode }) {
  const [preparata, setPreparata] = useState(false)
  const [arrivata, setArrivata] = useState(false) // da qui in poi l'immagine ferma non serve: vedi .ferma in index.css
  return (
    <TelaDiPagina
      preparata={preparata}
      className={arrivata ? 'arrivata' : 'in-arrivo'}
      shadows="percentage"
      dpr={[1, 2]}
      gl={{ toneMapping: TONO_VIVIDO }}
      aria-hidden="true"
    >
      <Inquadra largo={largo} alto={alto} />
      <Luci />
      <Suspense fallback={null}>
        {children}
        <Prepara suPreparata={() => setPreparata(true)} />
        <Arrivata avvisa={() => setArrivata(true)} />
      </Suspense>
      <mesh rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <planeGeometry args={[12, 0.8]} />
        <shadowMaterial opacity={0.4} />
      </mesh>
    </TelaDiPagina>
  )
}

const MAYA: Avatar = {
  pelle: 'bruna',
  capelli: 'codini',
  colore_capelli: 'nero',
  maglia: '#D3A24C',
  pantaloni: '#3F5573',
  occhi: 'grandi',
  occhi_grandezza: -40,
  occhi_distanza: 60,
  sopracciglia: 'corte',
  sopracciglia_altezza: 70,
  naso_grandezza: -30,
  bocca: 'denti',
  vestito: 'salopette',
  altezza: -45,
  larghezza: 45,
}
const THEO: Avatar = {
  pelle: 'chiara',
  capelli: 'ciuffo',
  colore_capelli: 'rame',
  maglia: '#6C8468',
  pantaloni: '#33363D',
  viso: 'occhiali_tondi',
  occhi: 'puntini',
  occhi_grandezza: 80,
  colore_occhi: 'verdi',
  sopracciglia: 'folte',
  naso_grandezza: 40,
  bocca: 'storta',
  forma_viso: 'lungo',
  lentiggini: 'si',
  vestito: 'maglione',
  colore_scarpe: '#33363D',
  altezza: 90,
  larghezza: -90,
}
const AMIRA: Avatar = {
  pelle: 'olivastra',
  capelli: 'velo',
  colore_capelli: '#C78C84',
  maglia: '#2F6166',
  pantaloni: '#8E3B32',
  occhi: 'dolci',
  occhi_grandezza: 60,
  colore_occhi: 'verdi',
  sopracciglia_altezza: 60,
  naso: 'puntino',
  bocca: 'piccola',
  forma_viso: 'ovale',
  guance: 'si',
  vestito: 'cardigan_e_gonna',
  scarpe: 'stivaletto',
  colore_scarpe: '#33363D',
  altezza: -80,
  larghezza: -25,
}

/** I tre che accolgono chi arriva: quella in mezzo tiene il cartello. */
export default function Benvenuto({ frase }: { frase: string }) {
  return (
    <Vetrina largo={3.3} alto={2.35}>
      <group position={[-1.08, 0, -0.1]} rotation={[0, 0.25, 0]}>
        <Avatar3D avatar={THEO} />
      </group>
      <Avatar3D avatar={MAYA} inMano={{ cosa: 'cartello', testo: frase }} />
      <group position={[1.08, 0, -0.1]} rotation={[0, -0.25, 0]}>
        <Avatar3D avatar={AMIRA} gesto="saluta" />
      </group>
    </Vetrina>
  )
}

/** Un avatar che si può rivestire: resta com'è finché i pezzi nuovi non sono caricati, così non sparisce mai. */
export function AvatarInProva(props: ProprietaAvatar) {
  const { avatar } = props
  const [addosso, setAddosso] = useState(avatar)
  const pronto = useCallback(() => setAddosso(avatar), [avatar])
  return (
    <>
      <Avatar3D {...props} avatar={addosso} />
      {avatar !== addosso && (
        <Suspense fallback={null}>
          <PreparaAvatar avatar={avatar} pronto={pronto} />
        </Suspense>
      )}
    </>
  )
}

/** Una persona da sola che si prova le cose: è la scena del negozio. Quelle di Sid le prova lui, al suo posto. */
export function Camerino(props: { avatar: Avatar; sid: SidDi | null; gesto: Gesto | null; girato: boolean }) {
  usePrecarica(props.avatar)
  return (
    <Vetrina largo={1.5} alto={2.45}>
      <Girevole girato={props.girato}>
        {props.sid === null && <AvatarInProva avatar={props.avatar} gesto={props.gesto} />}
        {props.sid !== null && <SidDaToccare sid={props.sid} gesto={props.gesto} />}
      </Girevole>
    </Vetrina>
  )
}

const DI_SPALLE = 2.7 // radianti: un po' di tre quarti, così si vede anche la faccia

function Girevole({ girato, children }: { girato: boolean; children: ReactNode }) {
  const gruppo = useRef<Group>(null)
  const fermo = useCalma()
  useFrame((_, passati) => {
    const giro = gruppo.current!.rotation
    const arrivo = girato ? DI_SPALLE : 0
    giro.y = fermo ? arrivo : MathUtils.damp(giro.y, arrivo, 6, Math.min(passati, 0.1))
  })
  return <group ref={gruppo}>{children}</group>
}

/** La parte che si sta cambiando: finché ce n'è una la persona non fa altro. */
export type InProva = 'viso' | 'corpo' | null

const SALUTO = 2600 // millisecondi

/** Sid, che se lo si tocca saluta. */
function SidDaToccare({ sid, gesto }: { sid: SidDi; gesto: Gesto | null }) {
  const [toccato, setToccato] = useState(false)
  useEffect(() => {
    if (toccato) {
      const fine = setTimeout(() => setToccato(false), SALUTO)
      return () => clearTimeout(fine)
    }
  }, [toccato])
  let adesso = gesto
  if (gesto === null && toccato) {
    adesso = 'saluta'
  }
  return (
    <group onClick={() => setToccato(true)}>
      <Sid3D livello={sid.sid} vestiti={sid.vestiti} spento={sid.spento} gesto={adesso} />
    </group>
  )
}

/** Lui da solo, nella pagina dove lo si veste. */
export function SoloSid({ sid, gesto }: { sid: SidDi; gesto: Gesto | null }) {
  return (
    <Vetrina largo={1.7} alto={1.95}>
      <SidDaToccare sid={sid} gesto={gesto} />
    </Vetrina>
  )
}

/** Una persona accanto a Sid, la mascotte che cresce con la sua streak: è la scena del profilo. */
export function ConSid(props: { avatar: Avatar; sid: SidDi; gesto: Gesto | null; inProva: InProva }) {
  usePrecarica(props.avatar)
  return (
    <Vetrina largo={3} alto={2.2}>
      <DaVicino
        largo={3}
        alto={2.2}
        vicino={props.inProva === 'viso'}
        volto={[-0.55, COLLO * staturaDi(props.avatar) + 0.29]}
      />
      <group position={[-0.55, 0, 0]} rotation={[0, 0.12, 0]}>
        <AvatarInProva
          avatar={props.avatar}
          gesto={props.gesto}
          attesa={props.inProva === null ? undefined : null}
        />
      </group>
      <group position={[0.85, 0, -0.1]} rotation={[0, -0.2, 0]}>
        <SidDaToccare sid={props.sid} gesto={null} />
      </group>
    </Vetrina>
  )
}

// i cuscini su cui ci si siede: per ora il luogo è una foto e i posti veri non ci sono
const CUSCINI = ['#C9573F', '#D9A441', '#2F6166', '#7A4E57', '#4B6A8A']

export interface InClasse extends Omit<ProprietaAvatar, 'avatar' | 'dietro'> {
  nome: string // non cambia mai per la stessa persona
  avatar: Avatar | null // null = un cuscino libero
  x: number
  dietro: boolean // seconda fila, su un gradino: serve sugli schermi stretti
}

/** Sid in piedi accanto a loro. */
interface SidInClasse extends SidDi {
  x: number
  gesto: Gesto | null
}

const GRADINO = 0.85 // quanto è più in alto la seconda fila

/** Un gruppo seduto a studiare sui cuscini. Chi non è seduto sta in piedi, e il suo cuscino sparisce. */
export function Classe(props: { persone: InClasse[]; largo: number; alto: number; sid?: SidInClasse }) {
  let gradino = 0 // quanto è largo: fin sotto l'ultimo della seconda fila
  for (const persona of props.persone) {
    if (persona.dietro) {
      gradino = Math.max(gradino, Math.abs(persona.x) * 2 + 1.46)
    }
  }
  return (
    <Vetrina largo={props.largo} alto={props.alto}>
      {props.persone.map((persona, numero) => (
        <group key={persona.nome} position={persona.dietro ? [persona.x, GRADINO, -0.9] : [persona.x, 0, 0]}>
          {(persona.seduto === true || persona.avatar === null) && (
            <mesh position={[0, 0.13, -0.04]} scale={[0.44, 0.15, 0.36]} castShadow receiveShadow>
              <sphereGeometry args={[1, 32, 16]} />
              <meshStandardMaterial color={CUSCINI[numero % CUSCINI.length]} roughness={0.8} />
            </mesh>
          )}
          {persona.avatar !== null && <AvatarInProva {...persona} avatar={persona.avatar} dietro={0} />}
        </group>
      ))}
      {props.sid !== undefined && (
        <group position={[props.sid.x, 0, 0]}>
          <Sid3D
            livello={props.sid.sid}
            vestiti={props.sid.vestiti}
            spento={props.sid.spento}
            gesto={props.sid.gesto}
          />
        </group>
      )}
      {gradino > 0 && (
        <mesh position={[0, GRADINO / 2, -0.95]} receiveShadow>
          <boxGeometry args={[gradino, GRADINO, 0.9]} />
          <meshStandardMaterial color="#8A4B28" roughness={0.75} />
        </mesh>
      )}
    </Vetrina>
  )
}

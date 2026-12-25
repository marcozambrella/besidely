// Gli avatar e la mascotte in 3D: caricano i pezzi, li colorano, li montano e li animano.
// Le persone le crea modelli3d/crea_persone.py, cappelli e mascotte crea_modelli.py: i nomi dei nodi e dei materiali
// sono gli stessi.
// Cosa fa una persona lo decide regia.ts, come sono fatti i movimenti sta in animazioni.ts e attese.ts.
import { Suspense, useEffect, useMemo, useRef, useState } from 'react'
import { createPortal, useFrame } from '@react-three/fiber'
import { RoundedBox, useGLTF } from '@react-three/drei'
import { CanvasTexture, Color, Group, MathUtils, SRGBColorSpace, Vector3 } from 'three'
import type { Mesh, MeshStandardMaterial, Object3D, Texture } from 'three'
import type { Avatar } from './api.ts'
import { ADDORMENTATO, avvicina, camminando, IN_PIEDI, mescola, PASSO, SEDUTO } from './animazioni.ts'
import type { Figura } from './animazioni.ts'
import {
  CAPELLI,
  coloreFelpa,
  COLORI_CAPELLI,
  COLORI_OCCHI,
  indossati,
  NASI,
  OCCHI,
  PELLI,
  SCARPE,
  scelto,
  STATURE,
  VESTITI,
} from './aspetto.ts'
import { FERME } from './attese.ts'
import type { NomeAttesa } from './attese.ts'
import { dritto, FACCIA_FERMA, misuraTesta, MODI_GAMBE, posaPersona, SEDUTA_NORMALE } from './corpo.ts'
import type { Pezzi } from './corpo.ts'
import { Cose } from './Cose3D.tsx'
import { indirizzoModello, salta, useImmagine, useVideo } from './modelli.ts'
import { chiParla, cosaFa, entra, esce, nuovaPersona } from './regia.ts'
import type { Persona } from './regia.ts'
import { useCalma } from './schermo.ts'

// ---------- Colori ----------

const PANTALONI = '#3F5573' // se il profilo non ha un colore
const CREMA = '#F3E7D3'
const SCARPE_ROSSE = '#C9573F'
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

// Le acconciature rifatte con le ciocche; le altre sono ancora quelle di prima
const CHIOME = ['ciuffo', 'codini', 'lunghi', 'rasati', 'ricci', 'velo']

/** Che vestito ha: sotto il camice ci vogliono le maniche lunghe. */
function vestitoDi(avatar: Avatar): string {
  if (avatar.corpo === 'camice') {
    return 'felpa'
  }
  return scelto(VESTITI, avatar.vestito, 'felpa')
}

/** I file che servono per questo avatar: corpo, occhi, capelli, vestito e scarpe, poi gli accessori. */
function modelliDi(avatar: Avatar): string[] {
  const capelli = scelto(CAPELLI, avatar.capelli, 'corti')
  const indirizzi = [
    indirizzoModello('persona'),
    indirizzoModello('occhi_' + scelto(OCCHI, avatar.occhi, 'tondi')),
    indirizzoModello((CHIOME.includes(capelli) ? 'chioma_' : 'capelli_') + capelli),
    indirizzoModello('vestito_' + vestitoDi(avatar)),
    indirizzoModello('scarpe_' + scelto(SCARPE, avatar.scarpe, 'tela')),
  ]
  for (const accessorio of indossati(avatar)) {
    indirizzi.push(indirizzoModello(accessorio.id))
  }
  return indirizzi
}

// A quale pezzo del corpo si attacca ogni oggetto
const AGGANCI = {
  testa: 'aggancio_testa',
  viso: 'aggancio_testa',
  corpo: 'tronco',
  schiena: 'tronco',
  mano: 'mano_sx', // con la destra saluta e alza la mano
}

// Quelli calzati fino alla fronte schiacciano i capelli; un fiocco o una corona ci stanno sopra
const CALZATI = ['berretto', 'cappellino', 'cilindro', 'cappello_da_laurea', 'cappello_da_mago']

// Il fiocco è appoggiato sui capelli lisci: su quelli più gonfi sale di qualche centimetro, o ci affonda
const RIALZO_FIOCCO: Record<string, number> = { ciuffo: 0.06, lunghi: 0.055, ricci: 0.05 }
const VERSO_FIOCCO = new Vector3(0.36, 0.77, 0.53) // dal centro della testa a dove sta il fiocco

/** Un filo di luce sul bordo, del colore della luce che c'è già: stacca la persona dallo sfondo. */
function filoDiLuce(materiale: MeshStandardMaterial, quanto: number) {
  materiale.onBeforeCompile = (disegno) => {
    disegno.fragmentShader = disegno.fragmentShader.replace(
      '#include <opaque_fragment>',
      `float bordo = 1.0 - saturate(dot(normal, normalize(vViewPosition)));
      outgoingLight *= 1.0 + ${quanto.toFixed(2)} * bordo * bordo * bordo;
      #include <opaque_fragment>`,
    )
  }
  materiale.customProgramCacheKey = () => 'filo di luce ' + quanto
}

/** Una copia dei pezzi: il file è caricato una volta sola, ma ogni avatar ha i suoi angoli e i suoi colori. */
function copia(modello: Object3D, colori: Record<string, string>, filo = 0): Object3D {
  const copiato = modello.clone(true)
  const miei: Record<string, MeshStandardMaterial> = {}
  copiato.traverse((nodo) => {
    const maglia = nodo as Mesh
    if (!maglia.isMesh) {
      return
    }
    maglia.castShadow = true
    maglia.receiveShadow = true
    const materiale = maglia.material as MeshStandardMaterial
    if (colori[materiale.name] === undefined && filo === 0) {
      return
    }
    if (miei[materiale.name] === undefined) {
      const mio = materiale.clone()
      if (colori[materiale.name] !== undefined) {
        mio.color.set(colori[materiale.name])
      }
      if (filo > 0) {
        filoDiLuce(mio, filo)
      }
      miei[materiale.name] = mio
    }
    maglia.material = miei[materiale.name]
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

/** Sposta un valore nascosto nella forma: mano chiusa, capelli sotto il cappello, viso lungo, gonna da seduti. */
function deforma(pezzo: Object3D | undefined, nome: string, quanto: number) {
  pezzo?.traverse((nodo) => {
    const maglia = nodo as Mesh
    const numero = maglia.morphTargetDictionary?.[nome]
    if (numero !== undefined) {
      maglia.morphTargetInfluences![numero] = quanto
    }
  })
}

// I pezzi di un vestito che servono due volte, uno per parte
const A_COPPIE = ['braccio', 'avambraccio', 'gamba', 'stinco', 'piede']
const ROBUSTO = { largo: 1.09, profondo: 1.15, braccia: 1.06, gambe: 1.08 } // quanto è più grosso chi è robusto

/** Attacca ogni pezzo del vestito, o delle scarpe, al suo osso. */
function vesti(pezzi: Pezzi, vestito: Object3D, robusto: boolean) {
  const trovati = trovaPezzi(vestito)
  for (const osso of A_COPPIE) {
    const pezzo = trovati[osso]
    if (pezzo === undefined) {
      continue
    }
    if (robusto && osso !== 'piede') {
      const grosso = osso.includes('braccio') ? ROBUSTO.braccia : ROBUSTO.gambe
      pezzo.scale.set(grosso, 1, grosso)
    }
    pezzi[osso + '_dx'].add(pezzo.clone(true))
    pezzi[osso + '_sx'].add(pezzo)
  }
  if (trovati.busto !== undefined) {
    pezzi.tronco.add(trovati.busto)
  }
  if (trovati.gonna !== undefined) {
    trovati.gonna.position.copy(pezzi.busto.position) // sta con il bacino: chinandosi non si muove
    pezzi.corpo.add(trovati.gonna)
    pezzi.gonna = trovati.gonna
  }
}

/** I colori di questa persona, per nome del materiale. */
function coloriDi(avatar: Avatar, vestito: string): Record<string, string> {
  let capelli = coloreDi(COLORI_CAPELLI, avatar.colore_capelli, COLORI_CAPELLI.castano.colore)
  if (avatar.capelli === 'velo' && avatar.colore_capelli === undefined) {
    capelli = '#C78C84'
  }
  const pelle = coloreDi(PELLI, avatar.pelle, PELLI.rosata.colore)
  const maglia = coloreFelpa(avatar)
  // le righe del maglione e le maniche della giacca, se non scelte, sono chiare
  let maniche = coloreDi({}, avatar.maniche, vestito === 'felpa' ? maglia : CREMA)
  if (avatar.corpo === 'camice') {
    maniche = CAMICE
  }
  return {
    pelle,
    capelli,
    maglia,
    maniche,
    pantaloni: coloreDi({}, avatar.pantaloni, PANTALONI),
    scarpe: coloreDi({}, avatar.colore_scarpe, SCARPE_ROSSE),
    iride: coloreDi(COLORI_OCCHI, avatar.colore_occhi, COLORI_OCCHI.scuri.colore),
    lentiggini: '#' + new Color(pelle).multiply(new Color('#C98A6A')).getHexString(),
    sopracciglia:
      avatar.capelli === 'velo' ? '#3A2620' : '#' + new Color(capelli).multiplyScalar(0.8).getHexString(),
  }
}

const FILO_PELLE = 0.55
const FILO_STOFFA = 0.7

function monta(modelli: Object3D[], avatar: Avatar): Pezzi {
  const vestito = vestitoDi(avatar)
  const colori = coloriDi(avatar, vestito)
  const corpo = copia(modelli[0], colori, FILO_PELLE)
  const pezzi = trovaPezzi(corpo)
  pezzi.corpo = corpo

  // statura e corporatura: la testa resta uguale per tutti, così i cappelli vanno bene a tutti
  const robusto = avatar.corporatura === 'robusta'
  const { alto } = STATURE[scelto(STATURE, avatar.statura, 'media')]
  corpo.scale.setScalar(alto)
  corpo.userData = { alto, modo_gambe: 'dritte' }
  const busto = new Group() // il torso e quello che ci sta sopra: respira e si schiaccia da solo
  if (robusto) {
    busto.scale.set(ROBUSTO.largo, 1, ROBUSTO.profondo)
  }
  pezzi.tronco.add(busto)
  const tronco = pezzi.tronco
  pezzi.tronco = busto

  const occhi = copia(modelli[1], colori, FILO_PELLE)
  Object.assign(pezzi, trovaPezzi(occhi))
  pezzi.sguardo.add(occhi)

  const capelli = copia(modelli[2], colori, FILO_STOFFA)
  pezzi.aggancio_testa.add(capelli)
  if (avatar.testa !== undefined && CALZATI.includes(avatar.testa)) {
    deforma(capelli, 'cappello', 1)
  }
  vesti(pezzi, copia(modelli[3], colori, FILO_STOFFA), robusto)
  vesti(pezzi, copia(modelli[4], colori, FILO_STOFFA), robusto)

  deforma(pezzi.testa, 'lungo', avatar.forma_viso === 'lungo' ? 1 : 0)
  deforma(pezzi.testa, 'largo', avatar.forma_viso === 'largo' ? 1 : 0)
  const naso = scelto(NASI, avatar.naso, 'bottone')
  for (const nome of Object.keys(NASI)) {
    pezzi['naso_' + nome].visible = nome === naso
  }
  pezzi.lentiggini.visible = avatar.lentiggini === 'si'

  // i modelli degli accessori vengono per ultimi, nello stesso ordine
  indossati(avatar).forEach((accessorio, numero) => {
    const aggiunta = copia(modelli[numero + 5], colori)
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
  pezzi.tronco = tronco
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

/** Quanto sono chiuse le due mani, da 0 a 1: strette su quello che tengono, aperte se salutano, se no morbide. */
function stringi(
  pezzi: Pezzi,
  memoria: Memoria,
  inMano: InMano | null | undefined,
  canna: boolean,
  secondi: number,
  fermo: boolean,
) {
  const { cose } = memoria.figura
  const tiene = Boolean(inMano) || canna
  let destra = 0.25
  let sinistra = 0.25
  if (memoria.alzata > 0.5) destra = 0
  if (cose.includes('matita') || cose.includes('borraccia')) destra = 1
  if (pezzi.tazza?.visible === true) sinistra = 1
  if (tiene) sinistra = 0.9
  if (tiene && memoria.alzata < 0.5) destra = 0.9
  const rapidita = fermo ? 1000 : 12
  memoria.dita[0] = MathUtils.damp(memoria.dita[0], sinistra, rapidita, secondi)
  memoria.dita[1] = MathUtils.damp(memoria.dita[1], destra, rapidita, secondi)
  deforma(pezzi.forma_mano_sx, 'chiusa', memoria.dita[0])
  deforma(pezzi.forma_mano_dx, 'chiusa', memoria.dita[1])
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
  dita: [number, number] // quanto sono chiuse le mani, sinistra e destra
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
    dita: [0.25, 0.25],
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
  const [gambe] = useState(() => MODI_GAMBE[Math.floor(Math.random() * MODI_GAMBE.length)])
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
    pezzi.corpo.userData.modo_gambe = perFoto ? 'dritte' : gambe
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
    deforma(pezzi.gonna, 'seduta', ricorda.figura.seduto)
    stringi(pezzi, ricorda, inMano, props.posa !== undefined, secondi, fermo)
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

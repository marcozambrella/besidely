// Dalla figura, che è fatta di numeri, ai pezzi in 3D: gomiti, faccia, bacino e piedi.
// Davanti è +z, la sua sinistra è +x. I nomi dei pezzi li dà modelli3d/crea_modelli.py.
import { MathUtils, Quaternion, Vector3 } from 'three'
import type { Mesh, Object3D } from 'three'
import { VISI } from './animazioni.ts'
import type { Figura } from './animazioni.ts'

export type Pezzi = Record<string, Object3D>

type Tre = [number, number, number]

const GAMBA = 0.36 // dal bacino a terra
export const SEDUTA_NORMALE = 0.26 // sedendosi a questa altezza il bacino non sale e non scende
const PALMO = new Vector3(0, -0.06, 0.012) // dal polso al centro della mano
const ALLUNGO = 2.4 // oltre, le braccia sembrano di gomma
const LARGO_BRACCIO = 0.085 // quanto spazio serve tra il braccio e i capelli
const BOCCHE = ['chiusa', 'aperta', 'tonda', 'dritta', 'triste', 'incerta', 'lingua']

function gradi(quanti: number): number {
  return MathUtils.degToRad(quanti)
}

/** [si china in avanti, si piega a sinistra, si gira a sinistra] */
function inclina(pezzo: Object3D, angoli: Tre) {
  pezzo.rotation.set(gradi(angoli[0]), gradi(angoli[2]), gradi(-angoli[1]))
}

// ---------- Le braccia ----------

/** Quanto sta dentro (meno di 1) o fuori (più di 1) da una forma tonda un po' squadrata. */
function lontananza(punto: Vector3, largo: number, alto: number, profondo: number): number {
  const potenza = 2.35 // la stessa di punto_testa in crea_modelli.py
  const somma =
    Math.abs(punto.x / largo) ** potenza +
    Math.abs(punto.y / alto) ** potenza +
    Math.abs(punto.z / profondo) ** potenza
  return somma ** (1 / potenza)
}

/**
 * Quanto è larga la testa con quello che porta, perché il braccio alzato ci giri attorno: `largo` conta tutto, per la
 * mano; `largo_basso` solo quello che sta sotto le orecchie (velo, capelli lunghi, cuffie), per il gomito.
 */
export function misuraTesta(pezzi: Pezzi) {
  pezzi.corpo.updateMatrixWorld(true)
  const inTesta = pezzi.aggancio_testa.matrixWorld.clone().invert()
  const punto = new Vector3()
  let largo = 0
  let largoBasso = 0
  pezzi.aggancio_testa.traverse((nodo) => {
    const maglia = nodo as Mesh
    if (!maglia.isMesh) {
      return
    }
    const posti = maglia.geometry.attributes.position
    for (let i = 0; i < posti.count; i++) {
      punto.fromBufferAttribute(posti, i).applyMatrix4(maglia.matrixWorld).applyMatrix4(inTesta)
      const inFuori = Math.abs(punto.x)
      largo = Math.max(largo, inFuori)
      if (punto.y > -0.35 && punto.y < 0.05) {
        largoBasso = Math.max(largoBasso, inFuori)
      }
    }
  })
  pezzi.testa.userData.largo = largo
  pezzi.testa.userData.largo_basso = largoBasso
}

/** Se la mano finirebbe dentro la testa o dentro la pancia, la porta sulla superficie. */
function tieniFuori(mano: Vector3, testa: Object3D) {
  // la testa: 0.3 sopra il collo c'è il suo centro. Le misure hanno già dentro lo spessore della mano
  const centro = new Vector3(0, 0.3, 0).applyQuaternion(testa.quaternion).add(testa.position)
  const dallaTesta = mano.clone().sub(centro).applyQuaternion(testa.quaternion.clone().invert())
  const quanto = lontananza(dallaTesta, 0.425, 0.4, 0.385)
  if (quanto < 1) {
    dallaTesta.divideScalar(Math.max(0.1, quanto)).applyQuaternion(testa.quaternion)
    mano.copy(dallaTesta.add(centro))
  }
  if (mano.y > -0.05 && mano.y < 0.46) {
    const dallaPancia = Math.hypot(mano.x / 0.29, mano.z / 0.25)
    if (dallaPancia < 1) {
      mano.x = mano.x / Math.max(0.1, dallaPancia)
      mano.z = mano.z / Math.max(0.1, dallaPancia)
    }
  }
}

/**
 * Dove comincia e dove finisce una manica lungo l'osso, misurato dalla spalla o dal gomito: serve per allungarla.
 * Va chiamata prima di attaccarla al braccio, quando le sue misure sono ancora solo sue.
 */
export function misuraManica(manica: Object3D, osso: Vector3) {
  const verso = osso.clone().normalize()
  const punto = new Vector3()
  manica.updateMatrixWorld(true)
  let comincia = Infinity
  let finisce = -Infinity
  manica.traverse((nodo) => {
    const maglia = nodo as Mesh
    if (!maglia.isMesh) {
      return
    }
    const posti = maglia.geometry.attributes.position
    for (let i = 0; i < posti.count; i++) {
      const lungo = punto.fromBufferAttribute(posti, i).applyMatrix4(maglia.matrixWorld).dot(verso)
      comincia = Math.min(comincia, lungo)
      finisce = Math.max(finisce, lungo)
    }
  })
  manica.userData = { verso, osso: osso.length(), comincia, finisce }
}

/**
 * Allunga una manica solo nel verso del braccio: la larghezza non cambia. Dalla parte dell'attaccatura resta dov'è,
 * dall'altra segue l'osso: così al gomito, anche piegato, le due maniche si toccano e nessuna spunta di dietro.
 */
function allunga(manica: Object3D, quanto: number) {
  const { verso, osso, comincia, finisce } = manica.userData
  const lunga = finisce - comincia
  const k = (lunga + osso * (quanto - 1)) / lunga - 1
  const sposta = -comincia * k
  const { x, y, z } = verso as Vector3
  // prettier-ignore
  manica.matrix.set(
    1 + k * x * x, k * x * y,     k * x * z,     x * sposta,
    k * x * y,     1 + k * y * y, k * y * z,     y * sposta,
    k * x * z,     k * y * z,     1 + k * z * z, z * sposta,
    0,             0,             0,             1,
  )
}

/**
 * Porta la mano in un punto e trova da solo dove va il gomito: in basso e in fuori. Le braccia sono corte e la testa
 * è grande: quando la mano è lontana si allungano, come nei cartoni.
 */
function posaBraccio(pezzi: Pezzi, lato: 'sx' | 'dx', dove: Tre, polso: Tre) {
  const parte = lato === 'sx' ? 1 : -1
  const braccio = pezzi['braccio_' + lato]
  const avambraccio = pezzi['avambraccio_' + lato]
  const mano = pezzi['mano_' + lato]
  const omero = avambraccio.userData.riposo as Vector3 // dalla spalla al gomito
  const ulna = mano.userData.riposo as Vector3 // dal gomito al polso

  const meta = new Vector3(dove[0] * parte, dove[1], dove[2])
  tieniFuori(meta, pezzi.testa)
  // chi alza la mano di fianco alla testa la tiene fuori dai capelli; chi se la gratta no
  const alta = MathUtils.smoothstep(dove[1], 0.6, 0.9)
  const accanto = alta * MathUtils.smoothstep(dove[0], 0.36, 0.46)
  const mancaMano = pezzi.testa.userData.largo + LARGO_BRACCIO - Math.abs(meta.x)
  meta.x += parte * Math.max(0, mancaMano) * accanto
  meta.sub(braccio.position)

  const ossa = omero.length() + ulna.length()
  const quanto = MathUtils.clamp((meta.length() / 0.97 - PALMO.length()) / ossa, 1, ALLUNGO)
  const sopra = omero.length() * quanto
  const dalGomito = ulna.clone().multiplyScalar(quanto).add(PALMO) // dal gomito al centro della mano
  const sotto = dalGomito.length()
  const lontano = MathUtils.clamp(meta.length(), Math.abs(sopra - sotto) + 0.01, (sopra + sotto) * 0.999)

  // un triangolo con i lati noti: spalla, gomito, mano
  const verso = meta.clone().normalize()
  const lungo = (lontano * lontano + sopra * sopra - sotto * sotto) / (2 * lontano)
  const sporge = Math.sqrt(Math.max(0, sopra * sopra - lungo * lungo))
  const fuori = new Vector3(0.75 * parte, -0.6, -0.3)
  fuori.addScaledVector(verso, -fuori.dot(verso)).normalize()
  const gomito = verso.clone().multiplyScalar(lungo).addScaledVector(fuori, sporge)
  const allaMano = verso.clone().multiplyScalar(lontano).sub(gomito)
  let quantoSopra = quanto
  let quantoSotto = quanto
  // dritto passerebbe nel velo o nei capelli lunghi: il braccio va di lato e l'avambraccio sale da lì
  const mancaGomito =
    pezzi.testa.userData.largo_basso + LARGO_BRACCIO - Math.abs(braccio.position.x + gomito.x)
  if (alta > 0 && mancaGomito > 0) {
    // se non ci arriva, il braccio si allunga ancora un po'
    const serve = Math.abs(gomito.x) + mancaGomito * alta
    const lungoSopra = MathUtils.clamp(serve / 0.97, sopra, sopra * 1.15)
    quantoSopra = (quanto * lungoSopra) / sopra
    const diLato = Math.min(serve, lungoSopra * 0.97)
    const resto = Math.sqrt(lungoSopra * lungoSopra - diLato * diLato) / Math.hypot(gomito.y, gomito.z)
    gomito.set(diLato * parte, gomito.y * resto, gomito.z * resto)
    allaMano.copy(meta).sub(gomito)
    // la strada è più lunga: l'avambraccio si allunga ancora un po', così la mano arriva in alto lo stesso
    quantoSotto = MathUtils.clamp((quanto * allaMano.length()) / sotto, quanto, quanto * 1.3)
  }

  const drittoSopra = omero.clone().normalize()
  braccio.quaternion.setFromUnitVectors(drittoSopra, gomito.normalize())
  allaMano.applyQuaternion(braccio.quaternion.clone().invert()).normalize()
  avambraccio.quaternion.setFromUnitVectors(dalGomito.normalize(), allaMano)
  avambraccio.position.copy(omero).multiplyScalar(quantoSopra)
  mano.position.copy(ulna).multiplyScalar(quantoSotto)
  mano.rotation.set(gradi(-polso[0]), gradi(polso[2] * parte), gradi(polso[1] * parte))
  allunga(pezzi['manica_braccio_' + lato], quantoSopra)
  allunga(pezzi['manica_avambraccio_' + lato], quantoSotto)
}

/** Come va girata una cosa in mano perché resti dritta rispetto alla persona. */
export function dritto(pezzi: Pezzi, lato: 'sx' | 'dx'): Quaternion {
  const verso = pezzi['braccio_' + lato].quaternion.clone()
  verso.multiply(pezzi['avambraccio_' + lato].quaternion).multiply(pezzi['mano_' + lato].quaternion)
  return verso.invert()
}

// ---------- La faccia ----------

/** Quello che della faccia si muove a poco a poco. */
export interface Faccia {
  apertura: number
  sopracciglia: Tre
  grande: number
}

export const FACCIA_FERMA: Faccia = { apertura: 1, sopracciglia: [0, 0, 0], grande: 1 }

/** `voce` va da 0 a 1 e vince sull'espressione: se parla, la bocca segue la voce. */
function posaFaccia(
  pezzi: Pezzi,
  figura: Figura,
  faccia: Faccia,
  battito: boolean,
  voce: number,
  quota: number,
) {
  const viso = VISI[figura.viso]
  faccia.apertura = MathUtils.lerp(faccia.apertura, viso.apertura, quota)
  faccia.grande = MathUtils.lerp(faccia.grande, viso.grande, quota)
  for (let i = 0; i < 3; i++) {
    faccia.sopracciglia[i] = MathUtils.lerp(faccia.sopracciglia[i], viso.sopracciglia[i], quota)
  }

  pezzi.occhi.visible = viso.occhi === 'aperti'
  pezzi.occhi_chiusi.visible = viso.occhi === 'chiusi'
  pezzi.occhi_felici.visible = viso.occhi === 'felici'
  pezzi.occhi.scale.y = battito ? 0.1 : faccia.apertura
  pezzi.sguardo.rotation.set(gradi(figura.sguardo[1] * -7), gradi(figura.sguardo[0] * 9), 0)

  const [altaSx, altaDx, piega] = faccia.sopracciglia
  const salgono = voce * 0.014
  pezzi.sopracciglio_sx.position.y = pezzi.sopracciglio_sx.userData.altezza + altaSx + salgono
  pezzi.sopracciglio_dx.position.y = pezzi.sopracciglio_dx.userData.altezza + altaDx + salgono
  pezzi.sopracciglio_sx.rotation.z = gradi(-piega)
  pezzi.sopracciglio_dx.rotation.z = gradi(piega)

  const parla = voce > 0.08
  const quale = parla ? 'aperta' : viso.bocca
  for (const nome of BOCCHE) {
    pezzi['bocca_' + nome].visible = nome === quale
  }
  if (parla) {
    pezzi.bocca_aperta.scale.set(0.75 + 0.25 * voce, Math.max(0.15, voce), 1)
  } else {
    pezzi['bocca_' + quale].scale.set(faccia.grande, faccia.grande, 1)
  }
}

// ---------- Tutto insieme ----------

export interface Vita {
  respiro: number // quanto si gonfia adesso
  battito: boolean // le ciglia sono chiuse
  voce: number
  quota: number // da 0 a 1: quanto della faccia nuova si prende in questo fotogramma
}

/** `seduta` e `dietro` sono metri: quanto è alta la sedia da terra, e quanto sta dietro i piedi. */
export function posaPersona(
  pezzi: Pezzi,
  figura: Figura,
  faccia: Faccia,
  vita: Vita,
  seduta: number,
  dietro: number,
) {
  // le gambe non si piegano: se il bacino scende si accorciano, se sono in avanti lo tengono su
  const scende = figura.corpo[1]
  const angolo = Math.min(Math.abs(figura.gamba_sx[0]), Math.abs(figura.gamba_dx[0]))
  const suiPiedi = GAMBA * Math.cos(gradi(angolo)) - GAMBA
  const sullaSedia = figura.seduto * (seduta - SEDUTA_NORMALE)
  const bacino = Math.max(sullaSedia, suiPiedi) + scende
  pezzi.corpo.position.set(figura.corpo[0], bacino, figura.corpo[2] - figura.seduto * dietro)
  pezzi.corpo.rotation.y = gradi(figura.giro)

  let corte = 1
  if (scende < 0 && figura.seduto < 0.5) {
    corte = Math.max(0.4, 1 + scende / GAMBA)
  }
  for (const lato of ['sx', 'dx'] as const) {
    const [avanti, infuori, lunga] = lato === 'sx' ? figura.gamba_sx : figura.gamba_dx
    const parte = lato === 'sx' ? 1 : -1
    const gamba = pezzi['gamba_' + lato]
    gamba.rotation.set(gradi(-avanti), gradi(infuori * parte), 0)
    gamba.scale.y = lunga * corte
  }

  inclina(pezzi.busto, figura.busto)
  inclina(pezzi.testa, figura.testa)
  // schiacciandosi si allarga, come una palla di gomma
  const alto = figura.schiaccia + vita.respiro
  const largo = 1 / Math.sqrt(figura.schiaccia)
  pezzi.busto.scale.set(largo, alto, largo)
  pezzi.testa.position.y = pezzi.testa.userData.altezza + vita.voce * 0.012

  posaBraccio(pezzi, 'sx', figura.mano_sx, figura.polso_sx)
  posaBraccio(pezzi, 'dx', figura.mano_dx, figura.polso_dx)
  posaFaccia(pezzi, figura, faccia, vita.battito, vita.voce, vita.quota)
}

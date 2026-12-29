// La faccia di ognuno: la forma della testa e dove stanno, quanto sono grandi e quanto pendono occhi, sopracciglia, naso
// e bocca. I tratti sono modellati sulla testa tonda: qui si spostano e si riappoggiano sulla pelle, punto per punto.
// Le misure sono dal centro della testa: x di lato, y in alto, z verso chi guarda.
import { BufferAttribute, MathUtils, Matrix4, Vector3 } from 'three'
import type { BufferGeometry, Mesh, Object3D } from 'three'
import type { Avatar } from './api.ts'

type Piega = (punto: Vector3) => void

// ---------- La testa ----------

// Le stesse misure di punto_testa in modelli3d/crea_modelli.py
const LARGA = 0.355
const ALTA = 0.35
const PROFONDA = 0.325
const POTENZA = 2.35

/** Quanto viene avanti la pelle nel punto (x, y) della testa tonda, guardata di fronte. */
function pelle(x: number, y: number): number {
  const guance = Math.exp(-(((y + 0.11) / 0.15) ** 2))
  const largo = x / (1 + 0.05 * guance - 0.03 * Math.max(0, y / ALTA))
  const resto = 1 - Math.abs(largo / LARGA) ** POTENZA - Math.abs(y / ALTA) ** POTENZA
  return PROFONDA * Math.max(0, resto) ** (1 / POTENZA) * (1 + 0.03 * guance)
}

/** Vale 1 all'altezza `y` e si spegne in `largo` metri. */
function vicino(y: number, centro: number, largo: number): number {
  return Math.exp(-(((y - centro) / largo) ** 2))
}

// Come cambia la testa tonda. Solo dalle orecchie in giù: sopra ci stanno i capelli e i cappelli, uguali per tutti
const FORME: Record<string, Piega> = {
  lungo(punto) {
    const giu = MathUtils.smoothstep(-punto.y, 0.02, 0.33)
    punto.x *= 1 - 0.13 * giu
    punto.y *= 1 + 0.1 * giu
  },
  largo(punto) {
    const giu = MathUtils.smoothstep(-punto.y, 0, 0.2)
    punto.x *= 1 + 0.075 * giu
    punto.z *= 1 + 0.02 * giu
    punto.y *= 1 - 0.04 * giu
  },
  ovale(punto) {
    punto.x *= 1 - 0.13 * MathUtils.smoothstep(-punto.y, -0.02, 0.16)
    punto.y *= 1 + 0.07 * MathUtils.smoothstep(-punto.y, 0.05, 0.33)
  },
  squadrato(punto) {
    punto.x *=
      1 + 0.05 * MathUtils.smoothstep(-punto.y, 0.02, 0.14) + 0.29 * MathUtils.smoothstep(-punto.y, 0.1, 0.34)
    punto.y *= 1 - 0.04 * MathUtils.smoothstep(-punto.y, 0.2, 0.34)
  },
  cuore(punto) {
    punto.x *=
      1 -
      0.14 * MathUtils.smoothstep(-punto.y, 0.02, 0.18) -
      0.32 * MathUtils.smoothstep(-punto.y, 0.14, 0.33)
    punto.y *= 1 + 0.08 * MathUtils.smoothstep(-punto.y, 0.1, 0.33)
  },
  paffuto(punto) {
    const guance = vicino(punto.y, -0.17, 0.11)
    punto.x *= 1 + 0.17 * guance
    punto.z *= 1 + 0.05 * guance
  },
  spigoloso(punto) {
    punto.x *= 1 + 0.09 * vicino(punto.y, -0.18, 0.07) - 0.34 * MathUtils.smoothstep(-punto.y, 0.22, 0.34)
    if (punto.z > 0) {
      punto.z += 0.035 * vicino(punto.y, -0.31, 0.06)
    }
  },
}

/**
 * Le due forme che c'erano già muovevano solo la pelle: capelli, occhi e bocca restavano dove sono. Chi le ha salvate
 * deve restare identico, quindi per loro il resto della faccia si piega solo se la persona lo sposta con un cursore.
 */
function soloLaPelle(avatar: Avatar): boolean {
  return avatar.forma_viso === 'lungo' || avatar.forma_viso === 'largo'
}

/** Come faceva il modello di prima: ferme le orecchie, e la luce di quando la testa era tonda. */
function piegaSoloLaPelle(testa: Object3D, centro: Object3D, forma: Piega, nuove: BufferGeometry[]) {
  const maglia = testa.getObjectByProperty('isMesh', true) as Mesh
  const luce = maglia.geometry.attributes.normal
  const senzaOrecchie: Piega = (punto) => {
    if (Math.abs(punto.x) < 0.36 || punto.y < -0.13) {
      forma(punto)
    }
  }
  piegaPezzo(testa, centro, senzaOrecchie, nuove)
  maglia.geometry.setAttribute('normal', luce)
}

// ---------- Dove stanno i tratti ----------

/** Un cursore del profilo va da -100 a 100, e a zero il tratto è com'è nato. */
function tra(cursore: number | undefined, meno: number, piu: number): number {
  const quanto = MathUtils.clamp((cursore ?? 0) / 100, -1, 1)
  return quanto < 0 ? -quanto * meno : quanto * piu
}

interface Posto {
  x: number // metri dal centro: per occhi e sopracciglia vale dalle due parti
  y: number
  grande: number
  giro: number // radianti: in su l'angolo di fuori
}

const NATI = {
  occhi: { x: 0.135, y: -0.041 },
  sopracciglia: { x: 0.14, y: 0.08 },
  naso: { x: 0, y: -0.095 },
  bocca: { x: 0, y: -0.165 },
}
type Tratto = keyof typeof NATI

// Quanto prende ogni forma, grande 1: servono a non farle toccare
const OCCHIO_IN_ALTO: Record<string, number> = {
  grandi: 0.084,
  puntini: 0.021,
  stretti: 0.023,
  assonnati: 0.012,
}
const OCCHIO_DENTRO: Record<string, number> = {
  grandi: 0.06,
  puntini: 0.019,
  felini: 0.062,
  stretti: 0.066,
  assonnati: 0.066,
}
const NASO_IN_BASSO: Record<string, number> = {
  puntino: 0.02,
  patata: 0.057,
  punta: 0.028,
  lungo: 0.05,
  aquilino: 0.04,
}

/** Le misure dei quattro tratti, già tenute lontane tra loro: nessuna combinazione può rompere la faccia. */
export function postiDelViso(avatar: Avatar): Record<Tratto, Posto> {
  const forma = avatar.occhi ?? 'tondi'
  const occhi = {
    x: NATI.occhi.x + tra(avatar.occhi_distanza, -0.05, 0.055),
    y: NATI.occhi.y + tra(avatar.occhi_altezza, -0.05, 0.055),
    grande: 1 + tra(avatar.occhi_grandezza, -0.4, 0.45),
    giro: tra(avatar.occhi_giro, -0.45, 0.45),
  }
  // l'angolo di dentro resta staccato dal naso
  occhi.x = Math.max(occhi.x, (OCCHIO_DENTRO[forma] ?? 0.053) * occhi.grande + 0.022)

  const sopracciglia = {
    x: NATI.sopracciglia.x + (occhi.x - NATI.occhi.x) * 0.7 + tra(avatar.sopracciglia_distanza, -0.028, 0.03),
    y: NATI.sopracciglia.y + (occhi.y - NATI.occhi.y) + tra(avatar.sopracciglia_altezza, -0.045, 0.055),
    grande: 1 + tra(avatar.sopracciglia_grandezza, -0.4, 0.5),
    giro: tra(avatar.sopracciglia_giro, -0.4, 0.4),
  }
  const sopraLOcchio = occhi.y + (OCCHIO_IN_ALTO[forma] ?? 0.055) * occhi.grande
  sopracciglia.y = MathUtils.clamp(sopracciglia.y, sopraLOcchio + 0.026 * sopracciglia.grande, 0.16)

  const naso = {
    x: 0,
    y: NATI.naso.y + tra(avatar.naso_altezza, -0.045, 0.05),
    grande: 1 + tra(avatar.naso_grandezza, -0.4, 0.6),
    giro: 0,
  }
  const bocca = {
    x: 0,
    y: NATI.bocca.y + tra(avatar.bocca_altezza, -0.04, 0.035),
    grande: 1 + tra(avatar.bocca_grandezza, -0.45, 0.45),
    giro: 0,
  }
  const sottoIlNaso = naso.y - (NASO_IN_BASSO[avatar.naso ?? 'bottone'] ?? 0.034) * naso.grande
  bocca.y = MathUtils.clamp(bocca.y, -0.225, sottoIlNaso - 0.02 * bocca.grande)
  return { occhi, sopracciglia, naso, bocca }
}

/** Sposta un tratto dal posto in cui è nato a quello nuovo. Quanto sporgeva dalla pelle, tanto sporge lì. */
function sposta(nato: { x: number; y: number }, posto: Posto, forma: Piega | undefined): Piega {
  const seno = Math.sin(posto.giro)
  const coseno = Math.cos(posto.giro)
  return (punto) => {
    const lato = nato.x > 0 && punto.x < 0 ? -1 : 1 // l'occhio destro è lo specchio del sinistro
    const sporge = punto.z - pelle(punto.x, punto.y)
    const x = (punto.x * lato - nato.x) * posto.grande
    const y = (punto.y - nato.y) * posto.grande
    punto.x = lato * (posto.x + x * coseno - y * seno)
    punto.y = posto.y + x * seno + y * coseno
    punto.z = pelle(punto.x, punto.y)
    forma?.(punto)
    punto.z += sporge * posto.grande
  }
}

// ---------- Piegare un pezzo ----------

const PASSO = 0.002 // metri: per sapere da che parte guarda la pelle dopo la piega

/**
 * Cambia tutti i punti di `pezzo` con `piega`, che ragiona dal centro della testa. `perno` sposta anche il punto attorno
 * a cui il pezzo si muove. Le forme nuove sono solo di questa persona: finiscono in `nuove`, per buttarle quando se ne va.
 */
function piegaPezzo(
  pezzo: Object3D,
  centro: Object3D,
  piega: Piega,
  nuove: BufferGeometry[],
  perno?: Vector3,
) {
  centro.updateWorldMatrix(true, false)
  pezzo.updateWorldMatrix(true, true)
  const dalMondo = centro.matrixWorld.clone().invert()
  const maglie: { maglia: Mesh; prima: Matrix4 }[] = []
  pezzo.traverse((nodo) => {
    if ((nodo as Mesh).isMesh) {
      maglie.push({ maglia: nodo as Mesh, prima: dalMondo.clone().multiply(nodo.matrixWorld) })
    }
  })
  if (perno !== undefined) {
    pezzo.position.copy(pezzo.parent!.worldToLocal(perno.clone().applyMatrix4(centro.matrixWorld)))
    pezzo.userData.altezza = pezzo.position.y // le espressioni partono da qui
    pezzo.updateWorldMatrix(true, true)
  }
  for (const { maglia, prima } of maglie) {
    const dopo = dalMondo.clone().multiply(maglia.matrixWorld).invert()
    maglia.geometry = piegaForma(maglia.geometry, prima, dopo, piega)
    nuove.push(maglia.geometry)
  }
}

function piegaForma(forma: BufferGeometry, prima: Matrix4, dopo: Matrix4, piega: Piega): BufferGeometry {
  const { position, normal } = forma.attributes
  const posti = new Float32Array(position.count * 3)
  const normali = new Float32Array(position.count * 3)
  const punto = new Vector3()
  const verso = new Vector3()
  const lungo = new Vector3()
  const largo = new Vector3()
  for (let i = 0; i < position.count; i++) {
    punto.fromBufferAttribute(position, i).applyMatrix4(prima)
    verso.fromBufferAttribute(normal, i).transformDirection(prima)
    // due passi sulla pelle attorno al punto: dopo la piega dicono da che parte guarda
    lungo.set(-verso.y, verso.x, 0)
    if (lungo.lengthSq() < 0.01) {
      lungo.set(0, -verso.z, verso.y)
    }
    lungo.normalize()
    largo.crossVectors(verso, lungo).multiplyScalar(PASSO).add(punto)
    lungo.multiplyScalar(PASSO).add(punto)
    piega(punto)
    piega(lungo)
    piega(largo)
    lungo.sub(punto)
    largo.sub(punto)
    verso
      .crossVectors(lungo, largo)
      .transformDirection(dopo)
      .toArray(normali, i * 3)
    punto.applyMatrix4(dopo).toArray(posti, i * 3)
  }
  const nuova = forma.clone()
  nuova.setAttribute('position', new BufferAttribute(posti, 3))
  nuova.setAttribute('normal', new BufferAttribute(normali, 3))
  nuova.computeBoundingSphere()
  return nuova
}

// ---------- La faccia intera ----------

// Dove può stare il neo. Nel modello è vicino al labbro
const NEI: Record<string, { x: number; y: number }> = {
  guancia: { x: -0.2, y: -0.1 },
  labbro: { x: 0.088, y: -0.142 },
  mento: { x: -0.06, y: -0.245 },
  occhio: { x: 0.2, y: -0.091 },
}

const BAFFI = ['baffi', 'baffi_sottili', 'baffi_manubrio']
const BAFFI_NATI = { x: 0, y: -0.14 }

// Mezza larghezza delle bocche più larghe del sorriso: la barba deve lasciarle libere
const BOCCA_LARGA: Record<string, number> = { larga: 0.102, denti: 0.08, storta: 0.078 }
const BUCO = 0.076 // metri: la bocca più larga che sta nel buco della barba com'è nata

/** I baffi stanno tra il naso e la bocca; una barba segue solo la bocca, e sotto resta attaccata al mento. */
function piegaBarba(avatar: Avatar, bocca: Posto, forma: Piega | undefined): Piega {
  const scende = bocca.y - NATI.bocca.y
  if (BAFFI.includes(avatar.barba ?? '')) {
    const grande = Math.sqrt(bocca.grande)
    return sposta(BAFFI_NATI, { x: 0, y: BAFFI_NATI.y + scende, grande, giro: 0 }, forma)
  }
  const largaBocca = (BOCCA_LARGA[avatar.bocca ?? 'sorriso'] ?? 0.066) * bocca.grande
  const inPiu = Math.max(0, largaBocca / BUCO - 1)
  return (punto) => {
    const prima = pelle(punto.x, punto.y)
    const dallaBocca = Math.hypot(punto.x / 0.092, (punto.y - NATI.bocca.y) / 0.054)
    const allarga = inPiu * (1 - MathUtils.smoothstep(dallaBocca, 1, 3))
    punto.x *= 1 + allarga
    punto.y += (punto.y - NATI.bocca.y) * allarga * 0.4
    punto.y += scende * vicino(punto.y, NATI.bocca.y, 0.09) * vicino(punto.x, 0, 0.16)
    punto.z += pelle(punto.x, punto.y) - prima
    forma?.(punto)
  }
}

/** I capelli seguono le guance; quello che scende sotto il mento resta com'è. */
function piegaCapelli(forma: Piega): Piega {
  const prima = new Vector3()
  return (punto) => {
    prima.copy(punto)
    forma(punto)
    punto.lerp(prima, MathUtils.smoothstep(-prima.y, 0.18, 0.38))
  }
}

/** Dà la forma alla testa e mette ogni tratto al suo posto. Torna le forme nuove, da liberare alla fine. */
export function modellaViso(
  pezzi: Record<string, Object3D>,
  capelli: Object3D,
  avatar: Avatar,
): BufferGeometry[] {
  const nuove: BufferGeometry[] = []
  const centro = pezzi.aggancio_testa
  const forma = FORME[avatar.forma_viso ?? 'tondo']
  const posti = postiDelViso(avatar)
  const metti = (nome: string, tratto: Tratto, perno?: Vector3) => {
    const { x, y, grande, giro } = posti[tratto]
    const fermo = x === NATI[tratto].x && y === NATI[tratto].y && grande === 1 && giro === 0
    if (fermo && (forma === undefined || soloLaPelle(avatar))) {
      return // è già dov'è nato
    }
    piegaPezzo(pezzi[nome], centro, sposta(NATI[tratto], posti[tratto], forma), nuove, perno)
  }

  if (forma !== undefined) {
    piegaPezzo(pezzi.guance, centro, forma, nuove)
    if (soloLaPelle(avatar)) {
      piegaSoloLaPelle(pezzi.testa_pelle, centro, forma, nuove)
    } else {
      piegaPezzo(pezzi.testa_pelle, centro, forma, nuove)
      piegaPezzo(capelli, centro, piegaCapelli(forma), nuove)
      piegaPezzo(pezzi.lentiggini, centro, forma, nuove)
    }
  }
  const { occhi, sopracciglia, bocca } = posti
  if (avatar.nei !== undefined && NEI[avatar.nei] !== undefined) {
    const neo = { ...NEI[avatar.nei], grande: 1, giro: 0 }
    if (avatar.nei === 'occhio') {
      neo.x = occhi.x + 0.03 + 0.035 * occhi.grande // sotto l'angolo di fuori, dovunque sia
      neo.y = occhi.y - 0.01 - 0.04 * occhi.grande
    }
    piegaPezzo(pezzi.neo, centro, sposta(NEI.labbro, neo, forma), nuove)
  }
  for (const nome of ['occhi', 'occhi_chiusi', 'occhi_felici']) {
    metti(nome, 'occhi', new Vector3(0, occhi.y, 0.3))
  }
  metti('sopracciglio_sx', 'sopracciglia', new Vector3(sopracciglia.x, sopracciglia.y, 0.3))
  metti('sopracciglio_dx', 'sopracciglia', new Vector3(-sopracciglia.x, sopracciglia.y, 0.3))
  metti('naso', 'naso')
  metti('bocca', 'bocca', new Vector3(0, bocca.y, 0.3))
  if (pezzi.barba !== undefined) {
    piegaPezzo(pezzi.barba, centro, piegaBarba(avatar, bocca, forma), nuove)
  }
  return nuove
}

const LENTE = 0.225 // metri dal centro: dove finiscono le lenti e cominciano le stanghette

/** Gli occhiali vanno dove sono gli occhi e si allargano con loro; le stanghette restano ai lati della testa. */
function piegaOcchiali(occhi: Posto, forma: Piega | undefined): Piega {
  const largo = MathUtils.clamp(occhi.x / NATI.occhi.x, 0.88, 1.25)
  const tempia = new Vector3(LARGA, NATI.occhi.y, 0)
  forma?.(tempia)
  const indietro = Math.min(0, pelle(occhi.x, occhi.y) - pelle(NATI.occhi.x, NATI.occhi.y))
  return (punto) => {
    const stanghetta = MathUtils.smoothstep(Math.abs(punto.x), LENTE, LARGA)
    punto.x *= MathUtils.lerp(largo, tempia.x / LARGA, stanghetta)
    punto.y += occhi.y - NATI.occhi.y
    punto.z += indietro * (1 - stanghetta)
  }
}

/** Quello che si porta in testa segue la faccia: senza, un berretto uscirebbe da una guancia stretta. */
export function piegaAccessorio(
  accessorio: Object3D,
  posto: 'testa' | 'viso',
  pezzi: Record<string, Object3D>,
  avatar: Avatar,
  nuove: BufferGeometry[],
) {
  const forma = FORME[avatar.forma_viso ?? 'tondo']
  const { occhi } = postiDelViso(avatar)
  const spostati = occhi.x !== NATI.occhi.x || occhi.y !== NATI.occhi.y
  const segue = forma !== undefined && !soloLaPelle(avatar)
  if (posto === 'viso' && (segue || spostati)) {
    piegaPezzo(accessorio, pezzi.aggancio_testa, piegaOcchiali(occhi, forma), nuove)
  }
  if (posto === 'testa' && segue) {
    piegaPezzo(accessorio, pezzi.aggancio_testa, forma, nuove)
  }
}

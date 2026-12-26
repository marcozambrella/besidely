// Dalla figura, che è fatta di numeri, ai pezzi in 3D: gomiti, ginocchia, faccia e bacino.
// Davanti è +z, la sua sinistra è +x. I nomi dei pezzi e le misure delle ossa li dà modelli3d/crea_persone.py.
import { MathUtils, Quaternion, Vector3 } from 'three'
import type { Mesh, Object3D } from 'three'
import { VISI } from './animazioni.ts'
import type { Figura } from './animazioni.ts'

export type Pezzi = Record<string, Object3D>

type Tre = [number, number, number]

const GIU = new Vector3(0, -1, 0) // braccia e gambe, a riposo, pendono dritte

const ANCHE = 0.4 // dal bacino a terra
const GAMBA = 0.335 // dal bacino alla caviglia, dritta
const SOPRA_LA_SEDIA = 0.1 // da seduti, dal centro del bacino alla sedia
export const SEDUTA_NORMALE = ANCHE - SOPRA_LA_SEDIA // sedendosi a questa altezza il bacino non sale e non scende
const SEDUTA_ALTA = 0.36 // da qui in su gli stinchi pendono dal bordo; più in basso i piedi stanno sul cuscino
const PALMO = new Vector3(0, -0.062, 0.012) // dal polso al centro della mano
const TESTA_NUDA = 0.36 // mezza larghezza della testa, orecchie comprese
const BOCCHE = ['chiusa', 'aperta', 'tonda', 'dritta', 'triste', 'incerta', 'lingua']

function gradi(quanti: number): number {
  return MathUtils.degToRad(quanti)
}

/** [si china in avanti, si piega a sinistra, si gira a sinistra] */
function inclina(pezzo: Object3D, angoli: Tre) {
  pezzo.rotation.set(gradi(angoli[0]), gradi(angoli[2]), gradi(-angoli[1]))
}

// ---------- Le braccia ----------

/** Quante volte la pancia è più larga e più profonda di quella di una persona snella, e che cosa ha sotto. */
interface Pancia {
  largo: number
  profondo: number
  svasato: number // metri dal centro, di fianco, di una gonna o di un camice con la mano accanto; 0 se non c'è
}

/** Quanto sta dentro (meno di 1) o fuori (più di 1) da una forma tonda un po' squadrata. */
function lontananza(punto: Vector3, largo: number, alto: number, profondo: number): number {
  const potenza = 2.35 // la stessa di punto_testa in crea_modelli.py
  const somma =
    Math.abs(punto.x / largo) ** potenza +
    Math.abs(punto.y / alto) ** potenza +
    Math.abs(punto.z / profondo) ** potenza
  return somma ** (1 / potenza)
}

/** Quanto è larga sotto le orecchie la testa con quello che porta (velo, capelli lunghi, cuffie): la mano ci sta fuori. */
export function misuraTesta(pezzi: Pezzi) {
  pezzi.corpo.updateMatrixWorld(true)
  const inTesta = pezzi.aggancio_testa.matrixWorld.clone().invert()
  const punto = new Vector3()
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
      if (punto.y > -0.35 && punto.y < 0.05) {
        largoBasso = Math.max(largoBasso, inFuori)
      }
    }
  })
  pezzi.testa.userData.largo_basso = largoBasso
}

/** Se la mano finirebbe dentro la testa o dentro la pancia, la porta sulla superficie. */
function tieniFuori(mano: Vector3, testa: Object3D, pancia: Pancia, inPiu = 0) {
  // la testa: 0.3 sopra il collo c'è il suo centro. Le misure hanno già dentro lo spessore della mano
  const grande = testa.scale.x
  const centro = new Vector3(0, 0.3 * grande, 0).applyQuaternion(testa.quaternion).add(testa.position)
  const dallaTesta = mano.clone().sub(centro).applyQuaternion(testa.quaternion.clone().invert())
  const quanto = lontananza(dallaTesta, 0.425 * grande + inPiu, 0.4 * grande + inPiu, 0.385 * grande + inPiu)
  if (quanto < 1) {
    dallaTesta.divideScalar(Math.max(0.1, quanto)).applyQuaternion(testa.quaternion)
    mano.copy(dallaTesta.add(centro))
  }
  if (mano.y > -0.05 && mano.y < 0.46) {
    const dallaPancia = Math.hypot(mano.x / (0.29 * pancia.largo), mano.z / (0.25 * pancia.profondo))
    if (dallaPancia < 1) {
      mano.x = mano.x / Math.max(0.1, dallaPancia)
      mano.z = mano.z / Math.max(0.1, dallaPancia)
    }
  } else if (pancia.svasato > 0 && mano.y <= -0.05) {
    const dallaStoffa = Math.hypot(mano.x / pancia.svasato, mano.z / (pancia.svasato * 0.87))
    if (dallaStoffa < 1) {
      mano.x = mano.x / Math.max(0.1, dallaStoffa)
      mano.z = mano.z / Math.max(0.1, dallaStoffa)
    }
  }
}

/**
 * Un osso doppio, braccio o gamba: dove va il gomito perché la punta arrivi in `meta`. Le due ossa non si allungano
 * mai: se la meta è troppo lontana ci si ferma prima, nella stessa direzione. `piega` è da che parte esce il gomito.
 */
function trovaGomito(meta: Vector3, primo: number, secondo: number, piega: Vector3): Vector3 {
  const lontano = MathUtils.clamp(meta.length(), Math.abs(primo - secondo) + 0.01, (primo + secondo) * 0.999)
  const verso = meta.clone().normalize() // una copia: meta qui sotto cambia lunghezza
  meta.copy(verso).multiplyScalar(lontano)
  const lungo = (lontano * lontano + primo * primo - secondo * secondo) / (2 * lontano)
  const sporge = Math.sqrt(Math.max(0, primo * primo - lungo * lungo))
  const fuori = piega.addScaledVector(verso, -piega.dot(verso)).normalize()
  return verso.clone().multiplyScalar(lungo).addScaledVector(fuori, sporge)
}

/**
 * Porta la mano in un punto. Quando la mano va in alto prima sale la spalla, come fa chiunque; se ha di fianco dei
 * capelli gonfi o un velo, il braccio ci gira attorno.
 */
function posaBraccio(pezzi: Pezzi, lato: 'sx' | 'dx', dove: Tre, polso: Tre, schiaccia: number) {
  const parte = lato === 'sx' ? 1 : -1
  const braccio = pezzi['braccio_' + lato]
  const avambraccio = pezzi['avambraccio_' + lato]
  const mano = pezzi['mano_' + lato]
  const omero = avambraccio.userData.riposo as Vector3 // dalla spalla al gomito
  const allaMano = (mano.userData.riposo as Vector3).clone().add(PALMO) // dal gomito al centro della mano

  const meta = new Vector3(dove[0] * parte, dove[1], dove[2])
  if (pezzi.corpo.userData.carico && dove[2] < -0.02 && dove[1] < 0.44) {
    // con uno zaino o un mantello le mani non vanno dietro la schiena: si fermano sui fianchi
    meta.x = Math.max(dove[0], 0.32) * parte
    meta.z = -0.02
  }
  const vicinoAllaTesta = MathUtils.smoothstep(dove[1], 0.44, 0.56)
  const misura = MathUtils.lerp(1, 1 / pezzi.corpo.userData.alto, vicinoAllaTesta) // la testa è grande uguale per tutti
  const collo = pezzi.testa.userData.altezza
  meta.set(meta.x * misura, collo + (meta.y - collo) * misura, meta.z * misura)
  const pancia = pezzi.corpo.userData.pancia as Pancia
  tieniFuori(meta, pezzi.testa, pancia)
  const alta = MathUtils.smoothstep(dove[1], 0.45, 0.85)
  const accanto = alta * MathUtils.smoothstep(dove[0], 0.3, 0.42) // di fianco alla testa, non davanti al viso
  braccio.position.copy(braccio.userData.riposo)
  braccio.position.x += parte * 0.012 * alta
  braccio.position.y =
    braccio.position.y * schiaccia + 0.11 * accanto * MathUtils.smoothstep(dove[1], 0.6, 0.92)
  // Il gomito: in basso e in fuori con la mano davanti, tutto in fuori con la mano in alto.
  // Il braccio non si allunga: se mano e avambraccio non ci stanno, la mano va nel punto libero più vicino.
  const piega = new Vector3((0.75 + 0.6 * accanto) * parte, -0.6 + 0.3 * accanto, -0.3 + 0.55 * accanto)
  const folti = MathUtils.clamp(pezzi.testa.userData.largo_basso - TESTA_NUDA, 0, 0.08) // velo e capelli lunghi
  let gomito = new Vector3()
  for (let volta = 0; volta < 5; volta++) {
    tieniFuori(meta, pezzi.testa, pancia, folti)
    meta.sub(braccio.position)
    gomito = trovaGomito(meta, omero.length(), allaMano.length(), piega.clone())
    const aMeta = gomito.clone().lerp(meta, 0.35).add(braccio.position) // a metà avambraccio
    const libero = aMeta.clone()
    tieniFuori(libero, pezzi.testa, pancia)
    if (volta < 4) {
      meta.add(braccio.position).addScaledVector(libero.sub(aMeta), 1.6)
    }
  }
  const verso = meta.sub(gomito)
  braccio.quaternion.setFromUnitVectors(GIU, gomito.normalize())
  verso.applyQuaternion(braccio.quaternion.clone().invert()).normalize()
  avambraccio.quaternion.setFromUnitVectors(allaMano.normalize(), verso)
  mano.rotation.set(gradi(-polso[0]), gradi(polso[2] * parte), gradi(polso[1] * parte))
}

/** Come va girata una cosa in mano perché resti dritta rispetto alla persona. */
export function dritto(pezzi: Pezzi, lato: 'sx' | 'dx'): Quaternion {
  const verso = pezzi['braccio_' + lato].quaternion.clone()
  verso.multiply(pezzi['avambraccio_' + lato].quaternion).multiply(pezzi['mano_' + lato].quaternion)
  return verso.invert()
}

// ---------- Le gambe ----------

// Come tiene le gambe da seduto: ognuno ha il suo modo
export type Gambe = 'dritte' | 'aperte' | 'incrociate' | 'una_avanti'
export const MODI_GAMBE: Gambe[] = ['dritte', 'aperte', 'incrociate', 'una_avanti']

const PASSO_CON_GONNA = 0.5 // a passi lunghi le ginocchia bucano la stoffa

/** Lo stesso passo, più corto: la gamba va meno avanti, meno in fuori e si piega di meno. */
function accorcia([avanti, infuori, lunga]: Tre, quanto: number): Tre {
  return [avanti * quanto, infuori * quanto, 1 - (1 - lunga) * quanto]
}

const SUL_CUSCINO = 0.31 // fin qui è un cuscino per terra, senza schienale; da qui alle sedie, un sacco morbido

/**
 * Quanti metri ci si siede più avanti del centro. Sulle poltrone le gambe sono più corte del cuscino, e i piedi ci
 * finivano dentro; chi ha qualcosa sulla schiena va ancora più avanti, se no buca lo schienale.
 */
function versoIlBordo(seduta: number, carico: boolean): number {
  if (seduta <= SUL_CUSCINO) {
    return 0
  }
  let avanti = 0.08
  if (carico) {
    avanti += 0.06
  }
  if (seduta <= SEDUTA_ALTA) {
    avanti += 0.08 // lo schienale di un sacco viene più avanti
  }
  return avanti
}

/** Quanto si piegano i vestiti da seduti: sui cuscini bassi le ginocchia sono più su, e l'orlo ci sale sopra. */
export function piegaVestiti(seduto: number, seduta: number): number {
  if (seduta > SEDUTA_ALTA) {
    return seduto
  }
  return seduto * 1.4
}

/** Dal bacino alla caviglia, per chi è seduto. `avanti` è l'angolo della figura: 84 è a riposo, di più è un calcio. */
function cavigliaSeduta(avanti: number, parte: number, pendono: boolean, modo: Gambe): Vector3 {
  const calcio = avanti - 84
  if (pendono) {
    // la coscia sulla sedia e lo stinco giù dal bordo
    let stinco = 9 + calcio * 1.1
    let fuori = 0.01
    if (modo === 'aperte') fuori = 0.045
    if (modo === 'una_avanti' && parte > 0) stinco += 26
    if (modo === 'incrociate') {
      // una passa davanti all'altra, che resta indietro sotto la sedia: allo stesso posto si fonderebbero
      fuori = parte > 0 ? -0.14 : 0.03
      stinco += parte > 0 ? 36 : -14
    }
    const coscia = gradi(88 + calcio * 0.3)
    return new Vector3(
      parte * fuori,
      -0.18 * Math.cos(coscia) - 0.155 * Math.cos(gradi(stinco)),
      0.18 * Math.sin(coscia) + 0.155 * Math.sin(gradi(stinco)),
    )
  }
  // i piedi appoggiati sul cuscino, o per terra, e le ginocchia su
  const suola = 0.065 - SOPRA_LA_SEDIA
  if (modo === 'incrociate')
    return parte > 0 ? new Vector3(-0.13, suola + 0.01, 0.27) : new Vector3(0.06, suola + 0.01, 0.16)
  if (modo === 'una_avanti' && parte > 0) return new Vector3(0.02, suola, 0.32 + calcio * 0.002)
  return new Vector3(parte * (modo === 'aperte' ? 0.05 : 0.015), suola, 0.27 + calcio * 0.002)
}

function posaGamba(
  pezzi: Pezzi,
  lato: 'sx' | 'dx',
  [avanti, infuori, lunga]: Tre,
  seduto: number,
  pendono: boolean,
  modo: Gambe,
  scende: number,
) {
  const parte = lato === 'sx' ? 1 : -1
  const gamba = pezzi['gamba_' + lato]
  const stinco = pezzi['stinco_' + lato]
  const piede = pezzi['piede_' + lato]
  const coscia = (stinco.userData.riposo as Vector3).length()
  const tibia = (piede.userData.riposo as Vector3).length()

  // in piedi: se il bacino scende le ginocchia si piegano e i piedi restano dove sono
  const meta = new Vector3(
    parte * GAMBA * lunga * Math.sin(gradi(infuori)),
    -GAMBA * lunga * Math.cos(gradi(avanti)) - scende,
    GAMBA * lunga * Math.sin(gradi(avanti)),
  )
  meta.lerp(cavigliaSeduta(avanti, parte, pendono, modo), seduto)
  const sedutoCosi = modo === 'incrociate' && !pendono // le ginocchia vanno in fuori, come i sarti
  const piega = new Vector3(parte * (sedutoCosi ? 1.6 * seduto : 0.12), 0.7 * seduto, 1)
  const ginocchio = trovaGomito(meta, coscia, tibia, piega)
  const verso = meta.sub(ginocchio)
  gamba.quaternion.setFromUnitVectors(GIU, ginocchio.normalize())
  verso.applyQuaternion(gamba.quaternion.clone().invert()).normalize()
  stinco.quaternion.setFromUnitVectors(GIU, verso)

  // il piede guarda sempre avanti, con la punta un po' in fuori: non segue lo stinco
  const punta = MathUtils.lerp(avanti * 0.35, pendono ? 8 + (avanti - 84) * 0.8 : -4, seduto)
  let inFuori = 9 + 7 * seduto
  if (modo === 'incrociate') inFuori = MathUtils.lerp(9, sedutoCosi ? 48 : 2, seduto)
  piede.rotation.set(gradi(-punta), gradi(inFuori * parte), 0, 'YXZ')
  piede.quaternion.premultiply(gamba.quaternion.clone().multiply(stinco.quaternion).invert())
}

// ---------- La faccia ----------

/** Quello che della faccia si muove a poco a poco. */
export interface Faccia {
  apertura: number
  sopracciglia: Tre
  grande: number
}

export const FACCIA_FERMA: Faccia = { apertura: 1, sopracciglia: [0, 0, 0], grande: 1 }

/**
 * Gli occhi girano intorno al centro della testa, ma la testa non è una palla: di lato e in basso la faccia
 * sporge di più, e gli occhi ci finivano dentro per metà. Quindi, girando, vengono anche un po' avanti.
 */
function posaSguardo(pezzi: Pezzi, sguardo: Figura['sguardo']) {
  const [lato, alto] = sguardo
  const inBasso = Math.max(0, -alto)
  let quantoAlto = 7
  if (alto < 0) {
    quantoAlto = 5
  }
  pezzi.sguardo.rotation.set(gradi(alto * -quantoAlto), gradi(lato * 7), 0)
  pezzi.sguardo.position.z = Math.abs(lato) * 0.008 + inBasso * 0.01
}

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

  // le ciglia che battono sono occhi chiusi veri: gli occhi aperti schiacciati lasciavano una fessura bianca
  let occhi = viso.occhi
  if (battito && occhi === 'aperti') {
    occhi = 'chiusi'
  }
  pezzi.occhi.visible = occhi === 'aperti'
  pezzi.occhi_chiusi.visible = occhi === 'chiusi'
  pezzi.occhi_felici.visible = occhi === 'felici'
  pezzi.occhi.scale.y = faccia.apertura
  posaSguardo(pezzi, figura.sguardo)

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
  // il bacino: se una gamba va in avanti si abbassa quanto basta perché il piede tocchi terra
  const { alto: statura, modo_gambe } = pezzi.corpo.userData
  let scende = figura.corpo[1]
  if (pezzi.gonna !== undefined) {
    // con la gonna ci si piega poco: le ginocchia la bucavano e l'orlo finiva nel pavimento
    if (scende < 0) {
      scende *= MathUtils.lerp(0.2, 1, figura.seduto)
    }
    // chinandosi la gonna segue un po' il busto, se no dietro resta aperta
    pezzi.gonna.rotation.x = gradi(figura.busto[0] * 0.35 * (1 - figura.seduto))
  }
  const angolo = Math.min(Math.abs(figura.gamba_sx[0]), Math.abs(figura.gamba_dx[0]))
  const suiPiedi = (GAMBA * Math.cos(gradi(angolo)) - GAMBA) * (1 - figura.seduto)
  const sullaSedia = figura.seduto * (seduta - SEDUTA_NORMALE * statura)
  const avanti = versoIlBordo(seduta, pezzi.corpo.userData.carico)
  pezzi.corpo.position.set(
    figura.corpo[0],
    sullaSedia + (suiPiedi + scende) * statura,
    figura.corpo[2] - figura.seduto * (dietro - avanti),
  )
  pezzi.corpo.rotation.y = gradi(figura.giro)
  const piegate = Math.min(0, scende) * (1 - figura.seduto)
  const pendono = seduta > SEDUTA_ALTA
  let passo = 1
  if (pezzi.gonna !== undefined) {
    passo = MathUtils.lerp(PASSO_CON_GONNA, 1, figura.seduto)
  }
  const gambaSx = accorcia(figura.gamba_sx, passo)
  const gambaDx = accorcia(figura.gamba_dx, passo)
  posaGamba(pezzi, 'sx', gambaSx, figura.seduto, pendono, modo_gambe, piegate)
  posaGamba(pezzi, 'dx', gambaDx, figura.seduto, pendono, modo_gambe, piegate)

  inclina(pezzi.busto, figura.busto)
  inclina(pezzi.testa, figura.testa)
  // schiacciandosi il busto si allarga, come una palla di gomma. Le braccia no: restano della loro misura
  const alto = figura.schiaccia + vita.respiro
  const largo = 1 / Math.sqrt(figura.schiaccia)
  pezzi.tronco.scale.set(largo, alto, largo)
  pezzi.testa.scale.set(largo, 1 + (alto - 1) * 0.6, largo).divideScalar(statura)
  pezzi.testa.position.y = pezzi.testa.userData.altezza * alto + vita.voce * 0.012

  posaBraccio(pezzi, 'sx', figura.mano_sx, figura.polso_sx, alto)
  posaBraccio(pezzi, 'dx', figura.mano_dx, figura.polso_dx, alto)
  posaFaccia(pezzi, figura, faccia, vita.battito, vita.voce, vita.quota)
}

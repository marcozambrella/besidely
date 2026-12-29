// Come si costruisce una persona: quali file servono, di che colore sono e a che osso si attacca ogni pezzo.
// Le persone le crea modelli3d/crea_persone.py, cappelli e accessori crea_modelli.py: qui si cercano gli stessi nomi.
import { Color, Group, MathUtils, MeshDepthMaterial, Vector3 } from 'three'
import type { Mesh, MeshStandardMaterial, Object3D, SkinnedMesh } from 'three'
import { clone } from 'three/addons/utils/SkeletonUtils.js'
import type { Avatar } from './api.ts'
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
  vestitoDi,
} from './aspetto.ts'
import { misuraTesta } from './corpo.ts'
import type { Pezzi } from './corpo.ts'
import { indirizzoModello } from './modelli.ts'

// ---------- Colori ----------

const PANTALONI = '#3F5573' // se il profilo non ha un colore
const CREMA = '#F3E7D3'
const SCARPE_ROSSE = '#BC6350'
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

/** I file che servono per questo avatar: corpo, occhi, capelli, vestito e scarpe, poi gli accessori. */
export function modelliDi(avatar: Avatar): string[] {
  const capelli = scelto(CAPELLI, avatar.capelli, 'corti')
  const indirizzi = [
    indirizzoModello('persona'),
    indirizzoModello('occhi_' + scelto(OCCHI, avatar.occhi, 'tondi')),
    indirizzoModello('chioma_' + capelli),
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
const MANTELLI = ['mantello', 'mantello_festa'] // da seduti si raccolgono: stesso collo e stessa lunghezza

// Quello che sta sopra i capelli è fatto per i capelli lisci: su quelli più gonfi sale di qualche centimetro, o affonda
const RIALZI: Record<string, Record<string, number>> = {
  fiocco: { ciuffo: 0.06, lunghi: 0.035, ricci: 0.05, afro: 0.03 },
  corona: { ciuffo: 0.06, rasati: 0.035, ricci: 0.11, afro: 0.1, codini: 0.12 },
  corona_di_carta: { ciuffo: 0.06, rasati: 0.05, ricci: 0.13, afro: 0.12, codini: 0.12 },
  cappello_festa: { corti: 0.02, ciuffo: 0.08, rasati: 0.06, ricci: 0.14, afro: 0.13, caschetto: 0.02 },
  orecchie_da_gatto: { ciuffo: 0.04, ricci: 0.08, afro: 0.05 },
}
// Tra i due codini ci sta solo una corona piccola; attorno ai ricci serve un archetto più largo
const MISURE: Record<string, Record<string, number>> = {
  corona: { codini: 0.72 },
  corona_di_carta: { codini: 0.66 },
  cuffie: { ricci: 1.13, afro: 1.13 },
}
const GONFI = ['ricci', 'afro'] // le cuffie li premono un po', come succede davvero
const DIETRO_I_CODINI = MathUtils.degToRad(-38) // l'archetto delle cuffie passa dietro, le coppe restano sulle orecchie
const VERSO_FIOCCO = new Vector3(0.36, 0.77, 0.53) // dal centro della testa a dove sta il fiocco
const IN_ALTO = new Vector3(0, 1, 0)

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

const SENZA_FILO = ['occhi', 'iride']
// L'ombra di queste cose è già dentro quella della persona: disegnarla due volte costa e non si vede
const SENZA_OMBRA = [
  ...SENZA_FILO,
  'sopracciglia',
  'lentiggini',
  'bocca',
  'denti',
  'lingua',
  'bordi',
  'metallo',
  'gomma',
  'suola',
]

// Un materiale usato da pezzi con e senza forme nascoste fa ricontrollare tutto a three.js a ogni disegno:
// su un telefono sono 5 millisecondi a fotogramma. Quindi uno per ogni numero di forme, anche per l'ombra
const OMBRE_CON_FORME = [new MeshDepthMaterial(), new MeshDepthMaterial(), new MeshDepthMaterial()]

/** Una copia dei pezzi: il file è caricato una volta sola, ma ogni avatar ha i suoi angoli e i suoi colori. */
export function copia(modello: Object3D, colori: Record<string, string>, filo = 0): Object3D {
  const copiato = clone(modello) // clone(true) di three.js lascerebbe Sid attaccato alle ossa dell'originale
  const miei: Record<string, MeshStandardMaterial> = {}
  copiato.traverse((nodo) => {
    const maglia = nodo as Mesh
    if (!maglia.isMesh) {
      return
    }
    const materiale = maglia.material as MeshStandardMaterial
    maglia.castShadow = !SENZA_OMBRA.includes(materiale.name)
    maglia.receiveShadow = true
    if (colori[materiale.name] === undefined && filo === 0) {
      return
    }
    let forme = 0
    if (maglia.morphTargetInfluences !== undefined) {
      forme = maglia.morphTargetInfluences.length
      maglia.customDepthMaterial = OMBRE_CON_FORME[forme]
    }
    const quale = materiale.uuid + forme
    if (miei[quale] === undefined) {
      const mio = materiale.clone()
      if (colori[materiale.name] !== undefined) {
        mio.color.set(colori[materiale.name])
      }
      if (filo > 0 && !SENZA_FILO.includes(materiale.name)) {
        filoDiLuce(mio, filo)
      }
      miei[quale] = mio
    }
    maglia.material = miei[quale]
  })
  return copiato
}

/** Le ossa di Sid hanno un'immagine loro nella scheda grafica: quando se ne va bisogna toglierla. */
export function liberaOssa(corpo: Object3D) {
  corpo.traverse((nodo) => {
    const pelle = nodo as SkinnedMesh
    if (pelle.isSkinnedMesh) {
      pelle.skeleton.dispose()
    }
  })
}

export function trovaPezzi(radice: Object3D): Pezzi {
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
export function deforma(pezzo: Object3D | undefined, nome: string, quanto: number) {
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

/** Nel seme dell'occhio il colore scelto va più scuro, così resta opaco come il viso. */
function coloreDegliOcchi(scelta: string | undefined): string {
  if (scelta !== undefined && scelta.startsWith('#')) {
    return '#' + new Color(scelta).multiplyScalar(0.3).getHexString()
  }
  if (scelta !== undefined && COLORI_OCCHI[scelta] !== undefined) {
    return COLORI_OCCHI[scelta].occhio
  }
  return COLORI_OCCHI.scuri.occhio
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
    iride: coloreDegliOcchi(avatar.colore_occhi),
    lentiggini: '#' + new Color(pelle).lerp(new Color('#8A4B2C'), 0.35).getHexString(),
    sopracciglia:
      avatar.capelli === 'velo' ? '#3A2620' : '#' + new Color(capelli).multiplyScalar(0.8).getHexString(),
  }
}

const FILO_PELLE = 0.55
const FILO_STOFFA = 0.7

export function monta(modelli: Object3D[], avatar: Avatar): Pezzi {
  const vestito = vestitoDi(avatar)
  const colori = coloriDi(avatar, vestito)
  const corpo = copia(modelli[0], colori, FILO_PELLE)
  const pezzi = trovaPezzi(corpo)
  pezzi.corpo = corpo

  // statura e corporatura: la testa resta uguale per tutti, così i cappelli vanno bene a tutti
  const robusto = avatar.corporatura === 'robusta'
  const { alto } = STATURE[scelto(STATURE, avatar.statura, 'media')]
  corpo.scale.setScalar(alto)
  const pancia = { largo: 1, profondo: 1, svasato: 0 } // le mani ci devono stare fuori
  if (robusto) {
    pancia.largo = ROBUSTO.largo
    pancia.profondo = ROBUSTO.profondo
  }
  if (avatar.corpo === 'camice') {
    pancia.svasato = 0.39 * pancia.largo
  } else if (vestito === 'cardigan_e_gonna') {
    pancia.svasato = 0.36
  }
  corpo.userData = { alto, modo_gambe: 'dritte', pancia, carico: avatar.schiena !== undefined }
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
  const taglio = scelto(CAPELLI, avatar.capelli, 'corti')
  if (avatar.testa !== undefined && CALZATI.includes(avatar.testa)) {
    deforma(capelli, 'cappello', 1)
  }
  if (avatar.testa === 'cuffie' && GONFI.includes(taglio)) {
    deforma(capelli, 'cappello', 0.35)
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
    if (MANTELLI.includes(accessorio.id)) {
      pezzi.mantello = aggiunta
    }
    aggiunta.scale.setScalar(MISURE[accessorio.id]?.[taglio] ?? 1)
    if (accessorio.id === 'cuffie' && taglio === 'codini') {
      aggiunta.rotation.x = DIETRO_I_CODINI
    }
    const rialzo = RIALZI[accessorio.id]?.[taglio]
    if (rialzo !== undefined) {
      const verso = accessorio.id === 'fiocco' ? VERSO_FIOCCO : IN_ALTO
      aggiunta.position.copy(verso).multiplyScalar(rialzo)
    }
  })
  pezzi.tronco = tronco
  misuraTesta(pezzi)
  return pezzi
}

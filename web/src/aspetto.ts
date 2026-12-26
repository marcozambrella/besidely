// Come può essere fatto un avatar: pelle, capelli e colori tra cui scegliere nel profilo.
// I colori sono gli stessi di modelli3d/crea_modelli.py
import type { Avatar, CosaUscita, Oggetto, Utente } from './api.ts'
import catalogo from './catalogo.json'

// Le chiavi finiscono nel profilo salvato sul server: si possono aggiungere, non cambiare
export const PELLI: Record<string, { nome: string; colore: string }> = {
  chiara: { nome: 'Tone 1', colore: '#F6D3BC' },
  rosata: { nome: 'Tone 2', colore: '#EDB796' },
  olivastra: { nome: 'Tone 3', colore: '#D79E72' },
  ambrata: { nome: 'Tone 4', colore: '#B97849' },
  bruna: { nome: 'Tone 5', colore: '#8A5434' },
  scura: { nome: 'Tone 6', colore: '#5E3826' },
}

export const CAPELLI: Record<string, string> = {
  corti: 'Short',
  ciuffo: 'Quiff',
  rasati: 'Fade',
  ricci: 'Curly',
  afro: 'Afro',
  treccine: 'Braids',
  codini: 'Puffs',
  caschetto: 'Bob',
  lunghi: 'Long',
  coda: 'Ponytail',
  raccolti: 'Bun',
  velo: 'Hijab',
}

// Per il velo, che è di stoffa, in colore_capelli va un colore qualsiasi: '#C78C84'
export const COLORI_CAPELLI: Record<string, { nome: string; colore: string }> = {
  nero: { nome: 'Black', colore: '#2A2426' },
  castano: { nome: 'Brown', colore: '#5B3828' },
  rame: { nome: 'Copper', colore: '#A65A38' },
  biondo: { nome: 'Blond', colore: '#DDAE62' },
  menta: { nome: 'Mint', colore: '#7FB8A4' },
}

// ---------- La faccia ----------

export const OCCHI: Record<string, string> = {
  tondi: 'Round',
  dolci: 'Lashes',
  mandorla: 'Almond',
  calmi: 'Relaxed',
}

// `colore` è il campione da scegliere nel profilo, `occhio` la stessa tinta più scura e opaca, com'è nel seme dell'occhio:
// i marroni quasi neri, o su una pelle dello stesso tono sparirebbero; gli altri abbastanza vivi da distinguersi
export const COLORI_OCCHI: Record<string, { nome: string; colore: string; occhio: string }> = {
  marroni: { nome: 'Brown', colore: '#8A5A34', occhio: '#2B1608' },
  nocciola: { nome: 'Hazel', colore: '#A9803F', occhio: '#43310D' },
  verdi: { nome: 'Green', colore: '#5E9464', occhio: '#27532F' },
  azzurri: { nome: 'Blue', colore: '#5F97BE', occhio: '#295A7A' },
  grigi: { nome: 'Gray', colore: '#8C98A3', occhio: '#58636D' },
  scuri: { nome: 'Dark', colore: '#56392B', occhio: '#160B07' },
}

export const NASI: Record<string, string> = { bottone: 'Button', largo: 'Wide', insu: 'Upturned' }

export const FORME_VISO: Record<string, string> = { tondo: 'Round', lungo: 'Long', largo: 'Wide' }

// ---------- Il corpo ----------

export const STATURE: Record<string, { nome: string; alto: number }> = {
  bassa: { nome: 'Short', alto: 0.93 },
  media: { nome: 'Medium', alto: 1 },
  alta: { nome: 'Tall', alto: 1.07 },
}

export const CORPORATURE: Record<string, string> = { snella: 'Slim', robusta: 'Broad' }

export const VESTITI: Record<string, string> = {
  felpa: 'Hoodie',
  maglietta: 'T-shirt',
  maglione: 'Striped sweater',
  giacca_college: 'Varsity jacket',
  camicia_aperta: 'Open shirt',
  salopette: 'Overalls',
  cardigan_e_gonna: 'Cardigan and skirt',
}

export const SCARPE: Record<string, string> = { tela: 'High-tops', corsa: 'Runners', stivaletto: 'Boots' }

// Per felpa, maniche e pantaloni
export const COLORI_VESTITI: { nome: string; colore: string }[] = [
  { nome: 'Cream', colore: '#F3E7D3' },
  { nome: 'Mustard', colore: '#D3A24C' },
  { nome: 'Rust', colore: '#BC6350' },
  { nome: 'Brick', colore: '#8E3B32' },
  { nome: 'Plum', colore: '#7A4E57' },
  { nome: 'Rose', colore: '#C98BA0' },
  { nome: 'Sage', colore: '#6C8468' },
  { nome: 'Teal', colore: '#2F6166' },
  { nome: 'Blue', colore: '#4F7390' },
  { nome: 'Denim', colore: '#3F5573' },
  { nome: 'Sand', colore: '#D9C7A5' },
  { nome: 'Charcoal', colore: '#33363D' },
]

const FELPA = '#4F7390' // se il profilo non ha un colore

// ---------- L'aspetto di chi si è appena iscritto ----------

// Vestiti già abbinati: colori presi a caso uno per uno starebbero male insieme. Sono tutte scelte gratuite.
// Il velo e la gonna non capitano mai: quelli li sceglie la persona. Statura e corporatura restano quelle medie.
const ABITI: Avatar[] = [
  { vestito: 'felpa', maglia: '#D3A24C', pantaloni: '#3F5573', scarpe: 'tela', colore_scarpe: '#F3E7D3' },
  { vestito: 'felpa', maglia: '#6C8468', pantaloni: '#D9C7A5', scarpe: 'corsa', colore_scarpe: '#8E3B32' },
  { vestito: 'felpa', maglia: '#C98BA0', pantaloni: '#33363D', scarpe: 'tela', colore_scarpe: '#F3E7D3' },
  { vestito: 'maglietta', maglia: '#BC6350', pantaloni: '#3F5573', scarpe: 'tela', colore_scarpe: '#33363D' },
  {
    vestito: 'maglietta',
    maglia: '#2F6166',
    pantaloni: '#D9C7A5',
    scarpe: 'corsa',
    colore_scarpe: '#D3A24C',
  },
  {
    vestito: 'maglione',
    maglia: '#4F7390',
    pantaloni: '#33363D',
    scarpe: 'stivaletto',
    colore_scarpe: '#8E3B32',
  },
  { vestito: 'maglione', maglia: '#8E3B32', pantaloni: '#3F5573', scarpe: 'tela', colore_scarpe: '#F3E7D3' },
  {
    vestito: 'giacca_college',
    maglia: '#2F6166',
    pantaloni: '#D9C7A5',
    scarpe: 'corsa',
    colore_scarpe: '#BC6350',
  },
  {
    vestito: 'giacca_college',
    maglia: '#7A4E57',
    pantaloni: '#33363D',
    scarpe: 'tela',
    colore_scarpe: '#F3E7D3',
  },
  {
    vestito: 'camicia_aperta',
    maglia: '#6C8468',
    pantaloni: '#3F5573',
    scarpe: 'tela',
    colore_scarpe: '#D3A24C',
  },
  {
    vestito: 'camicia_aperta',
    maglia: '#BC6350',
    pantaloni: '#33363D',
    scarpe: 'stivaletto',
    colore_scarpe: '#33363D',
  },
  { vestito: 'salopette', maglia: '#D3A24C', pantaloni: '#3F5573', scarpe: 'tela', colore_scarpe: '#8E3B32' },
]
const CAPELLI_NATURALI = ['nero', 'castano', 'rame', 'biondo']

function unoDi<Voce>(voci: Voce[]): Voce {
  return voci[Math.floor(Math.random() * voci.length)]
}

/** Così in una stanza di nuovi iscritti non sono tutti uguali. La persona lo cambia quando vuole. */
export function aspettoACaso(): Avatar {
  return {
    ...unoDi(ABITI),
    pelle: unoDi(Object.keys(PELLI)),
    capelli: unoDi(Object.keys(CAPELLI).filter((taglio) => taglio !== 'velo')),
    colore_capelli: unoDi(CAPELLI_NATURALI),
    occhi: unoDi(Object.keys(OCCHI)),
    colore_occhi: unoDi(Object.keys(COLORI_OCCHI)),
    naso: unoDi(Object.keys(NASI)),
    forma_viso: unoDi(Object.keys(FORME_VISO)),
  }
}

// ---------- Gli oggetti del catalogo addosso ----------

type Posto = Exclude<Oggetto['posto'], 'banner'>

const POSTI: Posto[] = ['testa', 'viso', 'corpo', 'mano', 'schiena']

const POSTO_DI: Record<string, string> = {}
for (const oggetto of catalogo) {
  POSTO_DI[oggetto.id] = oggetto.posto
}

/** Gli oggetti che ha addosso. Negli avatar vecchi in `corpo` può esserci il colore della felpa: non è un oggetto. */
export function indossati(avatar: Avatar): { id: string; posto: Posto }[] {
  const trovati = []
  for (const posto of POSTI) {
    const id = avatar[posto]
    if (id !== undefined && POSTO_DI[id] === posto) {
      trovati.push({ id, posto })
    }
  }
  return trovati
}

/** Gli avatar salvati prima che ci fosse `maglia` hanno il colore in `corpo` o, con una sciarpa addosso, in `maniche`. */
export function coloreFelpa(avatar: Avatar): string {
  if (avatar.maglia !== undefined) {
    return avatar.maglia
  }
  if (avatar.corpo !== undefined && avatar.corpo.startsWith('#')) {
    return avatar.corpo
  }
  if (avatar.maniche !== undefined && avatar.maniche.startsWith('#')) {
    return avatar.maniche
  }
  return FELPA
}

/** La voce scelta, se esiste ancora; se no quella di partenza. Gli avatar salvati prima non hanno occhi, naso, scarpe... */
export function scelto(
  tavola: Record<string, unknown>,
  scelta: string | undefined,
  partenza: string,
): string {
  if (scelta !== undefined && tavola[scelta] !== undefined) {
    return scelta
  }
  return partenza
}

// Il camice vuole le maniche lunghe, l'altra è solo la fascia sul petto: si portano sopra la felpa
const CON_LA_FELPA = ['camice', 'felpa_con_cappuccio']

export function vestitoDi(avatar: Avatar): string {
  if (avatar.corpo !== undefined && CON_LA_FELPA.includes(avatar.corpo)) {
    return 'felpa'
  }
  return scelto(VESTITI, avatar.vestito, 'felpa')
}

/** Lo stesso avatar con un altro vestito: quello che si porta solo sulla felpa va via, se no non cambierebbe niente. */
export function cambiaVestito(avatar: Avatar, vestito: string): Avatar {
  const nuovo = { ...avatar, vestito, maglia: coloreFelpa(avatar) }
  if (vestito !== 'felpa' && vestitoDi(nuovo) === 'felpa') {
    nuovo.corpo = undefined
  }
  return nuovo
}

/** Lo stesso avatar con un oggetto in più. `id` undefined lo toglie da quel posto. */
export function indossa(avatar: Avatar, posto: Posto, id: string | undefined): Avatar {
  if (posto === 'corpo') {
    return { ...avatar, corpo: id, maglia: coloreFelpa(avatar) }
  }
  return { ...avatar, [posto]: id }
}

export function haAddosso(utente: Utente, oggetto: Oggetto): boolean {
  if (oggetto.posto === 'banner') {
    return utente.banner === oggetto.id
  }
  return utente.avatar[oggetto.posto] === oggetto.id
}

/** Cosa mandare al server per mettersi un oggetto, o per toglierselo. */
export function modifichePer(utente: Utente, oggetto: Oggetto, addosso: boolean) {
  if (oggetto.posto === 'banner') {
    return { banner: addosso ? oggetto.id : '' }
  }
  return { avatar: indossa(utente.avatar, oggetto.posto, addosso ? oggetto.id : undefined) }
}

/** La festa di Trionfo.tsx c'è solo la prima volta: un doppione torna in monete, e sembrerebbe una presa in giro. */
export function meritaFesta(cosa: CosaUscita): boolean {
  return !cosa.doppione && (cosa.rarita === 'leggendario' || cosa.rarita === 'segreto')
}

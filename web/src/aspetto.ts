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
  ricci: 'Curly',
  lunghi: 'Long',
  codini: 'Puffs',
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

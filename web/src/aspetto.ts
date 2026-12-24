// Come può essere fatto un avatar: pelle, capelli e colori tra cui scegliere nel profilo.
// I colori sono gli stessi di modelli3d/crea_modelli.py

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

// Gli oggetti del catalogo che hanno già il modello; gli altri per ora non si vedono addosso
export const ACCESSORI_PRONTI = ['berretto', 'cappello_da_laurea', 'cappello_da_mago', 'occhiali_tondi']

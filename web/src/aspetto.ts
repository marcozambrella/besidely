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

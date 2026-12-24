// Gli oggetti che si guadagnano studiando, con gli stessi nomi del server.
// Il tipo dice dove può stare: nei luoghi 3D i punti si chiamano terra_1, terra_2, parete_1, e così via.
export type Tipo = 'tappeto' | 'terra' | 'piano' | 'parete' | 'appeso'

const CATALOGO: Record<string, { nome: string; tipo: Tipo }> = {
  tappeto: { nome: 'rug', tipo: 'tappeto' },
  lampada: { nome: 'lamp', tipo: 'terra' },
  pianta: { nome: 'plant', tipo: 'terra' },
  poster: { nome: 'poster', tipo: 'parete' },
  libreria: { nome: 'bookshelf', tipo: 'terra' },
  pouf: { nome: 'pouf', tipo: 'terra' },
  orologio: { nome: 'clock', tipo: 'piano' },
  lucine: { nome: 'string lights', tipo: 'appeso' },
  mappamondo: { nome: 'globe', tipo: 'piano' },
  coperta: { nome: 'blanket', tipo: 'piano' },
  giradischi: { nome: 'record player', tipo: 'piano' },
  acquario: { nome: 'fish tank', tipo: 'piano' },
}

// quanti punti ha ogni luogo per ogni tipo: venti in tutto
const PUNTI: Record<Tipo, number> = { tappeto: 1, terra: 6, piano: 6, parete: 5, appeso: 2 }

/** Ogni oggetto prende il primo punto libero del suo tipo, nell'ordine in cui è arrivato. Chi avanza non si vede. */
export function mettiAPosto(oggetti: string[]): { oggetto: string; punto: string }[] {
  const occupati: Record<Tipo, number> = { tappeto: 0, terra: 0, piano: 0, parete: 0, appeso: 0 }
  const messi = []
  for (const oggetto of oggetti) {
    if (CATALOGO[oggetto] === undefined) {
      continue
    }
    const { tipo } = CATALOGO[oggetto]
    if (occupati[tipo] < PUNTI[tipo]) {
      occupati[tipo] += 1
      messi.push({ oggetto, punto: tipo + '_' + occupati[tipo] })
    }
  }
  return messi
}

export const OGGETTI = Object.keys(CATALOGO)

export function nomiOggetti(oggetti: string[]): string {
  return oggetti.map((id) => CATALOGO[id]?.nome ?? id).join(', ')
}

/** "2027-01" diventa "January". */
export function nomeMese(mese: string): string {
  return new Date(mese + '-01T12:00:00').toLocaleDateString('en-US', { month: 'long' })
}

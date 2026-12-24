// I 12 oggetti che si guadagnano studiando, con lo stesso nome e lo stesso ordine del server.
// L'ordine conta: nei luoghi 3D il primo sta sul nodo oggetto_1, il secondo su oggetto_2, e così via.
const NOMI: Record<string, string> = {
  tappeto: 'rug',
  lampada: 'lamp',
  pianta: 'plant',
  poster: 'poster',
  libreria: 'bookshelf',
  pouf: 'pouf',
  orologio: 'clock',
  lucine: 'string lights',
  mappamondo: 'globe',
  coperta: 'blanket',
  giradischi: 'record player',
  acquario: 'fish tank',
}

export const OGGETTI = Object.keys(NOMI)

export function nomiOggetti(oggetti: string[]): string {
  return oggetti.map((id) => NOMI[id] ?? id).join(', ')
}

/** "2027-01" diventa "January". */
export function nomeMese(mese: string): string {
  return new Date(mese + '-01T12:00:00').toLocaleDateString('en-US', { month: 'long' })
}

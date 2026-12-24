// Gli oggetti che si guadagnano studiando. Il catalogo è in oggetti_stanza.json, che legge anche il server.
// Il tipo dice dove può stare: nei luoghi 3D i punti si chiamano terra_1, terra_2, parete_1, e così via.
import catalogo from './oggetti_stanza.json'

const NOMI: Record<string, string> = {}
const TIPI: Record<string, string> = {}
for (const { id, nome, tipo } of catalogo.oggetti) {
  NOMI[id] = nome
  TIPI[id] = tipo
}

export const OGGETTI = Object.keys(NOMI)

/** Ogni oggetto prende il primo punto libero del suo tipo, nell'ordine in cui è arrivato. */
export function mettiAPosto(oggetti: string[]): { oggetto: string; punto: string }[] {
  const occupati: Record<string, number> = {}
  const messi = []
  for (const oggetto of oggetti) {
    const tipo = TIPI[oggetto]
    if (tipo !== undefined) {
      occupati[tipo] = (occupati[tipo] ?? 0) + 1
      messi.push({ oggetto, punto: tipo + '_' + occupati[tipo] })
    }
  }
  return messi
}

export function nomiOggetti(oggetti: string[]): string {
  return oggetti.map((id) => NOMI[id] ?? id).join(', ')
}

/** "2027-01" diventa "January". */
export function nomeMese(mese: string): string {
  return new Date(mese + '-01T12:00:00').toLocaleDateString('en-US', { month: 'long' })
}

// Un colore per ogni materia, legato al nome: aggiungendone una nuova quasi tutte le altre tengono il loro.
import type { MinutiMateria } from './api.ts'

const COLORI = 8 // di più non si distinguono, nemmeno con i segni sul dorso
export const SENZA_CORSO = 'No course'

/** Una voce della legenda. `classe` dà colore e segni del dorso, in Statistiche.css. */
export interface Voce {
  nome: string
  classe: string
  materie: (string | null)[]
}

/** Dalla più studiata: le prime otto materie, le altre insieme, e in fondo il tempo senza un corso. */
export function vociMaterie(divise: MinutiMateria[]): Voce[] {
  const nomi: string[] = []
  let senzaCorso = false
  for (const { materia } of divise) {
    if (materia === null) {
      senzaCorso = true
    } else {
      nomi.push(materia)
    }
  }
  const prime = nomi.slice(0, COLORI)
  const altre = nomi.slice(COLORI)
  const colori = scegliColori(prime)
  const voci: Voce[] = []
  for (const nome of prime) {
    voci.push({ nome, classe: 'materia-' + colori.get(nome), materie: [nome] })
  }
  if (altre.length > 0) {
    voci.push({ nome: 'Other subjects', classe: 'materia-altre', materie: altre })
  }
  if (senzaCorso) {
    voci.push({ nome: SENZA_CORSO, classe: 'materia-nessuna', materie: [null] })
  }
  return voci
}

/** In ordine alfabetico: quello del server cambia con i minuti, e i colori non devono seguirlo. */
function scegliColori(nomi: string[]): Map<string, number> {
  const colori = new Map<string, number>()
  const presi: number[] = []
  for (const nome of [...nomi].sort()) {
    let colore = 0
    for (const lettera of nome.toLowerCase()) {
      colore += lettera.charCodeAt(0)
    }
    colore = colore % COLORI
    while (presi.includes(colore)) {
      colore = (colore + 1) % COLORI
    }
    presi.push(colore)
    colori.set(nome, colore)
  }
  return colori
}

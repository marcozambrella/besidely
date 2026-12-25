// I PDF da studiare. Di ognuno ci possono essere due parti: il file in questo browser (archivio.ts) e il suo testo sul
// server, che serve all'AI e a chi studia nella stessa aula. Qui si rimettono insieme.
import type { Documento } from './api.ts'
import type { Libro } from './archivio.ts'

/** Gli stessi numeri di limiti.py e appunti.py: il sito li dice prima che uno ci sbatta contro. */
export const LIMITI = {
  domande: 4, // a settimana
  materiali: 4, // a settimana, contando insieme mappe, schemi, flashcard e quiz
  materialiGruppo: 8,
  scansioni: 20, // pagine a settimana
  pagine: 60, // per documento
}

export interface Appunto {
  id: string // del documento sul server o, se non c'è, del libro
  titolo: string
  idAula: string | null // null = la mia, da solo
  quando: number // per metterli in ordine
  libro: Libro | null // null = il file non è in questo browser
  documento: Documento | null // null = si legge e basta, senza AI
}

export function abbina(libri: Libro[], documenti: Documento[]): Appunto[] {
  const appunti: Appunto[] = []
  const messi = new Set<string>()
  for (const documento of documenti) {
    const libro = libri.find((altro) => altro.documento === documento.id) ?? null
    let quando = Date.parse(documento.creato)
    if (libro !== null) {
      messi.add(libro.id)
      quando = libro.aperto
    }
    appunti.push({
      id: documento.id,
      titolo: documento.titolo,
      idAula: documento.id_aula,
      quando,
      libro,
      documento,
    })
  }
  // restano i libri senza AI, e quelli il cui documento sul server è stato tolto
  for (const libro of libri) {
    if (!messi.has(libro.id)) {
      appunti.push({
        id: libro.id,
        titolo: libro.titolo,
        idAula: libro.aula,
        quando: libro.aperto,
        libro,
        documento: null,
      })
    }
  }
  appunti.sort((uno, altro) => altro.quando - uno.quando)
  return appunti
}

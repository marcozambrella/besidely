// Quello che Sid può mettersi: i premi della streak e le cose della bottega fatte per lui, e quelle della persona che
// stanno bene anche a lui.
import { premiVisti } from './api.ts'
import type { Mascotte, Oggetto, PostoDiSid, VestitiSid } from './api.ts'
import catalogo from './catalogo.json'
import type { SidDi } from './foto.ts'

export interface Premio extends Oggetto {
  giorni: number
}

export const IN_VETRINA = 4 // il livello di Sid che prova le cose: sveglio e contento, anche se oggi il suo dorme

/** Le cose che porta solo Sid: sulla persona non si vedono. */
export function soloDiSid(posto: Oggetto['posto']): posto is PostoDiSid {
  return ['stile', 'fiamma', 'effetto', 'completo', 'pantaloncini', 'scarpe'].includes(posto)
}

export const PREMI: Premio[] = [] // nell'ordine del percorso
export const IN_COMUNE: Oggetto[] = []
export const DELLA_BOTTEGA: Oggetto[] = [] // solo per lui: si comprano o si pescano
for (const oggetto of catalogo as Oggetto[]) {
  if (oggetto.giorni !== undefined) {
    PREMI.push(oggetto as Premio)
  } else if (oggetto.anche_sid === true) {
    IN_COMUNE.push(oggetto)
  } else if (soloDiSid(oggetto.posto)) {
    DELLA_BOTTEGA.push(oggetto)
  }
}

/** Il Sid di qualcuno, com'è oggi e con addosso quello che ha scelto. */
export function sidDi(mascotte: Mascotte, vestiti: VestitiSid): SidDi {
  return { sid: mascotte.livello, spento: mascotte.spenta, vestiti }
}

export function metteSid(vestiti: VestitiSid, oggetto: Oggetto, addosso: boolean): VestitiSid {
  const id = addosso ? oggetto.id : undefined
  if (oggetto.posto === 'completo') {
    return { ...vestiti, pantaloncini: id, scarpe: id }
  }
  return { ...vestiti, [oggetto.posto]: id }
}

export function sidIndossa(vestiti: VestitiSid, oggetto: Oggetto): boolean {
  if (oggetto.posto === 'completo') {
    return vestiti.pantaloncini === oggetto.id && vestiti.scarpe === oggetto.id
  }
  return vestiti[oggetto.posto as keyof VestitiSid] === oggetto.id
}

/** Un completo si compra intero, ma Sid ne può mettere anche solo un pezzo. Le altre cose sono già un pezzo solo. */
export function inPezzi(oggetto: Oggetto): Oggetto[] {
  if (oggetto.posto !== 'completo') {
    return [oggetto]
  }
  return [
    { ...oggetto, posto: 'pantaloncini', nome: oggetto.nome.replace('Set', 'Shorts') },
    { ...oggetto, posto: 'scarpe', nome: oggetto.nome.replace('Set', 'Shoes') },
  ]
}

/** I premi appena arrivati, dal primo del percorso. */
export function premiNuovi(ids: string[]): Premio[] {
  return PREMI.filter((premio) => ids.includes(premio.id))
}

/** Annunciati: non si ripetono. Se la rete non va si rivedranno, e non è un guaio. */
export function segnaVisti() {
  premiVisti().catch(() => {})
}

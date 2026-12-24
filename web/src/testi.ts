// Piccole frasi che servono in più schermate, per scriverle sempre uguali.
import { ErroreServer } from './api.ts'
import type { Gruppo } from './api.ts'

export function giorniScritti(giorni: number): string {
  if (giorni === 7) {
    return 'every day'
  }
  if (giorni === 1) {
    return '1 day a week'
  }
  return giorni + ' days a week'
}

/** Solo chi è entrato davvero: gli invitati e chi aspetta non contano. */
export function quantiMembri(gruppo: Gruppo): number {
  return gruppo.persone.filter((persona) => persona.stato === 'membro').length
}

/** Da 2 a 7 giorni a settimana, per Scelta: meno di 2 non si può. */
export const VOCI_GIORNI: { valore: string; testo: string }[] = []
for (let giorni = 2; giorni <= 7; giorni++) {
  VOCI_GIORNI.push({ valore: String(giorni), testo: String(giorni) })
}

/** Quello che si dice alla persona quando qualcosa non va. */
export function messaggioDi(errore: unknown): string {
  if (errore instanceof ErroreServer) {
    return errore.messaggio
  }
  return 'Something went wrong. Please try again.'
}

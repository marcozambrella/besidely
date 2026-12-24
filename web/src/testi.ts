// Piccole frasi che servono in più schermate, per scriverle sempre uguali.
import { ErroreServer } from './api.ts'

export function giorniScritti(giorni: number): string {
  if (giorni === 7) {
    return 'every day'
  }
  if (giorni === 1) {
    return '1 day a week'
  }
  return giorni + ' days a week'
}

/** Quello che si dice alla persona quando qualcosa non va. */
export function messaggioDi(errore: unknown): string {
  if (errore instanceof ErroreServer) {
    return errore.messaggio
  }
  return 'Something went wrong. Please try again.'
}

// Piccole frasi che servono in più schermate, per scriverle sempre uguali.
import { ErroreServer } from './api.ts'
import type { Gruppo, Oggetto, Rarita } from './api.ts'
import { soloDiSid } from './sid.ts'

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

/** Dalla più facile alla più difficile da trovare. */
export const RARITA: Record<Rarita, { nome: string; rombi: number }> = {
  comune: { nome: 'Common', rombi: 1 },
  non_comune: { nome: 'Uncommon', rombi: 2 },
  raro: { nome: 'Rare', rombi: 3 },
  epico: { nome: 'Epic', rombi: 4 },
  leggendario: { nome: 'Legendary', rombi: 5 },
  segreto: { nome: 'Secret', rombi: 6 },
  compleanno: { nome: 'Birthday', rombi: 0 },
  premio: { nome: 'Streak reward', rombi: 0 },
}

interface Parole {
  metti: string
  togli: string
  addosso: string
  inBreve: string // sul cartellino
}

/** Un vestito si porta, un poster si appende, e le cose di Sid le porta lui. */
export function paroleDi(oggetto: Oggetto): Parole {
  if (oggetto.posto === 'banner') {
    return {
      metti: 'Hang it up',
      togli: 'Take it down',
      addosso: "It's on your wall.",
      inBreve: 'On your wall',
    }
  }
  if (soloDiSid(oggetto.posto)) {
    return { metti: 'Put it on Sid', togli: 'Take it off', addosso: 'Sid is wearing it.', inBreve: 'On Sid' }
  }
  return { metti: 'Wear it', togli: 'Take it off', addosso: "You're wearing it.", inBreve: 'Wearing it' }
}

/** Quello che si dice alla persona quando qualcosa non va. */
export function messaggioDi(errore: unknown): string {
  if (errore instanceof ErroreServer) {
    return errore.messaggio
  }
  return 'Something went wrong. Please try again.'
}

/** Una probabilità da leggere: due cifre dopo la virgola solo sotto l'1%, dove contano. */
export function percento(quanto: number): string {
  const cifre = quanto < 1 ? 2 : 1
  return Number(quanto.toFixed(cifre)) + '%'
}

// Gli inviti da mandare in chat. Dopo l'indirizzo non c'è il punto: alcune chat lo attaccano al link, che non si apre
// più. Quello della stanza, in Stanza.tsx, finisce allo stesso modo: "The room code is ..."
export function invitoAmico(codice: string): string {
  return 'Study with me on Besidely: ' + window.location.origin + '/friends My friend code is ' + codice
}

export function invitoGruppo(codice: string): string {
  return 'Study with my group on Besidely: ' + window.location.origin + '/groups Our group code is ' + codice
}

/** Chi riceve un invito spesso incolla tutto il messaggio, o solo il link: qui si tiene solo il codice. */
export function codiceDa(testo: string): string {
  if (testo.includes('/room/')) {
    // nel link dopo il codice può esserci altro: una barra, ?..., #..., o il resto del messaggio
    return testo.split('/room/')[1].split(/[^A-Za-z0-9-]/)[0]
  }
  const pezzi = testo.split('code is ')
  return pezzi[pezzi.length - 1]
}

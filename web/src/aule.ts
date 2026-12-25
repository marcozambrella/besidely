// Le aule: una stanza di studio per ogni insieme di persone. Come si chiamano, chi c'è dentro, dove portano.
import type { Aula, PersonaVicina } from './api.ts'

/** L'aula da solo non ha un id: nell'indirizzo si chiama "me". */
export function indirizzoAula(id: string | null): string {
  return '/rooms/' + (id ?? 'me')
}

/** Tutti tranne me. */
export function altriIn(aula: Aula, io: string): PersonaVicina[] {
  return aula.persone.filter((persona) => persona.id !== io)
}

/** "Ben" · "Ben and Ana" · "Ben, Ana and Luis" */
export function inFila(nomi: string[]): string {
  const ultimo = nomi[nomi.length - 1]
  if (nomi.length === 1) {
    return ultimo
  }
  return nomi.slice(0, -1).join(', ') + ' and ' + ultimo
}

function nomiDi(persone: PersonaVicina[]): string[] {
  return persone.map((persona) => persona.soprannome)
}

export function nomeAula(aula: Aula, io: string): string {
  if (aula.tipo === 'solo') {
    return 'Just me'
  }
  if (aula.tipo === 'gruppo') {
    return aula.nome
  }
  return inFila(['You', ...nomiDi(altriIn(aula, io))])
}

/** Chi c'è adesso, senza contare me: "Ben is in now", "3 people are in now". Vuoto se non c'è nessuno. */
export function chiCe(aula: Aula, io: string): string {
  const dentro = altriIn(aula, io).filter((persona) => aula.dentro.includes(persona.id))
  if (dentro.length === 0) {
    return ''
  }
  if (dentro.length === 1) {
    return dentro[0].soprannome + ' is in now'
  }
  if (dentro.length === 2) {
    return inFila(nomiDi(dentro)) + ' are in now'
  }
  return dentro.length + ' people are in now'
}

const GIORNO = 86_400_000

/** Vuoto per un'aula mai usata: scriverlo su ogni finestra nuova sarebbe solo rumore. */
export function ultimaVolta(quando: string | null): string {
  if (quando === null) {
    return ''
  }
  const oggi = new Date().setHours(0, 0, 0, 0)
  const allora = new Date(quando).setHours(0, 0, 0, 0)
  const giorni = Math.round((oggi - allora) / GIORNO)
  if (giorni <= 0) {
    return 'Last used today'
  }
  if (giorni === 1) {
    return 'Last used yesterday'
  }
  if (giorni < 14) {
    return 'Last used ' + giorni + ' days ago'
  }
  return 'Last used ' + Math.round(giorni / 7) + ' weeks ago'
}

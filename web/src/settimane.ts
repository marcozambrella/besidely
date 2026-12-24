// Dal calendario del server alle settimane da mostrare, da lunedì a domenica come le conta la streak.
import type { MinutiMateria, Progressi } from './api.ts'

export const SETTIMANE = 5 // il server manda 35 giorni

export interface Giorno {
  data: string // "2027-01-14"
  breve: string // "Thu"
  intero: string // "Thursday, January 14"
  minuti: number
  materie: MinutiMateria[] // gli stessi minuti, divisi
  vale: boolean // abbastanza per contare nella streak
  oggi: boolean
  futuro: boolean
}

export interface SettimanaStudio {
  nome: string
  minuti: number
  giorni: Giorno[]
}

const GIORNO = 86_400_000

/** I giorni si contano da mezzogiorno a Greenwich: così l'ora legale non ne salta nessuno. */
function scrivi(momento: number, forma: Intl.DateTimeFormatOptions): string {
  return new Date(momento).toLocaleDateString('en-US', { ...forma, timeZone: 'UTC' })
}

/** La prima è quella in corso. "Oggi" è il giorno di dove abita la persona, come per il server. */
export function settimane(calendario: Progressi['calendario'], fuso: string): SettimanaStudio[] {
  const oggi = new Date().toLocaleDateString('en-CA', { timeZone: fuso })
  const adesso = Date.parse(oggi + 'T12:00:00Z')
  const daLunedi = (new Date(adesso).getUTCDay() + 6) % 7
  const elenco = []
  for (let numero = 0; numero < SETTIMANE; numero++) {
    const lunedi = adesso - (daLunedi + numero * 7) * GIORNO
    const giorni = []
    let totale = 0
    for (let posto = 0; posto < 7; posto++) {
      const momento = lunedi + posto * GIORNO
      const data = new Date(momento).toISOString().slice(0, 10)
      const trovato = calendario.find((voce) => voce.giorno === data)
      const minuti = trovato?.minuti ?? 0
      totale += minuti
      giorni.push({
        data,
        breve: scrivi(momento, { weekday: 'short' }),
        intero: scrivi(momento, { weekday: 'long', month: 'long', day: 'numeric' }),
        minuti,
        materie: trovato?.materie ?? [],
        vale: trovato?.stato === 'studiato',
        oggi: data === oggi,
        futuro: data > oggi,
      })
    }
    const breve: Intl.DateTimeFormatOptions = { month: 'short', day: 'numeric' }
    let nome = scrivi(lunedi, breve) + ' to ' + scrivi(lunedi + 6 * GIORNO, breve)
    if (numero === 0) {
      nome = 'This week'
    } else if (numero === 1) {
      nome = 'Last week'
    }
    elenco.push({ nome, minuti: totale, giorni })
  }
  return elenco
}

/** 45 diventa "45 min", 65 diventa "1h 5m". */
export function durata(minuti: number): string {
  if (minuti < 60) {
    return minuti + ' min'
  }
  const ore = Math.floor(minuti / 60)
  const resto = minuti % 60
  if (resto === 0) {
    return ore + 'h'
  }
  return ore + 'h ' + resto + 'm'
}

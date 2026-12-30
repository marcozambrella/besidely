// Le preferenze di accessibilità: quali sono, chi le legge e come arrivano ai fogli di stile.
// Stanno nell'account, tra le `preferenze` dell'utente. Nella demo vivono finché la pagina è aperta.
import { createContext, useContext } from 'react'
import { cambiaUtente } from './api.ts'

export interface Preferenze {
  // su tutto il sito
  tema: 'chiaro' | 'scuro' | 'dispositivo'
  carattere: 'normale' | 'sans' | 'serif' | 'mono' | 'dislessia'
  calma: boolean // niente movimento, anche se il sistema non lo chiede
  filtro: 'no' | 'protan' | 'deutan' | 'tritan'
  suoni: boolean // quelli leggeri di viaggio, pesca e premi (chiamate.ts)
  // solo sui testi da studiare
  misura: number // 1 = normale
  lettere: number // spazio in più tra le lettere, in parti della loro altezza
  parole: number // lo stesso tra le parole
  interlinea: number
  larghezza: number // quante lettere per riga
  sfondo: 'crema' | 'grigio' | 'azzurro' | 'scuro'
  righello: boolean
  velocita: number // della voce che legge
  voce: string // vuota = la sceglie il sito
}

export const INIZIALI: Preferenze = {
  tema: 'chiaro',
  carattere: 'normale',
  calma: false,
  filtro: 'no',
  suoni: true,
  misura: 1,
  lettere: 0,
  parole: 0,
  interlinea: 1.6,
  larghezza: 65,
  sfondo: 'crema',
  righello: false,
  velocita: 1,
  voce: '',
}

// Dagli studi sulla dislessia aiutano gli spazi larghi e le righe corte. Il carattere speciale no: è solo un gusto.
export const TESTO_LARGO = { lettere: 0.12, parole: 0.16, interlinea: 1.8, larghezza: 50 }

// Niente bianco puro: a molti dà fastidio. `foglio` è il colore dei riquadri appoggiati sul fondo.
export const SFONDI = {
  crema: { nome: 'Cream', fondo: '#fff8e7', foglio: '#fffdf8', testo: '#1d2b33' },
  grigio: { nome: 'Gray', fondo: '#e9e9e6', foglio: '#f6f6f4', testo: '#1f1f1f' },
  azzurro: { nome: 'Blue', fondo: '#e4eef5', foglio: '#f3f8fb', testo: '#17232c' },
  scuro: { nome: 'Dark', fondo: '#1b1c20', foglio: '#2a2c32', testo: '#e8e2d4' },
}

export function leggiPreferenze(salvate: Record<string, unknown>): Preferenze {
  return { ...INIZIALI, ...salvate }
}

/** Scrive le scelte sulla pagina: da lì in poi ci pensano i fogli di stile. */
export function applicaPreferenze(preferenze: Preferenze) {
  const radice = document.documentElement
  let scuro = preferenze.tema === 'scuro'
  if (preferenze.tema === 'dispositivo') {
    scuro = window.matchMedia('(prefers-color-scheme: dark)').matches
  }
  radice.dataset.tema = scuro ? 'scuro' : 'chiaro'
  radice.dataset.carattere = preferenze.carattere
  radice.dataset.calma = preferenze.calma ? 'si' : 'no'
  radice.dataset.filtro = preferenze.filtro
  radice.dataset.suoni = preferenze.suoni ? 'si' : 'no'
  radice.dataset.sfondo = preferenze.sfondo

  const sfondo = SFONDI[preferenze.sfondo]
  radice.style.setProperty('--lettura-fondo', sfondo.fondo)
  radice.style.setProperty('--lettura-foglio', sfondo.foglio)
  radice.style.setProperty('--lettura-testo', sfondo.testo)
  radice.style.setProperty('--misura', String(preferenze.misura))
  radice.style.setProperty('--lettere', preferenze.lettere + 'em')
  radice.style.setProperty('--parole', preferenze.parole + 'em')
  radice.style.setProperty('--interlinea', String(preferenze.interlinea))
  radice.style.setProperty('--larghezza', preferenze.larghezza + 'ch')
}

let attesa = 0

/** Salva sul server quando la persona smette di toccare: un cursore cambia decine di volte al secondo. */
export function salvaTraPoco(preferenze: Record<string, unknown>, fallito: (guasto: unknown) => void) {
  clearTimeout(attesa)
  attesa = window.setTimeout(() => {
    cambiaUtente({ preferenze }).catch(fallito)
  }, 500)
}

interface Contesto {
  preferenze: Preferenze
  preferisci: (modifica: Partial<Preferenze>) => void
  errore: string // l'ultimo salvataggio non è andato
}

export const ContestoPreferenze = createContext<Contesto>({
  preferenze: INIZIALI,
  preferisci: () => {},
  errore: '',
})

export function usePreferenze(): Contesto {
  return useContext(ContestoPreferenze)
}

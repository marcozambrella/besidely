// Per i computer lenti: se i fotogrammi sono pochi si toglie qualcosa, un gradino alla volta. 0 tutto, 1 risoluzione più
// bassa, 2 via anche chi sta sullo sfondo, 3 resta l'immagine ferma. Il conto lo tiene Respiro.tsx; nel palazzo all'ultimo
// gradino portano solo i viaggi (Palazzo3D.tsx). Quello che si scopre contando non si salva: ricaricando si riparte da capo.
// Si salva solo la voce "Lighter graphics" delle impostazioni, e in questo browser: dipende dal computer, non dalla persona.
import { createContext, useContext, useSyncExternalStore } from 'react'

export const SENZA_EXTRA = 2
export const SENZA_SCENA = 3

/** Come sta andando una stanza. Chi rimette il 3D a mano lo tiene: da lì in poi non si conta più. */
export interface Fatica {
  gradino: number
  conta: boolean
}
export const RIPOSATO: Fatica = { gradino: 0, conta: true }
export const RIMESSA: Fatica = { gradino: SENZA_EXTRA, conta: false }

export const Extra = createContext(true)

/** Passanti, macchine, uccelli e piccioni chiedono qui se possono esserci. Gli amici e le insegne no: restano sempre. */
export function useExtra(): boolean {
  return useContext(Extra)
}

/** Quanti punti disegnare per ogni punto dello schermo: è la proprietà "dpr" del Canvas. */
export function finezza(gradino: number): number | [number, number] {
  if (gradino === 0) {
    return [1, 1.5]
  }
  return 1
}

// ---------- "Lighter graphics" ----------

const POSTO_LEGGERO = 'besidely_leggero'

function leggi(): boolean {
  try {
    return localStorage.getItem(POSTO_LEGGERO) === 'si'
  } catch {
    return false
  }
}

let leggero = leggi()
const daAvvisare = new Set<() => void>()

/** Vale subito, anche per una scena già aperta. */
export function scegliLeggero(nuovo: boolean) {
  leggero = nuovo
  try {
    localStorage.setItem(POSTO_LEGGERO, nuovo ? 'si' : 'no')
  } catch {
    // vietato dal browser: vale finché la pagina resta aperta
  }
  for (const avvisa of daAvvisare) {
    avvisa()
  }
}

function ascolta(avvisa: () => void) {
  daAvvisare.add(avvisa)
  return () => {
    daAvvisare.delete(avvisa)
  }
}

export function useLeggero(): boolean {
  return useSyncExternalStore(ascolta, () => leggero)
}

/** Il gradino a cui si è: chi ha scelto la grafica leggera parte già senza comparse. */
export function useGradino(sceso: number): number {
  return Math.max(sceso, useLeggero() ? SENZA_EXTRA : 0)
}

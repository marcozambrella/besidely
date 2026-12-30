// Per i computer lenti: se i fotogrammi sono pochi si toglie qualcosa, un gradino alla volta. 0 tutto, 1 risoluzione più
// bassa, 2 via anche chi sta sullo sfondo, 3 resta l'immagine ferma. Il conto lo tiene Respiro.tsx; nel palazzo all'ultimo
// gradino portano solo i viaggi (Palazzo3D.tsx). Non si salva niente: ricaricando si riparte da capo.
import { createContext, useContext } from 'react'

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

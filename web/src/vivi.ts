// Le persone vive negli elenchi (Friends, Groups, chiamate in arrivo). Le disegna Palco.tsx, tutte con una scheda
// grafica sola: una scena 3D per ogni amico sarebbe troppo pesante per un telefono.
import { useSyncExternalStore } from 'react'
import type { NomeAttesa } from './attese.ts'

/** Al massimo tante insieme: le altre restano una foto finché non si libera un posto. */
export const VIVI_INSIEME = 6

export interface Vivo {
  numero: number
  avatar: string // in JSON: così si capisce se è cambiato
  dorme: boolean
  seduto: boolean
  attesa: NomeAttesa | undefined
  tela: HTMLCanvasElement
  disegnato: () => void // chiamata al primo disegno: la foto può sparire
}

let vivi: Vivo[] = []
let ultimo = 0
const ascoltatori = new Set<() => void>()

function avvisa() {
  for (const ascoltatore of ascoltatori) {
    ascoltatore()
  }
}

function ascolta(ascoltatore: () => void) {
  ascoltatori.add(ascoltatore)
  return () => {
    ascoltatori.delete(ascoltatore)
  }
}

/** Mette in scena una persona. Ridà la funzione per toglierla. */
export function metti(chi: Omit<Vivo, 'numero'>): () => void {
  ultimo += 1
  const nuovo = { ...chi, numero: ultimo }
  vivi = [...vivi, nuovo]
  avvisa()
  return () => {
    vivi = vivi.filter((altro) => altro !== nuovo)
    avvisa()
  }
}

export function useVivi(): Vivo[] {
  return useSyncExternalStore(ascolta, () => vivi)
}

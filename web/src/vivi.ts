// Le persone vive negli elenchi (Friends, Groups, chiamate in arrivo), e Sid nella home. Li disegna Palco.tsx, tutti con una scheda
// grafica sola: una scena 3D per ogni amico sarebbe troppo pesante per un telefono.
import { useSyncExternalStore } from 'react'
import type { Gesto } from './animazioni.ts'
import type { Avatar } from './api.ts'
import type { NomeAttesa } from './attese.ts'
import type { SidDi } from './foto.ts'

/** Al massimo tante insieme: le altre restano una foto finché non si libera un posto. */
export const VIVI_INSIEME = 6

export type ChiVive =
  | { avatar: Avatar; dorme?: boolean; seduto?: boolean; attesa?: NomeAttesa }
  | (SidDi & { gesto: Gesto | null })

export interface Vivo {
  numero: number
  chi: ChiVive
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

/** Mette in scena qualcuno. Ridà il numero con cui poi lo si cambia o lo si toglie. */
export function metti(nuovo: Omit<Vivo, 'numero'>): number {
  ultimo += 1
  vivi = [...vivi, { ...nuovo, numero: ultimo }]
  avvisa()
  return ultimo
}

export function cambia(numero: number, chi: ChiVive) {
  vivi = vivi.map((vivo) => (vivo.numero === numero ? { ...vivo, chi } : vivo))
  avvisa()
}

export function togli(numero: number) {
  vivi = vivi.filter((vivo) => vivo.numero !== numero)
  avvisa()
}

export function useVivi(): Vivo[] {
  return useSyncExternalStore(ascolta, () => vivi)
}

// Come si muovono Sid e le mascotte dei gruppi, e le poche cose che fanno come le persone: respirare, sbattere gli occhi,
// aprire la bocca. Le persone per il resto hanno animazioni.ts.
import { useEffect, useMemo } from 'react'
import { useGLTF } from '@react-three/drei'
import { MathUtils } from 'three'
import type { Pezzi } from './corpo.ts'
import { coloraFiamma } from './fiamma.ts'
import { copia, liberaOssa, trovaPezzi } from './montaggio.ts'

/** I pezzi di un modello, una copia per ognuno. `sid`: lo stato della sua fiamma, che ha i colori a parte. */
export function usePezzi(indirizzo: string, sid?: string): Pezzi {
  const { scene } = useGLTF(indirizzo, false)
  const pezzi = useMemo(() => {
    const corpo = copia(scene, {})
    if (sid !== undefined) {
      coloraFiamma(corpo, sid)
    }
    return { ...trovaPezzi(corpo), corpo } as Pezzi
  }, [scene, sid])
  useEffect(() => () => liberaOssa(pezzi.corpo), [pezzi])
  return pezzi
}

// ---------- Le pose ----------
// Sid e le mascotte dei gruppi hanno braccia di un pezzo solo e fanno poche cose: a loro bastano questi angoli.

type Giuntura = 'busto' | 'testa' | 'braccio_sx' | 'braccio_dx' | 'gamba_sx' | 'gamba_dx'

// Gradi come in Blender: x negativo porta in avanti, y alza di fianco, z gira. "sx" è la sua sinistra
interface Angoli {
  x?: number
  y?: number
  z?: number
  allunga?: number // le braccia sono corte: alzandole si allungano, come nei cartoni
}

export type Posa = Partial<Record<Giuntura, Angoli>>

const GIUNTURE: Giuntura[] = ['busto', 'testa', 'braccio_sx', 'braccio_dx', 'gamba_sx', 'gamba_dx']

export const POSE = {
  in_piedi: { braccio_sx: { x: -6 }, braccio_dx: { x: -6 } },
  saluta: { braccio_dx: { x: -12, y: 112, allunga: 1.2 }, testa: { y: 7 } },
  spiega: {
    braccio_dx: { x: -12, y: 88, allunga: 1.15 },
    braccio_sx: { x: -48, z: -10 },
    testa: { y: 4, z: -6 },
  },
  festeggia: {
    braccio_dx: { x: -12, y: 116, allunga: 1.25 },
    braccio_sx: { x: -12, y: -116, allunga: 1.25 },
    testa: { x: -6 },
  },
} satisfies Record<string, Posa>

// ---------- Movimento ----------

/** Porta le giunture della mascotte verso la posa, un po' a ogni fotogramma. */
export function giraVerso(pezzi: Pezzi, posa: Posa, secondi: number, rapidita: number) {
  for (const nome of GIUNTURE) {
    const nodo = pezzi[nome]
    if (nodo === undefined) {
      continue // non tutte le mascotte dei gruppi hanno braccia e gambe
    }
    const angoli: Angoli = posa[nome] ?? {}
    const giri = nodo.rotation
    giri.x = MathUtils.damp(giri.x, MathUtils.degToRad(angoli.x ?? 0), rapidita, secondi)
    giri.y = MathUtils.damp(giri.y, MathUtils.degToRad(angoli.z ?? 0), rapidita, secondi)
    giri.z = MathUtils.damp(giri.z, MathUtils.degToRad(-(angoli.y ?? 0)), rapidita, secondi)
    if (nome === 'braccio_sx' || nome === 'braccio_dx') {
      nodo.scale.y = MathUtils.damp(nodo.scale.y, angoli.allunga ?? 1, rapidita, secondi)
      pezzi[nome.replace('braccio', 'mano')].scale.y = 1 / nodo.scale.y // la mano resta della sua misura
    }
  }
}

export function muoviBocca(pezzi: Pezzi, apertura: number) {
  const aperta = apertura > 0.08
  pezzi.bocca_chiusa.visible = !aperta
  pezzi.bocca_aperta.visible = aperta
  pezzi.bocca_aperta.scale.set(0.75 + 0.25 * apertura, Math.max(0.15, apertura), 1)
}

/** Quello che si muove sempre: ciglia, respiro, testa e sopracciglia che accompagnano la voce, salti di festa. */
export function vivi(pezzi: Pezzi, tempo: number, respiro: number, voce: number, salta: boolean) {
  const momento = (tempo + Math.sin(tempo * 0.37) * 0.8) % 4.3 // le ciglia si chiudono ogni quattro secondi circa
  pezzi.occhi.scale.y = momento < 0.13 ? 0.1 : 1
  pezzi.busto.scale.y = 1 + respiro
  pezzi.testa.position.y = pezzi.testa.userData.altezza + voce * 0.012
  if (pezzi.sopracciglia !== undefined) {
    pezzi.sopracciglia.position.y = pezzi.sopracciglia.userData.altezza + voce * 0.014
  }
  pezzi.corpo.position.y = salta ? Math.abs(Math.sin(tempo * 6)) * 0.09 : 0
}

/** Chi non deve muoversi resta in piedi con gli occhi aperti, anche se stava saltando un attimo prima. */
export function fermati(pezzi: Pezzi) {
  vivi(pezzi, 1, 0, 0, false)
}

export function chiudiOcchi(pezzi: Pezzi) {
  pezzi.occhi.scale.y = 0.1
}

/** La stessa posa con una giuntura girata di qualche grado in più. */
export function dondola(posa: Posa, nome: Giuntura, gradi: number): Posa {
  const angoli = posa[nome] ?? {}
  return { ...posa, [nome]: { ...angoli, y: (angoli.y ?? 0) + gradi } }
}

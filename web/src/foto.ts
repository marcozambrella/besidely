// La fila delle foto da fare ai personaggi. Negli elenchi si usa una foto: una scena 3D per ogni amico
// sarebbe troppo pesante per un telefono. Le scatta Studio.tsx, una alla volta.
import { useEffect, useSyncExternalStore } from 'react'
import type { Avatar, VestitiSid } from './api.ts'

/** Sid con il suo livello, da 0 a 5, e i suoi vestiti. Chi ha perso la streak ce l'ha spento. */
export interface SidDi {
  sid: number
  spento?: boolean
  vestiti?: VestitiSid
}

/** Chi va fotografato: un avatar in piedi o seduto, la mascotte di un gruppo con il suo umore da 0 a 5, oppure Sid. */
export type Soggetto = { avatar: Avatar; seduto?: boolean } | { mascotte: string; livello: number } | SidDi

// Le chiavi sono i soggetti scritti in JSON: due persone vestite uguali usano la stessa foto
const fatte = new Map<string, string>() // l'indirizzo dell'immagine, vuoto se il modello non si carica
let fila: string[] = []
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

export function consegnaFoto(chiave: string, immagine: Blob | null) {
  let indirizzo = ''
  if (immagine !== null) {
    indirizzo = URL.createObjectURL(immagine)
  }
  fatte.set(chiave, indirizzo)
  fila = fila.filter((altra) => altra !== chiave)
  avvisa()
}

/** Il prossimo da fotografare, o undefined se la fila è vuota. */
export function useProssimo(): string | undefined {
  return useSyncExternalStore(ascolta, () => fila[0])
}

/** L'indirizzo della foto: undefined finché non è pronta, vuoto se non si può fare. */
export function useFoto(soggetto: Soggetto): string | undefined {
  const chiave = JSON.stringify(soggetto)
  const indirizzo = useSyncExternalStore(ascolta, () => fatte.get(chiave))
  useEffect(() => {
    if (!fatte.has(chiave) && !fila.includes(chiave)) {
      fila = [...fila, chiave]
      avvisa()
    }
  }, [chiave])
  return indirizzo
}

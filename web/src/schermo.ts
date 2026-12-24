// Lo schermo stretto, cioè il telefono tenuto dritto: dove cambia la disposizione, non solo le misure.
import { useSyncExternalStore } from 'react'

const stretto = window.matchMedia('(max-width: 46rem)') // la stessa misura dei fogli di stile

function ascolta(avvisa: () => void) {
  stretto.addEventListener('change', avvisa)
  return () => stretto.removeEventListener('change', avvisa)
}

export function useStretto(): boolean {
  return useSyncExternalStore(ascolta, () => stretto.matches)
}

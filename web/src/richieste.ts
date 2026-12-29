// Chi aspetta una mia risposta: le richieste di amicizia e gli inviti nei gruppi. Sono i numeri accanto a Friends e
// Groups sui cartelli della home, e in tutto quello sulla casetta delle altre pagine. Le pagine che li hanno già letti li segnano qui, senza richiederli.
import { useEffect, useSyncExternalStore } from 'react'
import { leggiGruppi, leggiRichiesteAmicizia } from './api.ts'
import type { Gruppo } from './api.ts'

const OGNI_MINUTO = 60_000

export interface Richieste {
  amici: number
  gruppi: number
}

const NESSUNA: Richieste = { amici: 0, gruppi: 0 }

let richieste = NESSUNA
const ascoltatori = new Set<() => void>()

function segna(nuove: Richieste) {
  richieste = nuove
  for (const avvisa of ascoltatori) {
    avvisa()
  }
}

export function segnaRichieste(quante: number) {
  segna({ ...richieste, amici: quante })
}

export function segnaInviti(gruppi: Gruppo[]) {
  const inviti = gruppi.filter((gruppo) => gruppo.mio_stato === 'invitato')
  segna({ ...richieste, gruppi: inviti.length })
}

function ascolta(avvisa: () => void) {
  ascoltatori.add(avvisa)
  return () => {
    ascoltatori.delete(avvisa)
  }
}

export function useRichieste(): Richieste {
  return useSyncExternalStore(ascolta, () => richieste)
}

/** Chiede i numeri al server subito e poi ogni minuto, finché la pagina che lo usa è aperta. */
export function useGuardaRichieste() {
  useEffect(() => {
    let uscito = false
    async function guarda() {
      try {
        const { ricevute } = await leggiRichiesteAmicizia()
        const gruppi = await leggiGruppi()
        if (!uscito) {
          segnaRichieste(ricevute.length)
          segnaInviti(gruppi)
        }
      } catch {
        // restano i numeri di prima: il guasto lo dice la pagina, se riguarda anche lei
      }
    }
    guarda()
    const giro = setInterval(guarda, OGNI_MINUTO)
    return () => {
      uscito = true
      clearInterval(giro)
      segna(NESSUNA) // chi entra dopo con un altro account non deve vedere i numeri di prima
    }
  }, [])
}

// Com'è lo schermo e cosa ha chiesto la persona: quello che i componenti devono sapere, non solo i fogli di stile.
import { useEffect, useState, useSyncExternalStore } from 'react'

const stretto = window.matchMedia('(max-width: 46rem)') // la stessa misura dei fogli di stile

function ascoltaStretto(avvisa: () => void) {
  stretto.addEventListener('change', avvisa)
  return () => stretto.removeEventListener('change', avvisa)
}

/** Lo schermo stretto, cioè il telefono tenuto dritto: dove cambia la disposizione, non solo le misure. */
export function useStretto(): boolean {
  return useSyncExternalStore(ascoltaStretto, () => stretto.matches)
}

const inPiedi = window.matchMedia('(max-aspect-ratio: 2/3)')

function ascoltaInPiedi(avvisa: () => void) {
  inPiedi.addEventListener('change', avvisa)
  return () => inPiedi.removeEventListener('change', avvisa)
}

/** Lo schermo è molto più alto che largo: qui il palazzo in 3D si allontana, e serve l'immagine fatta da lontano. */
export function useInPiedi(): boolean {
  return useSyncExternalStore(ascoltaInPiedi, () => inPiedi.matches)
}

const piccolo = window.matchMedia('(max-width: 46rem), (max-height: 34rem)')

function ascoltaPiccolo(avvisa: () => void) {
  piccolo.addEventListener('change', avvisa)
  return () => piccolo.removeEventListener('change', avvisa)
}

/** Il telefono, dritto o girato, e la pagina molto ingrandita: due cose grandi insieme non ci stanno. */
export function usePiccolo(): boolean {
  return useSyncExternalStore(ascoltaPiccolo, () => piccolo.matches)
}

const affiancati = window.matchMedia('(min-width: 60rem) and (min-height: 34rem)') // la misura di Lettore.css

function ascoltaAffiancati(avvisa: () => void) {
  affiancati.addEventListener('change', avvisa)
  return () => affiancati.removeEventListener('change', avvisa)
}

/** C'è posto per il documento e l'AI uno accanto all'altra. */
export function useAffiancati(): boolean {
  return useSyncExternalStore(ascoltaAffiancati, () => affiancati.matches)
}

const fermo = window.matchMedia('(prefers-reduced-motion: reduce)')

function ascoltaCalma(avvisa: () => void) {
  const guardia = new MutationObserver(avvisa)
  guardia.observe(document.documentElement, { attributeFilter: ['data-calma'] })
  fermo.addEventListener('change', avvisa)
  return () => {
    guardia.disconnect()
    fermo.removeEventListener('change', avvisa)
  }
}

/**
 * true se niente deve muoversi: lo chiede il sistema, o la persona nelle nostre impostazioni. Vale subito, anche
 * per una scena già aperta. Da guardare in ogni animazione fatta dal codice: le altre le ferma index.css.
 */
export function useCalma(): boolean {
  return useSyncExternalStore(
    ascoltaCalma,
    () => fermo.matches || document.documentElement.dataset.calma === 'si',
  )
}

/** Diventa vero quando la pagina ha finito di caricarsi e il browser non ha altro da fare. */
export function useTranquillo(): boolean {
  const [tranquillo, setTranquillo] = useState(false)
  useEffect(() => {
    let attesa = 0
    function aspetta() {
      attesa = window.setTimeout(() => setTranquillo(true), 600)
    }
    if (document.readyState === 'complete') {
      aspetta()
    } else {
      window.addEventListener('load', aspetta)
    }
    return () => {
      window.removeEventListener('load', aspetta)
      clearTimeout(attesa)
    }
  }, [])
  return tranquillo
}

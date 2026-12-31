// Il viaggio della telecamera da un posto all'altro del palazzo, visto dalla pagina. La pagina c'è da subito, così i
// dati si caricano, ma si vede solo nell'ultimo tratto: finché <html> ha `data-viaggio` la nasconde Palazzo.css.
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { effetto } from './chiamate.ts'

export const VIAGGIO = 1200 // millisecondi
const COMPARE = 800 // quando la pagina comincia a vedersi
const MARGINE = 100 // la telecamera parte un attimo dopo la pagina, e quindi arriva dopo

let arrivo = 0 // quando finisce l'ultimo viaggio partito

const TASTI_DELLA_PAGINA = ['Tab', 'Enter', ' ']

/** Il fuoco sta già sul titolo, ma la pagina non si vede ancora: con la tastiera si premerebbe qualcosa a caso. */
function fermaTasti(evento: KeyboardEvent) {
  if (TASTI_DELLA_PAGINA.includes(evento.key)) {
    evento.preventDefault()
  }
}

/**
 * Il posto per cui è vestito il palazzo. Chi parte dalla home vede ancora le finestre e i passanti di lì finché la pagina
 * nuova non comincia a comparire: da lontano, vederli sparire al clic è uno scatto. Negli altri casi è subito `vista`.
 */
export function useScenario(vista: string): string {
  const [daCasa, setDaCasa] = useState(vista === 'home')
  useEffect(() => {
    if (vista === 'home') {
      setDaCasa(true)
      return
    }
    const attesa = setTimeout(() => setDaCasa(false), COMPARE)
    return () => clearTimeout(attesa)
  }, [vista])
  return daCasa ? 'home' : vista
}

/** Vero quando la telecamera è arrivata. Chi apre il sito da una pagina non viaggia, e non aspetta niente. */
export function useArrivati(): boolean {
  const [arrivati, setArrivati] = useState(false)
  useEffect(() => {
    const attesa = setTimeout(() => setArrivati(true), arrivo - performance.now())
    return () => clearTimeout(attesa)
  }, [])
  return arrivati
}

/** Segue la telecamera a ogni cambio di vista. Il viaggio dura sempre uguale e non si salta; con "Less motion" non c'è. */
export function useViaggio(vista: string | null) {
  const prima = useRef(vista)

  useLayoutEffect(() => {
    const radice = document.documentElement
    const partito = prima.current !== vista
    prima.current = vista
    // senza 3D non c'è viaggio: le due immagini ferme sfumano una nell'altra
    if (!partito || vista === null || radice.dataset.palazzo !== 'vivo') {
      return
    }
    radice.dataset.viaggio = 'si'
    arrivo = performance.now() + VIAGGIO + MARGINE
    effetto('viaggio')
    window.addEventListener('keydown', fermaTasti, true)
    function arriva() {
      delete radice.dataset.viaggio
      window.removeEventListener('keydown', fermaTasti, true)
    }
    const compare = setTimeout(arriva, COMPARE)
    return () => {
      clearTimeout(compare)
      arriva()
    }
  }, [vista])
}

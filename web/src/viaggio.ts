// Il viaggio della telecamera da un posto all'altro del palazzo, visto dalla pagina. La pagina c'è da subito, così i
// dati si caricano, ma si vede solo nell'ultimo tratto: finché <html> ha `data-viaggio` la nasconde Palazzo.css.
import { useLayoutEffect, useRef } from 'react'
import { effetto } from './chiamate.ts'

export const VIAGGIO = 1200 // millisecondi
const COMPARE = 800 // quando la pagina comincia a vedersi

const TASTI_DELLA_PAGINA = ['Tab', 'Enter', ' ']

/** Il fuoco sta già sul titolo, ma la pagina non si vede ancora: con la tastiera si premerebbe qualcosa a caso. */
function fermaTasti(evento: KeyboardEvent) {
  if (TASTI_DELLA_PAGINA.includes(evento.key)) {
    evento.preventDefault()
  }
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

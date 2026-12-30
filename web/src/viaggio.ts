// Il viaggio della telecamera da un posto all'altro del palazzo, visto dalla pagina. La pagina c'è da subito, così i
// dati si caricano, ma si vede solo nell'ultimo tratto: finché <html> ha `data-viaggio` la nasconde Palazzo.css.
import { useLayoutEffect, useRef, useState } from 'react'

export const VIAGGIO = 1200 // millisecondi
const COMPARE = 800 // quando la pagina comincia a vedersi

/** Dice se chi guarda ha toccato qualcosa durante il viaggio: allora si è subito arrivati. */
export function useViaggio(vista: string | null): boolean {
  const prima = useRef(vista)
  const [tagliato, setTagliato] = useState<string | null>(null) // il posto dove si è voluti arrivare subito

  useLayoutEffect(() => {
    const radice = document.documentElement
    const partito = prima.current !== vista
    prima.current = vista
    // senza 3D non c'è viaggio: le due immagini ferme sfumano una nell'altra
    if (!partito || vista === null || radice.dataset.palazzo !== 'vivo') {
      return
    }
    radice.dataset.viaggio = 'si'
    const arriva = () => delete radice.dataset.viaggio
    const compare = setTimeout(arriva, COMPARE)
    function taglia() {
      setTagliato(vista)
      arriva()
    }
    function smetti() {
      window.removeEventListener('pointerdown', taglia)
      window.removeEventListener('keydown', taglia)
      setTagliato(null)
    }
    window.addEventListener('pointerdown', taglia)
    window.addEventListener('keydown', taglia)
    const finito = setTimeout(smetti, VIAGGIO)
    return () => {
      clearTimeout(compare)
      clearTimeout(finito)
      smetti()
      arriva()
    }
  }, [vista])

  return vista !== null && tagliato === vista
}

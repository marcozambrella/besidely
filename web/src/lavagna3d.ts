// La lavagna appesa dentro il luogo: gli stessi tratti della lavagna vera, disegnati su un'immagine per three.js.
import { useEffect, useMemo, useRef } from 'react'
import { CanvasTexture, SRGBColorSpace } from 'three'
import type { Tratto } from './api.ts'
import { LARGHEZZA_FOGLIO, PROPORZIONI_FOGLIO, coloraTratto, creaForma } from './tratti.ts'

const PIXEL = 1024 // quanto è larga l'immagine: nella stanza la lavagna si vede da lontano
const PAUSA = 200 // millisecondi tra un disegno e l'altro: chi scrive manda punti di continuo

type Sfondo = HTMLImageElement | HTMLCanvasElement | null

interface Pronta {
  immagine: CanvasTexture
  proporzioni: number
  forme: WeakMap<Tratto, Path2D> // calcolare una forma costa: si tiene finché il tratto non cambia
}

function creaLavagna(proporzioni: number): Pronta {
  const tela = document.createElement('canvas')
  tela.width = PIXEL
  tela.height = Math.round(PIXEL / proporzioni)
  const immagine = new CanvasTexture(tela)
  immagine.colorSpace = SRGBColorSpace
  return { immagine, proporzioni, forme: new WeakMap() }
}

function ridisegna(lavagna: Pronta, tratti: Tratto[], foglio: number, sfondo: Sfondo) {
  const pennello = lavagna.immagine.image.getContext('2d')!
  const altezza = LARGHEZZA_FOGLIO / lavagna.proporzioni
  const scala = PIXEL / LARGHEZZA_FOGLIO
  pennello.setTransform(scala, 0, 0, scala, 0, 0)
  pennello.fillStyle = '#ffffff'
  pennello.fillRect(0, 0, LARGHEZZA_FOGLIO, altezza)
  if (sfondo !== null) {
    pennello.drawImage(sfondo, 0, 0, LARGHEZZA_FOGLIO, altezza)
  }
  for (const tratto of tratti) {
    if (tratto.foglio !== foglio) {
      continue
    }
    let forma = lavagna.forme.get(tratto)
    if (forma === undefined) {
      forma = creaForma(tratto, lavagna.proporzioni)
      lavagna.forme.set(tratto, forma)
    }
    coloraTratto(pennello, tratto, forma)
  }
  lavagna.immagine.needsUpdate = true
}

/** L'immagine da dare a `lavagna` di Luogo3D. `sfondo` è la pagina di appunti sotto i tratti, se c'è. */
export function useLavagna(tratti: Tratto[], foglio: number, sfondo: Sfondo = null): CanvasTexture {
  let proporzioni = PROPORZIONI_FOGLIO
  if (sfondo !== null) {
    proporzioni = sfondo.width / sfondo.height
  }
  const lavagna = useMemo(() => creaLavagna(proporzioni), [proporzioni])
  const daDisegnare = useRef<Tratto[] | null>(null) // null = non è cambiato niente dall'ultimo disegno

  useEffect(() => {
    return () => lavagna.immagine.dispose()
  }, [lavagna])

  useEffect(() => {
    daDisegnare.current = tratti
  }, [tratti, foglio, sfondo, lavagna])

  useEffect(() => {
    function disegna() {
      if (daDisegnare.current !== null) {
        ridisegna(lavagna, daDisegnare.current, foglio, sfondo)
        daDisegnare.current = null
      }
    }
    disegna() // subito: una tela vuota nella stanza è nera
    const orologio = setInterval(disegna, PAUSA)
    return () => clearInterval(orologio)
  }, [lavagna, foglio, sfondo])

  return lavagna.immagine
}

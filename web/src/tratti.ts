// Come si disegna un tratto. Lo usano la lavagna a tutto schermo e quella appesa dentro il luogo in 3D.
import { getStroke } from 'perfect-freehand'
import type { Punto, Tratto } from './api.ts'

// Il foglio è largo 1000 unità su ogni schermo: così i tratti hanno la stessa forma per tutti
export const LARGHEZZA_FOGLIO = 1000
export const PROPORZIONI_FOGLIO = 4 / 3 // larghezza diviso altezza, quando non c'è uno sfondo

// Queste hanno solo due punti, da dove si preme a dove si lascia, e partono tutte intere alla fine
export const FIGURE = ['linea', 'rettangolo', 'cerchio']

/** Da coordinate 0-1 a unità del foglio. */
function inUnita(punto: Punto, proporzioni: number): { x: number; y: number } {
  return { x: punto[0] * LARGHEZZA_FOGLIO, y: (punto[1] * LARGHEZZA_FOGLIO) / proporzioni }
}

/** I punti per cui passa la linea, in unità del foglio. Le figure ne hanno solo due: gli altri si calcolano qui. */
export function percorso(tratto: Tratto, proporzioni: number): { x: number; y: number }[] {
  const punti = []
  for (const punto of tratto.punti) {
    punti.push(inUnita(punto, proporzioni))
  }
  const a = punti[0]
  const b = punti[punti.length - 1]
  if (tratto.strumento === 'rettangolo') {
    return [a, { x: b.x, y: a.y }, b, { x: a.x, y: b.y }, a]
  }
  if (tratto.strumento === 'cerchio') {
    const giro = []
    for (let i = 0; i <= 64; i++) {
      const angolo = (i / 64) * 2 * Math.PI
      giro.push({
        x: (a.x + b.x) / 2 + (Math.cos(angolo) * (b.x - a.x)) / 2,
        y: (a.y + b.y) / 2 + (Math.sin(angolo) * (b.y - a.y)) / 2,
      })
    }
    return giro
  }
  return punti
}

/** La forma di un tratto, in unità del foglio: vale per qualsiasi ingrandimento. */
export function creaForma(tratto: Tratto, proporzioni: number): Path2D {
  if (FIGURE.includes(tratto.strumento)) {
    const contorno = new Path2D()
    for (const { x, y } of percorso(tratto, proporzioni)) {
      contorno.lineTo(x, y)
    }
    return contorno
  }

  // a mano libera la linea è più larga dove si preme: la forma è il suo bordo, da riempire
  const punti: number[][] = []
  for (const punto of tratto.punti) {
    const { x, y } = inUnita(punto, proporzioni)
    punti.push([x, y, punto[2] ?? 0.5])
  }
  const evidenziatore = tratto.strumento === 'evidenziatore'
  const bordo = getStroke(punti, {
    size: tratto.spessore * LARGHEZZA_FOGLIO,
    thinning: evidenziatore ? 0 : 0.6,
    // dito e mouse non misurano la pressione: la si immagina dalla velocità
    simulatePressure: tratto.punti[0].length === 2,
    last: true,
  })

  const forma = new Path2D()
  for (let i = 0; i < bordo.length; i++) {
    // ogni curva finisce a metà strada dal punto dopo: così il bordo non ha spigoli
    const [x, y] = bordo[i]
    const [xDopo, yDopo] = bordo[(i + 1) % bordo.length]
    forma.quadraticCurveTo(x, y, (x + xDopo) / 2, (y + yDopo) / 2)
  }
  forma.closePath()
  return forma
}

export function coloraTratto(pennello: CanvasRenderingContext2D, tratto: Tratto, forma: Path2D) {
  if (FIGURE.includes(tratto.strumento)) {
    pennello.strokeStyle = tratto.colore
    pennello.lineWidth = tratto.spessore * LARGHEZZA_FOGLIO * 0.6 // larga come la penna premuta a metà
    pennello.lineCap = 'round'
    pennello.lineJoin = 'round'
    pennello.stroke(forma)
    return
  }
  pennello.globalAlpha = tratto.strumento === 'evidenziatore' ? 0.35 : 1
  pennello.fillStyle = tratto.colore
  pennello.fill(forma)
  pennello.globalAlpha = 1
}

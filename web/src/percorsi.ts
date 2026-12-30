// Come si va a piedi da un punto all'altro di una stanza senza attraversare mobili e persone.
// Il pavimento è diviso in quadretti: si cerca la strada che costa meno, poi si raddrizza.
// Metri: x verso destra, z verso chi guarda.

export interface Punto {
  x: number
  z: number
}

/** Un rettangolo sul pavimento. `giro` in radianti, come la rotazione di three.js attorno all'altezza. */
export interface Ostacolo extends Punto {
  giro: number
  largo: number
  fondo: number
  alto?: number // metri: solo la pedana, dove si sale
}

/** Da dove si guarda la scena: y è quanto sta in alto. */
export interface Occhio extends Punto {
  y: number
}

const LATO = 0.2 // di un quadretto
const SINISTRA = -4.1
const DIETRO = -2.1
const COLONNE = 42
const RIGHE = 24
const CORPO = 0.22 // mezza larghezza di chi passa
const PASSO_STRETTO = 4 // vicino a un mobile un metro ne vale quattro: ci si passa solo se conviene
// dentro un mobile non è vietato ma quasi: chi si alza dal letto parte da lì, e deve poterne uscire
const PASSO_ATTRAVERSO = 60
const PASSO_DAVANTI = 10 // davanti alla faccia di qualcuno: meglio fare il giro largo
const TESTA = 1.6 // metri da terra: la cima dei capelli. In piedi e seduti è quasi alla stessa altezza
const MENTO = 0.6
const LARGO_FASCIA = 1.5 // metri: di meno, le due teste si toccano. Misure prese contando i pixel di sei persone

export function dentro(punto: Punto, ostacolo: Ostacolo, margine: number): boolean {
  const dx = punto.x - ostacolo.x
  const dz = punto.z - ostacolo.z
  const seno = Math.sin(ostacolo.giro)
  const coseno = Math.cos(ostacolo.giro)
  const diLato = Math.abs(dx * coseno - dz * seno)
  const inFondo = Math.abs(dx * seno + dz * coseno)
  return diLato < ostacolo.largo / 2 + margine && inFondo < ostacolo.fondo / 2 + margine
}

export function occupato(punto: Punto, ostacoli: Ostacolo[]): boolean {
  return ostacoli.some((ostacolo) => dentro(punto, ostacolo, 0))
}

/**
 * La fascia di pavimento davanti a una persona, verso chi guarda: chi ci sta le copre la faccia. Non è infinita:
 * l'occhio sta in alto, e più in là la faccia si vede sopra la testa di chi passa.
 */
export function davantiA(persona: Punto, occhio: Occhio): Ostacolo {
  const dx = occhio.x - persona.x
  const dz = occhio.z - persona.z
  const distanza = Math.hypot(dx, dz)
  const fondo = (distanza * (TESTA - MENTO)) / (occhio.y - MENTO)
  const x = persona.x + ((dx / distanza) * fondo) / 2
  const z = persona.z + ((dz / distanza) * fondo) / 2
  return { x, z, giro: Math.atan2(dx, dz), largo: LARGO_FASCIA, fondo }
}

function costo(punto: Punto, ostacoli: Ostacolo[], fasce: Ostacolo[]): number {
  let quanto = occupato(punto, fasce) ? PASSO_DAVANTI : 1
  for (const ostacolo of ostacoli) {
    if (dentro(punto, ostacolo, 0)) {
      return PASSO_ATTRAVERSO
    }
    if (dentro(punto, ostacolo, CORPO)) {
      quanto = Math.max(quanto, PASSO_STRETTO)
    }
  }
  return quanto
}

function costoDritto(da: Punto, a: Punto, ostacoli: Ostacolo[], fasce: Ostacolo[]): number {
  const lungo = Math.hypot(a.x - da.x, a.z - da.z)
  const prove = Math.max(1, Math.ceil(lungo / 0.07))
  let somma = 0
  for (let i = 0; i < prove; i++) {
    const quota = (i + 0.5) / prove
    somma += costo({ x: da.x + (a.x - da.x) * quota, z: da.z + (a.z - da.z) * quota }, ostacoli, fasce)
  }
  return (somma / prove) * lungo
}

function quadretto(punto: Punto): number {
  const colonna = Math.round((punto.x - SINISTRA) / LATO)
  const riga = Math.round((punto.z - DIETRO) / LATO)
  return Math.min(Math.max(riga, 0), RIGHE - 1) * COLONNE + Math.min(Math.max(colonna, 0), COLONNE - 1)
}

function centroDi(numero: number): Punto {
  return { x: SINISTRA + (numero % COLONNE) * LATO, z: DIETRO + Math.floor(numero / COLONNE) * LATO }
}

function vicini(numero: number): number[] {
  const colonna = numero % COLONNE
  const riga = Math.floor(numero / COLONNE)
  const trovati = []
  for (let r = Math.max(0, riga - 1); r <= Math.min(RIGHE - 1, riga + 1); r++) {
    for (let c = Math.max(0, colonna - 1); c <= Math.min(COLONNE - 1, colonna + 1); c++) {
      if (r !== riga || c !== colonna) {
        trovati.push(r * COLONNE + c)
      }
    }
  }
  return trovati
}

/** Il quadretto più vicino che non è sotto un mobile: i piedi di chi è seduto sono proprio sul bordo. */
function quadrettoLibero(punto: Punto, ostacoli: Ostacolo[]): number {
  const sotto = quadretto(punto)
  let migliore = sotto
  let distanza = Infinity
  for (const numero of [sotto, ...vicini(sotto)]) {
    const centro = centroDi(numero)
    const lontano = Math.hypot(centro.x - punto.x, centro.z - punto.z)
    if (lontano < distanza && !occupato(centro, ostacoli)) {
      migliore = numero
      distanza = lontano
    }
  }
  return migliore
}

/** I quadretti da attraversare, dal primo all'ultimo: l'algoritmo di Dijkstra. */
function cerca(partenza: number, arrivo: number, ostacoli: Ostacolo[], fasce: Ostacolo[]): number[] {
  const speso: number[] = []
  const prima: number[] = []
  for (let numero = 0; numero < COLONNE * RIGHE; numero++) {
    speso.push(Infinity)
    prima.push(-1)
  }
  speso[partenza] = 0
  const daGuardare = new Set([partenza])
  while (daGuardare.size > 0) {
    let attuale = -1
    for (const numero of daGuardare) {
      if (attuale === -1 || speso[numero] < speso[attuale]) {
        attuale = numero
      }
    }
    if (attuale === arrivo) {
      break
    }
    daGuardare.delete(attuale)
    for (const vicino of vicini(attuale)) {
      if (speso[vicino] <= speso[attuale]) {
        continue // da lì si è già passati spendendo meno
      }
      const totale = speso[attuale] + costoDritto(centroDi(attuale), centroDi(vicino), ostacoli, fasce)
      if (totale < speso[vicino] - 1e-9) {
        speso[vicino] = totale
        prima[vicino] = attuale
        daGuardare.add(vicino)
      }
    }
  }
  if (arrivo !== partenza && prima[arrivo] === -1) {
    return [arrivo] // non c'è strada: si va dritti, invece di cercarla all'infinito con la pagina bloccata
  }
  const strada = [arrivo]
  while (strada[0] !== partenza) {
    strada.unshift(prima[strada[0]])
  }
  return strada
}

/** I punti da raggiungere uno dopo l'altro. L'ultimo è l'arrivo, la partenza non c'è. `fasce` viene da davantiA. */
export function trovaStrada(da: Punto, a: Punto, ostacoli: Ostacolo[], fasce: Ostacolo[]): Punto[] {
  const punti = [da]
  const partenza = quadrettoLibero(da, ostacoli)
  const arrivo = quadrettoLibero(a, ostacoli)
  for (const numero of cerca(partenza, arrivo, ostacoli, fasce)) {
    punti.push(centroDi(numero))
  }
  punti.push(a)

  // si salta avanti finché andare dritti non costa più che seguire i quadretti
  const strada = []
  let qui = 0
  while (qui < punti.length - 1) {
    let prossimo = qui + 1
    let seguendo = costoDritto(punti[qui], punti[prossimo], ostacoli, fasce)
    for (let i = qui + 2; i < punti.length; i++) {
      seguendo += costoDritto(punti[i - 1], punti[i], ostacoli, fasce)
      if (costoDritto(punti[qui], punti[i], ostacoli, fasce) <= seguendo + 0.01) {
        prossimo = i
      }
    }
    strada.push({ x: punti[prossimo].x, z: punti[prossimo].z })
    qui = prossimo
  }
  return strada
}

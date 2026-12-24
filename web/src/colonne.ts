// Come stanno le righe su una pagina: quanto distano di solito, e le colonne. Alcuni PDF con due o più colonne salvano
// il testo riga per riga da un bordo all'altro del foglio: letto così, metà frase di sinistra finisce attaccata a metà
// frase di destra. Qui le colonne si separano.

/** Un pezzetto di riga come lo dà PDF.js, con le misure in punti. */
export interface Parte {
  str: string
  x: number
  y: number
  larghezza: number
  altezza: number
  carattere: string
  hasEOL: boolean // dopo questo pezzetto il PDF va a capo
}

const BUCO = 0.8 // il vuoto tra due colonne, in altezze del carattere: tra due parole è meno
const RIGHE_MINIME = 4 // con meno righe non sono colonne: un titolo, una formula, due etichette
const LARGA = 10 // una colonna di testo, in altezze del carattere: le celle di una tabella sono più strette
const A_META = 0.35 // quante righe cominciano a metà di una frase: nei testi tante, nelle tabelle quasi nessuna
export const CORTA = 0.7 // sotto questa parte della larghezza solita una riga finisce prima: lì finisce il paragrafo
const CONTINUA = /^[\p{Ll}\p{Lo}]/u // comincia minuscola, o con una lettera di un alfabeto senza maiuscole

/** Le stesse parti, con le colonne una dopo l'altra. Una pagina già in ordine torna com'era. */
export function separaColonne(parti: Parte[]): Parte[] {
  const righe = dividiInRighe(parti)
  const taglio = trovaTaglio(righe)
  if (taglio === null) {
    return parti
  }

  const ordinate: Parte[] = []
  let fascia: Parte[][] = [] // le righe una sotto l'altra che il taglio non attraversa
  for (const riga of righe) {
    if (attraversa(riga, taglio)) {
      ordinate.push(...ordinaFascia(fascia, taglio), ...riga)
      fascia = []
    } else {
      fascia.push(riga)
    }
  }
  ordinate.push(...ordinaFascia(fascia, taglio))
  return ordinate
}

/** Prima tutta la sinistra e poi tutta la destra, se sono davvero due colonne di testo. */
function ordinaFascia(righe: Parte[][], taglio: number): Parte[] {
  const sinistra: Parte[][] = []
  const destra: Parte[][] = []
  let divise = 0 // righe con del testo da tutte e due le parti
  for (const riga of righe) {
    const prima = riga.filter((parte) => parte.x < taglio)
    const dopo = riga.filter((parte) => parte.x >= taglio)
    if (prima.some(piena)) {
      sinistra.push(prima)
    }
    if (dopo.some(piena)) {
      destra.push(dopo)
    }
    if (prima.some(piena) && dopo.some(piena)) {
      divise++
    }
  }
  if (divise < RIGHE_MINIME || !eTesto(sinistra) || !eTesto(destra)) {
    return righe.flat()
  }
  // con tre colonne una delle due parti ne contiene ancora due
  return [...separaColonne(conACapo(sinistra)), ...separaColonne(conACapo(destra))]
}

function piena(parte: Parte): boolean {
  return parte.str.trim() !== ''
}

/** Le righe del PDF: ognuna finisce dove va a capo. */
function dividiInRighe(parti: Parte[]): Parte[][] {
  const righe: Parte[][] = []
  let riga: Parte[] = []
  for (const parte of parti) {
    riga.push(parte)
    if (parte.hasEOL) {
      righe.push(riga)
      riga = []
    }
  }
  righe.push(riga)
  return righe
}

/** I vuoti larghi dentro una riga, da dove a dove. */
function buchiDi(riga: Parte[]): [number, number][] {
  const buchi: [number, number][] = []
  const piene = riga.filter(piena)
  for (let i = 1; i < piene.length; i++) {
    const inizio = piene[i - 1].x + piene[i - 1].larghezza
    if (piene[i].x - inizio > BUCO * piene[i].altezza) {
      buchi.push([inizio, piene[i].x])
    }
  }
  return buchi
}

/** Il punto della pagina che cade nel vuoto di più righe, o null se quasi nessuna riga ne ha. */
function trovaTaglio(righe: Parte[][]): number | null {
  const buchi: [number, number][] = []
  for (const riga of righe) {
    buchi.push(...buchiDi(riga))
  }
  let migliore: number | null = null
  let massimo = RIGHE_MINIME - 1
  for (const [inizio, fine] of buchi) {
    const punto = (inizio + fine) / 2
    const quante = buchi.filter((buco) => buco[0] < punto && punto < buco[1]).length
    if (quante > massimo) {
      massimo = quante
      migliore = punto
    }
  }
  return migliore
}

/** Vero se la riga ha del testo da una parte e dall'altra del taglio senza un vuoto largo in mezzo. */
function attraversa(riga: Parte[], taglio: number): boolean {
  const piene = riga.filter(piena)
  const aSinistra = piene.some((parte) => parte.x < taglio)
  const aDestra = piene.some((parte) => parte.x + parte.larghezza > taglio)
  if (!aSinistra || !aDestra) {
    return false
  }
  return !buchiDi(riga).some(([inizio, fine]) => inizio < taglio && taglio < fine)
}

/** Vero se è una colonna di testo: righe larghe, e molte cominciano a metà di una frase. */
function eTesto(righe: Parte[][]): boolean {
  let larghezze = 0
  let aMeta = 0
  for (const riga of righe) {
    const piene = riga.filter(piena)
    const ultima = piene[piene.length - 1]
    larghezze += (ultima.x + ultima.larghezza - piene[0].x) / ultima.altezza
    if (CONTINUA.test(piene[0].str)) {
      aMeta++
    }
  }
  return larghezze / righe.length >= LARGA && aMeta / righe.length >= A_META
}

/** Le righe di una colonna di nuovo in fila, ognuna con il suo a capo alla fine. */
function conACapo(righe: Parte[][]): Parte[] {
  const parti: Parte[] = []
  for (const riga of righe) {
    for (const parte of riga) {
      parti.push({ ...parte, hasEOL: parte === riga[riga.length - 1] })
    }
  }
  return parti
}

/**
 * Quanto distano di solito le righe scritte in quel corpo, e quanto sono larghe. Conta solo dove una frase continua
 * sulla riga dopo, cioè dove la riga dopo comincia minuscola. Zero se sono poche o tutte diverse, come le formule.
 */
export function misuraACapo(parti: Parte[], corpo: number): { distanza: number; larghezza: number } {
  const distanze: number[] = []
  const larghezze: number[] = []
  let sopra: Parte[] = []
  for (const riga of dividiInRighe(parti)) {
    const piene = riga.filter(piena)
    if (piene.length === 0 || Math.abs(piene[0].altezza - corpo) > corpo * 0.05) {
      continue
    }
    if (sopra.length > 0 && CONTINUA.test(piene[0].str) && piene[0].y > sopra[0].y) {
      const ultima = sopra[sopra.length - 1]
      distanze.push(piene[0].y - sopra[0].y)
      larghezze.push(ultima.x + ultima.larghezza - sopra[0].x)
    }
    sopra = piene
  }

  const distanza = mediana(distanze)
  const larghezza = mediana(larghezze)
  let regolari = 0
  for (let i = 0; i < distanze.length; i++) {
    if (Math.abs(distanze[i] - distanza) < distanza * 0.1 && larghezze[i] > larghezza * CORTA) {
      regolari++
    }
  }
  if (regolari < RIGHE_MINIME || regolari < distanze.length * 0.75) {
    return { distanza: 0, larghezza: 0 }
  }
  return { distanza, larghezza }
}

/** Il numero in mezzo, dal più piccolo al più grande. */
function mediana(numeri: number[]): number {
  const inFila = [...numeri].sort((uno, due) => uno - due)
  return inFila[Math.floor(inFila.length / 2)]
}

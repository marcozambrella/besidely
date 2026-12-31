// Le animazioni delle persone. Qui ci sono solo numeri: chi muove i pezzi è Avatar3D.tsx, chi sceglie è regia.ts.
//
// Un'animazione è un elenco di momenti. Ogni momento dice a che secondo arriva e cosa è cambiato: quello che non è
// scritto resta com'era nel momento prima, e tra un momento e l'altro il passaggio è morbido. Si parte sempre dalla
// posa di riposo e alla fine ci si torna da soli. Per aggiungerne una basta una voce in più in attese.ts.
//
// Le misure, tutte dalla parte della persona:
//   corpo                 metri: [verso la sua sinistra, in alto, in avanti]
//   giro                  gradi: tutta la persona che gira su sé stessa
//   seduto                0 in piedi, 1 seduto
//   busto, testa          gradi: [si china in avanti, si piega a sinistra, si gira a sinistra]
//   mano_sx, mano_dx      metri dal bacino a dove sta la mano: [in fuori, in alto, in avanti]. Il gomito viene da sé
//   polso_sx, polso_dx    gradi: [in avanti, in fuori, gira]
//   cosa                  gradi: come è inclinato quello che tiene in mano, con lo stesso ordine del busto
//   gamba_sx, gamba_dx    [gradi in avanti, gradi in fuori, lunghezza: 1 è normale]
//   sguardo               da -1 a 1: [a sinistra, in alto]
//   schiaccia             1 normale, meno di 1 schiacciato, più di 1 allungato
// Punti utili: bocca [0.03, 0.58, 0.42], occhio [0.14, 0.74, 0.4], tempia [0.44, 0.86, 0.06], ginocchia
// [0.13, 0.18, 0.38]. La testa va da 0.43 a 1.13 di altezza ed è larga 0.37 per parte.

type Tre = [number, number, number]
type Due = [number, number]

export interface Figura {
  corpo: Tre
  giro: number
  seduto: number
  busto: Tre
  testa: Tre
  mano_sx: Tre
  mano_dx: Tre
  polso_sx: Tre
  polso_dx: Tre
  cosa: Tre
  gamba_sx: Tre
  gamba_dx: Tre
  sguardo: Due
  schiaccia: number
  viso: NomeViso
  cose: NomeCosa[]
}

const CANALI = [
  'corpo',
  'giro',
  'seduto',
  'busto',
  'testa',
  'mano_sx',
  'mano_dx',
  'polso_sx',
  'polso_dx',
  'cosa',
  'gamba_sx',
  'gamba_dx',
  'sguardo',
  'schiaccia',
] as const

/** Un momento può anche rimandare a riposo una parte sola: `mano_dx: 'riposo'`. */
export type Momento = { a: number; scatto?: boolean } & { [parte in keyof Figura]?: Figura[parte] | 'riposo' }

export interface Animazione {
  dove: 'seduti' | 'in piedi' | 'ovunque'
  durata: number
  momenti: Momento[]
  serve?: 'occhiali' | 'posto davanti' // la fa solo chi ha gli occhiali, o i piedi davanti alla sedia e non sopra
  senza_mani?: boolean // si capisce anche se le mani tengono altro
  con_la_destra?: boolean // non si fa allo specchio: le cose in mano stanno nella destra
}

// ---------- Le espressioni ----------

export type Bocca = 'chiusa' | 'aperta' | 'tonda' | 'dritta' | 'triste' | 'incerta' | 'lingua'

interface Viso {
  occhi: 'aperti' | 'chiusi' | 'felici'
  apertura: number // quanto sono aperti: 1 normale
  sopracciglia: Tre // [quanto è alta la sinistra, la destra, gradi: in su è preoccupato, in giù è concentrato]
  bocca: Bocca
  grande: number // quanto è grande la bocca
}

export const VISI = {
  normale: { occhi: 'aperti', apertura: 1, sopracciglia: [0, 0, 0], bocca: 'chiusa', grande: 1 },
  felice: { occhi: 'felici', apertura: 1, sopracciglia: [0.02, 0.02, 4], bocca: 'aperta', grande: 0.85 },
  contento: { occhi: 'felici', apertura: 1, sopracciglia: [0.012, 0.012, 0], bocca: 'chiusa', grande: 1.25 },
  sorpreso: { occhi: 'aperti', apertura: 1.28, sopracciglia: [0.04, 0.04, 6], bocca: 'tonda', grande: 0.9 },
  concentrato: {
    occhi: 'aperti',
    apertura: 0.9,
    sopracciglia: [0.008, 0.008, 3], // in giù sembrava arrabbiato: chi studia qui è tranquillo
    bocca: 'lingua',
    grande: 1,
  },
  serio: { occhi: 'aperti', apertura: 0.95, sopracciglia: [0.012, 0.012, 3], bocca: 'chiusa', grande: 1 },
  pensieroso: {
    occhi: 'aperti',
    apertura: 1,
    sopracciglia: [0.03, 0.006, 2],
    bocca: 'chiusa',
    grande: 0.9,
  },
  dubbioso: {
    occhi: 'aperti',
    apertura: 1.05,
    sopracciglia: [0.006, 0.034, 10],
    bocca: 'incerta',
    grande: 1.1,
  },
  assonnato: {
    occhi: 'aperti',
    apertura: 0.36,
    sopracciglia: [0.006, 0.006, 12],
    bocca: 'dritta',
    grande: 0.8,
  },
  addormentato: {
    occhi: 'chiusi',
    apertura: 1,
    sopracciglia: [-0.004, -0.004, 8],
    bocca: 'tonda',
    grande: 0.42,
  },
  sbadiglio: { occhi: 'chiusi', apertura: 1, sopracciglia: [0.034, 0.034, 14], bocca: 'tonda', grande: 1.9 },
  strizzato: {
    occhi: 'chiusi',
    apertura: 1,
    sopracciglia: [-0.02, -0.02, -20],
    bocca: 'dritta',
    grande: 1.1,
  },
  sereno: { occhi: 'chiusi', apertura: 1, sopracciglia: [0.01, 0.01, 4], bocca: 'chiusa', grande: 1 },
  triste: { occhi: 'aperti', apertura: 0.85, sopracciglia: [0.004, 0.004, 22], bocca: 'triste', grande: 1.1 },
  fischietta: { occhi: 'aperti', apertura: 1, sopracciglia: [0.022, 0.022, 2], bocca: 'tonda', grande: 0.5 },
  curioso: { occhi: 'aperti', apertura: 1.15, sopracciglia: [0.034, 0.02, 2], bocca: 'chiusa', grande: 0.9 },
} satisfies Record<string, Viso>

export type NomeViso = keyof typeof VISI

// Le cose che compaiono da sole: in mano, in grembo o sopra la testa. Sono in cose.glb
export type NomeCosa =
  'matita' | 'quaderno' | 'libro' | 'borraccia' | 'lampadina' | 'zeta' | 'nota_musicale' | 'domanda'

// ---------- Le pose di riposo ----------

export const IN_PIEDI: Figura = {
  corpo: [0, 0, 0],
  giro: 0,
  seduto: 0,
  busto: [0, 0, 0],
  testa: [0, 0, 0],
  mano_sx: [0.28, -0.09, 0.04],
  mano_dx: [0.28, -0.09, 0.04],
  polso_sx: [0, 0, 0],
  polso_dx: [0, 0, 0],
  cosa: [0, 0, 0],
  gamba_sx: [0, 0, 1],
  gamba_dx: [0, 0, 1],
  sguardo: [0, 0],
  schiaccia: 1,
  viso: 'normale',
  cose: [],
}

export const SEDUTO: Figura = {
  ...IN_PIEDI,
  seduto: 1,
  mano_sx: [0.22, 0.22, 0.3],
  mano_dx: [0.22, 0.22, 0.3],
  gamba_sx: [84, 4, 1],
  gamba_dx: [84, 4, 1],
}

// ---------- Sedersi, alzarsi, dormire ----------

export const DURATA_SEDERSI = 1.1
export const DURATA_ALZARSI = 1

export const MOVIMENTI = {
  si_siede: {
    dove: 'ovunque',
    durata: DURATA_SEDERSI,
    momenti: [
      // un'occhiata indietro alla sedia, poi giù
      { a: 0.25, testa: [12, 0, 48], busto: [10, 0, 14], corpo: [0, -0.03, 0], sguardo: [1, -0.6] },
      {
        a: 0.55,
        seduto: 0.6,
        testa: [-6, 0, 0],
        busto: [30, 0, 0],
        mano_sx: [0.34, 0.2, 0.26],
        mano_dx: [0.34, 0.2, 0.26],
        gamba_sx: [24, 5, 1],
        gamba_dx: [24, 5, 1],
        sguardo: [0, 0],
      },
      {
        a: 0.75,
        seduto: 1,
        corpo: [0, 0, 0],
        busto: [6, 0, 0],
        gamba_sx: [92, 6, 1],
        gamba_dx: [92, 6, 1],
        schiaccia: 0.88,
        viso: 'contento',
      },
      { a: 0.92, schiaccia: 1.04, busto: 'riposo', testa: 'riposo', gamba_sx: 'riposo', gamba_dx: 'riposo' },
    ],
  },
  si_alza: {
    dove: 'ovunque',
    durata: DURATA_ALZARSI,
    momenti: [
      // le mani sulle ginocchia, si carica in avanti e si dà la spinta
      {
        a: 0.25,
        busto: [30, 0, 0],
        testa: [-14, 0, 0],
        mano_sx: [0.15, 0.14, 0.4],
        mano_dx: [0.15, 0.14, 0.4],
        schiaccia: 0.92,
        viso: 'serio',
      },
      { a: 0.55, seduto: 0.35, busto: [26, 0, 0], gamba_sx: [34, 5, 1], gamba_dx: [34, 5, 1], schiaccia: 1 },
      {
        a: 0.75,
        seduto: 0,
        busto: [-3, 0, 0],
        testa: [0, 0, 0],
        gamba_sx: 'riposo',
        gamba_dx: 'riposo',
        mano_sx: 'riposo',
        mano_dx: 'riposo',
        schiaccia: 1.06,
        viso: 'normale',
      },
    ],
  },
  si_addormenta: {
    dove: 'seduti',
    durata: 4,
    momenti: [
      { a: 0.6, viso: 'assonnato', testa: [6, 4, 0] },
      {
        a: 1.4,
        testa: [26, 10, 4],
        busto: [5, 3, 0],
        mano_sx: [0.09, 0.19, 0.36],
        mano_dx: [0.09, 0.19, 0.36],
      },
      { a: 1.6, scatto: true, testa: [-6, 0, 0], busto: [0, 0, 0], viso: 'sorpreso' }, // la testa cade e si riprende
      { a: 2.3, testa: [0, 0, 0], viso: 'assonnato' },
    ],
  },
  dorme: { dove: 'seduti', durata: 4, momenti: [] },
  si_sveglia: {
    dove: 'seduti',
    durata: 3,
    momenti: [
      {
        a: 0.12,
        scatto: true,
        testa: [-12, 0, 0],
        busto: [-6, 0, 0],
        corpo: [0, 0.07, 0],
        mano_sx: [0.36, 0.34, 0.26],
        mano_dx: [0.36, 0.34, 0.26],
        viso: 'sorpreso',
        cose: [],
      },
      { a: 0.35, corpo: [0, 0, 0], testa: [0, 0, 0], schiaccia: 0.94 },
      { a: 0.7, testa: [0, 0, 38], schiaccia: 1, sguardo: [1, 0] },
      { a: 1.15, testa: [0, 0, -38], sguardo: [-1, 0] },
      // si stropiccia un occhio
      {
        a: 1.6,
        testa: [8, 0, 0],
        sguardo: [0, 0],
        viso: 'assonnato',
        mano_dx: [0.14, 0.72, 0.42],
        mano_sx: 'riposo',
      },
      { a: 1.8, mano_dx: [0.18, 0.76, 0.41] },
      { a: 2, mano_dx: [0.12, 0.71, 0.42] },
      { a: 2.2, mano_dx: [0.18, 0.76, 0.41] },
      { a: 2.4, mano_dx: [0.12, 0.71, 0.42] },
    ],
  },
} satisfies Record<string, Animazione>

export const ADDORMENTATO: Figura = {
  ...SEDUTO,
  busto: [9, 7, 0],
  testa: [24, 17, 6],
  mano_sx: [0.09, 0.19, 0.36],
  mano_dx: [0.09, 0.19, 0.36],
  viso: 'addormentato',
  cose: ['zeta'],
}

// ---------- Quello che si chiede da fuori ----------

export type Gesto = 'saluta' | 'spiega' | 'festeggia'

export const GESTI: Record<Gesto, Partial<Figura>> = {
  saluta: { mano_dx: [0.62, 0.68, 0.2], busto: [0, 6, 0], testa: [0, 8, 0], viso: 'felice' },
  spiega: { mano_dx: [0.62, 0.56, 0.16], mano_sx: [0.24, 0.26, 0.32], testa: [0, 4, -8] },
  festeggia: { mano_dx: [0.62, 0.74, 0.12], mano_sx: [0.62, 0.74, 0.12], testa: [-6, 0, 0], viso: 'felice' },
}

export const MANO_ALZATA: Partial<Figura> = {
  mano_dx: [0.46, 0.92, 0], // dritta sopra la testa: sale la spalla e si piega il busto, il braccio non si allunga
  polso_dx: [0, 0, 70], // il palmo verso chi guarda
  busto: [0, 18, 0],
  testa: [0, 18, 0],
  schiaccia: 1.05,
  viso: 'curioso',
}

// le mani sulle due aste, che stanno a 44 cm dal centro
export const CARTELLO_SU: Partial<Figura> = { mano_dx: [0.44, 0.42, 0.18], mano_sx: [0.44, 0.42, 0.18] }
export const CARTELLO_GIU: Partial<Figura> = { mano_dx: [0.36, 0.2, 0.4], mano_sx: [0.36, 0.2, 0.4] }

// ---------- Camminare ----------

export const PASSO = 0.36 // metri: le gambe sono corte

/** `fase` cresce di mezzo giro a ogni passo, `quanto` va da 0, fermo, a 1, passo pieno. */
export function camminando(fase: number, quanto: number): Figura {
  const onda = Math.sin(fase) * quanto
  const avanti = Math.cos(fase) // la gamba che sta tornando avanti si accorcia, così il piede non striscia
  return {
    ...IN_PIEDI,
    corpo: [0, Math.abs(Math.sin(fase)) * -0.02 + Math.abs(avanti) * 0.03 * quanto, 0],
    busto: [5 * quanto, Math.cos(fase) * 5 * quanto, -onda * 9],
    testa: [-3 * quanto, Math.cos(fase) * -4 * quanto, onda * 7],
    gamba_sx: [onda * 34, 0, 1 - 0.16 * quanto * Math.max(0, avanti)],
    gamba_dx: [-onda * 34, 0, 1 - 0.16 * quanto * Math.max(0, -avanti)],
    mano_sx: [0.29, -0.07 + 0.06 * Math.abs(onda), 0.05 - onda * 0.24],
    mano_dx: [0.29, -0.07 + 0.06 * Math.abs(onda), 0.05 + onda * 0.24],
  }
}

// ---------- I conti ----------

/** Le figure intere di ogni momento, con i loro secondi: quello che un momento non dice viene da quello prima. */
export interface Tappa {
  a: number
  scatto: boolean
  figura: Figura
}

export function preparaTappe(animazione: Animazione, da: Figura, riposo: Figura): Tappa[] {
  const tappe: Tappa[] = [{ a: 0, scatto: false, figura: da }]
  for (const momento of animazione.momenti) {
    const figura: Record<string, unknown> = { ...tappe[tappe.length - 1].figura }
    for (const parte of [...CANALI, 'viso', 'cose'] as const) {
      const valore = momento[parte]
      if (valore === 'riposo') {
        figura[parte] = riposo[parte]
      } else if (valore !== undefined) {
        figura[parte] = valore
      }
    }
    tappe.push({ a: momento.a, scatto: momento.scatto === true, figura: figura as unknown as Figura })
  }
  // un giro intero su sé stessi finisce dove è cominciato: non si torna indietro girando al contrario
  const fine = { ...riposo, giro: tappe[tappe.length - 1].figura.giro }
  tappe.push({ a: animazione.durata, scatto: false, figura: fine })
  return tappe
}

function inMezzo(prima: number | number[], dopo: number | number[], quota: number): number | number[] {
  if (typeof prima === 'number') {
    return prima + ((dopo as number) - prima) * quota
  }
  const misto = []
  for (let i = 0; i < prima.length; i++) {
    misto.push(prima[i] + ((dopo as number[])[i] - prima[i]) * quota)
  }
  return misto
}

/** Una figura a metà strada tra due. L'espressione e le cose in mano non hanno vie di mezzo: sono già le nuove. */
export function mescola(prima: Figura, dopo: Figura, quota: number): Figura {
  const mista: Record<string, unknown> = { viso: dopo.viso, cose: dopo.cose }
  for (const canale of CANALI) {
    mista[canale] = inMezzo(prima[canale], dopo[canale], quota)
  }
  return mista as unknown as Figura
}

/** Com'è la persona a un certo secondo dell'animazione. */
export function figuraAl(tappe: Tappa[], secondi: number): Figura {
  let numero = 1
  while (numero < tappe.length - 1 && tappe[numero].a <= secondi) {
    numero += 1
  }
  const prima = tappe[numero - 1]
  const dopo = tappe[numero]
  const quota = Math.min(1, Math.max(0, (secondi - prima.a) / (dopo.a - prima.a)))
  // morbido: parte piano e arriva piano. A scatto: parte subito
  const andamento = dopo.scatto ? 1 - (1 - quota) ** 3 : quota * quota * (3 - 2 * quota)
  return mescola(prima.figura, dopo.figura, andamento)
}

/** Porta una figura verso un'altra, un po' a ogni fotogramma: così si passa bene da qualunque cosa a qualunque altra. */
export function avvicina(attuale: Figura, meta: Figura, rapidita: number, secondi: number): Figura {
  return mescola(attuale, meta, 1 - Math.exp(-rapidita * secondi))
}

/** La stessa figura allo specchio. */
export function specchia(figura: Figura): Figura {
  return {
    ...figura,
    corpo: [-figura.corpo[0], figura.corpo[1], figura.corpo[2]],
    giro: -figura.giro,
    busto: [figura.busto[0], -figura.busto[1], -figura.busto[2]],
    testa: [figura.testa[0], -figura.testa[1], -figura.testa[2]],
    mano_sx: figura.mano_dx,
    mano_dx: figura.mano_sx,
    polso_sx: figura.polso_dx,
    polso_dx: figura.polso_sx,
    gamba_sx: figura.gamba_dx,
    gamba_dx: figura.gamba_sx,
    sguardo: [-figura.sguardo[0], figura.sguardo[1]],
  }
}

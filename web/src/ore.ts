// Che ora è, e com'è la luce a quell'ora. Gli orologi sono due.
//
// Nelle stanze ogni ora vera è un giorno intero: all'ora in punto è l'alba, verso il minuto 20 mezzogiorno, al 40 il
// tramonto, poi la notte. Conta i minuti dell'orologio universale, che sono gli stessi in tutto il mondo: chi è nella
// stessa stanza vede la stessa luce senza chiedere niente al server.
// Nella home è l'ora vera di chi guarda: la sera è sera.
//
// Le ombre dei luoghi sono già dipinte (modelli3d/prepara_luogo.py): qui cambiano solo i colori e la forza delle due
// luci, che le moltiplicano insieme a quelle delle persone e della folla. Così vanno tutti d'accordo.
import { Color, MathUtils } from 'three'

const UN_GIORNO = 3_600_000 // millisecondi veri

/** Che ora è: da 0 a 1, un giorno intero da un'alba all'altra. "scarto" è l'ora del server meno la nostra. */
export function oraDelGioco(scarto: number): number {
  return ((Date.now() + scarto) % UN_GIORNO) / UN_GIORNO
}

/** Che ora è a casa di chi guarda: da 0 a 1, da mezzanotte a mezzanotte. */
export function oraDiCasa(): number {
  const adesso = new Date(Date.now())
  return (adesso.getHours() + adesso.getMinutes() / 60 + adesso.getSeconds() / 3600) / 24
}

export type Momento = {
  volta: string[] // i colori del cielo, dall'orizzonte in su
  cielo: string // la luce che scende dall'alto...
  terra: string // ...e quella che torna dal prato
  forzaCielo: number
  sole: string // di notte è la luce delle lanterne
  forzaSole: number
  lampade: number // 0 spente, 1 accese
}

export type Giornata = { alba: Momento; giorno: Momento; tramonto: Momento; notte: Momento }

// a che punto del giorno c'è ognuno. In mezzo si sfuma dall'uno all'altro
export type Tappa = { quando: number; momento: keyof Giornata }

/** Nelle stanze: in minuti veri, su 60. */
const TAPPE: Tappa[] = [
  { quando: 0, momento: 'alba' },
  { quando: 9 / 60, momento: 'giorno' },
  { quando: 30 / 60, momento: 'giorno' },
  { quando: 40 / 60, momento: 'tramonto' },
  { quando: 48 / 60, momento: 'notte' },
  { quando: 55 / 60, momento: 'notte' },
  { quando: 1, momento: 'alba' },
]

/** Nella home: in ore vere, su 24. */
export const TAPPE_DI_CASA: Tappa[] = [
  { quando: 0, momento: 'notte' },
  { quando: 5.5 / 24, momento: 'notte' },
  { quando: 7 / 24, momento: 'alba' },
  { quando: 8.5 / 24, momento: 'giorno' },
  { quando: 16.5 / 24, momento: 'giorno' },
  { quando: 18.5 / 24, momento: 'tramonto' },
  { quando: 20.5 / 24, momento: 'notte' },
  { quando: 1, momento: 'notte' },
]

export const GIORNATE: Record<string, Giornata> = {
  casa: {
    alba: {
      volta: ['#FFD9B0', '#FBC4B4', '#EBB3C6', '#C3A8DA', '#9AA3DE', '#7C94D6'],
      cielo: '#EBDFF2',
      terra: '#B89C92',
      forzaCielo: 2,
      sole: '#FFD7B0',
      forzaSole: 2.1,
      lampade: 0.35,
    },
    giorno: {
      volta: ['#E9F5F8', '#C9E7F6', '#A3D3F2', '#7FBDEC', '#62A6E2', '#4F92D6'],
      cielo: '#EFF6FF',
      terra: '#CDBFA6',
      forzaCielo: 2.3,
      sole: '#FFF0D8',
      forzaSole: 2.6,
      lampade: 0,
    },
    tramonto: {
      volta: ['#FFCB8E', '#FBA98A', '#E8839A', '#B96BA8', '#7F57A6', '#54479A'],
      cielo: '#F0D3E0',
      terra: '#B98A78',
      forzaCielo: 1.9,
      sole: '#FFC08C',
      forzaSole: 2.3,
      lampade: 0.6,
    },
    notte: {
      volta: ['#F09A78', '#C4688F', '#7F4C98', '#4A3A8C', '#2C2A72', '#1D1F5C'],
      cielo: '#A89BE8',
      terra: '#6E5488',
      forzaCielo: 1.5,
      sole: '#B9A2E6',
      forzaSole: 0.9,
      lampade: 1,
    },
  },
  colosseo: {
    alba: {
      volta: ['#FBE3C0', '#F9D3C2', '#EDBFCB', '#CDB2D8', '#A6A8DC', '#8796D2'],
      cielo: '#F1E6F4',
      terra: '#BFA68C',
      forzaCielo: 2.1,
      sole: '#FFE0C0',
      forzaSole: 2.2,
      lampade: 0.3,
    },
    giorno: {
      volta: ['#E3F1F6', '#C4E3F4', '#A0D0F0', '#7FBBEA', '#66A6E0', '#5896D6'],
      cielo: '#EAF4FF',
      terra: '#CDBF95',
      forzaCielo: 2.4,
      sole: '#FFF3DC',
      forzaSole: 2.8,
      lampade: 0,
    },
    tramonto: {
      volta: ['#F7DCA6', '#F6CFA0', '#F2B79A', '#E79F98', '#C98AA0', '#A57BA6'],
      cielo: '#FFE9D2',
      terra: '#C9A070',
      forzaCielo: 2.2,
      sole: '#FFDEB8',
      forzaSole: 2.6,
      lampade: 0.25,
    },
    notte: {
      volta: ['#E9A183', '#A96F92', '#665390', '#40427F', '#2A3265', '#1C244E'],
      cielo: '#A9ABE6',
      terra: '#6E5C7C',
      forzaCielo: 1.8,
      sole: '#FFCB96',
      forzaSole: 1.9,
      lampade: 1,
    },
  },
}

export type Luce = {
  volta: Color[]
  cielo: Color
  terra: Color
  forzaCielo: number
  sole: Color
  forzaSole: number
  lampade: number
}

function sfuma(da: string, a: string, quota: number): Color {
  return new Color(da).lerp(new Color(a), quota)
}

/** La luce di quel luogo a quell'ora: tra la tappa appena passata e quella dopo. */
export function luceDelle(ora: number, giornata: Giornata, tappe: Tappa[] = TAPPE): Luce {
  let numero = 0
  while (numero < tappe.length - 2 && tappe[numero + 1].quando <= ora) {
    numero++
  }
  const quota = MathUtils.smoothstep(ora, tappe[numero].quando, tappe[numero + 1].quando)
  const prima = giornata[tappe[numero].momento]
  const dopo = giornata[tappe[numero + 1].momento]
  const volta: Color[] = []
  for (let riga = 0; riga < prima.volta.length; riga++) {
    volta.push(sfuma(prima.volta[riga], dopo.volta[riga], quota))
  }
  return {
    volta,
    cielo: sfuma(prima.cielo, dopo.cielo, quota),
    terra: sfuma(prima.terra, dopo.terra, quota),
    forzaCielo: MathUtils.lerp(prima.forzaCielo, dopo.forzaCielo, quota),
    sole: sfuma(prima.sole, dopo.sole, quota),
    forzaSole: MathUtils.lerp(prima.forzaSole, dopo.forzaSole, quota),
    lampade: MathUtils.lerp(prima.lampade, dopo.lampade, quota),
  }
}

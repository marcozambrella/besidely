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
      volta: ['#FFDDB8', '#FDD6C0', '#F6CFC8', '#DCCBD8', '#B3C0E0', '#8FB0DC'],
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
      volta: ['#FFC98C', '#FFC493', '#FDB89A', '#EFB0AA', '#BFAFC4', '#86A3CC'],
      cielo: '#EEDCE4',
      terra: '#B28D7E',
      forzaCielo: 1.9,
      sole: '#FFCBA2',
      forzaSole: 2.3,
      lampade: 0.6,
    },
    notte: {
      volta: ['#C98F84', '#7C6C99', '#47568F', '#2C4280', '#1C3064', '#12224A'],
      cielo: '#97A8E2',
      terra: '#585E80',
      forzaCielo: 1.5,
      sole: '#A9B6EA',
      forzaSole: 0.9,
      lampade: 1,
    },
  },
  colosseo: {
    alba: {
      volta: ['#FBE3C0', '#FAD8C6', '#F0CFD0', '#CFCBDD', '#AEBFE0', '#93B0DB'],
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
      volta: ['#F7D8A8', '#F6C9A2', '#F0B69E', '#DDA9A4', '#B9A4B6', '#94A2C6'],
      cielo: '#F4E3E8',
      terra: '#C39C80',
      forzaCielo: 2.2,
      sole: '#FFD9C6',
      forzaSole: 2.6,
      lampade: 0.25,
    },
    notte: {
      volta: ['#D99A86', '#8F6F96', '#565B96', '#37487F', '#233764', '#16264C'],
      cielo: '#A3B0E2',
      terra: '#66607C',
      forzaCielo: 1.8,
      sole: '#FFD0AC',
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

/** Nella home, quanto sono accese le lampade adesso: 0 di giorno, 1 di notte. */
export function lampadeAdesso(): number {
  return luceDelle(oraDiCasa(), GIORNATE.casa, TAPPE_DI_CASA).lampade
}

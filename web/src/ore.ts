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
      volta: ['#FFDFB8', '#FEDCC4', '#F8DACB', '#DDD6DA', '#B6CCE8', '#8FB8E4'],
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
      volta: ['#FFD196', '#FFCA95', '#FDC09D', '#EFC0AE', '#C2C2CC', '#8AAED4'],
      cielo: '#EFE0E0',
      terra: '#B28D7E',
      forzaCielo: 1.9,
      sole: '#FFCBA2',
      forzaSole: 2.3,
      lampade: 0.6,
    },
    notte: {
      volta: ['#CF9C8C', '#8C7C98', '#58658C', '#3C4E76', '#2B3B5C', '#1E2A45'],
      cielo: '#A9B4DC',
      terra: '#6A6676',
      forzaCielo: 1.7,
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
  parigi: {
    alba: {
      volta: ['#FCE4C6', '#FBDACB', '#F4CFD2', '#D8CCDF', '#B4C2E2', '#97B4DE'],
      cielo: '#F2E8F2',
      terra: '#B9AE8C',
      forzaCielo: 2.1,
      sole: '#FFE0C2',
      forzaSole: 2.2,
      lampade: 0.35,
    },
    giorno: {
      volta: ['#E8F3F6', '#CBE6F4', '#A8D4F0', '#87BEEA', '#6FAAE0', '#6099D6'],
      cielo: '#EDF5FF',
      terra: '#C3C698',
      forzaCielo: 2.4,
      sole: '#FFF2DC',
      forzaSole: 2.7,
      lampade: 0,
    },
    tramonto: {
      volta: ['#FBD9B0', '#F9CBAE', '#F4BBAE', '#E6B0B6', '#C2A9C0', '#9BA5CA'],
      cielo: '#F5E4E8',
      terra: '#B8A584',
      forzaCielo: 2.2,
      sole: '#FFD8C2',
      forzaSole: 2.5,
      lampade: 0.4,
    },
    notte: {
      volta: ['#CF968E', '#87709A', '#525A96', '#354680', '#223664', '#15254C'],
      cielo: '#A2B0E4',
      terra: '#5F6678',
      forzaCielo: 1.8,
      sole: '#FFD0AC',
      forzaSole: 1.9,
      lampade: 1,
    },
  },
  spagna: {
    alba: {
      volta: ['#FCE6C8', '#FADCC8', '#F1D2D2', '#D3CDDF', '#B0C1E1', '#94B2DD'],
      cielo: '#F1E7F2',
      terra: '#C8AC8A',
      forzaCielo: 2.1,
      sole: '#FFE1C2',
      forzaSole: 2.2,
      lampade: 0.3,
    },
    giorno: {
      volta: ['#E6F2F6', '#C6E4F4', '#A2D1F0', '#80BCEA', '#67A7E0', '#5997D6'],
      cielo: '#ECF4FF',
      terra: '#D8C09A',
      forzaCielo: 2.3,
      sole: '#FFF1DA',
      forzaSole: 2.6,
      lampade: 0,
    },
    tramonto: {
      volta: ['#FAD6A6', '#F8CAA4', '#F2B8A2', '#E0ABA8', '#BCA6B8', '#96A4C8'],
      cielo: '#F4E3E6',
      terra: '#C69E80',
      forzaCielo: 2.1,
      sole: '#FFD6BC',
      forzaSole: 2.4,
      lampade: 0.35,
    },
    notte: {
      volta: ['#D69888', '#8C7098', '#555B96', '#374780', '#233764', '#16264C'],
      cielo: '#A3B0E2',
      terra: '#6C6278',
      forzaCielo: 1.7,
      sole: '#FFD0AC',
      forzaSole: 1.8,
      lampade: 1,
    },
  },
  washington: {
    alba: {
      volta: ['#FBE6CE', '#F8DCD0', '#EFD2D8', '#D2CDE0', '#AFC2E2', '#93B3DF'],
      cielo: '#F0E9F4',
      terra: '#BDB59C',
      forzaCielo: 2.1,
      sole: '#FFE3C6',
      forzaSole: 2.2,
      lampade: 0.3,
    },
    giorno: {
      volta: ['#EAF4F7', '#CCE7F5', '#A6D4F1', '#82BEEB', '#68A9E2', '#5998D8'],
      cielo: '#EEF6FF',
      terra: '#CCCFAE',
      forzaCielo: 2.2,
      sole: '#FFF4E2',
      forzaSole: 2.5,
      lampade: 0,
    },
    tramonto: {
      volta: ['#F9D8AC', '#F7CCA8', '#F1BAA6', '#DFADAE', '#BAA8BE', '#94A6CC'],
      cielo: '#F3E4EA',
      terra: '#BBA68C',
      forzaCielo: 2.1,
      sole: '#FFD9C0',
      forzaSole: 2.4,
      lampade: 0.35,
    },
    notte: {
      volta: ['#CE968C', '#866F9A', '#515A97', '#344681', '#213665', '#14254D'],
      cielo: '#A2B1E6',
      terra: '#606880',
      forzaCielo: 1.7,
      sole: '#FFD2B0',
      forzaSole: 1.8,
      lampade: 1,
    },
  },
  // Al chiuso il cielo è quello della finestra. Dalla camera è sempre quasi sera: i palazzi fuori sono sagome accese
  lofi: {
    alba: {
      volta: ['#FFC7A6', '#F3A5A4', '#C98BB4', '#9079BC', '#6E6CB4', '#5F64AC'],
      cielo: '#FFE8D4',
      terra: '#CFA6A8',
      forzaCielo: 2.3,
      sole: '#FFE0BC',
      forzaSole: 1.9,
      lampade: 0.35,
    },
    giorno: {
      volta: ['#FFD0A0', '#FBB391', '#E093A0', '#AA82B8', '#7C78BC', '#6A70B6'],
      cielo: '#FFEEDC',
      terra: '#D2ACA4',
      forzaCielo: 2.5,
      sole: '#FFE8C8',
      forzaSole: 2.1,
      lampade: 0.2,
    },
    tramonto: {
      volta: ['#F29A7E', '#DD7F8C', '#A86596', '#6F4F92', '#443C80', '#34306C'],
      cielo: '#FFE4CC',
      terra: '#C99CA0',
      forzaCielo: 2.2,
      sole: '#FFDCB2',
      forzaSole: 1.9,
      lampade: 0.6,
    },
    notte: {
      volta: ['#B0728C', '#7A5490', '#4C4482', '#30346C', '#202756', '#181D44'],
      cielo: '#F2DCD8',
      terra: '#A88A9C',
      forzaCielo: 2,
      sole: '#FFD2A6',
      forzaSole: 1.8,
      lampade: 1,
    },
  },
  // Dalla finestra del salotto si vede tutta la giornata
  salotto: {
    alba: {
      volta: ['#FFE3C2', '#FBD6C6', '#EECBD2', '#C6C6E0', '#A2BCE4', '#8AB0E0'],
      cielo: '#FFF1E2',
      terra: '#D8BC9E',
      forzaCielo: 2.4,
      sole: '#FFE6CA',
      forzaSole: 1.9,
      lampade: 0.35,
    },
    giorno: {
      volta: ['#E4F3F8', '#C6E6F6', '#A4D6F2', '#84C4EE', '#6EB2E8', '#60A4E0'],
      cielo: '#FFF9EE',
      terra: '#DCC6A4',
      forzaCielo: 2.5,
      sole: '#FFF2DE',
      forzaSole: 2,
      lampade: 0,
    },
    tramonto: {
      volta: ['#FFD29A', '#FDC49A', '#F4B0A0', '#D3A3B4', '#A79EC6', '#8898CA'],
      cielo: '#FFEBD8',
      terra: '#CFAC8E',
      forzaCielo: 2.3,
      sole: '#FFDDBA',
      forzaSole: 1.9,
      lampade: 0.6,
    },
    notte: {
      volta: ['#8C6F92', '#5C5A90', '#3C4A80', '#2A3A6A', '#1E2C54', '#172344'],
      cielo: '#EADCD6',
      terra: '#A68E86',
      forzaCielo: 1.9,
      sole: '#FFD4AA',
      forzaSole: 1.7,
      lampade: 1,
    },
  },
  // Senza finestre: di giorno è solo un filo più chiara
  gaming: {
    alba: {
      volta: ['#4A3E86', '#4A3E86'],
      cielo: '#EFE6FF',
      terra: '#B09CC8',
      forzaCielo: 2.4,
      sole: '#FFF1E4',
      forzaSole: 2.3,
      lampade: 0,
    },
    giorno: {
      volta: ['#4A3E86', '#4A3E86'],
      cielo: '#F2ECFF',
      terra: '#B4A2CC',
      forzaCielo: 2.5,
      sole: '#FFF3E8',
      forzaSole: 2.4,
      lampade: 0,
    },
    tramonto: {
      volta: ['#4A3E86', '#4A3E86'],
      cielo: '#F0E4FA',
      terra: '#B29AC2',
      forzaCielo: 2.4,
      sole: '#FFEDDC',
      forzaSole: 2.3,
      lampade: 0,
    },
    notte: {
      volta: ['#4A3E86', '#4A3E86'],
      cielo: '#E6DEFA',
      terra: '#A694C4',
      forzaCielo: 2.2,
      sole: '#FFEBDC',
      forzaSole: 2.2,
      lampade: 0,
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

/** La tappa appena passata, quella dopo, e a che punto si è tra le due. */
function traLeTappe(ora: number, giornata: Giornata, tappe: Tappa[]) {
  let numero = 0
  while (numero < tappe.length - 2 && tappe[numero + 1].quando <= ora) {
    numero++
  }
  const quota = MathUtils.smoothstep(ora, tappe[numero].quando, tappe[numero + 1].quando)
  return { prima: giornata[tappe[numero].momento], dopo: giornata[tappe[numero + 1].momento], quota }
}

/** La luce di quel luogo a quell'ora. */
export function luceDelle(ora: number, giornata: Giornata, tappe: Tappa[] = TAPPE): Luce {
  const { prima, dopo, quota } = traLeTappe(ora, giornata, tappe)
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
  const { prima, dopo, quota } = traLeTappe(oraDiCasa(), GIORNATE.casa, TAPPE_DI_CASA)
  return MathUtils.lerp(prima.lampade, dopo.lampade, quota)
}

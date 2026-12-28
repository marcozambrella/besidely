// Che ora è nel gioco, e com'è la luce a quell'ora. Ogni ora vera è un giorno intero: all'ora in punto è l'alba, verso il
// minuto 20 mezzogiorno, al 40 il tramonto, poi la notte. Conta i minuti dell'orologio universale, che sono gli stessi in
// tutto il mondo: chi è nella stessa stanza vede la stessa luce senza chiedere niente al server.
//
// Le ombre dei luoghi sono già dipinte (modelli3d/prepara_luogo.py): qui cambiano solo i colori e la forza delle due
// luci, che le moltiplicano insieme a quelle delle persone e della folla. Così vanno tutti d'accordo.
import { Color, MathUtils } from 'three'

const UN_GIORNO = 3_600_000 // millisecondi veri

/** Che ora è: da 0 a 1, un giorno intero da un'alba all'altra. "scarto" è l'ora del server meno la nostra. */
export function oraDelGioco(scarto: number): number {
  return ((Date.now() + scarto) % UN_GIORNO) / UN_GIORNO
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

// a che punto del giorno c'è ognuno, in minuti veri. In mezzo si sfuma dall'uno all'altro
const TAPPE: { minuto: number; momento: keyof Giornata }[] = [
  { minuto: 0, momento: 'alba' },
  { minuto: 9, momento: 'giorno' },
  { minuto: 30, momento: 'giorno' },
  { minuto: 40, momento: 'tramonto' },
  { minuto: 48, momento: 'notte' },
  { minuto: 55, momento: 'notte' },
  { minuto: 60, momento: 'alba' },
]

export const GIORNATE: Record<string, Giornata> = {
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
export function luceDelle(ora: number, giornata: Giornata): Luce {
  const minuto = MathUtils.clamp(ora, 0, 1) * 60
  let numero = 0
  while (numero < TAPPE.length - 2 && TAPPE[numero + 1].minuto <= minuto) {
    numero++
  }
  const quota = MathUtils.smoothstep(minuto, TAPPE[numero].minuto, TAPPE[numero + 1].minuto)
  const prima = giornata[TAPPE[numero].momento]
  const dopo = giornata[TAPPE[numero + 1].momento]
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

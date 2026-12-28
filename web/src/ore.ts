// Com'è la luce nei luoghi di giorno, al tramonto e di sera. Che ora è lo dice un numero solo: 0 giorno, 0.5 tramonto,
// 1 sera; in mezzo si sfuma. Chi lo sceglie sta fuori di qui: a tutti nella stessa stanza deve arrivare lo stesso.
//
// Le ombre dei luoghi sono già dipinte (modelli3d/prepara_luogo.py): qui cambiano solo i colori e la forza delle due
// luci, che le moltiplicano insieme a quelle delle persone e della folla. Così vanno tutti d'accordo.
import { Color, MathUtils } from 'three'

export type Momento = {
  volta: string[] // i colori del cielo, dall'orizzonte in su
  cielo: string // la luce che scende dall'alto...
  terra: string // ...e quella che torna dal prato
  forzaCielo: number
  sole: string // di sera è la luce delle lanterne
  forzaSole: number
  lampade: number // 0 spente, 1 accese
}

export type Giornata = {
  solita: number // l'ora che si vede se nessuno ne chiede una
  momenti: [Momento, Momento, Momento]
}

export const GIORNATE: Record<string, Giornata> = {
  colosseo: {
    solita: 0.5,
    momenti: [
      {
        volta: ['#E3F1F6', '#C4E3F4', '#A0D0F0', '#7FBBEA', '#66A6E0', '#5896D6'],
        cielo: '#EAF4FF',
        terra: '#CDBF95',
        forzaCielo: 2.4,
        sole: '#FFF3DC',
        forzaSole: 2.8,
        lampade: 0,
      },
      {
        volta: ['#F7DCA6', '#F6CFA0', '#F2B79A', '#E79F98', '#C98AA0', '#A57BA6'],
        cielo: '#FFE9D2',
        terra: '#C9A070',
        forzaCielo: 2.2,
        sole: '#FFDEB8',
        forzaSole: 2.6,
        lampade: 0.25,
      },
      {
        volta: ['#E9A183', '#A96F92', '#665390', '#40427F', '#2A3265', '#1C244E'],
        cielo: '#A9ABE6',
        terra: '#6E5C7C',
        forzaCielo: 1.8,
        sole: '#FFCB96',
        forzaSole: 1.9,
        lampade: 1,
      },
    ],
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

/** La luce di quel luogo a quell'ora: a metà strada tra i due momenti più vicini. */
export function luceDelle(ora: number, momenti: Momento[]): Luce {
  const posto = MathUtils.clamp(ora, 0, 1) * (momenti.length - 1)
  const numero = Math.min(Math.floor(posto), momenti.length - 2)
  const quota = posto - numero
  const prima = momenti[numero]
  const dopo = momenti[numero + 1]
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

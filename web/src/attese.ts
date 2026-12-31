// Quello che fanno le persone mentre studiano: le attese, i gesti di chi parla, le pose di riposo.
// Come si scrive un'animazione è spiegato in cima ad animazioni.ts. Devono leggersi da lontano: movimenti grandi.
import { IN_PIEDI, SEDUTO } from './animazioni.ts'
import type { Animazione, Figura, Momento } from './animazioni.ts'

/** Ripete gli stessi momenti: per grattarsi, scrivere, tamburellare. `ogni` è quanto dura un giro, in secondi. */
function ripeti(volte: number, da: number, ogni: number, giro: Momento[]): Momento[] {
  const tutti: Momento[] = []
  for (let volta = 0; volta < volte; volta++) {
    for (const momento of giro) {
      tutti.push({ ...momento, a: da + volta * ogni + momento.a })
    }
  }
  return tutti
}

export const ATTESE = {
  // ---------- seduti e in piedi ----------
  stiracchiarsi: {
    dove: 'ovunque',
    durata: 3.8,
    momenti: [
      { a: 0.5, busto: [8, 0, 0], mano_sx: [0.12, 0.3, 0.36], mano_dx: [0.12, 0.3, 0.36], schiaccia: 0.93 },
      { a: 0.8, mano_sx: [0.5, 0.7, 0.3], mano_dx: [0.5, 0.7, 0.3], viso: 'assonnato' },
      {
        a: 1.4,
        busto: [-10, 0, 0],
        testa: [-14, 0, 0],
        mano_sx: [0.52, 0.86, 0.06],
        mano_dx: [0.52, 0.86, 0.06],
        schiaccia: 1.1,
        viso: 'sbadiglio',
      },
      { a: 1.9, busto: [-8, 13, 0] },
      { a: 2.5, busto: [-8, -13, 0] },
      {
        a: 3.1,
        busto: [0, 0, 0],
        testa: [0, 0, 0],
        mano_sx: [0.62, 0.46, 0.14],
        mano_dx: [0.62, 0.46, 0.14],
        schiaccia: 0.95,
        viso: 'contento',
      },
    ],
  },
  grattarsi_la_testa: {
    dove: 'ovunque',
    durata: 3.4,
    momenti: [
      { a: 0.4, mano_dx: [0.52, 0.8, 0.2], viso: 'dubbioso' },
      {
        a: 0.7,
        mano_dx: [0.42, 0.85, 0.1],
        polso_dx: [0, 30, 0],
        testa: [4, 9, -8],
        sguardo: [0.8, 0.9],
        cose: ['domanda'],
      },
      ...ripeti(6, 0.7, 0.32, [
        { a: 0.16, mano_dx: [0.42, 0.89, 0.06] },
        { a: 0.32, mano_dx: [0.42, 0.82, 0.12] },
      ]),
      { a: 2.9, mano_dx: [0.52, 0.6, 0.24], polso_dx: [0, 0, 0], cose: [] },
    ],
  },
  sbadigliare: {
    dove: 'ovunque',
    durata: 3.4,
    senza_mani: true,
    momenti: [
      { a: 0.4, viso: 'assonnato', testa: [6, 0, 0] },
      { a: 1, viso: 'sbadiglio', testa: [-16, 5, 0], schiaccia: 1.07, mano_dx: [0.26, 0.5, 0.42] },
      { a: 2, testa: [-20, 7, 0], schiaccia: 1.09 },
      { a: 2.3, viso: 'assonnato', testa: [10, 0, 0], schiaccia: 0.95, mano_dx: 'riposo' },
      { a: 2.45, testa: [6, 0, 22], viso: 'strizzato' }, // scuote la testa per svegliarsi
      { a: 2.62, testa: [6, 0, -22] },
      { a: 2.79, testa: [4, 0, 18] },
      { a: 2.96, testa: [2, 0, -12], viso: 'normale' },
    ],
  },
  bere: {
    dove: 'ovunque',
    durata: 3.8,
    con_la_destra: true,
    momenti: [
      { a: 0.35, mano_dx: [0.36, 0.2, 0.32], cose: ['borraccia'] },
      { a: 0.7, mano_dx: [0.24, 0.46, 0.42], sguardo: [-0.7, -0.5], viso: 'contento' },
      { a: 1.1, mano_dx: [0.03, 0.63, 0.47], cosa: [-68, 0, 0], testa: [-15, 0, 0], viso: 'sereno' },
      ...ripeti(3, 1.1, 0.42, [
        { a: 0.2, schiaccia: 1.05, testa: [-19, 0, 0] },
        { a: 0.42, schiaccia: 1, testa: [-15, 0, 0] },
      ]),
      { a: 2.8, mano_dx: [0.24, 0.4, 0.4], cosa: [0, 0, 0], testa: [-4, 0, 0], viso: 'felice' },
      { a: 3.3, mano_dx: [0.36, 0.2, 0.3], viso: 'contento' },
      { a: 3.5, cose: [] },
    ],
  },
  guardare_il_vicino: {
    dove: 'ovunque',
    durata: 3.8,
    senza_mani: true,
    momenti: [
      { a: 0.3, sguardo: [1, 0], viso: 'curioso' },
      { a: 0.8, busto: [8, 17, 10], testa: [4, 6, 44] },
      { a: 1.7, busto: [10, 20, 12], testa: [10, 8, 44], sguardo: [1, -0.6] }, // sbircia più da vicino
      { a: 2.3, viso: 'felice', testa: [-4, 6, 40] },
      { a: 2.55, testa: [10, 6, 40] },
      { a: 2.8, testa: [-2, 6, 36], sguardo: [0.6, 0] },
      { a: 3.2, viso: 'contento', busto: [0, 0, 0], sguardo: [0, 0] },
    ],
  },
  contare_sulle_dita: {
    dove: 'ovunque',
    durata: 4,
    momenti: [
      {
        a: 0.6,
        mano_sx: [0.08, 0.28, 0.42],
        mano_dx: [0.14, 0.46, 0.42],
        testa: [16, 0, 6],
        sguardo: [0.3, -1],
        viso: 'pensieroso',
      },
      ...ripeti(4, 0.6, 0.62, [
        { a: 0.16, scatto: true, mano_dx: [-0.05, 0.38, 0.45], testa: [22, 0, 6] },
        { a: 0.62, mano_dx: [0.2, 0.5, 0.42], testa: [14, 0, 6] },
      ]),
      { a: 3.4, testa: [-6, 0, 0], sguardo: [0, 0], viso: 'contento', mano_dx: [0.3, 0.42, 0.34] },
    ],
  },
  annuire: {
    dove: 'ovunque',
    durata: 2.6,
    senza_mani: true,
    momenti: [
      { a: 0.3, testa: [-8, 0, 0], viso: 'contento' },
      ...ripeti(4, 0.3, 0.44, [
        { a: 0.2, testa: [20, 0, 0], busto: [5, 0, 0] },
        { a: 0.44, testa: [-7, 0, 0], busto: [0, 0, 0] },
      ]),
    ],
  },
  avere_un_idea: {
    dove: 'ovunque',
    durata: 3.8,
    con_la_destra: true,
    momenti: [
      { a: 0.4, mano_dx: [0.07, 0.45, 0.36], testa: [6, 6, 0], sguardo: [0.8, 0.8], viso: 'pensieroso' },
      { a: 1.2, sguardo: [-0.8, 0.9], testa: [6, -6, 0] },
      { a: 1.35, corpo: [0, -0.04, 0], schiaccia: 0.9 },
      {
        a: 1.55,
        scatto: true,
        corpo: [0, 0.09, 0],
        schiaccia: 1.1,
        testa: [-4, 10, 0], // la testa fa posto al braccio
        busto: [0, 6, 0],
        mano_dx: [0.48, 0.92, 0.08],
        mano_sx: [0.36, 0.4, 0.3],
        sguardo: [0, 0],
        viso: 'sorpreso',
        cose: ['lampadina'],
      },
      { a: 1.8, corpo: [0, 0, 0], schiaccia: 1 },
      { a: 2, viso: 'felice', mano_dx: [0.5, 0.84, 0.1] },
      { a: 2.2, mano_dx: [0.48, 0.92, 0.08] },
      { a: 2.4, mano_dx: [0.5, 0.84, 0.1] },
      { a: 3, mano_dx: [0.48, 0.9, 0.08] },
      { a: 3.2, cose: [] },
    ],
  },
  sistemarsi_gli_occhiali: {
    dove: 'ovunque',
    durata: 2.6,
    serve: 'occhiali',
    momenti: [
      { a: 0.45, mano_dx: [0.2, 0.68, 0.44], testa: [12, 0, 0], viso: 'serio' },
      { a: 0.9, mano_dx: [0.2, 0.74, 0.44], testa: [-8, 0, 0] },
      { a: 1.5, sguardo: [0, 0.3] },
      { a: 1.9, mano_dx: [0.34, 0.5, 0.3], viso: 'contento' },
    ],
  },
  stropicciarsi_un_occhio: {
    dove: 'ovunque',
    durata: 3,
    momenti: [
      { a: 0.45, mano_dx: [0.24, 0.7, 0.4], testa: [10, -8, 0], busto: [4, 0, 0], viso: 'strizzato' },
      ...ripeti(3, 0.45, 0.36, [
        { a: 0.18, mano_dx: [0.27, 0.64, 0.4], testa: [10, -13, 0] },
        { a: 0.36, mano_dx: [0.24, 0.76, 0.4], testa: [10, -6, 0] },
      ]),
      { a: 1.9, viso: 'sorpreso', testa: [-5, 0, 0], busto: [0, 0, 0], mano_dx: 'riposo' },
      { a: 2.2, testa: [0, 0, 16] },
      { a: 2.5, testa: [0, 0, -12], viso: 'normale' },
    ],
  },
  ballare_sul_posto: {
    dove: 'ovunque',
    durata: 5.4,
    senza_mani: true,
    momenti: [
      { a: 0.3, viso: 'sereno', cose: ['nota_musicale'] },
      ...ripeti(5, 0.3, 0.92, [
        {
          a: 0.23,
          testa: [9, 14, 0],
          busto: [0, -8, 6],
          corpo: [0.03, -0.03, 0],
          mano_sx: [0.3, 0.44, 0.34],
          mano_dx: [0.24, 0.26, 0.36],
        },
        { a: 0.46, testa: [-4, 8, 0], corpo: [0.02, 0.01, 0] },
        {
          a: 0.69,
          testa: [9, -14, 0],
          busto: [0, 8, -6],
          corpo: [-0.03, -0.03, 0],
          mano_sx: [0.24, 0.26, 0.36],
          mano_dx: [0.3, 0.44, 0.34],
        },
        { a: 0.92, testa: [-4, -8, 0], corpo: [-0.02, 0.01, 0] },
      ]),
      { a: 5, cose: [], viso: 'contento', corpo: [0, 0, 0] },
    ],
  },
  sgranchirsi_il_collo: {
    dove: 'ovunque',
    durata: 4,
    senza_mani: true,
    momenti: [
      { a: 0.6, testa: [0, 26, 0], viso: 'sereno', schiaccia: 0.97 },
      { a: 1.2, testa: [26, 0, 0] },
      { a: 1.8, testa: [0, -26, 0] },
      { a: 2.4, testa: [-18, 0, 0], schiaccia: 1.03 },
      { a: 2.9, testa: [0, 24, 0] },
      { a: 3.3, testa: [4, 0, 0], viso: 'contento' },
    ],
  },
  scrocchiarsi_le_mani: {
    dove: 'ovunque',
    durata: 2.8,
    momenti: [
      { a: 0.4, mano_sx: [0.05, 0.3, 0.33], mano_dx: [0.05, 0.3, 0.33], viso: 'serio' },
      {
        a: 0.9,
        mano_sx: [0.05, 0.36, 0.56],
        mano_dx: [0.05, 0.36, 0.56],
        busto: [-7, 0, 0],
        testa: [6, 0, 0],
        viso: 'strizzato',
      },
      { a: 1.5, mano_sx: [0.05, 0.4, 0.58], mano_dx: [0.05, 0.4, 0.58] },
      { a: 1.8, mano_sx: [0.34, 0.4, 0.34], mano_dx: [0.34, 0.4, 0.34], busto: [0, 0, 0], viso: 'contento' },
      { a: 1.93, mano_sx: [0.36, 0.26, 0.34], mano_dx: [0.36, 0.46, 0.34] }, // e le scuote
      { a: 2.06, mano_sx: [0.36, 0.46, 0.34], mano_dx: [0.36, 0.26, 0.34] },
      { a: 2.19, mano_sx: [0.36, 0.26, 0.34], mano_dx: [0.36, 0.46, 0.34] },
    ],
  },
  starnutire: {
    dove: 'ovunque',
    durata: 3.4,
    senza_mani: true,
    momenti: [
      { a: 0.4, testa: [-9, 0, 0], viso: 'sorpreso', schiaccia: 1.03 },
      { a: 0.6, testa: [-6, 0, 0] },
      { a: 0.9, testa: [-16, 0, 0], schiaccia: 1.06, viso: 'sbadiglio' },
      { a: 1.05, testa: [-13, 0, 0] },
      { a: 1.35, testa: [-24, 0, 0], busto: [-8, 0, 0], schiaccia: 1.1, mano_dx: [0.3, 0.5, 0.42] },
      {
        a: 1.47,
        scatto: true,
        testa: [30, 0, 0],
        busto: [20, 0, 0],
        schiaccia: 0.86,
        mano_dx: [0.12, 0.4, 0.44],
        viso: 'strizzato',
      },
      { a: 1.9, schiaccia: 1 },
      { a: 2.4, testa: [0, 0, 18], busto: [0, 0, 0], mano_dx: 'riposo', viso: 'dubbioso' }, // qualcuno l'ha visto?
      { a: 2.8, testa: [0, 0, -18] },
    ],
  },
  ridere: {
    dove: 'ovunque',
    durata: 3.2,
    senza_mani: true,
    momenti: [
      { a: 0.3, viso: 'felice', testa: [-14, 6, 0], mano_dx: [0.08, 0.26, 0.3] },
      ...ripeti(8, 0.3, 0.26, [
        { a: 0.13, busto: [7, 2, 0], schiaccia: 0.94, corpo: [0, 0.02, 0] },
        { a: 0.26, busto: [-4, -2, 0], schiaccia: 1.03, corpo: [0, 0, 0] },
      ]),
      { a: 2.7, viso: 'contento', testa: [4, 0, 0], busto: [0, 0, 0], schiaccia: 1 },
    ],
  },
  pensare: {
    dove: 'ovunque',
    durata: 4.6,
    momenti: [
      {
        a: 0.5,
        mano_dx: [0.09, 0.44, 0.36],
        mano_sx: [-0.04, 0.24, 0.32],
        testa: [4, -10, -8],
        busto: [4, 0, -6],
        sguardo: [0.9, 0.9],
        viso: 'pensieroso',
      },
      { a: 1.3, mano_dx: [0.1, 0.41, 0.38] },
      { a: 1.5, mano_dx: [0.09, 0.45, 0.36] },
      { a: 1.7, mano_dx: [0.1, 0.41, 0.38] },
      { a: 1.9, mano_dx: [0.09, 0.45, 0.36] },
      { a: 2.5, sguardo: [-0.9, 0.9], testa: [2, 8, 10] },
      { a: 3.6, viso: 'dubbioso' },
    ],
  },
  esultare: {
    dove: 'ovunque',
    durata: 2.6,
    momenti: [
      { a: 0.3, schiaccia: 0.88, busto: [12, 0, 0], mano_dx: [0.24, 0.3, 0.36], mano_sx: [0.24, 0.3, 0.36] },
      {
        a: 0.48,
        scatto: true,
        schiaccia: 1.1,
        busto: [-7, 6, 0],
        testa: [-4, 10, 0],
        corpo: [0, 0.1, 0],
        mano_dx: [0.48, 0.92, 0.1],
        mano_sx: [0.3, 0.4, 0.32],
        viso: 'felice',
      },
      { a: 0.75, corpo: [0, 0, 0], schiaccia: 0.96 },
      ...ripeti(3, 0.75, 0.36, [
        { a: 0.18, mano_dx: [0.36, 0.62, 0.32], busto: [4, 4, 0] },
        { a: 0.36, mano_dx: [0.48, 0.92, 0.1], busto: [-6, 6, 0], schiaccia: 1.04 },
      ]),
    ],
  },
  dimenticare_qualcosa: {
    dove: 'ovunque',
    durata: 3.6,
    momenti: [
      { a: 0.25, scatto: true, viso: 'sorpreso', testa: [-8, 0, 0], schiaccia: 1.07 },
      { a: 0.7, mano_dx: [0.36, 0.7, 0.44] },
      {
        a: 0.85,
        scatto: true,
        mano_dx: [0.12, 0.84, 0.44],
        polso_dx: [0, 30, 0],
        testa: [14, -8, 0],
        busto: [8, 0, 0],
        schiaccia: 0.94,
        viso: 'strizzato',
      },
      { a: 1.5, testa: [18, 0, 12] },
      { a: 1.8, testa: [18, 0, -12] },
      { a: 2.1, testa: [18, 0, 12] },
      {
        a: 2.6,
        mano_dx: [0.26, 0.4, 0.34],
        polso_dx: [0, 0, 0],
        testa: [8, 6, 0],
        schiaccia: 1,
        viso: 'dubbioso',
      },
    ],
  },
  sbuffare: {
    dove: 'ovunque',
    durata: 3.4,
    momenti: [
      { a: 0.9, schiaccia: 1.1, testa: [-10, 0, 0], busto: [-6, 0, 0], viso: 'serio', sguardo: [0, 1] },
      { a: 1.1, viso: 'fischietta', sguardo: [0, 0] },
      { a: 2.1, schiaccia: 0.88, testa: [20, 0, 0], busto: [14, 0, 0] },
      { a: 2.7, viso: 'sereno' },
    ],
  },
  salutare: {
    dove: 'ovunque',
    durata: 2.8,
    momenti: [
      { a: 0.4, mano_dx: [0.52, 0.88, 0.14], testa: [0, 11, -12], busto: [0, 6, -4], viso: 'felice' },
      ...ripeti(4, 0.4, 0.4, [
        { a: 0.2, mano_dx: [0.6, 0.84, 0.14], polso_dx: [0, 26, 0] },
        { a: 0.4, mano_dx: [0.48, 0.9, 0.14], polso_dx: [0, -20, 0] },
      ]),
    ],
  },
  battere_le_mani: {
    dove: 'ovunque',
    durata: 2.8,
    momenti: [
      { a: 0.3, mano_sx: [0.24, 0.46, 0.4], mano_dx: [0.24, 0.46, 0.4], viso: 'felice', testa: [-5, 0, 0] },
      ...ripeti(8, 0.3, 0.25, [
        { a: 0.11, mano_sx: [0.05, 0.48, 0.42], mano_dx: [0.05, 0.48, 0.42], schiaccia: 0.98 },
        { a: 0.25, mano_sx: [0.24, 0.46, 0.4], mano_dx: [0.24, 0.46, 0.4], schiaccia: 1.02 },
      ]),
    ],
  },
  sistemarsi_i_capelli: {
    dove: 'ovunque',
    durata: 3,
    momenti: [
      { a: 0.3, mano_sx: [0.52, 0.7, 0.2], mano_dx: [0.52, 0.7, 0.2] },
      { a: 0.4, polso_sx: [0, 30, 0], polso_dx: [0, 30, 0] },
      { a: 0.6, mano_sx: [0.5, 0.84, 0.12], mano_dx: [0.5, 0.84, 0.12], testa: [8, 0, 0], viso: 'sereno' },
      { a: 1.1, mano_sx: [0.48, 0.66, 0.08], mano_dx: [0.48, 0.66, 0.08], testa: [0, 8, 0] },
      { a: 1.5, mano_sx: [0.5, 0.84, 0.12], mano_dx: [0.5, 0.84, 0.12], testa: [8, 0, 0] },
      { a: 2, mano_sx: [0.48, 0.66, 0.08], mano_dx: [0.48, 0.66, 0.08], testa: [0, -8, 0] },
      { a: 2.4, viso: 'contento', testa: [-6, 0, 14], polso_sx: [0, 0, 0], polso_dx: [0, 0, 0] },
    ],
  },
  scaldarsi_le_mani: {
    dove: 'ovunque',
    durata: 3.8,
    momenti: [
      {
        a: 0.4,
        mano_sx: [0.05, 0.42, 0.42],
        mano_dx: [0.05, 0.42, 0.42],
        testa: [10, 0, 0],
        busto: [6, 0, 0],
        viso: 'fischietta',
        schiaccia: 0.95,
      },
      { a: 1.3, testa: [14, 0, 0], schiaccia: 0.91 },
      ...ripeti(6, 1.3, 0.28, [
        {
          a: 0.14,
          mano_sx: [0.05, 0.3, 0.38],
          mano_dx: [0.05, 0.41, 0.42],
          viso: 'contento',
          testa: [6, 3, 0],
        },
        { a: 0.28, mano_sx: [0.05, 0.41, 0.42], mano_dx: [0.05, 0.3, 0.38], testa: [6, -3, 0] },
      ]),
    ],
  },

  // ---------- solo seduti ----------
  scrivere: {
    dove: 'seduti',
    durata: 7.5,
    con_la_destra: true,
    momenti: [
      {
        a: 0.3,
        mano_sx: [0.2, 0.26, 0.4],
        mano_dx: [0.24, 0.32, 0.4],
        cose: ['quaderno', 'matita'],
        cosa: [0, -24, 0],
      },
      {
        a: 0.6,
        mano_sx: [0.17, 0.24, 0.42],
        mano_dx: [0.04, 0.3, 0.45],
        testa: [22, 5, 0],
        busto: [9, 0, 0],
        sguardo: [0, -1],
        viso: 'concentrato',
      },
      ...ripeti(4, 0.6, 1, [
        { a: 0.15, mano_dx: [0.06, 0.34, 0.47] },
        { a: 0.3, mano_dx: [0.09, 0.29, 0.43] },
        { a: 0.45, mano_dx: [0.12, 0.34, 0.47] },
        { a: 0.6, mano_dx: [0.15, 0.29, 0.43] },
        { a: 0.8, mano_dx: [0.19, 0.34, 0.46] },
        { a: 1, mano_dx: [0.03, 0.3, 0.45] }, // a capo
      ]),
      { a: 5, mano_dx: [0.26, 0.5, 0.4], testa: [-4, -6, 0], sguardo: [0.6, 1], viso: 'pensieroso' },
      { a: 6, mano_dx: [0.06, 0.32, 0.45], testa: [22, 5, 0], sguardo: [0, -1], viso: 'concentrato' },
      { a: 6.2, mano_dx: [0.14, 0.29, 0.43] },
      { a: 6.4, mano_dx: [0.18, 0.34, 0.46] },
      { a: 6.8, testa: [0, 0, 0], sguardo: [0, 0], viso: 'contento', mano_dx: [0.24, 0.4, 0.38] },
      { a: 7, cose: [] },
    ],
  },
  leggere: {
    dove: 'seduti',
    durata: 7.5,
    con_la_destra: true,
    momenti: [
      {
        a: 0.5,
        mano_sx: [0.2, 0.32, 0.4],
        mano_dx: [0.2, 0.32, 0.4],
        testa: [15, 0, 6],
        sguardo: [0.8, -0.6],
        viso: 'serio',
        cose: ['libro'],
      },
      ...ripeti(3, 0.5, 0.9, [
        { a: 0.7, sguardo: [-0.8, -0.8], testa: [16, 0, -6] },
        { a: 0.9, sguardo: [0.8, -0.8], testa: [16, 0, 6] },
      ]),
      { a: 3.5, mano_dx: [0.14, 0.42, 0.46] }, // gira la pagina
      { a: 3.8, mano_dx: [-0.12, 0.42, 0.5], viso: 'curioso' },
      { a: 4.2, mano_dx: [0.2, 0.32, 0.4] },
      ...ripeti(2, 4.2, 0.9, [
        { a: 0.7, sguardo: [-0.8, -0.8], testa: [16, 0, -6] },
        { a: 0.9, sguardo: [0.8, -0.8], testa: [16, 0, 6] },
      ]),
      { a: 6.4, viso: 'sorpreso', testa: [6, 0, 0], sguardo: [0, -0.6] },
      { a: 6.9, cose: [], viso: 'contento', testa: [0, 0, 0], sguardo: [0, 0] },
    ],
  },
  appisolarsi: {
    dove: 'seduti',
    durata: 7,
    momenti: [
      { a: 0.6, viso: 'assonnato', testa: [8, 5, 0] },
      { a: 1.8, testa: [24, 14, 4], busto: [7, 5, 0], schiaccia: 0.95 },
      { a: 2, viso: 'addormentato', cose: ['zeta'] },
      { a: 3, schiaccia: 1.02 },
      { a: 4, testa: [30, 20, 6], busto: [12, 10, 0], schiaccia: 0.95 },
      {
        a: 4.15,
        scatto: true,
        testa: [-12, 0, 0],
        busto: [-6, 0, 0],
        corpo: [0, 0.09, 0],
        schiaccia: 1.08,
        mano_sx: [0.42, 0.42, 0.3],
        mano_dx: [0.42, 0.42, 0.3],
        viso: 'sorpreso',
        cose: [],
      },
      { a: 4.4, corpo: [0, 0, 0], schiaccia: 0.95 },
      { a: 4.8, testa: [0, 0, 36], sguardo: [1, 0], schiaccia: 1, mano_sx: 'riposo', mano_dx: 'riposo' },
      { a: 5.3, testa: [0, 0, -36], sguardo: [-1, 0] },
      { a: 5.8, testa: [-6, 0, 0], sguardo: [0.8, 0.9], viso: 'fischietta' }, // come se niente fosse
    ],
  },
  tamburellare: {
    dove: 'seduti',
    durata: 4,
    momenti: [
      {
        a: 0.4,
        mano_sx: [0.14, 0.2, 0.4],
        mano_dx: [0.14, 0.2, 0.4],
        viso: 'fischietta',
        sguardo: [0.7, 0.9],
      },
      ...ripeti(9, 0.4, 0.34, [
        { a: 0.17, mano_sx: [0.15, 0.42, 0.42], mano_dx: [0.14, 0.17, 0.4], testa: [3, 8, 0] },
        { a: 0.34, mano_sx: [0.14, 0.17, 0.4], mano_dx: [0.15, 0.42, 0.42], testa: [3, -8, 0] },
      ]),
    ],
  },
  girare_la_penna: {
    dove: 'seduti',
    durata: 4.4,
    con_la_destra: true,
    momenti: [
      { a: 0.4, mano_dx: [0.24, 0.42, 0.42], cose: ['matita'], testa: [8, -8, -14], sguardo: [-0.8, -0.3] },
      { a: 1.4, cosa: [0, 360, 0], viso: 'contento' },
      { a: 1.9, cosa: [0, 720, 0] },
      { a: 2.2, scatto: true, mano_dx: [0.26, 0.66, 0.42], testa: [-6, -8, -14], sguardo: [-0.7, 0.8] }, // e in aria
      { a: 2.7, cosa: [0, 1080, 0], mano_dx: [0.24, 0.4, 0.42], testa: [8, -8, -14] },
      { a: 3.2, viso: 'felice' },
      { a: 3.8, cose: [], testa: [0, 0, 0], sguardo: [0, 0] },
    ],
  },
  dondolare_le_gambe: {
    dove: 'seduti',
    durata: 4,
    senza_mani: true,
    momenti: [
      { a: 0.3, busto: [-7, 0, 0], viso: 'contento' },
      ...ripeti(4, 0.3, 0.8, [
        { a: 0.4, gamba_sx: [112, 6, 1], gamba_dx: [84, 6, 1], testa: [0, 9, 0], busto: [-7, -4, 0] },
        { a: 0.8, gamba_sx: [84, 6, 1], gamba_dx: [112, 6, 1], testa: [0, -9, 0], busto: [-7, 4, 0] },
      ]),
    ],
  },
  alzarsi_e_stirarsi: {
    dove: 'seduti',
    durata: 6,
    serve: 'posto davanti',
    momenti: [
      { a: 0.35, busto: [30, 0, 0], testa: [-12, 0, 0], schiaccia: 0.92, viso: 'serio' },
      { a: 0.65, seduto: 0.35, gamba_sx: [34, 5, 1], gamba_dx: [34, 5, 1] },
      {
        a: 0.95,
        seduto: 0,
        busto: [0, 0, 0],
        testa: [0, 0, 0],
        gamba_sx: [0, 4, 1],
        gamba_dx: [0, 4, 1],
        mano_sx: [0.4, 0.3, 0.2],
        mano_dx: [0.4, 0.3, 0.2],
        schiaccia: 1.04,
      },
      { a: 1.3, mano_sx: [0.6, 0.7, 0.2], mano_dx: [0.6, 0.7, 0.2] },
      {
        a: 1.8,
        mano_sx: [0.52, 0.86, 0.06],
        mano_dx: [0.52, 0.86, 0.06],
        busto: [-10, 0, 0],
        testa: [-12, 0, 0],
        schiaccia: 1.12,
        viso: 'sbadiglio',
      },
      { a: 2.5, busto: [-6, 15, 0], corpo: [-0.03, 0, 0] },
      { a: 3.2, busto: [-6, -15, 0], corpo: [0.03, 0, 0] },
      {
        a: 3.8,
        busto: [0, 0, 0],
        testa: [0, 0, 0],
        corpo: [0, 0, 0],
        mano_sx: [0.6, 0.4, 0.14],
        mano_dx: [0.6, 0.4, 0.14],
        schiaccia: 0.97,
        viso: 'contento',
      },
      {
        a: 4.1,
        testa: [12, 0, 48],
        busto: [10, 0, 14],
        mano_sx: [0.34, 0.2, 0.26],
        mano_dx: [0.34, 0.2, 0.26],
      },
      {
        a: 4.5,
        seduto: 0.45,
        testa: [-6, 0, 0],
        busto: [30, 0, 0],
        gamba_sx: [40, 5, 1],
        gamba_dx: [40, 5, 1],
      },
      { a: 4.8, seduto: 1, busto: [6, 0, 0], gamba_sx: [92, 6, 1], gamba_dx: [92, 6, 1], schiaccia: 0.88 },
      { a: 5.1, schiaccia: 1.04, gamba_sx: 'riposo', gamba_dx: 'riposo', testa: [0, 0, 0] },
    ],
  },
  accasciarsi: {
    dove: 'seduti',
    durata: 5,
    momenti: [
      { a: 0.4, schiaccia: 1.05, viso: 'dubbioso', testa: [-6, 0, 0] },
      {
        a: 1.2,
        busto: [36, 0, 0],
        testa: [22, 0, 0],
        mano_sx: [0.26, 0.16, 0.5],
        mano_dx: [0.26, 0.16, 0.5],
        schiaccia: 0.92,
      },
      { a: 2.6, testa: [26, 6, 0] },
      { a: 3, busto: [0, 0, 0], testa: [0, 0, 0], schiaccia: 1.04, viso: 'serio' }, // su, si ricomincia
      { a: 3.3, mano_sx: [0.56, 0.6, 0.26], mano_dx: [0.56, 0.6, 0.26] },
      { a: 3.42, scatto: true, mano_sx: [0.4, 0.62, 0.2], mano_dx: [0.4, 0.62, 0.2], viso: 'strizzato' },
      { a: 3.65, mano_sx: [0.56, 0.6, 0.26], mano_dx: [0.56, 0.6, 0.26] },
      { a: 3.77, scatto: true, mano_sx: [0.4, 0.62, 0.2], mano_dx: [0.4, 0.62, 0.2] },
      { a: 4.2, viso: 'serio' },
    ],
  },
  raccogliere_la_matita: {
    dove: 'seduti',
    serve: 'posto davanti', // da un cuscino si piega troppo: nella demo chi sta in fondo alla fila esce dall'immagine
    durata: 4.4,
    con_la_destra: true,
    momenti: [
      { a: 0.4, testa: [14, -10, -30], sguardo: [-1, -1], viso: 'sorpreso' },
      { a: 1.2, busto: [20, -34, 0], testa: [12, -8, -14], mano_dx: [0.52, 0.1, 0.24], viso: 'strizzato' },
      { a: 1.7, busto: [22, -38, 0], mano_dx: [0.56, 0.04, 0.26], cose: ['matita'] },
      {
        a: 2.4,
        busto: [0, 0, 0],
        testa: [0, 4, 0],
        mano_dx: [0.38, 0.7, 0.34],
        sguardo: [-0.4, 0],
        viso: 'felice',
      },
      { a: 3, mano_dx: [0.4, 0.78, 0.34] },
      { a: 3.7, mano_dx: [0.3, 0.3, 0.34], viso: 'contento', cose: [] },
    ],
  },

  // ---------- solo in piedi ----------
  spostare_il_peso: {
    dove: 'in piedi',
    durata: 5,
    senza_mani: true,
    momenti: [
      {
        a: 0.6,
        corpo: [0.08, 0, 0],
        busto: [0, -12, 0],
        testa: [0, 16, 0],
        gamba_sx: [0, -3, 1],
        gamba_dx: [10, 13, 1],
        mano_sx: [0.31, 0.15, 0.05],
      },
      { a: 2.2, testa: [4, 16, 16], sguardo: [0.6, 0] },
      {
        a: 2.9,
        corpo: [-0.08, 0, 0],
        busto: [0, 12, 0],
        testa: [0, -16, 0],
        gamba_sx: [10, 13, 1],
        gamba_dx: [0, -3, 1],
        mano_dx: [0.3, 0.13, 0.05],
        sguardo: [0, 0],
      },
      { a: 4.4, testa: [4, -16, -16] },
    ],
  },
  guardare_lontano: {
    dove: 'in piedi',
    durata: 4.6,
    momenti: [
      {
        a: 0.6,
        mano_dx: [0.14, 0.82, 0.44],
        polso_dx: [0, 20, 0],
        mano_sx: [0.3, 0.14, 0.04],
        busto: [6, 0, 24],
        testa: [0, 0, 0],
      },
      { a: 0.7, viso: 'curioso' },
      { a: 1.6, corpo: [0, 0.03, 0], schiaccia: 1.05 },
      { a: 2.6, busto: [6, 0, -24], testa: [0, 0, -20] },
      { a: 3.4, corpo: [0, 0, 0], schiaccia: 1 },
      { a: 3.9, viso: 'contento', busto: [0, 0, 0], testa: [0, 0, 0] },
    ],
  },
  saltellare: {
    dove: 'in piedi',
    durata: 2.8,
    momenti: [
      { a: 0.25, schiaccia: 0.86, corpo: [0, -0.07, 0], viso: 'felice' },
      ...ripeti(4, 0.25, 0.52, [
        {
          a: 0.2,
          scatto: true,
          corpo: [0, 0.17, 0],
          schiaccia: 1.1,
          mano_sx: [0.56, 0.66, 0.16],
          mano_dx: [0.56, 0.66, 0.16],
          gamba_sx: [0, 10, 1],
          gamba_dx: [0, 10, 1],
        },
        {
          a: 0.52,
          corpo: [0, -0.06, 0],
          schiaccia: 0.88,
          mano_sx: [0.38, 0.2, 0.14],
          mano_dx: [0.38, 0.2, 0.14],
          gamba_sx: [0, 2, 1],
          gamba_dx: [0, 2, 1],
        },
      ]),
    ],
  },
  toccarsi_le_punte: {
    dove: 'in piedi',
    durata: 4.2,
    momenti: [
      {
        a: 0.6,
        mano_sx: [0.52, 0.86, 0.06],
        mano_dx: [0.52, 0.86, 0.06],
        busto: [-8, 0, 0],
        schiaccia: 1.06,
      },
      { a: 0.9, mano_sx: [0.4, 0.6, 0.44], mano_dx: [0.4, 0.6, 0.44] },
      {
        a: 1.4,
        busto: [58, 0, 0],
        testa: [-14, 0, 0],
        mano_sx: [0.16, 0.06, 0.42],
        mano_dx: [0.16, 0.06, 0.42],
        corpo: [0, 0, -0.08],
        viso: 'strizzato',
      },
      { a: 1.8, busto: [46, 0, 0] },
      { a: 2.1, busto: [62, 0, 0] },
      { a: 2.4, busto: [46, 0, 0] },
      { a: 2.7, busto: [62, 0, 0] },
      { a: 3.5, busto: [-4, 0, 0], testa: [0, 0, 0], mano_sx: 'riposo', mano_dx: 'riposo', viso: 'contento' },
    ],
  },
  marciare_sul_posto: {
    dove: 'in piedi',
    durata: 3.6,
    momenti: [
      { a: 0.2, viso: 'contento' },
      ...ripeti(4, 0.2, 0.76, [
        {
          a: 0.19,
          gamba_sx: [62, 2, 0.9],
          gamba_dx: [0, 0, 1],
          mano_dx: [0.28, 0.42, 0.36],
          mano_sx: [0.32, 0.14, -0.12],
          corpo: [0, 0.03, 0],
          busto: [0, -4, -7],
        },
        { a: 0.38, gamba_sx: [0, 0, 1], corpo: [0, -0.02, 0] },
        {
          a: 0.57,
          gamba_dx: [62, 2, 0.9],
          mano_sx: [0.28, 0.42, 0.36],
          mano_dx: [0.32, 0.14, -0.12],
          corpo: [0, 0.03, 0],
          busto: [0, 4, 7],
        },
        { a: 0.76, gamba_dx: [0, 0, 1], corpo: [0, -0.02, 0] },
      ]),
    ],
  },
  giravolta: {
    dove: 'in piedi',
    durata: 3.8,
    momenti: [
      { a: 0.35, busto: [6, 0, -26], schiaccia: 0.9, corpo: [0, -0.04, 0], viso: 'contento' },
      {
        a: 0.7,
        giro: 160,
        busto: [0, 0, 0],
        corpo: [0, 0.13, 0],
        schiaccia: 1.08,
        mano_sx: [0.6, 0.5, 0.1],
        mano_dx: [0.6, 0.5, 0.1],
        viso: 'felice',
      },
      { a: 1.1, giro: 360, corpo: [0, 0, 0], schiaccia: 0.92 },
      { a: 1.5, testa: [6, 14, 0], schiaccia: 1, viso: 'dubbioso', corpo: [0.05, 0, 0], busto: [0, 6, 0] }, // gira tutto
      { a: 1.9, testa: [10, 0, 0], corpo: [0, 0, 0.02] },
      { a: 2.3, testa: [6, -14, 0], corpo: [-0.05, 0, 0], busto: [0, -6, 0] },
      { a: 2.7, testa: [-4, 0, 0], corpo: [0, 0, 0], busto: [0, 0, 0] },
      { a: 3.1, viso: 'contento', mano_sx: 'riposo', mano_dx: 'riposo' },
    ],
  },
  dondolarsi_sui_talloni: {
    dove: 'in piedi',
    durata: 4.4,
    senza_mani: true,
    momenti: [
      {
        a: 0.4,
        mano_sx: [0.19, 0.1, -0.35],
        mano_dx: [0.19, 0.1, -0.35],
        viso: 'fischietta',
        sguardo: [0.6, 0.9],
        cose: ['nota_musicale'],
      },
      ...ripeti(4, 0.4, 0.9, [
        { a: 0.45, corpo: [0, 0.03, 0.05], busto: [7, 0, 0], testa: [-6, 7, 0] },
        { a: 0.9, corpo: [0, 0, -0.04], busto: [-6, 0, 0], testa: [4, -7, 0] },
      ]),
      { a: 4.1, cose: [], viso: 'contento', corpo: [0, 0, 0] },
    ],
  },
  fare_piegamenti: {
    dove: 'in piedi',
    durata: 4,
    momenti: [
      { a: 0.3, viso: 'serio', mano_sx: [0.2, 0.44, 0.46], mano_dx: [0.2, 0.44, 0.46] },
      ...ripeti(3, 0.3, 1, [
        {
          a: 0.5,
          corpo: [0, -0.17, -0.05],
          busto: [18, 0, 0],
          schiaccia: 0.94,
          gamba_sx: [0, 12, 1],
          gamba_dx: [0, 12, 1],
          viso: 'strizzato',
        },
        { a: 1, corpo: [0, 0, 0], busto: [0, 0, 0], schiaccia: 1.04, viso: 'serio' },
      ]),
      { a: 3.6, viso: 'contento', gamba_sx: [0, 0, 1], gamba_dx: [0, 0, 1] },
    ],
  },
  svegliare_la_gamba: {
    dove: 'in piedi',
    durata: 3.6,
    momenti: [
      {
        a: 0.4,
        corpo: [0.05, 0, 0],
        busto: [0, 10, 0],
        testa: [14, 0, -10],
        gamba_dx: [26, 12, 1],
        mano_sx: [0.56, 0.4, 0.12],
        mano_dx: [0.5, 0.34, 0.14],
        sguardo: [-0.5, -1],
        viso: 'dubbioso',
      },
      ...ripeti(7, 0.4, 0.28, [
        { a: 0.14, gamba_dx: [46, 14, 1] },
        { a: 0.28, gamba_dx: [14, 14, 1] },
      ]),
      { a: 2.8, gamba_dx: [0, 0, 1], corpo: [0, 0, 0], busto: [0, 0, 0], testa: [0, 0, 0], viso: 'contento' },
      { a: 3, sguardo: [0, 0] },
    ],
  },
} satisfies Record<string, Animazione>

export type NomeAttesa = keyof typeof ATTESE

// ---------- Chi parla in chiamata ----------
// La bocca la muove la voce vera; qui ci sono le mani e la testa.

export const PARLATE: Record<string, Animazione> = {
  mani_aperte: {
    dove: 'ovunque',
    durata: 2.6,
    momenti: [
      { a: 0.3, mano_sx: [0.36, 0.4, 0.36], mano_dx: [0.36, 0.4, 0.36], testa: [-3, 5, 0] },
      { a: 0.7, mano_sx: [0.42, 0.3, 0.38], mano_dx: [0.42, 0.3, 0.38], testa: [5, 5, 0], busto: [4, 0, 0] },
      { a: 1.1, mano_sx: [0.34, 0.44, 0.36], mano_dx: [0.34, 0.44, 0.36], testa: [-3, -5, 0] },
      { a: 1.5, mano_sx: [0.44, 0.3, 0.38], mano_dx: [0.44, 0.3, 0.38], testa: [5, -5, 0] },
      { a: 2, mano_sx: [0.34, 0.4, 0.36], mano_dx: [0.34, 0.4, 0.36], testa: [0, 0, 0] },
    ],
  },
  dito_alzato: {
    dove: 'ovunque',
    durata: 2.8,
    momenti: [
      { a: 0.35, mano_dx: [0.42, 0.74, 0.32], testa: [-4, 5, -6], sguardo: [0, 0.2] },
      { a: 0.7, mano_dx: [0.4, 0.56, 0.4], testa: [7, 5, -6] },
      { a: 1.05, mano_dx: [0.42, 0.74, 0.32], testa: [-4, 0, 0] },
      { a: 1.4, mano_dx: [0.4, 0.56, 0.4], testa: [7, 0, 0] },
      { a: 1.8, mano_dx: [0.42, 0.72, 0.32], testa: [-2, -4, 6] },
      { a: 2.3, mano_dx: [0.36, 0.4, 0.36] },
    ],
  },
  una_mano_poi_l_altra: {
    dove: 'ovunque',
    durata: 3,
    momenti: [
      { a: 0.35, mano_sx: [0.46, 0.46, 0.3], testa: [0, 6, 12], busto: [0, 4, 8] },
      { a: 0.8, mano_sx: [0.4, 0.34, 0.36], testa: [6, 6, 12] },
      { a: 1.3, mano_dx: [0.46, 0.46, 0.3], testa: [0, -6, -12], busto: [0, -4, -8] },
      { a: 1.8, mano_dx: [0.4, 0.34, 0.36], testa: [6, -6, -12] },
      { a: 2.4, mano_sx: [0.3, 0.4, 0.36], mano_dx: [0.3, 0.4, 0.36], testa: [0, 0, 0], busto: [0, 0, 0] },
    ],
  },
  tante_cose: {
    dove: 'ovunque',
    durata: 2.8,
    momenti: [
      { a: 0.3, mano_sx: [0.16, 0.38, 0.4], mano_dx: [0.16, 0.38, 0.4], busto: [5, 0, 0] },
      {
        a: 0.8,
        mano_sx: [0.58, 0.56, 0.24],
        mano_dx: [0.58, 0.56, 0.24],
        busto: [-4, 0, 0],
        testa: [-6, 0, 0],
      },
      { a: 1.3, mano_sx: [0.54, 0.5, 0.26], mano_dx: [0.54, 0.5, 0.26], testa: [0, 6, 0] },
      { a: 1.8, mano_sx: [0.14, 0.36, 0.4], mano_dx: [0.14, 0.36, 0.4], busto: [4, 0, 0], testa: [6, 0, 0] },
    ],
  },
}

// ---------- Tra un'attesa e l'altra ----------

const BRACCIA_CONSERTE = {
  mano_sx: [-0.05, 0.21, 0.31], // una sopra l'altra: alla stessa altezza i polsi si fondevano
  mano_dx: [-0.05, 0.36, 0.34],
} satisfies Partial<Figura>
const MANI_IN_GREMBO = { mano_sx: [0.06, 0.18, 0.36], mano_dx: [0.06, 0.22, 0.38] } satisfies Partial<Figura>
const MANI_AI_FIANCHI = { mano_sx: [0.3, 0.13, 0.05], mano_dx: [0.3, 0.13, 0.05] } satisfies Partial<Figura>

export const RIPOSI: { seduti: Figura[]; in_piedi: Figura[] } = {
  seduti: [
    SEDUTO,
    { ...SEDUTO, ...MANI_IN_GREMBO, busto: [3, 0, 0] },
    {
      ...SEDUTO,
      mano_sx: [0.38, 0.03, -0.2],
      mano_dx: [0.38, 0.03, -0.2],
      busto: [-9, 0, 0],
      testa: [5, 0, 0],
    },
    {
      ...SEDUTO,
      mano_dx: [0.12, 0.44, 0.33],
      mano_sx: [0.1, 0.2, 0.36],
      busto: [9, -5, 0],
      testa: [-3, -9, 0],
    },
    { ...SEDUTO, ...BRACCIA_CONSERTE, busto: [-3, 0, 0], testa: [0, 5, 0] },
    {
      ...SEDUTO,
      mano_sx: [0.13, 0.19, 0.4],
      mano_dx: [0.13, 0.19, 0.4],
      busto: [11, 0, 0],
      testa: [-9, 0, 0],
    },
  ],
  in_piedi: [
    IN_PIEDI,
    { ...IN_PIEDI, ...MANI_AI_FIANCHI, gamba_sx: [0, 5, 1], gamba_dx: [0, 5, 1] },
    { ...IN_PIEDI, mano_sx: [0.19, 0.1, -0.35], mano_dx: [0.19, 0.1, -0.35], busto: [-2, 0, 0] },
    { ...IN_PIEDI, ...BRACCIA_CONSERTE, corpo: [0.03, 0, 0], busto: [0, -4, 0], testa: [0, 6, 0] },
    { ...IN_PIEDI, mano_dx: [0.3, 0.13, 0.05], corpo: [-0.03, 0, 0], busto: [0, 5, 0], testa: [0, -6, 0] },
    { ...IN_PIEDI, ...MANI_IN_GREMBO, testa: [2, 6, 0] },
  ],
}

/** Con "Less motion" nessuno si muove, ma ognuno sta in un modo suo. */
export const FERME: { seduti: Figura[]; in_piedi: Figura[] } = {
  seduti: [
    {
      ...SEDUTO,
      mano_sx: [0.2, 0.32, 0.4],
      mano_dx: [0.2, 0.32, 0.4],
      testa: [13, 0, 0],
      sguardo: [0, -0.7],
      cose: ['libro'],
    },
    { ...RIPOSI.seduti[3], viso: 'pensieroso', sguardo: [0.6, 0.7] },
    { ...RIPOSI.seduti[2], viso: 'contento' },
    {
      ...SEDUTO,
      mano_sx: [0.17, 0.24, 0.42],
      mano_dx: [0.06, 0.3, 0.45],
      cosa: [0, -24, 0],
      busto: [8, 0, 0],
      testa: [18, 6, 0],
      sguardo: [0, -0.9],
      viso: 'concentrato',
      cose: ['quaderno', 'matita'],
    },
    { ...RIPOSI.seduti[4], viso: 'curioso', testa: [0, 7, 14] },
    { ...RIPOSI.seduti[1], viso: 'sereno', testa: [4, -8, 0] },
  ],
  in_piedi: [
    IN_PIEDI,
    { ...RIPOSI.in_piedi[1], viso: 'curioso' },
    { ...RIPOSI.in_piedi[3], viso: 'contento' },
    { ...RIPOSI.in_piedi[2], testa: [0, 8, 10] },
    { ...IN_PIEDI, mano_dx: [0.09, 0.44, 0.36], testa: [4, -8, 0], sguardo: [0.6, 0.8], viso: 'pensieroso' },
    { ...RIPOSI.in_piedi[4], viso: 'sereno' },
  ],
}

// Dove sta la gente che si vede da lontano nei luoghi all'aperto. Come si muove e com'è vestita: comparse.ts.
//
// Metri, come nel file del luogo: davanti è +z, quindi lo sfondo ha la z negativa. Più sono lontani più sono piccoli:
// anche i monumenti sono in scala ridotta. Mai più vicini di sette metri: chi studia resta il protagonista.
// In ogni luogo i primi 24 sono quelli in mezzo: sul telefono ci sono solo loro.

// 'seduto' ha le gambe che pendono, sul 'prato' sono stese in avanti
export type Posa = 'guarda' | 'parla' | 'indica' | 'foto' | 'festeggia' | 'seduto' | 'prato' | 'cammina'

export type Comparsa = {
  posa: Posa
  dove: [number, number] // x e z
  verso?: number // in gradi: 0 guarda chi studia, 180 il monumento
  alto: number // 1 = come i nostri personaggi
  su?: number // quanto è alto da terra il gradino, o la panchina
  fino?: [number, number] // chi cammina va fin qui, si ferma e torna
  suFino?: number // l'altezza di là, se cammina in salita
  fase?: number // chi ha la stessa cammina a fianco dell'altro
}

// "cielo" è il colore verso cui tutti sfumano un po', come le cose lontane.
export const FOLLE: Record<string, { cielo: string; gente: Comparsa[] }> = {
  colosseo: {
    cielo: '#F2B79A',
    gente: [
      { posa: 'cammina', dove: [-8.5, -16.9], fino: [4.4, -16.9], alto: 0.74 },
      { posa: 'cammina', dove: [4.6, -20.4], fino: [-7.5, -20.5], alto: 0.68 },
      { posa: 'cammina', dove: [3.4, -18.9], fino: [-9.2, -18], alto: 0.7 },
      { posa: 'guarda', dove: [-0.12, -14.4], verso: -176, alto: 0.8 },
      { posa: 'indica', dove: [0.52, -14.5], verso: 176, alto: 0.74 },
      { posa: 'guarda', dove: [-4.85, -24.05], verso: -20, alto: 0.6, su: 2 },
      { posa: 'guarda', dove: [-3.27, -23.6], verso: -12, alto: 0.6, su: 4 },
      { posa: 'indica', dove: [-6.33, -24.7], verso: -28, alto: 0.6, su: 4 },
      { posa: 'guarda', dove: [-2.95, -10.2], verso: 178, alto: 0.82 },
      { posa: 'guarda', dove: [-4.54, -13.91], verso: 158, alto: 0.8 },
      { posa: 'guarda', dove: [-3.86, -14.04], verso: 164, alto: 0.74 },
      { posa: 'foto', dove: [-4.9, -13.27], verso: -178, alto: 0.77 },
      { posa: 'indica', dove: [2.94, -14.88], verso: -180, alto: 0.72 },
      { posa: 'parla', dove: [-0.36, -16.25], verso: 40, alto: 0.73 },
      { posa: 'guarda', dove: [0.43, -15.96], verso: -80, alto: 0.72 },
      { posa: 'guarda', dove: [-5.42, -14.97], verso: 158, alto: 0.72 },
      { posa: 'foto', dove: [-2.54, -21.18], verso: 158, alto: 0.69 },
      { posa: 'guarda', dove: [1.51, -18.1], verso: -156, alto: 0.71 },
      { posa: 'guarda', dove: [-3.98, -21.13], verso: 168, alto: 0.71 },
      { posa: 'indica', dove: [-0.95, -17.61], verso: 164, alto: 0.75 },
      { posa: 'guarda', dove: [-1.74, -17.6], verso: 167, alto: 0.72 },
      { posa: 'foto', dove: [-3.25, -12], verso: 170, alto: 0.82 },
      { posa: 'festeggia', dove: [-2.75, -15.3], verso: 0, alto: 0.78 },
      { posa: 'guarda', dove: [-2.05, -15.4], verso: -10, alto: 0.72 },
      { posa: 'foto', dove: [-1.62, -23.35], verso: -5, alto: 0.6, su: 2 },
      { posa: 'guarda', dove: [1.72, -23.49], verso: 10, alto: 0.6, su: 2 },
      { posa: 'indica', dove: [3.33, -23.88], verso: 17, alto: 0.6, su: 2 },
      { posa: 'indica', dove: [-2.32, -10.45], verso: -174, alto: 0.74 },
      { posa: 'indica', dove: [-4.54, -15.16], verso: -10, alto: 0.8 },
      { posa: 'guarda', dove: [-5.19, -14.02], verso: 173, alto: 0.72 },
      { posa: 'guarda', dove: [-4.17, -13.29], verso: 178, alto: 0.77 },
      { posa: 'guarda', dove: [-1.05, -14.61], verso: 176, alto: 0.79 },
      { posa: 'guarda', dove: [2.33, -14.97], verso: -164, alto: 0.79 },
      { posa: 'parla', dove: [-0.22, -15.42], verso: 160, alto: 0.78 },
      { posa: 'guarda', dove: [3.21, -16.12], verso: -164, alto: 0.74 },
      { posa: 'guarda', dove: [-6.02, -14.97], verso: 174, alto: 0.79 },
      { posa: 'guarda', dove: [2.2, -21.24], verso: -160, alto: 0.72 },
      { posa: 'guarda', dove: [2.75, -21.15], verso: -176, alto: 0.65 },
      { posa: 'guarda', dove: [0.98, -19.43], verso: 178, alto: 0.71 },
      { posa: 'indica', dove: [2.06, -19.39], verso: -158, alto: 0.69 },
      { posa: 'guarda', dove: [-1.93, -19.31], verso: 176, alto: 0.69 },
      { posa: 'cammina', dove: [7, -16.2], fino: [14, -17.5], alto: 0.74 },
      { posa: 'cammina', dove: [-9.5, -19.4], fino: [-14.5, -21], alto: 0.68 },
      { posa: 'cammina', dove: [-14, -12.2], fino: [-8.9, -13.4], alto: 0.8, fase: 21 },
      { posa: 'cammina', dove: [-14, -12.85], fino: [-8.9, -14.05], alto: 0.74, fase: 21 },
      { posa: 'cammina', dove: [18, -24.4], fino: [11.6, -24.8], alto: 0.64 },
      { posa: 'parla', dove: [-7.3, -12.8], verso: 80, alto: 0.84 },
      { posa: 'parla', dove: [-6.55, -13], verso: -75, alto: 0.78 },
      { posa: 'foto', dove: [8.9, -12.6], verso: 165, alto: 0.82 },
      { posa: 'guarda', dove: [9.6, -13.2], verso: 170, alto: 0.76 },
      { posa: 'parla', dove: [15.34, -18.25], verso: -141, alto: 0.67 },
      { posa: 'guarda', dove: [14.58, -18.54], verso: 99, alto: 0.74 },
      { posa: 'parla', dove: [15.21, -19.05], verso: -21, alto: 0.67 },
      { posa: 'parla', dove: [-10.59, -15.2], verso: -64, alto: 0.76 },
      { posa: 'guarda', dove: [-11.07, -14.49], verso: 176, alto: 0.74 },
      { posa: 'parla', dove: [-11.44, -15.26], verso: 56, alto: 0.77 },
      { posa: 'foto', dove: [-9.84, -21.48], verso: 139, alto: 0.72 },
      { posa: 'guarda', dove: [11.46, -21.02], verso: -174, alto: 0.72 },
      { posa: 'foto', dove: [12.35, -20.99], verso: 174, alto: 0.69 },
      { posa: 'guarda', dove: [11.9, -20.9], verso: 175, alto: 0.43 },
      { posa: 'guarda', dove: [-11.53, -23.38], verso: 147, alto: 0.7 },
      { posa: 'guarda', dove: [-10.99, -23.43], verso: 131, alto: 0.63 },
      { posa: 'guarda', dove: [15.6, -17.35], verso: -172, alto: 0.76 },
      { posa: 'foto', dove: [16.19, -17.42], verso: 172, alto: 0.69 },
    ],
  },
}

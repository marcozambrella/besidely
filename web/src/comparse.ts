// La gente che si vede da lontano nei luoghi all'aperto: dove sta, cosa fa e com'è vestita. La disegna Folla.tsx.
//
// Metri, come nel file del luogo: davanti è +z, quindi lo sfondo ha la z negativa. Più sono lontani più sono piccoli:
// anche i monumenti sono in scala ridotta. Mai più vicini di sette metri: chi studia resta il protagonista.

export type Posa = 'guarda' | 'parla' | 'indica' | 'foto' | 'festeggia' | 'seduto' | 'cammina'

export type Comparsa = {
  posa: Posa
  dove: [number, number] // x e z
  verso: number // in gradi: 0 guarda chi studia, 180 il monumento
  alto: number // 1 = come i nostri personaggi
  su?: number // l'altezza del gradino, da terra
  fino?: [number, number] // chi cammina va fin qui, si ferma e torna
}

// I primi sono quelli che si vedono anche sul telefono (vedi SUL_TELEFONO): i più in mezzo.
// "cielo" è il colore verso cui tutti sfumano un po', come le cose lontane.
export const FOLLE: Record<string, { cielo: string; gente: Comparsa[] }> = {
  colosseo: {
    cielo: '#F2B79A',
    gente: [
      { posa: 'foto', dove: [-3.25, -12], verso: 170, alto: 0.82 },
      { posa: 'festeggia', dove: [-2.75, -15.3], verso: 0, alto: 0.78 },
      { posa: 'guarda', dove: [-2.05, -15.4], verso: -10, alto: 0.72 },
      { posa: 'guarda', dove: [-0.12, -14.4], verso: 184, alto: 0.8 },
      { posa: 'indica', dove: [0.52, -14.5], verso: 176, alto: 0.74 },
      { posa: 'cammina', dove: [-8.5, -16.9], fino: [4.4, -16.9], verso: 90, alto: 0.74 },
      { posa: 'guarda', dove: [-1.35, -18.4], verso: 180, alto: 0.7 },
      { posa: 'guarda', dove: [-0.95, -18.4], verso: 170, alto: 0.46 },
      { posa: 'foto', dove: [2.1, -18.5], verso: 185, alto: 0.7 },
      { posa: 'guarda', dove: [2.9, -17.6], verso: 190, alto: 0.72 },
      { posa: 'parla', dove: [-7.3, -12.8], verso: 80, alto: 0.84 },
      { posa: 'parla', dove: [-6.55, -13.0], verso: -75, alto: 0.78 },
      { posa: 'foto', dove: [8.9, -12.6], verso: 165, alto: 0.82 },
      { posa: 'guarda', dove: [9.6, -13.2], verso: 170, alto: 0.76 },
      { posa: 'cammina', dove: [7.0, -16.2], fino: [14, -17.5], verso: 90, alto: 0.74 },
      { posa: 'guarda', dove: [-6.2, -18.0], verso: 165, alto: 0.7 },
      { posa: 'cammina', dove: [-9.5, -19.4], fino: [-14.5, -21], verso: -90, alto: 0.68 },
      { posa: 'guarda', dove: [12.2, -23], verso: 160, alto: 0.64 },
      { posa: 'indica', dove: [12.9, -23.2], verso: 175, alto: 0.66 },
      { posa: 'foto', dove: [16.6, -22.5], verso: 200, alto: 0.66 },
      { posa: 'parla', dove: [-15.6, -24], verso: 60, alto: 0.64 },
      { posa: 'parla', dove: [-14.9, -24.2], verso: -90, alto: 0.6 },
      { posa: 'cammina', dove: [4.6, -20], fino: [-7.5, -19.4], verso: -90, alto: 0.68 },
      { posa: 'guarda', dove: [-5.85, -19.2], verso: 172, alto: 0.68 },
      { posa: 'indica', dove: [-5.3, -19.3], verso: 180, alto: 0.7 },
      { posa: 'parla', dove: [1.05, -19.4], verso: 60, alto: 0.66 },
      { posa: 'parla', dove: [1.6, -19.3], verso: -80, alto: 0.68 },
      { posa: 'guarda', dove: [3.35, -19.6], verso: 186, alto: 0.66 },
      { posa: 'guarda', dove: [-6.5, -15.6], verso: 175, alto: 0.78 },
      { posa: 'foto', dove: [-5.9, -15.2], verso: 182, alto: 0.72 },
      { posa: 'guarda', dove: [10.8, -18.6], verso: 165, alto: 0.7 },
      { posa: 'guarda', dove: [11.3, -18.5], verso: 180, alto: 0.44 },
    ],
  },
}

export const SUL_TELEFONO = 12 // quante comparse, delle prime

// ---------- Com'è fatta ognuna ----------

const PELLI = ['#EDB796', '#8A5434', '#D79E72', '#F6D3BC', '#5E3826', '#B97849']
const CAPELLI = ['#5B3828', '#2F2829', '#A65A38', '#2F2829', '#7A4A34', '#CFA055', '#8C5A3C']
const ACCONCIATURE = ['corti', 'lunghi', 'ricci', 'corti', 'raccolti', 'corti', 'velo', 'lunghi']
const MAGLIE = [
  '#C98A6B',
  '#7F97A8',
  '#E9DEC8',
  '#93A583',
  '#D3B06C',
  '#A97A86',
  '#6F8F8C',
  '#C77F74',
  '#8E86A6',
]
const VELI = ['#C98A6A', '#6593A8', '#B8718A']
const SOTTO = ['#51698C', '#C2A67C', '#4F5563', '#8A6A52', '#66806A']
const ZAINI = ['#B9523C', '#3F7480', '#CF9A3E']

export type Aspetto = {
  pelle: string
  acconciatura: string
  capelli: string
  maglia: string
  sotto: string
  scarpe: string
  zaino: string | null
  gonna: boolean
  cappello: boolean
}

/** Tutti diversi, ma sempre gli stessi: i colori girano ognuno con il suo passo. */
export function aspettoDi(numero: number): Aspetto {
  const acconciatura = ACCONCIATURE[(numero * 3) % ACCONCIATURE.length]
  const conVelo = acconciatura === 'velo'
  return {
    pelle: PELLI[(numero * 5 + 1) % PELLI.length],
    acconciatura,
    capelli: conVelo ? VELI[numero % VELI.length] : CAPELLI[(numero * 2) % CAPELLI.length],
    maglia: MAGLIE[(numero * 4) % MAGLIE.length],
    sotto: SOTTO[(numero * 2) % SOTTO.length],
    scarpe: numero % 2 === 0 ? '#E8DDCB' : '#6B5A50',
    zaino: numero % 3 === 0 ? ZAINI[(numero / 3) % ZAINI.length] : null,
    gonna: conVelo || acconciatura === 'lunghi' || acconciatura === 'raccolti',
    cappello: acconciatura === 'corti' && numero % 4 === 0,
  }
}

// ---------- Come sta in questo momento ----------

export type Figura = {
  x: number
  z: number
  verso: number // in gradi
  braccia: [number, number] // sinistro e destro, quanto si alzano in avanti
  largo: [number, number] // quanto si allargano
  cosce: [number, number] // quanto si alzano in avanti
  ginocchia: [number, number] // quanto si piegano
  testa: [number, number] // si gira a sinistra, si alza
  telefono: boolean
}

const PASSO = 0.55 // metri al secondo, per chi è alto 1: passeggiano
const SOSTA = 7 // secondi, prima di tornare indietro
const GIRARSI = 1.2

/** Da 0 a 1 e ritorno: alzato per un po', poi giù. Il gesto dura "secondi". */
function gesto(ora: number, secondi: number, quotaAlzata: number): number {
  const quota = (ora / secondi) % 1
  const salita = Math.min(1, quota * 8)
  const discesa = Math.min(1, Math.max(0, (quotaAlzata - quota) * 8 + 1))
  const alzato = Math.min(salita, discesa)
  return alzato * alzato * (3 - 2 * alzato)
}

/** Avanti fino in fondo, una sosta a guardarsi attorno, e indietro. */
function cammina(comparsa: Comparsa, figura: Figura, ora: number) {
  const [x1, z1] = comparsa.dove
  const [x2, z2] = comparsa.fino!
  const lungo = Math.hypot(x2 - x1, z2 - z1)
  const strada = lungo / (PASSO * comparsa.alto) // in secondi
  const giro = (ora / (strada + SOSTA)) % 2
  const andata = giro < 1
  const secondi = (giro % 1) * (strada + SOSTA)
  const fatta = Math.min(1, secondi / strada)
  const quota = andata ? fatta : 1 - fatta
  figura.x = x1 + (x2 - x1) * quota
  figura.z = z1 + (z2 - z1) * quota

  const avanti = (Math.atan2(x2 - x1, z2 - z1) * 180) / Math.PI
  const verso = andata ? avanti : avanti - 180
  const girato = Math.min(1, Math.max(0, (secondi - strada - SOSTA + GIRARSI) / GIRARSI))
  figura.verso = andata ? verso + 180 * girato : verso + 180 - 180 * (1 - girato)
  if (fatta < 1) {
    // due passi al secondo, più corti di quelli dei nostri personaggi
    const onda = Math.sin(secondi * 5.6)
    figura.cosce = [24 * onda, -24 * onda]
    figura.ginocchia = [Math.max(0, -26 * onda), Math.max(0, 26 * onda)]
    figura.braccia = [-20 * onda, 20 * onda]
  }
}

/** Com'è messa una comparsa all'istante "ora", in secondi. */
export function figuraDi(comparsa: Comparsa, numero: number, ora: number): Figura {
  const tempo = ora + numero * 3.7 // ognuna è a un punto diverso del suo giro
  const sguardo = Math.sin(tempo * 0.35) * Math.sin(tempo * 0.13 + numero)
  const figura: Figura = {
    x: comparsa.dove[0],
    z: comparsa.dove[1],
    verso: comparsa.verso,
    braccia: [3 * sguardo, -3 * sguardo],
    largo: [9, 9],
    cosce: [0, 0],
    ginocchia: [0, 0],
    testa: [22 * sguardo, 0],
    telefono: comparsa.posa === 'foto',
  }
  if (comparsa.posa === 'guarda') {
    figura.testa = [22 * sguardo, 10]
  } else if (comparsa.posa === 'foto') {
    const su = gesto(tempo, 14, 0.7)
    figura.braccia = [25 + 60 * su, 25 + 60 * su]
    figura.largo = [-14, -14]
    figura.testa = [0, 6 * su - 8]
  } else if (comparsa.posa === 'indica') {
    figura.braccia[1] = 125 * gesto(tempo, 11, 0.45)
    figura.testa = [14 * sguardo, 10]
  } else if (comparsa.posa === 'festeggia') {
    const su = gesto(tempo, 14, 0.7)
    figura.largo = [12 + 128 * su, 12 + 128 * su]
    figura.testa = [0, 6 * su]
  } else if (comparsa.posa === 'parla') {
    figura.braccia[1] = 55 * gesto(tempo, 6, 0.5) + 6 * Math.sin(tempo * 2)
    figura.testa = [6 * sguardo, 3 * Math.sin(tempo * 1.4)]
  } else if (comparsa.posa === 'seduto') {
    figura.braccia = [38, 38]
    figura.largo = [-6, -6]
    figura.cosce = [82, 82]
    figura.ginocchia = [78, 78]
  } else if (comparsa.posa === 'cammina') {
    cammina(comparsa, figura, tempo)
  }
  return figura
}

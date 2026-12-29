// La gente sullo sfondo dei luoghi all'aperto: com'è vestita ognuna, e come sta in ogni momento. Dove sta è in folle.ts.
import type { Comparsa } from './folle.ts'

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
    gonna: (conVelo || acconciatura === 'lunghi' || acconciatura === 'raccolti') && numero % 4 !== 1,
    cappello: acconciatura === 'corti' && numero % 4 === 0,
  }
}

// ---------- Come sta in questo momento ----------

export type Figura = {
  x: number
  z: number
  su: number
  verso: number // in gradi
  braccia: [number, number] // sinistro e destro, quanto si alzano in avanti
  largo: [number, number] // quanto si allargano
  cosce: [number, number] // quanto si alzano in avanti
  ginocchia: [number, number] // quanto si piegano
  testa: [number, number] // si gira a sinistra, si alza
  dondola: [number, number] // tutto il corpo, dai piedi: in avanti e di lato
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

/** Nessuno sta mai del tutto fermo: ondeggiano sui piedi, ognuno con il suo ritmo e la sua ampiezza. */
function dondolio(numero: number, tempo: number): [number, number] {
  const ritmo = 0.75 + 0.6 * ((numero * 0.618) % 1)
  const quanto = 0.6 + 0.8 * ((numero * 0.755) % 1)
  return [1.6 * quanto * Math.sin(tempo * ritmo * 0.7 + 1), 3.2 * quanto * Math.sin(tempo * ritmo)]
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
  if (comparsa.suFino !== undefined) {
    figura.su += (comparsa.suFino - figura.su) * quota
  }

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
    figura.dondola = [2, 3 * Math.cos(secondi * 5.6)] // il peso passa da un piede all'altro
  }
}

/** Com'è messa una comparsa all'istante "ora", in secondi. */
export function figuraDi(comparsa: Comparsa, numero: number, ora: number): Figura {
  const tempo = ora + (comparsa.fase ?? numero * 3.7) // ognuna è a un punto diverso del suo giro
  const sguardo = Math.sin(tempo * 0.35) * Math.sin(tempo * 0.13 + numero)
  const figura: Figura = {
    x: comparsa.dove[0],
    z: comparsa.dove[1],
    su: comparsa.su ?? 0,
    verso: comparsa.verso ?? 0,
    braccia: [3 * sguardo, -3 * sguardo],
    largo: [9, 9],
    cosce: [0, 0],
    ginocchia: [0, 0],
    testa: [22 * sguardo, 0],
    dondola: dondolio(numero, tempo),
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
    const chiacchiera = numero % 3 === 0 ? 30 * gesto(tempo, 9, 0.4) : 0
    figura.braccia = [38, 38 + chiacchiera]
    figura.largo = [-6, -6]
    figura.cosce = [82, 82]
    figura.ginocchia = [78, 78]
    figura.dondola = [0, figura.dondola[1] * 0.4] // da seduti si muove poco
  } else if (comparsa.posa === 'prato') {
    figura.braccia = [-38, -38] // le mani appoggiate dietro
    figura.largo = [16, 16]
    figura.cosce = [88, 84]
    figura.ginocchia = [6, 14]
    figura.dondola = [0, figura.dondola[1] * 0.4]
  } else if (comparsa.posa === 'cammina') {
    cammina(comparsa, figura, tempo)
  }
  return figura
}

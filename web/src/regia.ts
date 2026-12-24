// Chi fa cosa, e quando. Ogni persona in 3D della pagina si iscrive qui da sola: così due non fanno quasi mai la
// stessa cosa insieme, nessuno ripete quello che ha appena fatto, e chi ascolta sa dove sta chi parla.
import { ADDORMENTATO, figuraAl, IN_PIEDI, MOVIMENTI, preparaTappe, SEDUTO, specchia } from './animazioni.ts'
import type { Animazione, Figura, Tappa } from './animazioni.ts'
import { ATTESE, FERME, PARLATE, RIPOSI } from './attese.ts'
import type { NomeAttesa } from './attese.ts'

const MEMORIA = 8 // quante delle ultime cose fatte non si ripetono
const PAUSA = [0.4, 2.4] // secondi tra una e l'altra: da un minimo a un massimo
const SILENZIO = 0.9 // secondi: dopo, chi parlava ha finito

export interface Persona {
  seduto: boolean
  perTerra: boolean // si è seduto lì dov'era, per dormire: non ha una sedia sotto
  dorme: boolean
  fa: string | null // il nome dell'animazione in corso; null = una pausa nella posa di riposo
  tappe: Tappa[]
  inizio: number
  durata: number
  ritmo: number // 1 è normale: ogni volta un po' diverso
  allo_specchio: boolean
  riposo: Figura
  pausaFinoA: number
  ultime: string[]
  ferma: number // quale posa tiene con "Less motion"
  occhiali: boolean
  postoDavanti: boolean // la sedia sta dietro ai piedi: alzandosi non ci finisce dentro
  voce: number // quanto forte parla adesso
  parlatoA: number // l'ultimo momento in cui si sentiva
  testa: [number, number, number] // dov'è nel mondo
  adesso: Figura // com'è messa in questo fotogramma
}

/** Quello che chi usa l'avatar chiede in questo momento. */
export interface Voluto {
  seduto: boolean
  dorme: boolean
  occupato: boolean // cammina o fa un gesto: niente animazioni di attesa
  maniOccupate: boolean // tiene qualcosa: solo le animazioni che non usano le mani
  attesa: NomeAttesa | null | undefined // una sola, sempre quella; null = nessuna; undefined = decide la regia
}

const presenti = new Set<Persona>()

function caso(da: number, a: number): number {
  return da + Math.random() * (a - da)
}

/** Chi arriva già addormentato non deve prima sedersi: se non ha una sedia è seduto per terra. */
export function nuovaPersona(suUnaSedia: boolean, dorme = false): Persona {
  const seduto = suUnaSedia || dorme
  return {
    seduto,
    perTerra: dorme && !suUnaSedia,
    dorme,
    fa: null,
    tappe: [],
    inizio: 0,
    durata: 0,
    ritmo: 1,
    allo_specchio: false,
    riposo: seduto ? SEDUTO : IN_PIEDI,
    pausaFinoA: caso(0, 3), // non cominciano tutti insieme
    ultime: [],
    ferma: 0,
    occhiali: false,
    postoDavanti: false,
    voce: 0,
    parlatoA: -100,
    testa: [0, 0, 0],
    adesso: seduto ? SEDUTO : IN_PIEDI,
  }
}

export function entra(persona: Persona) {
  // la prima posa ferma che non ha nessun altro
  const prese = []
  for (const altra of presenti) {
    prese.push(altra.ferma)
  }
  while (prese.includes(persona.ferma) && persona.ferma < FERME.seduti.length - 1) {
    persona.ferma += 1
  }
  riposati(persona)
  presenti.add(persona)
}

export function esce(persona: Persona) {
  presenti.delete(persona)
}

/** Chi sta parlando adesso più forte, a parte lei. */
export function chiParla(persona: Persona): Persona | null {
  let trovata: Persona | null = null
  for (const altra of presenti) {
    if (altra !== persona && altra.voce > 0.1 && (trovata === null || altra.voce > trovata.voce)) {
      trovata = altra
    }
  }
  return trovata
}

// ---------- Scegliere ----------

function haPosto(animazione: Animazione, persona: Persona): boolean {
  if (animazione.serve === 'occhiali' && !persona.occhiali) {
    return false
  }
  if (animazione.serve === 'posto davanti' && !persona.postoDavanti) {
    return false
  }
  if (animazione.dove === 'ovunque') {
    return true
  }
  return animazione.dove === (persona.seduto ? 'seduti' : 'in piedi')
}

/** Una che non sta facendo nessun altro e che lei non ha fatto da un po'. Se non ce n'è, quella di più tempo fa. */
export function scegliAttesa(persona: Persona, soloSenzaMani: boolean): NomeAttesa {
  const degliAltri: (string | null)[] = []
  for (const altra of presenti) {
    if (altra !== persona) {
      degliAltri.push(altra.fa)
    }
  }
  const nuove: NomeAttesa[] = []
  const gia_fatte: NomeAttesa[] = []
  for (const chiave of Object.keys(ATTESE)) {
    const nome = chiave as NomeAttesa
    const animazione: Animazione = ATTESE[nome]
    if (!haPosto(animazione, persona) || degliAltri.includes(nome)) {
      continue
    }
    if (soloSenzaMani && animazione.senza_mani !== true) {
      continue
    }
    if (persona.ultime.includes(nome)) {
      gia_fatte.push(nome)
    } else {
      nuove.push(nome)
    }
  }
  if (nuove.length > 0) {
    return nuove[Math.floor(Math.random() * nuove.length)]
  }
  gia_fatte.sort((una, altra) => persona.ultime.indexOf(una) - persona.ultime.indexOf(altra))
  return gia_fatte[0]
}

function comincia(persona: Persona, nome: string, animazione: Animazione, ora: number, da = persona.riposo) {
  persona.fa = nome
  persona.tappe = preparaTappe(animazione, da, persona.riposo)
  persona.inizio = ora
  persona.durata = animazione.durata
  persona.ritmo = caso(0.9, 1.12)
  // chi tiene qualcosa in mano usa sempre la destra: lì sono attaccati la matita e il resto
  persona.allo_specchio = animazione.con_la_destra !== true && Math.random() < 0.5
}

/** Una posa di riposo che adesso non ha nessun altro. */
function riposati(persona: Persona) {
  const prese: Figura[] = []
  for (const altra of presenti) {
    if (altra !== persona) {
      prese.push(altra.riposo)
    }
  }
  const libere = []
  for (const posa of persona.seduto ? RIPOSI.seduti : RIPOSI.in_piedi) {
    if (!prese.includes(posa)) {
      libere.push(posa)
    }
  }
  if (libere.length > 0) {
    persona.riposo = libere[Math.floor(Math.random() * libere.length)]
  } else {
    persona.riposo = persona.seduto ? SEDUTO : IN_PIEDI
  }
}

function muovi(persona: Persona, nome: keyof typeof MOVIMENTI, ora: number) {
  const prima = persona.riposo
  riposati(persona)
  comincia(persona, nome, MOVIMENTI[nome], ora, prima)
  persona.ritmo = 1 // chi aspetta che si sia alzata conta su DURATA_ALZARSI
}

// ---------- A ogni fotogramma ----------

/** La figura di adesso. Cambia da sola quello che la persona sta facendo, quando è il momento. */
export function cosaFa(persona: Persona, voluto: Voluto, ora: number): Figura {
  const finita = persona.fa === null || (ora - persona.inizio) * persona.ritmo >= persona.durata
  const siMuove = persona.fa !== null && persona.fa in MOVIMENTI

  if (finita || !siMuove) {
    scegliCosaFare(persona, voluto, ora, finita)
  }
  let figura = persona.dorme ? ADDORMENTATO : persona.riposo
  if (persona.fa !== null) {
    figura = figuraAl(persona.tappe, (ora - persona.inizio) * persona.ritmo)
  }
  return persona.allo_specchio ? specchia(figura) : figura
}

function scegliCosaFare(persona: Persona, voluto: Voluto, ora: number, finita: boolean) {
  // per dormire ci si siede, anche senza sedia
  const daSeduto = voluto.seduto || voluto.dorme
  if (persona.dorme && !voluto.dorme) {
    persona.dorme = false
    muovi(persona, 'si_sveglia', ora)
    return
  }
  if (daSeduto !== persona.seduto) {
    persona.seduto = daSeduto
    if (daSeduto) {
      persona.perTerra = !voluto.seduto
    }
    muovi(persona, daSeduto ? 'si_siede' : 'si_alza', ora)
    return
  }
  if (voluto.dorme) {
    if (!persona.dorme) {
      persona.dorme = true
      muovi(persona, 'si_addormenta', ora)
    } else if (finita) {
      persona.fa = null
    }
    return
  }
  if (voluto.occupato || voluto.attesa === null) {
    persona.fa = null
    persona.pausaFinoA = ora + caso(PAUSA[0], PAUSA[1])
    return
  }
  if (voluto.attesa !== undefined) {
    if (finita || persona.fa !== voluto.attesa) {
      comincia(persona, voluto.attesa, ATTESE[voluto.attesa], ora)
      persona.allo_specchio = false // chiesta per nome: sempre uguale
      persona.ritmo = 1
    }
    return
  }
  scegliDaSola(persona, voluto, ora, finita)
}

function scegliDaSola(persona: Persona, voluto: Voluto, ora: number, finita: boolean) {
  const staParlando = ora - persona.parlatoA < SILENZIO
  const gesticola = persona.fa !== null && persona.fa in PARLATE
  if (staParlando && !voluto.maniOccupate) {
    if (finita || !gesticola) {
      const nomi = Object.keys(PARLATE)
      const nome = nomi[Math.floor(Math.random() * nomi.length)]
      comincia(persona, nome, PARLATE[nome], ora)
    }
    return
  }
  const smettiDiParlare = gesticola || (staParlando && persona.fa !== null)
  if (smettiDiParlare || (persona.fa !== null && finita)) {
    persona.fa = null
    persona.pausaFinoA = ora + caso(PAUSA[0], PAUSA[1])
    riposati(persona)
    return
  }
  if (persona.fa === null && ora >= persona.pausaFinoA && !staParlando) {
    const nome = scegliAttesa(persona, voluto.maniOccupate)
    comincia(persona, nome, ATTESE[nome], ora)
    persona.ultime.push(nome)
    if (persona.ultime.length > MEMORIA) {
      persona.ultime.shift()
    }
  }
}

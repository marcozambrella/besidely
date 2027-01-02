// La lavagna condivisa: un foglio su cui si scrive con dito, penna o mouse. Lo stesso foglio, trasparente,
// va anche sopra lo schermo che qualcuno condivide.
// Non parla col server: riceve i tratti dalle proprietà e avvisa chi la usa quando se ne fa o se ne cancella uno.
import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { KeyboardEvent, PointerEvent } from 'react'
import { FOGLIO_SCHERMO, MASSIMO_FOGLI } from './api.ts'
import type { Punto, StrumentoTratto, Tratto } from './api.ts'
import { Icona } from './Pezzi.tsx'
import { FIGURE, LARGHEZZA_FOGLIO, PROPORZIONI_FOGLIO, coloraTratto, creaForma, percorso } from './tratti.ts'
import './Lavagna.css'

const ZOOM_MASSIMO = 8
const LARGHEZZA_LETTURA = 800 // pixel: così larga una pagina fitta si legge
const RAGGIO_GOMMA = 12 // pixel sullo schermo

const PAUSA_INVII = 50 // millisecondi tra due gruppi di punti dello stesso tratto
const ATTESA_SECONDO_DITO = 300 // entro questi millisecondi un secondo dito vuol dire "sposta", non "scrivi"
const TEMPO_IN_CORSO = 1500 // per quanti millisecondi dopo l'ultimo punto si vede il nome di chi scrive
const MASSIMO_PUNTI = 2900 // il server ne accetta 3000 per tratto: un po' prima si continua con un tratto nuovo

type Strumento = StrumentoTratto | 'gomma'

const STRUMENTI: { valore: Strumento; nome: string; disegno: string }[] = [
  { valore: 'penna', nome: 'Pen', disegno: 'M4 20l1.2-5L16.5 3.7l3.8 3.8L9 18.8zM14 6.2l3.8 3.8' },
  {
    valore: 'evidenziatore',
    nome: 'Highlighter',
    disegno: 'M9 13l7-9 5 4-7 9zM9 13l-2 4 2 1.5 5-1.5M7 17l-4 3.5h5',
  },
  { valore: 'linea', nome: 'Line', disegno: 'M5 19L19 5' },
  { valore: 'rettangolo', nome: 'Rectangle', disegno: 'M4 6h16v12H4z' },
  { valore: 'cerchio', nome: 'Circle', disegno: 'M12 20.5a8.5 8.5 0 1 0 0-17 8.5 8.5 0 0 0 0 17' },
  { valore: 'gomma', nome: 'Eraser', disegno: 'M9 20l-5.5-5.5L14 4l6.5 6.5L11 20zM8.5 9.5L15 16M9 20h11' },
]
// scelti perché restino diversi anche per chi confonde rosso e verde, o blu e verde
const COLORI = [
  { valore: '#1b1b1f', nome: 'Black' },
  { valore: '#b83020', nome: 'Red' },
  { valore: '#1546f4', nome: 'Blue' },
  { valore: '#1fa679', nome: 'Green' },
  { valore: '#e26b05', nome: 'Orange' },
  { valore: '#8141a6', nome: 'Purple' },
]
const SPESSORI = [
  { valore: 0.004, nome: 'Thin' },
  { valore: 0.008, nome: 'Medium' },
  { valore: 0.016, nome: 'Thick' },
]
const INGROSSA_EVIDENZIATORE = 4

const ICONE = {
  attrezzi: 'M4 7h9M17 7h3M4 17h3M11 17h9M15 4.5v5M9 14.5v5',
  annulla: 'M8 4.5L3.5 9 8 13.5M4 9h10a5.5 5.5 0 0 1 0 11h-4',
  intera: 'M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5',
  indietro: 'M15 5l-7 7 7 7',
  avanti: 'M9 5l7 7-7 7',
  nuova: 'M6 3h8l5 5v13H6zM14 3v5h5M12.5 11.5v6M9.5 14.5h6',
}

interface Proprieta {
  foglio: number // quello aperto, da 1; FOGLIO_SCHERMO insieme a `schermo`
  quantiFogli: number
  suFoglio?: (foglio: number) => void // se manca, chi guarda non può cambiare pagina
  tratti: Tratto[] // di tutti i fogli, aggiornati con aggiornaTratti di api.ts
  io: string // id di chi usa questo schermo
  nomi: Record<string, string> // id -> soprannome
  sfondo?: string | HTMLCanvasElement // indirizzo di un'immagine, o pagina PDF (un canvas nuovo per ogni pagina)
  schermo?: MediaStream // lo schermo condiviso, al posto del foglio bianco
  puoScrivere: boolean
  avviso?: string // di chi è lo schermo e se ci si può scrivere, in inglese
  suTratto: (pezzo: Tratto) => void // solo i punti nuovi: va aggiunto a `tratti` e mandato agli altri
  suCancella: (foglio: number, id: string) => void
}

// Quello che sta facendo il puntatore che scrive o cancella
interface Gesto {
  puntatore: number
  penna: boolean
  iniziato: number
  tratto: Tratto | null // null = sta usando la gomma
  gomma: { x: number; y: number } // ultima posizione della gomma, in pixel dell'area
  inviati: number // quanti punti sono già partiti
  ultimoInvio: number
}

// ---------- Geometria ----------

interface Misura {
  larghezza: number
  altezza: number
}

// centroX e centroY dicono quale punto del foglio (da 0 a 1) sta in mezzo allo schermo
interface Vista {
  zoom: number
  centroX: number
  centroY: number
}

const TUTTO_IL_FOGLIO: Vista = { zoom: 1, centroX: 0.5, centroY: 0.5 }

interface Rettangolo extends Misura {
  sinistra: number
  alto: number
}

/** Dove sta il foglio dentro l'area visibile, in pixel. */
function rettangoloFoglio(vista: Vista, area: Misura, proporzioni: number): Rettangolo {
  const larghezza = Math.min(area.larghezza, area.altezza * proporzioni) * vista.zoom
  const altezza = larghezza / proporzioni
  return {
    larghezza,
    altezza,
    sinistra: area.larghezza / 2 - vista.centroX * larghezza,
    alto: area.altezza / 2 - vista.centroY * altezza,
  }
}

/** Impedisce di portare il foglio fuori dallo schermo. */
function limitaCentro(centro: number, latoFoglio: number, latoArea: number): number {
  if (latoFoglio <= latoArea) {
    return 0.5
  }
  const margine = latoArea / 2 / latoFoglio
  return Math.min(Math.max(centro, margine), 1 - margine)
}

/** Una pagina in piedi, vista intera, sarebbe un francobollo: si parte dall'alto, larga quanto serve per leggerla. */
function vistaIniziale(area: Misura, proporzioni: number): Vista {
  const intero = rettangoloFoglio(TUTTO_IL_FOGLIO, area, proporzioni)
  const larghezza = Math.min(area.larghezza, LARGHEZZA_LETTURA)
  if (proporzioni >= 1 || intero.larghezza >= larghezza) {
    return TUTTO_IL_FOGLIO
  }
  const zoom = Math.min(larghezza / intero.larghezza, ZOOM_MASSIMO)
  return { zoom, centroX: 0.5, centroY: limitaCentro(0, intero.altezza * zoom, area.altezza) }
}

/** Il punto del foglio che era sotto `prima` finisce sotto `dopo`, ingrandito di `fattore`. */
function muoviVista(
  vista: Vista,
  area: Misura,
  proporzioni: number,
  prima: { x: number; y: number },
  dopo: { x: number; y: number },
  fattore: number,
): Vista {
  const zoom = Math.min(Math.max(vista.zoom * fattore, 1), ZOOM_MASSIMO)
  const vecchio = rettangoloFoglio(vista, area, proporzioni)
  const x = (prima.x - vecchio.sinistra) / vecchio.larghezza
  const y = (prima.y - vecchio.alto) / vecchio.altezza

  const nuovo = rettangoloFoglio({ ...vista, zoom }, area, proporzioni)
  const centroX = x + (area.larghezza / 2 - dopo.x) / nuovo.larghezza
  const centroY = y + (area.altezza / 2 - dopo.y) / nuovo.altezza
  return {
    zoom,
    centroX: limitaCentro(centroX, nuovo.larghezza, area.larghezza),
    centroY: limitaCentro(centroY, nuovo.altezza, area.altezza),
  }
}

/** Il centro dei tocchi e quanto sono lontani tra loro. */
function riassumiTocchi(tocchi: Map<number, { x: number; y: number }>) {
  let x = 0
  let y = 0
  for (const tocco of tocchi.values()) {
    x += tocco.x / tocchi.size
    y += tocco.y / tocchi.size
  }
  let apertura = 0
  for (const tocco of tocchi.values()) {
    apertura += Math.hypot(tocco.x - x, tocco.y - y)
  }
  return { x, y, apertura }
}

/** Dice se il tratto passa a meno di `raggio` dal punto (tutto in unità del foglio). */
function toccaTratto(tratto: Tratto, x: number, y: number, raggio: number, proporzioni: number): boolean {
  const vicino = raggio + (tratto.spessore * LARGHEZZA_FOGLIO) / 2
  const punti = percorso(tratto, proporzioni)
  let a = punti[0]
  for (const b of punti) {
    // distanza dal segmento che va dal punto precedente (a) a questo (b)
    const lunghezza2 = (b.x - a.x) ** 2 + (b.y - a.y) ** 2
    let quota = 0
    if (lunghezza2 > 0) {
      quota = ((x - a.x) * (b.x - a.x) + (y - a.y) * (b.y - a.y)) / lunghezza2
      quota = Math.min(Math.max(quota, 0), 1)
    }
    const distanza = Math.hypot(x - a.x - quota * (b.x - a.x), y - a.y - quota * (b.y - a.y))
    if (distanza <= vicino) {
      return true
    }
    a = b
  }
  return false
}

// ---------- Disegno ----------

/** Svuota la tela e la prepara a disegnare in unità del foglio, con tutti i pixel veri dello schermo. */
function preparaTela(
  tela: HTMLCanvasElement,
  area: Misura,
  rettangolo: Rettangolo,
): CanvasRenderingContext2D {
  const densita = window.devicePixelRatio
  const larghezza = Math.round(area.larghezza * densita)
  const altezza = Math.round(area.altezza * densita)
  if (tela.width !== larghezza || tela.height !== altezza) {
    tela.width = larghezza
    tela.height = altezza
  }
  const pennello = tela.getContext('2d')!
  pennello.setTransform(1, 0, 0, 1, 0, 0)
  pennello.clearRect(0, 0, larghezza, altezza)
  const scala = (rettangolo.larghezza * densita) / LARGHEZZA_FOGLIO
  pennello.setTransform(scala, 0, 0, scala, rettangolo.sinistra * densita, rettangolo.alto * densita)
  return pennello
}

// ---------- Componente ----------

export default function Lavagna(proprieta: Proprieta) {
  const { foglio, quantiFogli, suFoglio, tratti, io, nomi, sfondo, schermo } = proprieta
  const { puoScrivere, avviso, suTratto, suCancella } = proprieta

  const [strumento, setStrumento] = useState<Strumento>('penna')
  const [colore, setColore] = useState(COLORI[0].valore)
  const [spessore, setSpessore] = useState(SPESSORI[1].valore)
  const [attrezzi, setAttrezzi] = useState(false) // aperti: conta solo sul telefono, vedi Lavagna.css
  const [ditoScrive, setDitoScrive] = useState(true) // si spegne da solo quando compare una penna

  const [area, setArea] = useState<Misura>({ larghezza: 0, altezza: 0 })
  const [vista, setVista] = useState<Vista>(TUTTO_IL_FOGLIO)
  const [caricata, setCaricata] = useState<HTMLImageElement | null>(null) // l'ultima immagine di sfondo scaricata
  const [proporzioniSchermo, setProporzioniSchermo] = useState(16 / 9) // si sa solo quando il video parte
  const [idMio, setIdMio] = useState('') // il tratto che sto facendo adesso
  const [adesso, setAdesso] = useState(0)
  const [, setGiro] = useState(0) // cambia solo per ridisegnare il tratto in corso

  const nomeGruppo = useId()
  const riquadro = useRef<HTMLDivElement>(null)
  const video = useRef<HTMLVideoElement>(null)
  const telaFerma = useRef<HTMLCanvasElement>(null)
  const telaViva = useRef<HTMLCanvasElement>(null)
  const gesto = useRef<Gesto | null>(null)
  const tocchi = useRef(new Map<number, { x: number; y: number }>()) // dita e mouse premuti, in pixel dell'area
  const pennaVista = useRef(false)
  const fotogramma = useRef(0)

  let immagine: HTMLImageElement | HTMLCanvasElement | null = null
  if (typeof sfondo !== 'string') {
    immagine = sfondo ?? null
  } else if (caricata !== null && caricata.getAttribute('src') === sfondo) {
    immagine = caricata // finché non arriva quella giusta il foglio resta bianco
  }
  let proporzioni = PROPORZIONI_FOGLIO
  if (schermo !== undefined) {
    proporzioni = proporzioniSchermo
  } else if (immagine !== null) {
    proporzioni = immagine.width / immagine.height
  }
  const rettangolo = rettangoloFoglio(vista, area, proporzioni)

  // I tratti finiti stanno su una tela che si rifà di rado, quelli in corso su un'altra che cambia di continuo
  const fermi: Tratto[] = []
  const inCorso: Tratto[] = []
  const chiScrive: Record<string, Tratto> = {} // id della persona -> il suo ultimo tratto in corso
  let ultimoMio: Tratto | null = null
  for (const tratto of tratti) {
    if (tratto.foglio !== foglio) {
      continue
    }
    if (tratto.da === io) {
      ultimoMio = tratto
    }
    if (tratto.id === idMio) {
      continue // lo disegno dai punti che ho qui, più freschi
    }
    if (tratto.aggiornato !== undefined && adesso - tratto.aggiornato < TEMPO_IN_CORSO) {
      inCorso.push(tratto)
      if (tratto.da !== io) {
        chiScrive[tratto.da] = tratto
      }
    } else {
      fermi.push(tratto)
    }
  }
  const nomiDiChiScrive: string[] = []
  for (const id of Object.keys(chiScrive)) {
    nomiDiChiScrive.push(nomi[id] ?? 'Someone')
  }

  // Calcolare la forma costa: si tiene da parte finché il tratto non cambia (o non cambia la forma del foglio)
  const forme = useMemo(() => {
    return { proporzioni, salvate: new WeakMap<Tratto, Path2D>() }
  }, [proporzioni])

  function formaDi(tratto: Tratto): Path2D {
    let forma = forme.salvate.get(tratto)
    if (forma === undefined) {
      forma = creaForma(tratto, forme.proporzioni)
      forme.salvate.set(tratto, forma)
    }
    return forma
  }

  // ---------- Quando ridisegnare ----------

  useEffect(() => {
    const elemento = riquadro.current! // può scattare ancora una volta mentre la lavagna si chiude
    const osservatore = new ResizeObserver(() => {
      setArea({ larghezza: elemento.clientWidth, altezza: elemento.clientHeight })
    })
    osservatore.observe(elemento)
    return () => osservatore.disconnect()
  }, [])

  useEffect(() => {
    if (typeof sfondo !== 'string') {
      return
    }
    const nuova = new Image()
    nuova.onload = () => {
      const { clientWidth, clientHeight } = riquadro.current!
      setCaricata(nuova)
      setVista(vistaIniziale({ larghezza: clientWidth, altezza: clientHeight }, nuova.width / nuova.height))
    }
    nuova.src = sfondo
    return () => {
      nuova.onload = null // intanto lo sfondo è cambiato di nuovo
      setVista(TUTTO_IL_FOGLIO)
    }
  }, [sfondo])

  // React non sa dare un MediaStream a <video>: si mette a mano
  useEffect(() => {
    if (video.current !== null && schermo !== undefined) {
      video.current.srcObject = schermo
    }
  }, [schermo])

  // Finché qualcuno scrive si ricontrolla ogni mezzo secondo se ha finito
  const qualcunoScrive = inCorso.length > 0
  useEffect(() => {
    if (!qualcunoScrive) {
      return
    }
    const orologio = setInterval(() => setAdesso(Date.now()), 500)
    return () => clearInterval(orologio)
  }, [qualcunoScrive])

  let elencoFermi = ''
  for (const tratto of fermi) {
    elencoFermi += tratto.id + ' '
  }
  useLayoutEffect(() => {
    const pennello = preparaTela(telaFerma.current!, area, rettangolo)
    const altezzaFoglio = LARGHEZZA_FOGLIO / proporzioni
    if (schermo === undefined) {
      pennello.fillStyle = '#ffffff' // sempre bianco: i colori dei tratti devono leggersi uguali per tutti
      pennello.fillRect(0, 0, LARGHEZZA_FOGLIO, altezzaFoglio)
    }
    if (schermo === undefined && immagine !== null) {
      pennello.drawImage(immagine, 0, 0, LARGHEZZA_FOGLIO, altezzaFoglio)
    }
    for (const tratto of fermi) {
      coloraTratto(pennello, tratto, formaDi(tratto))
    }
    // `fermi` è un elenco nuovo a ogni giro: per sapere se è cambiato davvero si guarda `elencoFermi`
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [elencoFermi, foglio, area, vista, immagine, schermo, proporzioni])

  // Senza elenco di dipendenze: a ogni giro si rifà, ma qui ci sono solo pochi tratti
  useLayoutEffect(() => {
    const pennello = preparaTela(telaViva.current!, area, rettangolo)
    for (const tratto of inCorso) {
      coloraTratto(pennello, tratto, formaDi(tratto))
    }
    const mio = gesto.current?.tratto
    if (mio) {
      coloraTratto(pennello, mio, creaForma(mio, proporzioni))
    }
  })

  // ---------- Scrivere e cancellare ----------

  function posizione(evento: { clientX: number; clientY: number }) {
    const bordi = riquadro.current!.getBoundingClientRect()
    return { x: evento.clientX - bordi.left, y: evento.clientY - bordi.top }
  }

  function puntoSulFoglio(evento: globalThis.PointerEvent): Punto {
    const { x, y } = posizione(evento)
    const punto = [
      (x - rettangolo.sinistra) / rettangolo.larghezza,
      (y - rettangolo.alto) / rettangolo.altezza,
    ]
    if (evento.pointerType === 'pen') {
      punto.push(evento.pressure)
    }
    // 4 cifre bastano (un decimo di unità) e i messaggi restano corti
    for (let i = 0; i < punto.length; i++) {
      punto[i] = Math.round(Math.min(Math.max(punto[i], 0), 1) * 10000) / 10000
    }
    return punto
  }

  function inizia(evento: PointerEvent) {
    const { x, y } = posizione(evento)
    const dentroX = x >= rettangolo.sinistra && x <= rettangolo.sinistra + rettangolo.larghezza
    const dentroY = y >= rettangolo.alto && y <= rettangolo.alto + rettangolo.altezza
    if (!dentroX || !dentroY) {
      return
    }
    const ora = Date.now()
    const nuovo: Gesto = {
      puntatore: evento.pointerId,
      penna: evento.pointerType === 'pen',
      iniziato: ora,
      tratto: null,
      gomma: { x, y },
      inviati: 0,
      ultimoInvio: ora,
    }
    if (evento.pointerType === 'touch') {
      // non si manda niente finché può ancora arrivare il secondo dito
      nuovo.ultimoInvio = ora + ATTESA_SECONDO_DITO
    }
    gesto.current = nuovo
    if (strumento === 'gomma') {
      cancellaSotto(nuovo, evento)
      return
    }
    nuovo.tratto = {
      foglio,
      id: io + '-' + ora,
      strumento,
      colore,
      spessore: strumento === 'evidenziatore' ? spessore * INGROSSA_EVIDENZIATORE : spessore,
      punti: [puntoSulFoglio(evento.nativeEvent)],
      da: io,
    }
    setIdMio(nuovo.tratto.id)
    chiediFotogramma()
  }

  function continua(tratto: Tratto, evento: globalThis.PointerEvent) {
    if (FIGURE.includes(tratto.strumento)) {
      tratto.punti = [tratto.punti[0], puntoSulFoglio(evento)]
      chiediFotogramma()
      return
    }
    // il browser dà un evento per fotogramma, ma dentro ci sono anche le posizioni intermedie (non sugli iPad vecchi)
    let campioni = [evento]
    if (evento.getCoalescedEvents !== undefined && evento.getCoalescedEvents().length > 0) {
      campioni = evento.getCoalescedEvents()
    }
    for (const campione of campioni) {
      const punto = puntoSulFoglio(campione)
      const ultimo = tratto.punti[tratto.punti.length - 1]
      if (punto[0] !== ultimo[0] || punto[1] !== ultimo[1]) {
        tratto.punti.push(punto)
      }
    }
    chiediFotogramma()
  }

  function chiediFotogramma() {
    if (fotogramma.current !== 0) {
      return
    }
    fotogramma.current = requestAnimationFrame(() => {
      fotogramma.current = 0
      setGiro((giro) => giro + 1)
      if (gesto.current !== null && Date.now() - gesto.current.ultimoInvio >= PAUSA_INVII) {
        inviaPunti(gesto.current)
      }
    })
  }

  function inviaPunti(corrente: Gesto) {
    if (corrente.tratto === null || corrente.inviati === corrente.tratto.punti.length) {
      return
    }
    if (FIGURE.includes(corrente.tratto.strumento) && gesto.current !== null) {
      return // finché si trascina la figura cambia tutta: si manda quando è finita
    }
    const nuovi = corrente.tratto.punti.slice(corrente.inviati)
    corrente.inviati = corrente.tratto.punti.length
    corrente.ultimoInvio = Date.now()
    suTratto({ ...corrente.tratto, punti: nuovi })
  }

  /** Finisce il gesto in corso; con `butta` il tratto sparisce, anche dagli altri schermi. */
  function finisci(butta: boolean) {
    const corrente = gesto.current
    gesto.current = null
    setIdMio('')
    if (corrente === null || corrente.tratto === null) {
      return
    }
    const figura = FIGURE.includes(corrente.tratto.strumento)
    if (figura && corrente.tratto.punti.length === 1) {
      return // solo un tocco: non è una figura
    }
    if (!butta) {
      inviaPunti(corrente)
    } else if (corrente.inviati > 0) {
      suCancella(corrente.tratto.foglio, corrente.tratto.id)
    }
  }

  /** Cancella i tratti sfiorati dall'ultima posizione a questa: se la mano va veloce sono lontane. */
  function cancellaSotto(corrente: Gesto, evento: PointerEvent) {
    const prima = corrente.gomma
    const dopo = posizione(evento)
    corrente.gomma = dopo
    const passi = Math.ceil(Math.hypot(dopo.x - prima.x, dopo.y - prima.y) / RAGGIO_GOMMA) + 1
    const scala = LARGHEZZA_FOGLIO / rettangolo.larghezza

    for (const tratto of tratti) {
      if (tratto.foglio !== foglio) {
        continue
      }
      for (let passo = 1; passo <= passi; passo++) {
        const x = (prima.x + ((dopo.x - prima.x) * passo) / passi - rettangolo.sinistra) * scala
        const y = (prima.y + ((dopo.y - prima.y) * passo) / passi - rettangolo.alto) * scala
        if (toccaTratto(tratto, x, y, RAGGIO_GOMMA * scala, proporzioni)) {
          suCancella(foglio, tratto.id)
          break
        }
      }
    }
  }

  function annulla() {
    if (puoScrivere && ultimoMio !== null) {
      suCancella(foglio, ultimoMio.id)
    }
  }

  // Pagina cambiata o permesso tolto a metà tratto: ci si ferma lì
  useEffect(() => {
    return () => {
      gesto.current = null
      setIdMio('')
    }
  }, [foglio, puoScrivere])

  // ---------- Puntatori ----------

  function suGiu(evento: PointerEvent<HTMLDivElement>) {
    if (evento.button !== 0) {
      return // tasto destro o pulsante della penna
    }
    setAttrezzi(false)
    evento.currentTarget.setPointerCapture(evento.pointerId)
    const penna = evento.pointerType === 'pen'

    if (penna) {
      if (!pennaVista.current) {
        // solo la prima volta: se poi la persona riaccende il dito, resta acceso
        pennaVista.current = true
        setDitoScrive(false)
      }
      // il palmo si appoggia spesso prima della punta: quello che aveva iniziato si butta
      tocchi.current.clear()
      finisci(true)
    }

    // chi sta già scrivendo non va disturbato da un altro dito o dal palmo
    const corrente = gesto.current
    if (corrente !== null && (corrente.penna || Date.now() - corrente.iniziato > ATTESA_SECONDO_DITO)) {
      return
    }

    tocchi.current.set(evento.pointerId, posizione(evento))
    if (tocchi.current.size > 1) {
      finisci(true) // il primo dito non voleva scrivere: insieme al secondo sposta il foglio
      return
    }
    if (puoScrivere && (evento.pointerType !== 'touch' || ditoScrive)) {
      inizia(evento)
    }
  }

  function suMuovi(evento: PointerEvent) {
    const prima = riassumiTocchi(tocchi.current)
    if (tocchi.current.has(evento.pointerId)) {
      tocchi.current.set(evento.pointerId, posizione(evento))
    }
    const dopo = riassumiTocchi(tocchi.current)

    const corrente = gesto.current
    if (corrente !== null) {
      if (corrente.puntatore !== evento.pointerId) {
        return
      }
      if (corrente.tratto === null) {
        cancellaSotto(corrente, evento)
      } else {
        continua(corrente.tratto, evento.nativeEvent)
        if (corrente.tratto.punti.length >= MASSIMO_PUNTI) {
          finisci(false)
          inizia(evento)
        }
      }
      return
    }

    // chi scrive sposta il foglio con due dita, a chi guarda ne basta uno (o il mouse)
    const servono = puoScrivere ? 2 : 1
    if (tocchi.current.has(evento.pointerId) && tocchi.current.size >= servono) {
      const fattore = prima.apertura > 0 ? dopo.apertura / prima.apertura : 1
      setVista((attuale) => muoviVista(attuale, area, proporzioni, prima, dopo, fattore))
    }
  }

  function suFine(evento: PointerEvent) {
    tocchi.current.delete(evento.pointerId)
    if (gesto.current !== null && gesto.current.puntatore === evento.pointerId) {
      // pointercancel su un dito: il sistema ha capito che era il palmo
      finisci(evento.type === 'pointercancel' && !gesto.current.penna)
    }
  }

  // ---------- Zoom con rotella, tastiera e pulsanti ----------

  const mezzo = { x: area.larghezza / 2, y: area.altezza / 2 }

  function ingrandisci(fattore: number) {
    setVista((attuale) => muoviVista(attuale, area, proporzioni, mezzo, mezzo, fattore))
  }

  function sposta(x: number, y: number) {
    const dopo = { x: mezzo.x + x, y: mezzo.y + y }
    setVista((attuale) => muoviVista(attuale, area, proporzioni, mezzo, dopo, 1))
  }

  // Due dita sul touchpad arrivano come rotella (con ctrl se si pizzica). React non lascia bloccare lo
  // scorrimento della pagina da onWheel, quindi l'ascoltatore si mette a mano
  useEffect(() => {
    const elemento = riquadro.current!
    function suRotella(evento: WheelEvent) {
      if (evento.ctrlKey) {
        evento.preventDefault()
        const quanto = Math.min(Math.max(evento.deltaY, -25), 25)
        const dove = posizione(evento)
        const fattore = Math.exp(-quanto * 0.01)
        setVista((attuale) => muoviVista(attuale, area, proporzioni, dove, dove, fattore))
      } else if (vista.zoom > 1) {
        evento.preventDefault()
        sposta(-evento.deltaX, -evento.deltaY)
      }
    }
    elemento.addEventListener('wheel', suRotella, { passive: false })
    return () => elemento.removeEventListener('wheel', suRotella)
  })

  function suTasto(evento: KeyboardEvent) {
    const passo = 60
    if (evento.ctrlKey || evento.metaKey) {
      // ctrl e + ingrandiscono tutta la pagina: quelli restano al browser
      if (evento.key === 'z') annulla()
      return
    }
    if (evento.key === 'ArrowLeft') sposta(passo, 0)
    else if (evento.key === 'ArrowRight') sposta(-passo, 0)
    else if (evento.key === 'ArrowUp') sposta(0, passo)
    else if (evento.key === 'ArrowDown') sposta(0, -passo)
    else if (evento.key === '+') ingrandisci(1.25)
    else if (evento.key === '-') ingrandisci(0.8)
    else return
    evento.preventDefault()
  }

  // ---------- Pagina ----------

  const nomeFoglio = foglio === FOGLIO_SCHERMO ? 'Shared screen' : 'Page ' + foglio

  return (
    <section className="lavagna" aria-label="Whiteboard">
      <div className="lavagna-barra">
        {puoScrivere && (
          <button
            type="button"
            className="lavagna-apri"
            aria-expanded={attrezzi}
            onClick={() => setAttrezzi(!attrezzi)}
          >
            <Icona disegno={ICONE.attrezzi} />
            Tools
          </button>
        )}
        {puoScrivere && (
          <div className={attrezzi ? 'lavagna-attrezzi aperti' : 'lavagna-attrezzi'}>
            <fieldset>
              <legend className="nascosto">Tool</legend>
              {STRUMENTI.map((voce) => (
                <label key={voce.valore} title={voce.nome}>
                  <input
                    type="radio"
                    name={nomeGruppo + 'strumento'}
                    checked={strumento === voce.valore}
                    onChange={() => setStrumento(voce.valore)}
                  />
                  <Icona disegno={voce.disegno} />
                  <span className="nascosto">{voce.nome}</span>
                </label>
              ))}
            </fieldset>

            <fieldset disabled={strumento === 'gomma'}>
              <legend className="nascosto">Color</legend>
              {COLORI.map((voce) => (
                <label key={voce.valore} title={voce.nome}>
                  <input
                    type="radio"
                    name={nomeGruppo + 'colore'}
                    checked={colore === voce.valore}
                    onChange={() => setColore(voce.valore)}
                  />
                  <span className="lavagna-campione" style={{ background: voce.valore }} />
                  <span className="nascosto">{voce.nome}</span>
                </label>
              ))}
            </fieldset>

            <fieldset disabled={strumento === 'gomma'}>
              <legend className="nascosto">Thickness</legend>
              {SPESSORI.map((voce) => (
                <label key={voce.valore} title={voce.nome}>
                  <input
                    type="radio"
                    name={nomeGruppo + 'spessore'}
                    checked={spessore === voce.valore}
                    onChange={() => setSpessore(voce.valore)}
                  />
                  <span className="lavagna-spessore" style={{ height: voce.valore * 800 }} />
                  <span className="nascosto">{voce.nome}</span>
                </label>
              ))}
            </fieldset>

            {navigator.maxTouchPoints > 0 && (
              <label className="lavagna-dito">
                <input
                  type="checkbox"
                  checked={ditoScrive}
                  onChange={(evento) => setDitoScrive(evento.target.checked)}
                />
                Draw with finger
              </label>
            )}
          </div>
        )}
        {puoScrivere && (
          <button type="button" title="Undo my last stroke" onClick={annulla} disabled={ultimoMio === null}>
            <Icona disegno={ICONE.annulla} />
            <span className="nascosto">Undo my last stroke</span>
          </button>
        )}

        <div className="lavagna-zoom" role="group" aria-label="Zoom">
          <button type="button" aria-label="Zoom out" onClick={() => ingrandisci(0.8)}>
            −
          </button>
          <button type="button" aria-label="Zoom in" onClick={() => ingrandisci(1.25)}>
            +
          </button>
          <button type="button" title="Fit page" onClick={() => ingrandisci(1 / ZOOM_MASSIMO)}>
            <Icona disegno={ICONE.intera} />
            <span className="nascosto">Fit page</span>
          </button>
        </div>

        {foglio !== FOGLIO_SCHERMO && (
          <div role="group" aria-label="Pages">
            {suFoglio && (
              <button
                type="button"
                title="Previous page"
                onClick={() => suFoglio(foglio - 1)}
                disabled={foglio <= 1}
              >
                <Icona disegno={ICONE.indietro} />
                <span className="nascosto">Previous page</span>
              </button>
            )}
            <span>
              <span className="nascosto">Page</span> {foglio} of {quantiFogli}
            </span>
            {suFoglio && foglio < quantiFogli && (
              <button type="button" title="Next page" onClick={() => suFoglio(foglio + 1)}>
                <Icona disegno={ICONE.avanti} />
                <span className="nascosto">Next page</span>
              </button>
            )}
            {suFoglio && foglio === quantiFogli && (
              <button
                type="button"
                title="New page"
                onClick={() => suFoglio(foglio + 1)}
                disabled={foglio >= MASSIMO_FOGLI}
              >
                <Icona disegno={ICONE.nuova} />
                <span className="nascosto">New page</span>
              </button>
            )}
          </div>
        )}
      </div>

      <p className="lavagna-avviso" role="status">
        {avviso}
      </p>

      <div
        ref={riquadro}
        className="lavagna-area"
        style={{ cursor: puoScrivere ? 'crosshair' : 'grab' }}
        tabIndex={0}
        role="group"
        aria-label={nomeFoglio + '. Arrow keys move it, plus and minus zoom.'}
        onPointerDown={suGiu}
        onPointerMove={suMuovi}
        onPointerUp={suFine}
        onPointerCancel={suFine}
        onKeyDown={suTasto}
      >
        {schermo !== undefined && (
          <video
            ref={video}
            autoPlay
            muted
            playsInline
            onResize={(evento) => {
              // anche a metà: chi condivide può allargare la finestra o passare a un'altra
              setProporzioniSchermo(evento.currentTarget.videoWidth / evento.currentTarget.videoHeight)
            }}
            style={{
              left: rettangolo.sinistra,
              top: rettangolo.alto,
              width: rettangolo.larghezza,
              height: rettangolo.altezza,
            }}
          />
        )}
        <canvas ref={telaFerma} />
        <canvas ref={telaViva} />
        {Object.values(chiScrive).map((tratto) => {
          const [x, y] = tratto.punti[tratto.punti.length - 1]
          const dove = {
            left: rettangolo.sinistra + x * rettangolo.larghezza,
            top: rettangolo.alto + y * rettangolo.altezza,
          }
          return (
            <span key={tratto.da} className="lavagna-nome" style={dove} aria-hidden="true">
              {nomi[tratto.da] ?? 'Someone'}
            </span>
          )
        })}
      </div>

      <p className="lavagna-avviso" role="status">
        {nomiDiChiScrive.length > 0 && 'Writing now: ' + nomiDiChiScrive.join(', ')}
      </p>
    </section>
  )
}

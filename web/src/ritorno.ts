// Indietro porta sempre alla home, da dove si va dappertutto: da un posto alla home, da dentro un posto a quel posto.
// Vale per il tasto del browser, qualunque strada si sia fatta: si ascolta `popstate` prima del router e, se la pagina
// non è quella giusta, si corregge l'indirizzo. Così la pagina sbagliata non compare nemmeno per un attimo.
// Chi ha qualcosa da perdere lo dice con `useTrattieni`: prima di andare via glielo si chiede (PrimaDiUscire.tsx).
import { useEffect } from 'react'
import { haAccesso } from './api.ts'

export const CASA = '/'

const POSTI = ['/rooms', '/friends', '/groups', '/shop', '/fish', '/profile']
const DENTRO = [
  { inizio: '/rooms/', posto: '/rooms' },
  { inizio: '/groups/', posto: '/groups' },
  { inizio: '/profile/', posto: '/friends' }, // il profilo di un amico
  { inizio: '/stats', posto: '/profile' },
]

/** Dove si torna da qui. null se lo decide il browser: home, accesso, un documento, la stanza dal vivo. */
export function tornaDa(indirizzo: string): string | null {
  if (POSTI.includes(indirizzo)) {
    return CASA
  }
  for (const { inizio, posto } of DENTRO) {
    if (indirizzo.startsWith(inizio)) {
      return posto
    }
  }
  return null
}

// ---------- Prima di andare via ----------

export interface Domanda {
  titolo: string
  testo: string
  resta: string
  esci: string
  suEsci?: () => void // al posto di andare via: la stanza dal vivo prima chiude la sessione
}

const domande: Domanda[] = [] // vale l'ultima
let mostra: (domanda: Domanda, poi: () => void) => void = () => {}

/** Da adesso prima di andare via si chiede. Torna la funzione che toglie la domanda. */
function trattieni(domanda: Domanda) {
  const mia = { ...domanda } // la pagina e una finestra possono fare la stessa: ognuno deve togliere la sua
  domande.push(mia)
  return () => togli(mia)
}

function togli(domanda: Domanda) {
  const posto = domande.indexOf(domanda)
  if (posto !== -1) {
    domande.splice(posto, 1)
  }
}

export const NON_SALVATO: Domanda = {
  titolo: 'Leave without saving?',
  testo: "Your changes aren't saved yet.",
  resta: 'Keep editing',
  esci: 'Leave',
}

/** La pagina ha qualcosa da perdere: finché `domanda` non è null, prima di andare via si chiede. */
export function useTrattieni(domanda: Domanda | null) {
  useEffect(() => {
    if (domanda !== null) {
      return trattieni(domanda)
    }
  }, [domanda])
}

export function mostraDomandeCon(come: typeof mostra) {
  mostra = come
}

/**
 * Fa la domanda, se c'è. `poi` parte solo se la persona vuole andare via lo stesso. Dice se ha chiesto.
 * `soloLaFinestra`: si chiude una finestra e la pagina resta, con le sue cose da salvare.
 */
export function chiediPrima(poi: () => void, soloLaFinestra = false): boolean {
  const domanda = domande.at(-1)
  if (domanda === undefined) {
    return false
  }
  mostra(domanda, () => {
    if (domanda.suEsci !== undefined) {
      domanda.suEsci()
      return
    }
    togli(domanda)
    if (!soloLaFinestra) {
      // si lascia tutto: la stessa domanda, della finestra e della pagina, non si fa due volte
      for (const altra of domande.filter((una) => una.titolo === domanda.titolo)) {
        togli(altra)
      }
    }
    poi()
  })
  return true
}

// ---------- Il tasto indietro ----------

let qui = { indirizzo: window.location.pathname, numero: numeroPagina() }
let prima = CASA // la pagina da cui si è arrivati qui
let annullato = false

/** Il router numera le pagine visitate: serve a capire se si va indietro o avanti. */
function numeroPagina(): number {
  return window.history.state?.idx ?? 0
}

/** App.tsx lo dice a ogni pagina nuova. */
export function segnaPagina() {
  if (qui.indirizzo !== window.location.pathname) {
    prima = qui.indirizzo
  }
  qui = { indirizzo: window.location.pathname, numero: numeroPagina() }
}

/** Il posto del palazzo da cui si è appena tornati, es. "/rooms" anche se si era dentro una stanza. */
export function postoLasciato(): string {
  return '/' + prima.split('/')[1]
}

function correggi(indirizzo: string) {
  window.history.replaceState({ idx: numeroPagina(), key: crypto.randomUUID(), usr: null }, '', indirizzo)
}

function suIndietro(evento: PopStateEvent) {
  if (annullato) {
    annullato = false
    evento.stopImmediatePropagation()
    return
  }
  if (window.history.state?.idx === undefined) {
    return // non è un ritorno: è un indirizzo con # scritto a mano, e il router sa già cosa farne
  }
  const passi = numeroPagina() - qui.numero
  if (passi !== 0 && chiediPrima(() => window.history.go(passi))) {
    // il browser si è già spostato: lo si riporta qui, senza che il router lo sappia
    evento.stopImmediatePropagation()
    annullato = true
    window.history.go(-passi)
    return
  }
  if (passi >= 0) {
    segnaPagina()
    return
  }
  const arrivo = window.location.pathname
  const giusta = tornaDa(qui.indirizzo)
  if (qui.indirizzo === CASA && (arrivo === CASA || haAccesso())) {
    // chi va indietro dalla home se ne vuole andare: non rientra in un posto, qualunque strada abbia fatto
    if (arrivo !== CASA) {
      correggi(CASA)
    }
    window.history.back()
  } else if (giusta !== null && arrivo !== giusta && arrivo !== CASA) {
    correggi(giusta)
  } else if (giusta === null && arrivo.startsWith('/room/')) {
    correggi(CASA) // in una stanza da cui si è usciti non si rientra per sbaglio
  }
  segnaPagina() // chi preme due volte in fretta non aspetta che la pagina si disegni
}

function suCollegamento(evento: MouseEvent) {
  const collegamento = (evento.target as Element).closest<HTMLAnchorElement>('a[href^="/"]')
  if (collegamento === null || collegamento.target !== '') {
    return
  }
  if (evento.ctrlKey || evento.metaKey || evento.shiftKey) {
    return // si apre in un'altra scheda: questa pagina resta com'è
  }
  if (chiediPrima(() => collegamento.click())) {
    evento.preventDefault()
    evento.stopPropagation()
  }
}

/** Una volta sola, prima che parta il router: chi arriva da un collegamento diretto trova la home dietro di sé. */
export function preparaRitorno() {
  const { pathname, search, hash } = window.location
  const nuova = window.history.state?.idx === undefined
  if (nuova && haAccesso() && pathname !== CASA) {
    window.history.replaceState({ idx: 0, key: 'casa', usr: null }, '', CASA)
    window.history.pushState({ idx: 1, key: 'arrivo', usr: null }, '', pathname + search + hash)
  }
  segnaPagina()
  window.addEventListener('popstate', suIndietro)
  document.addEventListener('click', suCollegamento, true)
}

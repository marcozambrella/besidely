// Leggere ad alta voce con la voce del browser, una frase per volta. Non serve sapere cosa c'è scritto:
// le frasi si cercano nella pagina, quindi va bene per qualunque testo.
import { useEffect, useState } from 'react'
import type { RefObject } from 'react'
import { usePreferenze } from './preferenze.ts'

/** La voce scelta nelle impostazioni, altrimenti una inglese che funziona senza mandare il testo in rete. */
function trovaVoce(nome: string): SpeechSynthesisVoice | null {
  let riserva = null
  for (const voce of speechSynthesis.getVoices()) {
    if (voce.voiceURI === nome) {
      return voce
    }
    if (riserva === null && voce.localService && voce.lang.startsWith('en')) {
      riserva = voce
    }
  }
  return riserva
}

export function ciSonoVoci(): boolean {
  return 'speechSynthesis' in window && speechSynthesis.getVoices().length > 0
}

/**
 * Dice `testo` e alla fine chiama `finito`. Con null sta zitto. Ricomincia quando cambia `turno`, che dice quale
 * frase è: due frasi di fila possono essere uguali. Per la pausa si smette e si riparte dall'inizio della frase,
 * perché pause() e resume() del browser non funzionano su molti telefoni.
 */
export function useParlante(testo: string | null, turno: string, finito: () => void, fallito: () => void) {
  const { voce: nome, velocita } = usePreferenze().preferenze

  useEffect(() => {
    if (testo === null) {
      return
    }
    const detta = new SpeechSynthesisUtterance(testo)
    const voce = trovaVoce(nome)
    detta.lang = 'en-US'
    if (voce !== null) {
      detta.voice = voce
      detta.lang = voce.lang
    }
    detta.rate = velocita
    detta.onend = finito
    detta.onerror = fallito
    // Un attimo di attesa: alcuni browser perdono la frase se arriva subito dopo cancel()
    const attesa = setTimeout(() => speechSynthesis.speak(detta), 60)
    return () => {
      clearTimeout(attesa)
      detta.onend = null
      detta.onerror = null
      speechSynthesis.cancel()
    }
    // finito e fallito sono funzioni nuove a ogni disegno, ma per lo stesso turno fanno la stessa cosa
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [testo, turno, nome, velocita])
}

// ---------- Le frasi di un pezzo di pagina ----------

interface Frase {
  testo: string
  pezzo: Range // dove sta nella pagina
}

interface Blocco {
  elemento: Element // un paragrafo, un titolo, un pulsante
  nodi: Text[]
}

const DA_SALTARE = '[aria-hidden="true"], .pagina, .comandi' // il retro di una carta, i rimandi e i pulsanti per girare

function trovaBlocchi(area: HTMLElement): Blocco[] {
  const blocchi: Blocco[] = []
  const giro = document.createTreeWalker(area, NodeFilter.SHOW_TEXT)
  while (giro.nextNode() !== null) {
    const nodo = giro.currentNode as Text
    let elemento = nodo.parentElement!
    if (elemento.closest(DA_SALTARE) !== null || elemento.getClientRects().length === 0) {
      continue
    }
    while (getComputedStyle(elemento).display === 'inline') {
      elemento = elemento.parentElement! // un grassetto fa parte del suo paragrafo
    }
    const ultimo = blocchi[blocchi.length - 1]
    if (ultimo !== undefined && ultimo.elemento === elemento) {
      ultimo.nodi.push(nodo)
    } else {
      blocchi.push({ elemento, nodi: [nodo] })
    }
  }
  return blocchi
}

/** Da due posizioni nel testo di un blocco al pezzo di pagina che va dall'una all'altra. */
function segna(nodi: Text[], inizio: number, fine: number): Range {
  const pezzo = document.createRange()
  let prima = 0 // quante lettere ci sono nei nodi già visti
  for (const nodo of nodi) {
    const dopo = prima + nodo.length
    if (inizio >= prima && inizio < dopo) {
      pezzo.setStart(nodo, inizio - prima)
    }
    if (fine > prima && fine <= dopo) {
      pezzo.setEnd(nodo, fine - prima)
    }
    prima = dopo
  }
  return pezzo
}

function trovaFrasi(area: HTMLElement): Frase[] {
  const divisore = new Intl.Segmenter('en', { granularity: 'sentence' })
  const frasi: Frase[] = []
  for (const { nodi } of trovaBlocchi(area)) {
    let testo = ''
    for (const nodo of nodi) {
      testo += nodo.data
    }
    for (const { segment, index } of divisore.segment(testo)) {
      if (segment.trim() !== '') {
        frasi.push({ testo: segment.trim(), pezzo: segna(nodi, index, index + segment.trimEnd().length) })
      }
    }
  }
  return frasi
}

// ---------- Leggere una pagina ----------

/** Legge quello che c'è scritto dentro `area`, evidenziando la frase che sta dicendo. */
export function useLettore(area: RefObject<HTMLElement | null>) {
  const [frasi, setFrasi] = useState<Frase[]>([]) // vuoto = non sta leggendo
  const [quale, setQuale] = useState(0)
  const [inPausa, setInPausa] = useState(false)
  const [errore, setErrore] = useState('')
  const legge = frasi.length > 0
  const frase = frasi[quale]

  function comincia() {
    if (!ciSonoVoci()) {
      setErrore("This browser has no voices installed, so it can't read aloud.")
      return
    }
    setErrore('')
    setFrasi(trovaFrasi(area.current!))
    setQuale(0)
    setInPausa(false)
  }

  function smetti() {
    setFrasi([])
  }

  function vaiA(nuova: number) {
    if (nuova === frasi.length) {
      smetti()
    } else {
      setQuale(Math.max(nuova, 0))
    }
  }

  function guasto() {
    smetti()
    setErrore('Your browser could not read aloud. Try another voice in Reading options.')
  }

  useParlante(legge && !inPausa ? frase.testo : null, String(quale), () => vaiA(quale + 1), guasto)

  // i browser caricano le voci in ritardo, e solo se qualcuno le chiede
  useEffect(() => {
    ciSonoVoci()
  }, [])

  useEffect(() => {
    if (frase === undefined) {
      return
    }
    frase.pezzo.startContainer.parentElement!.scrollIntoView({ block: 'nearest' })
    // dove manca questo modo di evidenziare (Firefox prima del 140) si sente e basta
    if ('highlights' in CSS) {
      CSS.highlights.set('voce', new Highlight(frase.pezzo))
      return () => {
        CSS.highlights.delete('voce')
      }
    }
  }, [frase])

  // se il testo cambia, per esempio con la domanda dopo, le frasi trovate non valgono più
  useEffect(() => {
    if (!legge) {
      return
    }
    const guardia = new MutationObserver(() => setFrasi([]))
    guardia.observe(area.current!, {
      childList: true,
      subtree: true,
      characterData: true,
      attributeFilter: ['aria-hidden'],
    })
    return () => guardia.disconnect()
  }, [area, legge])

  return { legge, inPausa, setInPausa, quale, errore, comincia, smetti, vaiA }
}

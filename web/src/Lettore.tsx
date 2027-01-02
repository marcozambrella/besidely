// Il lettore di PDF: pagine, evidenziazioni, ricerca e vista testo con lettura ad alta voce.
// Dall'alto in basso: Lettore > VistaPagine e Pagina > VistaTesto > pannelli.
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { TextLayer } from 'pdfjs-dist'
import type { PDFDocumentProxy, RenderTask } from 'pdfjs-dist'
import {
  apriPdf,
  disegnaPagina,
  elencaEvidenziazioni,
  eliminaEvidenziazione,
  leggiFile,
  leggiTesto,
  messaggioLibro,
  salvaEvidenziazione,
  salvaLibro,
  trovaFrase,
  trovaRettangoli,
} from './archivio.ts'
import type { Evidenziazione, Libro, Rettangolo, TestoPagina, TipoEvidenziazione } from './archivio.ts'
import { PannelloLettura, Righello } from './Lettura.tsx'
import { Icona } from './Pezzi.tsx'
import { usePreferenze } from './preferenze.ts'
import { ciSonoVoci, useParlante } from './voce.ts'
import './Lettore.css'

// Ogni tipo ha un nome, un'etichetta corta e un motivo diverso: si distinguono anche senza colore
const TIPI: { id: TipoEvidenziazione; nome: string; etichetta: string }[] = [
  { id: 'idea', nome: 'Key idea', etichetta: 'Key' },
  { id: 'definizione', nome: 'Definition', etichetta: 'Def' },
  { id: 'domanda', nome: 'Question', etichetta: 'Que' },
  { id: 'esempio', nome: 'Example', etichetta: 'Ex' },
]

function trovaTipo(id: TipoEvidenziazione) {
  for (const tipo of TIPI) {
    if (tipo.id === id) {
      return tipo
    }
  }
  return TIPI[0]
}

// Testo selezionato ma non ancora evidenziato
type Bozza = { pagina: number; testo: string; rettangoli: Rettangolo[] }

// Punto del libro da raggiungere: y va da 0 (cima della pagina) a 1 (fondo)
type Punto = { pagina: number; y: number }

// Un pezzo di testo trovato con la ricerca, oppure la frase citata dall'AI. Inizio e fine contano nella pagina
type Trovato = { pagina: number; inizio: number; fine: number; rettangoli: Rettangolo[] }

type NomePannello = 'indice' | 'evidenziazioni' | 'ricerca' | 'lettura'

const STRUMENTI: { id: NomePannello; nome: string; disegno: string }[] = [
  { id: 'indice', nome: 'Contents', disegno: 'M4 6h.1M4 12h.1M4 18h.1M9 6h11M9 12h11M9 18h11' },
  { id: 'evidenziazioni', nome: 'Highlights', disegno: 'M14 4l6 6-8 8H6v-6zM11 7l6 6M4 21h9' },
  {
    id: 'ricerca',
    nome: 'Search',
    disegno: 'M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13M15.5 15.5L20 20',
  },
  { id: 'lettura', nome: 'Reading options', disegno: 'M4 7h8M17 7h3M4 17h3M12 17h8M14.5 4.5v5M9.5 14.5v5' },
]

// ---------- Lettore ----------

/** Una citazione da raggiungere. `volta` cambia a ogni tocco: la stessa si può riaprire. */
export type Meta = { pagina: number; frase: string; volta: number }

/** Mette una pagina sulla lavagna della stanza. La tela la disegna il lettore, quando gliela si chiede. */
export type AllaLavagna = (disegna: () => Promise<HTMLCanvasElement>) => Promise<void>

const LATO_LAVAGNA = 1600 // punti del lato lungo

type DatiLettore = {
  libro: Libro
  meta: Meta | null
  torna: string // dove porta la freccia
  suChiudi: () => void
  suLavagna?: AllaLavagna // solo dentro la stanza
  attrezzi?: ReactNode // in fondo alla barra
  children?: ReactNode // accanto alle pagine
}

export function Lettore(dati: DatiLettore) {
  const { libro, meta, torna, suChiudi, suLavagna, attrezzi, children } = dati
  const radice = useRef<HTMLDivElement>(null)
  const [documento, setDocumento] = useState<PDFDocumentProxy | null>(null)
  const [errore, setErrore] = useState('')
  const [pagina, setPagina] = useState(libro.pagina)
  const [punto, setPunto] = useState<Punto>({ pagina: libro.pagina, y: 0 }) // dove portare la vista
  const [zoom, setZoom] = useState(1)
  const [vistaTesto, setVistaTesto] = useState(false)
  const [pannello, setPannello] = useState<NomePannello | null>(null)
  const [evidenziazioni, setEvidenziazioni] = useState<Evidenziazione[]>([])
  const [bozza, setBozza] = useState<Bozza | null>(null)
  const [scelta, setScelta] = useState('') // evidenziazione aperta nell'elenco
  const [trovato, setTrovato] = useState<Trovato | null>(null)
  const [avviso, setAvviso] = useState('')
  const vaInLavagna = useRef(false) // un secondo tocco farebbe un secondo foglio

  // Apre il file e lo chiude quando si esce
  useEffect(() => {
    let uscito = false
    let daChiudere: PDFDocumentProxy | null = null
    async function apri() {
      try {
        const aperto = await apriPdf(await leggiFile(libro.id))
        if (uscito) {
          aperto.loadingTask.destroy()
          return
        }
        daChiudere = aperto
        setDocumento(aperto)
        setEvidenziazioni(await elencaEvidenziazioni(libro.id))
      } catch (problema) {
        setErrore(messaggioLibro(problema))
      }
    }
    apri()
    return () => {
      uscito = true
      daChiudere?.loadingTask.destroy()
    }
  }, [libro.id])

  // Ricorda la pagina, ma non a ogni scatto mentre si scorre veloce
  useEffect(() => {
    const attesa = setTimeout(() => salvaLibro({ ...libro, pagina, aperto: Date.now() }), 400)
    return () => clearTimeout(attesa)
  }, [libro, pagina])

  // La frase citata dall'AI: si va alla sua pagina e la si segna. In una scansione il testo non c'è: basta la pagina
  useEffect(() => {
    if (documento === null || meta === null) {
      return
    }
    let superato = false
    async function vai(aperto: PDFDocumentProxy, cercata: Meta) {
      const letta = await leggiTesto(aperto, cercata.pagina)
      if (superato) {
        return
      }
      const posto = trovaFrase(letta.testo, cercata.frase)
      setPagina(cercata.pagina)
      if (posto === null) {
        setTrovato(null)
        setPunto({ pagina: cercata.pagina, y: 0 })
      } else {
        const rettangoli = trovaRettangoli(letta, posto.inizio, posto.fine)
        setTrovato({ ...posto, pagina: cercata.pagina, rettangoli })
        setPunto({ pagina: cercata.pagina, y: rettangoli[0].y })
      }
    }
    vai(documento, meta).catch((problema) => setAvviso(messaggioLibro(problema)))
    return () => {
      superato = true
    }
  }, [documento, meta])

  async function chiudi() {
    await salvaLibro({ ...libro, pagina, aperto: Date.now() })
    suChiudi()
  }

  async function mettiInLavagna() {
    if (vaInLavagna.current) {
      return
    }
    vaInLavagna.current = true
    await suLavagna!(async () => disegnaPagina(await documento!.getPage(pagina), LATO_LAVAGNA))
    vaInLavagna.current = false
  }

  function vaiA(numero: number, y = 0) {
    const giusta = Math.min(Math.max(Math.round(numero), 1), libro.pagine)
    setPagina(giusta)
    setPunto({ pagina: giusta, y })
  }

  // L'altra vista si apre sulla pagina che si sta leggendo
  function cambiaVista() {
    setBozza(null)
    setPunto({ pagina, y: 0 })
    setVistaTesto(!vistaTesto)
  }

  function cambiaZoom(passo: number) {
    const nuovo = Math.round((zoom + passo) * 100) / 100
    setZoom(Math.min(Math.max(nuovo, 0.5), 3))
  }

  function apriPannello(nome: NomePannello) {
    if (pannello === nome) {
      setPannello(null)
      return
    }
    if (nome === 'lettura' && !vistaTesto) {
      cambiaVista() // le scelte di lettura si vedono solo sul testo
    }
    setPannello(nome)
  }

  function chiudiPannello() {
    document.getElementById('apri-' + pannello)?.focus()
    setPannello(null)
  }

  async function evidenzia(tipo: TipoEvidenziazione, nota: string) {
    if (!bozza) {
      return
    }
    const nuova: Evidenziazione = { ...bozza, id: crypto.randomUUID(), id_libro: libro.id, tipo, nota }
    setBozza(null)
    window.getSelection()?.removeAllRanges()
    try {
      await salvaEvidenziazione(nuova)
      setEvidenziazioni([...evidenziazioni, nuova])
      setAvviso('Saved as ' + trovaTipo(tipo).nome + '.')
    } catch (problema) {
      setAvviso(messaggioLibro(problema))
    }
  }

  async function modifica(cambiata: Evidenziazione) {
    await salvaEvidenziazione(cambiata)
    setEvidenziazioni(evidenziazioni.map((altra) => (altra.id === cambiata.id ? cambiata : altra)))
  }

  async function cancella(id: string) {
    await eliminaEvidenziazione(id)
    setEvidenziazioni(evidenziazioni.filter((altra) => altra.id !== id))
    setAvviso('Highlight deleted.')
  }

  // Tasti: frecce per le pagine, + e - per lo zoom, 1-4 per evidenziare, Esc per chiudere
  function premiTasto(evento: KeyboardEvent) {
    const bersaglio = evento.target as HTMLElement
    // dentro la stanza può essere nascosto, e chi sta usando la chat o una finestra non vuole girare le pagine
    const visibile = radice.current !== null && radice.current.offsetParent !== null
    if (!visibile || (bersaglio !== document.body && !radice.current!.contains(bersaglio))) {
      return
    }
    if (evento.key === 'Escape') {
      if (bozza) {
        setBozza(null)
      } else if (pannello) {
        chiudiPannello()
      }
      return
    }
    const staScrivendo = bersaglio.closest('input, textarea, select') !== null
    if (staScrivendo || evento.ctrlKey || evento.altKey || evento.metaKey) {
      return
    }
    if (evento.shiftKey && evento.key.startsWith('Arrow')) {
      return // Shift e frecce selezionano il testo
    }
    // Pagina ingrandita più dello schermo: le frecce la spostano di lato, come fa già il browser
    const area = document.querySelector('.pagine')
    const daSpostare = area !== null && area.scrollWidth > area.clientWidth + 1

    if (evento.key === 'ArrowRight' && !daSpostare) {
      vaiA(pagina + 1)
    } else if (evento.key === 'ArrowLeft' && !daSpostare) {
      vaiA(pagina - 1)
    } else if (evento.key === '+' || evento.key === '=') {
      cambiaZoom(0.25)
    } else if (evento.key === '-') {
      cambiaZoom(-0.25)
    } else if (bozza && ['1', '2', '3', '4'].includes(evento.key)) {
      evidenzia(TIPI[Number(evento.key) - 1].id, '')
    }
  }

  // Senza elenco di dipendenze: a ogni disegno il tasto usa i valori più recenti
  useEffect(() => {
    window.addEventListener('keydown', premiTasto)
    return () => window.removeEventListener('keydown', premiTasto)
  })

  if (errore) {
    return (
      <div className="lettore">
        <header className="cruscotto">
          <Indietro torna={torna} suChiudi={suChiudi} />
          <h1>{libro.titolo}</h1>
        </header>
        <p role="alert" className="errore">
          {errore}
        </p>
      </div>
    )
  }

  return (
    <div className="lettore" ref={radice}>
      <header className="cruscotto">
        <Indietro torna={torna} suChiudi={chiudi} />
        <h1>{libro.titolo}</h1>
        <VaiAPagina pagina={pagina} pagine={libro.pagine} suVai={vaiA} />
        <div className="strumenti">
          <button aria-pressed={vistaTesto} aria-label="Text view" title="Text view" onClick={cambiaVista}>
            <Icona disegno="M4 6h16M4 10h16M4 14h16M4 18h9" />
            <span>Text view</span>
          </button>
          {STRUMENTI.map((strumento) => (
            <button
              key={strumento.id}
              id={'apri-' + strumento.id}
              aria-expanded={pannello === strumento.id}
              aria-label={strumento.nome}
              title={strumento.nome}
              onClick={() => apriPannello(strumento.id)}
            >
              <Icona disegno={strumento.disegno} />
              <span>{strumento.nome}</span>
            </button>
          ))}
        </div>
        {attrezzi}
      </header>
      <p role="status" className="nascosto">
        {avviso}
      </p>

      <div className="piano">
        {pannello !== null && documento !== null && (
          <aside className="pannello" aria-label="Side panel">
            <button className="chiudi" aria-label="Close panel" onClick={chiudiPannello}>
              <Icona disegno="M6 6l12 12M18 6L6 18" />
            </button>
            {pannello === 'indice' && <Indice documento={documento} suVai={vaiA} />}
            {pannello === 'ricerca' && (
              <Ricerca
                documento={documento}
                suVai={(uno) => {
                  setTrovato(uno)
                  vaiA(uno.pagina, uno.rettangoli[0]?.y)
                }}
              />
            )}
            {pannello === 'evidenziazioni' && (
              <ElencoEvidenziazioni
                evidenziazioni={evidenziazioni}
                scelta={scelta}
                suVai={(una) => vaiA(una.pagina, una.rettangoli[0]?.y)}
                suModifica={modifica}
                suCancella={cancella}
              />
            )}
            {pannello === 'lettura' && (
              <>
                <h2>Reading options</h2>
                <PannelloLettura />
              </>
            )}
          </aside>
        )}

        {/* se l'editore vieta la copia il testo resta qui: si può leggere e segnare, non portare via */}
        <div
          className="foglietti"
          onCopy={libro.copiaVietata ? (evento) => evento.preventDefault() : undefined}
        >
          {documento === null && <p className="attesa">Opening the PDF…</p>}
          {documento !== null && vistaTesto && (
            <VistaTesto
              documento={documento}
              pagina={pagina}
              evidenziazioni={evidenziazioni}
              trovato={trovato}
              suPagina={vaiA}
              suBozza={setBozza}
            />
          )}
          {documento !== null && !vistaTesto && (
            <>
              <VistaPagine
                documento={documento}
                pagina={pagina}
                punto={punto}
                zoom={zoom}
                evidenziazioni={evidenziazioni}
                bozza={bozza}
                trovato={trovato}
                suPagina={setPagina}
                suBozza={setBozza}
                suScelta={(id) => {
                  setScelta(id)
                  setPannello('evidenziazioni')
                }}
              />
              <div className="zoom" role="group" aria-label="Zoom">
                <button onClick={() => cambiaZoom(-0.25)} disabled={zoom <= 0.5} aria-label="Zoom out">
                  <Icona disegno="M6 12h12" />
                </button>
                <output>{Math.round(zoom * 100)}%</output>
                <button onClick={() => cambiaZoom(0.25)} disabled={zoom >= 3} aria-label="Zoom in">
                  <Icona disegno="M6 12h12M12 6v12" />
                </button>
              </div>
              {suLavagna !== undefined && !libro.copiaVietata && (
                <button
                  className="bottone piccolo in-lavagna"
                  title="Everyone in the room will see a picture of this page"
                  onClick={mettiInLavagna}
                >
                  Put on the board
                </button>
              )}
            </>
          )}
          {bozza && <BarraEvidenzia bozza={bozza} suSalva={evidenzia} suChiudi={() => setBozza(null)} />}
        </div>
        {children}
      </div>
    </div>
  )
}

export function Indietro({ torna, suChiudi }: { torna: string; suChiudi: () => void }) {
  return (
    <button className="indietro" aria-label={torna} onClick={suChiudi}>
      <Icona disegno="M14 5l-7 7 7 7" />
    </button>
  )
}

type DatiVaiAPagina = { pagina: number; pagine: number; suVai: (numero: number) => void }

export function VaiAPagina({ pagina, pagine, suVai }: DatiVaiAPagina) {
  const [scritto, setScritto] = useState<string | null>(null) // null = mostra la pagina letta
  return (
    <form
      className="vai-a-pagina"
      onSubmit={(evento) => {
        evento.preventDefault()
        suVai(Number(scritto ?? pagina))
        setScritto(null)
      }}
    >
      <button
        type="button"
        onClick={() => suVai(pagina - 1)}
        disabled={pagina <= 1}
        aria-label="Previous page"
      >
        <Icona disegno="M14 6l-6 6 6 6" />
      </button>
      <label>
        <span className="nascosto">Go to page</span>
        <input
          type="number"
          min={1}
          max={pagine}
          required
          value={scritto ?? pagina}
          onChange={(evento) => setScritto(evento.target.value)}
          onBlur={() => setScritto(null)}
        />
      </label>
      <span>of {pagine}</span>
      <button
        type="button"
        onClick={() => suVai(pagina + 1)}
        disabled={pagina >= pagine}
        aria-label="Next page"
      >
        <Icona disegno="M10 6l6 6-6 6" />
      </button>
    </form>
  )
}

// ---------- Selezione del testo ----------

type Parte = { elemento: HTMLElement; nodo: Node; da: number; a: number }

// Le parti di testo selezionate dentro gli elementi che contengono un solo nodo di testo
function leggiSelezione(selettore: string): Parte[] {
  const parti: Parte[] = []
  const selezione = window.getSelection()
  if (selezione === null || selezione.isCollapsed) {
    return parti
  }
  const intervallo = selezione.getRangeAt(0)
  for (const elemento of document.querySelectorAll<HTMLElement>(selettore)) {
    const nodo = elemento.firstChild
    if (nodo === null || !intervallo.intersectsNode(nodo)) {
      continue
    }
    let da = 0
    let a = elemento.textContent.length
    if (nodo === intervallo.startContainer) {
      da = intervallo.startOffset
    }
    if (nodo === intervallo.endContainer) {
      a = intervallo.endOffset
    }
    if (da < a) {
      parti.push({ elemento, nodo, da, a })
    }
  }
  return parti
}

// Vale per mouse, tastiera e dito: aspetta che la selezione sia ferma e la trasforma in bozza
function ascoltaSelezione(creaBozza: () => Bozza | null, suBozza: (bozza: Bozza | null) => void) {
  let attesa = 0
  function cambia() {
    clearTimeout(attesa)
    attesa = window.setTimeout(() => {
      const nuova = creaBozza()
      const scriveNota = document.activeElement?.closest('.barra-evidenzia')
      if (nuova !== null || !scriveNota) {
        suBozza(nuova)
      }
    }, 250)
  }
  document.addEventListener('selectionchange', cambia)
  return () => {
    clearTimeout(attesa)
    document.removeEventListener('selectionchange', cambia)
  }
}

// Una selezione su due pagine tiene solo la prima: ogni evidenziazione sta su una pagina
function bozzaDallaPagina(): Bozza | null {
  const parti = leggiSelezione('.testo-pdf span[role="presentation"]')
  if (parti.length === 0) {
    return null
  }
  const foglio = parti[0].elemento.closest<HTMLElement>('.foglio')
  if (foglio === null) {
    return null
  }
  const bordo = foglio.getBoundingClientRect()
  const rettangoli: Rettangolo[] = []
  let testo = ''
  for (const parte of parti) {
    if (!foglio.contains(parte.elemento)) {
      break
    }
    const intervallo = document.createRange()
    intervallo.setStart(parte.nodo, parte.da)
    intervallo.setEnd(parte.nodo, parte.a)
    const riga = intervallo.getBoundingClientRect()
    rettangoli.push({
      x: (riga.left - bordo.left) / bordo.width,
      y: (riga.top - bordo.top) / bordo.height,
      larghezza: riga.width / bordo.width,
      altezza: riga.height / bordo.height,
    })
    testo += intervallo.toString()
    if (parte.elemento.nextElementSibling?.nodeName === 'BR') {
      testo += ' ' // fine della riga
    }
  }
  testo = testo.replace(/\s+/g, ' ').trim()
  if (testo === '') {
    return null
  }
  return { pagina: Number(foglio.dataset.numero), testo, rettangoli }
}

type DatiBarra = {
  bozza: Bozza
  suSalva: (tipo: TipoEvidenziazione, nota: string) => void
  suChiudi: () => void
}

function BarraEvidenzia({ bozza, suSalva, suChiudi }: DatiBarra) {
  const [nota, setNota] = useState('')
  const barra = useRef<HTMLDivElement>(null)

  // Aperta da un pulsante e non da una selezione: il focus passa alla prima scelta
  useEffect(() => {
    if (window.getSelection()?.isCollapsed) {
      barra.current?.querySelector('button')?.focus()
    }
  }, [])

  return (
    <div className="barra-evidenzia" ref={barra} role="region" aria-label="Highlight the selected text">
      <p className="scelto">“{bozza.testo}”</p>
      <div className="fila">
        {TIPI.map((tipo, posto) => (
          <button
            key={tipo.id}
            className={'tipo segno-' + tipo.id}
            onMouseDown={(evento) => evento.preventDefault()} // non perde la selezione
            onClick={() => suSalva(tipo.id, nota)}
            aria-keyshortcuts={String(posto + 1)}
          >
            {tipo.nome}
          </button>
        ))}
      </div>
      <div className="fila">
        <label className="campo">
          <span className="nascosto">Note, optional</span>
          <input
            value={nota}
            onChange={(evento) => setNota(evento.target.value)}
            placeholder="Add a note first (optional)"
          />
        </label>
        <button className="bottone chiaro piccolo" onClick={suChiudi}>
          Cancel
        </button>
      </div>
    </div>
  )
}

// ---------- Pagine del PDF ----------

const LARGHEZZA_PAGINA = 860 // al 100% la pagina riempie lo schermo, ma non oltre questi punti
const MASSIMO_PUNTI = 12_000_000 // per tela: oltre, telefoni e PC con poca memoria si bloccano

function inPercento(rettangolo: Rettangolo) {
  return {
    left: rettangolo.x * 100 + '%',
    top: rettangolo.y * 100 + '%',
    width: rettangolo.larghezza * 100 + '%',
    height: rettangolo.altezza * 100 + '%',
  }
}

type DatiVistaPagine = {
  documento: PDFDocumentProxy
  pagina: number
  punto: Punto
  zoom: number
  evidenziazioni: Evidenziazione[]
  bozza: Bozza | null
  trovato: Trovato | null
  suPagina: (numero: number) => void
  suBozza: (bozza: Bozza | null) => void
  suScelta: (id: string) => void
}

function VistaPagine(dati: DatiVistaPagine) {
  const { documento, pagina, punto, zoom, suPagina, suBozza } = dati
  const area = useRef<HTMLDivElement>(null)
  const posizione = useRef<Punto>(punto) // punto del libro in cima all'area, per ritrovarlo dopo lo zoom
  const [spazio, setSpazio] = useState(0) // larghezza libera
  const [proporzioni, setProporzioni] = useState<Record<number, number>>({}) // altezza / larghezza
  const larghezza = Math.round(Math.min(spazio, LARGHEZZA_PAGINA) * zoom)
  const pronto = larghezza > 0 && proporzioni[1] !== undefined

  // Finché una pagina non è disegnata le diamo la forma della prima
  function ricordaForma(numero: number, proporzione: number) {
    setProporzioni((prima) => ({ ...prima, [numero]: proporzione }))
  }

  useEffect(() => {
    async function misuraPrimaPagina() {
      const prima = await documento.getPage(1)
      const vista = prima.getViewport({ scale: 1 })
      ricordaForma(1, vista.height / vista.width)
    }
    misuraPrimaPagina()
  }, [documento])

  // Misura lo spazio, aspettando che la finestra abbia finito di cambiare
  useEffect(() => {
    let attesa = 0
    const osservatore = new ResizeObserver(() => {
      clearTimeout(attesa)
      attesa = window.setTimeout(() => {
        if (area.current) {
          setSpazio(area.current.clientWidth - 18) // meno i margini e il bordo del foglio
        }
      }, 100)
    })
    osservatore.observe(area.current!)
    return () => {
      clearTimeout(attesa)
      osservatore.disconnect()
    }
  }, [])

  function portaA(dove: Punto, margine: number) {
    const foglio = area.current?.querySelector<HTMLElement>(`[data-numero="${dove.pagina}"]`)
    if (foglio) {
      area.current!.scrollTop = foglio.offsetTop + dove.y * foglio.offsetHeight - margine
    }
  }

  // Dopo zoom o cambio di larghezza si resta sullo stesso punto del libro
  useLayoutEffect(() => {
    portaA(posizione.current, 0)
  }, [larghezza, pronto])

  // Salto a una pagina: con un margine sopra, così la riga cercata non è attaccata al bordo
  useLayoutEffect(() => {
    posizione.current = punto
    if (punto.y > 0) {
      portaA(punto, 100)
    } else {
      portaA(punto, 8)
    }
  }, [punto])

  function ricordaPosizione() {
    const foglio = area.current?.querySelector<HTMLElement>(`[data-numero="${pagina}"]`)
    if (foglio) {
      const y = (area.current!.scrollTop - foglio.offsetTop) / foglio.offsetHeight
      posizione.current = { pagina, y }
    }
  }

  // La pagina letta è quella che passa a un quarto dell'area
  useEffect(() => {
    if (!pronto) {
      return
    }
    const osservatore = new IntersectionObserver(
      (cambi) => {
        for (const cambio of cambi) {
          if (cambio.isIntersecting) {
            suPagina(Number((cambio.target as HTMLElement).dataset.numero))
          }
        }
      },
      { root: area.current, rootMargin: '-25% 0px -74% 0px' },
    )
    for (const foglio of area.current!.querySelectorAll('.foglio')) {
      osservatore.observe(foglio)
    }
    return () => osservatore.disconnect()
  }, [pronto, suPagina])

  useEffect(() => ascoltaSelezione(bozzaDallaPagina, suBozza), [suBozza])

  // Il focus va sulle pagine: le frecce su e giù scorrono subito
  useEffect(() => {
    area.current?.focus({ preventScroll: true })
  }, [])

  // Disegna solo le pagine vicine; se sono molto ingrandite ne basta una per parte
  let vicine = 2
  if (zoom > 1.5) {
    vicine = 1
  }
  const fogli = []
  for (let numero = 1; pronto && numero <= documento.numPages; numero++) {
    const proporzione = proporzioni[numero] ?? proporzioni[1]
    fogli.push(
      <div
        key={numero}
        className="foglio"
        data-numero={numero}
        role="group"
        aria-label={'Page ' + numero}
        style={{ width: larghezza, height: larghezza * proporzione }}
      >
        {Math.abs(numero - pagina) <= vicine && (
          <Pagina {...dati} numero={numero} larghezza={larghezza} suForma={ricordaForma} />
        )}
      </div>,
    )
  }

  return (
    <div
      className="pagine"
      ref={area}
      tabIndex={0}
      role="region"
      aria-label="Pages"
      onScroll={ricordaPosizione}
    >
      {fogli}
    </div>
  )
}

type DatiPagina = DatiVistaPagine & {
  numero: number
  larghezza: number
  suForma: (numero: number, proporzione: number) => void
}

function Pagina({
  documento,
  numero,
  larghezza,
  evidenziazioni,
  bozza,
  trovato,
  suScelta,
  suForma,
}: DatiPagina) {
  const postoTela = useRef<HTMLDivElement>(null)
  const postoTesto = useRef<HTMLDivElement>(null)
  const [scala, setScala] = useState(1)
  const [scansione, setScansione] = useState(false)
  const [errore, setErrore] = useState('')

  useEffect(() => {
    let uscito = false
    let disegno: RenderTask | null = null
    let testo: TextLayer | null = null

    async function disegna() {
      const pagina = await documento.getPage(numero)
      if (uscito) {
        return
      }
      const naturale = pagina.getViewport({ scale: 1 })
      const vista = pagina.getViewport({ scale: larghezza / naturale.width })
      suForma(numero, naturale.height / naturale.width)
      setScala(vista.scale)

      // Sugli schermi densi la tela ha più punti di quelli che occupa, così le lettere restano nitide
      const densita = Math.min(
        window.devicePixelRatio,
        Math.sqrt(MASSIMO_PUNTI / (vista.width * vista.height)),
      )
      const tela = document.createElement('canvas')
      tela.width = Math.floor(vista.width * densita)
      tela.height = Math.floor(vista.height * densita)
      disegno = pagina.render({ canvas: tela, viewport: vista, transform: [densita, 0, 0, densita, 0, 0] })
      await disegno.promise
      if (uscito) {
        return
      }
      postoTela.current!.replaceChildren(tela)

      // Testo trasparente sopra il disegno: serve per selezionare e per i lettori di schermo
      const contenuto = await pagina.getTextContent()
      if (uscito) {
        return
      }
      setScansione(contenuto.items.length === 0)
      postoTesto.current!.replaceChildren()
      testo = new TextLayer({
        textContentSource: contenuto,
        container: postoTesto.current!,
        viewport: vista,
      })
      await testo.render()
      // Tiene ferma la selezione quando il mouse passa sul bianco (vedi .fine in Lettore.css)
      const fine = document.createElement('div')
      fine.className = 'fine'
      postoTesto.current?.append(fine)
    }

    disegna().catch((problema) => {
      if (!uscito) {
        setErrore('This page could not be drawn.')
        console.error(problema)
      }
    })
    return () => {
      uscito = true
      disegno?.cancel()
      testo?.cancel()
    }
    // suForma cambia a ogni disegno del padre, ma fa sempre la stessa cosa
  }, [documento, numero, larghezza]) // oxlint-disable-line react/exhaustive-deps

  const mie = evidenziazioni.filter((una) => una.pagina === numero)
  return (
    <>
      <div className="tela" ref={postoTela} aria-hidden="true" />
      <div className="segni" aria-hidden="true">
        {mie.map((una) =>
          una.rettangoli.map((rettangolo, posto) => (
            <span key={una.id + posto} className={'segno segno-' + una.tipo} style={inPercento(rettangolo)} />
          )),
        )}
        {bozza?.pagina === numero &&
          bozza.rettangoli.map((rettangolo, posto) => (
            <span key={posto} className="segno segno-bozza" style={inPercento(rettangolo)} />
          ))}
        {trovato?.pagina === numero &&
          trovato.rettangoli.map((rettangolo, posto) => (
            <span key={posto} className="segno segno-trovato" style={inPercento(rettangolo)} />
          ))}
      </div>
      <div
        className="testo-pdf"
        ref={postoTesto}
        style={
          { '--total-scale-factor': scala, '--scale-round-x': '1px', '--scale-round-y': '1px' } as object
        }
      />
      {mie.map((una) => (
        <button
          key={una.id}
          className={'linguetta tipo segno-' + una.tipo}
          style={{ top: una.rettangoli[0].y * 100 + '%' }}
          onClick={() => suScelta(una.id)}
          aria-label={trovaTipo(una.tipo).nome + ': ' + una.testo}
        >
          {trovaTipo(una.tipo).etichetta}
        </button>
      ))}
      {scansione && <p className="nascosto">This page is a scanned image without text.</p>}
      {errore && (
        <p role="alert" className="errore">
          {errore}
        </p>
      )}
    </>
  )
}

// ---------- Vista testo e lettura ad alta voce ----------

type Frase = { inizio: number; fine: number; testo: string }

// Paragrafi del testo, ognuno diviso in frasi. Inizio e fine contano dalla prima lettera della pagina
function dividiInFrasi(testo: string): Frase[][] {
  const divisore = new Intl.Segmenter('en', { granularity: 'sentence' })
  const paragrafi: Frase[][] = []
  let inizio = 0
  for (const paragrafo of testo.split('\n\n')) {
    const frasi: Frase[] = []
    for (const parte of divisore.segment(paragrafo)) {
      const da = inizio + parte.index
      frasi.push({ inizio: da, fine: da + parte.segment.length, testo: parte.segment })
    }
    paragrafi.push(frasi)
    inizio += paragrafo.length + 2 // i due "a capo" tolti da split
  }
  return paragrafi
}

// L'evidenziazione che copre una frase, se c'è: confronta le parole, senza badare agli spazi
function evidenziazioneDi(frase: Frase, pagina: number, evidenziazioni: Evidenziazione[]) {
  const cercata = frase.testo.replace(/\s/g, '')
  for (const una of evidenziazioni) {
    const testo = una.testo.replace(/\s/g, '')
    if (una.pagina === pagina && cercata !== '' && (testo.includes(cercata) || cercata.includes(testo))) {
      return una
    }
  }
  return null
}

type DatiVistaTesto = {
  documento: PDFDocumentProxy
  pagina: number
  evidenziazioni: Evidenziazione[]
  trovato: Trovato | null
  suPagina: (numero: number) => void
  suBozza: (bozza: Bozza | null) => void
}

function VistaTesto(dati: DatiVistaTesto) {
  const { documento, pagina, evidenziazioni, trovato, suPagina, suBozza } = dati
  const { preferenze } = usePreferenze()
  const [contenuto, setContenuto] = useState<(TestoPagina & { pagina: number }) | null>(null)
  const [attuale, setAttuale] = useState(0) // posto della frase da leggere
  const [legge, setLegge] = useState(false)
  const [errore, setErrore] = useState('')
  const area = useRef<HTMLDivElement>(null)

  useEffect(() => {
    let uscito = false
    async function carica() {
      const letto = await leggiTesto(documento, pagina)
      if (!uscito) {
        setContenuto({ ...letto, pagina })
        setAttuale(0)
        area.current?.scrollTo(0, 0)
      }
    }
    carica().catch(() => setErrore('The text of this page could not be read.'))
    return () => {
      uscito = true
    }
  }, [documento, pagina])

  const caricato = contenuto !== null && contenuto.pagina === pagina
  let paragrafi: Frase[][] = []
  if (caricato && contenuto.testo.trim() !== '') {
    paragrafi = dividiInFrasi(contenuto.testo)
  }
  const frasi = paragrafi.flat()
  const frase = frasi[attuale]

  function avanti() {
    if (attuale + 1 < frasi.length) {
      setAttuale(attuale + 1)
    } else if (pagina < documento.numPages) {
      suPagina(pagina + 1)
    } else {
      setLegge(false)
    }
  }

  function guasto() {
    setLegge(false)
    setErrore('Your browser could not read aloud. Try another voice in Reading options.')
  }

  const daDire = legge && caricato && frase !== undefined
  useParlante(daDire ? frase.testo : null, pagina + ':' + attuale, avanti, guasto)

  useEffect(() => {
    if (!legge || !caricato) {
      return
    }
    if (frasi.length === 0) {
      const poi = setTimeout(avanti, 500) // pagina senza testo: la si fa vedere e si passa alla prossima
      return () => clearTimeout(poi)
    }
    document.querySelector('.frase.attuale')?.scrollIntoView({ block: 'nearest' })
    // le frasi dipendono da contenuto; suPagina fa sempre la stessa cosa
  }, [legge, attuale, contenuto, pagina]) // oxlint-disable-line react/exhaustive-deps

  // la frase cercata si porta in vista appena la sua pagina è pronta
  useEffect(() => {
    area.current?.querySelector('.frase.trovata')?.scrollIntoView({ block: 'center' })
  }, [contenuto, trovato])

  // Anche qui si evidenzia selezionando: dalle lettere si risale alla posizione sulla pagina
  useEffect(() => {
    if (contenuto === null) {
      return
    }
    function bozzaDalTesto(): Bozza | null {
      const parti = leggiSelezione('.frase')
      if (parti.length === 0) {
        return null
      }
      const prima = parti[0]
      const ultima = parti[parti.length - 1]
      const inizio = Number(prima.elemento.dataset.inizio) + prima.da
      const fine = Number(ultima.elemento.dataset.inizio) + ultima.a
      return creaBozza(contenuto!, inizio, fine)
    }
    return ascoltaSelezione(bozzaDalTesto, suBozza)
  }, [contenuto, suBozza])

  function creaBozza(letto: TestoPagina & { pagina: number }, inizio: number, fine: number): Bozza | null {
    const testo = letto.testo.slice(inizio, fine).replace(/\s+/g, ' ').trim()
    const rettangoli = trovaRettangoli(letto, inizio, fine)
    if (testo === '' || rettangoli.length === 0) {
      return null
    }
    return { pagina: letto.pagina, testo, rettangoli }
  }

  function leggiOFerma() {
    setErrore('')
    if (!ciSonoVoci()) {
      setErrore('This browser has no voices installed, so it cannot read aloud.')
      return
    }
    setLegge(!legge)
  }

  return (
    <section className="vista-testo">
      <div className="scorri" ref={area} tabIndex={0} role="region" aria-label={'Text of page ' + pagina}>
        <div className="testo-pagina lettura">
          <div className="lettura-testo">
            {caricato && paragrafi.length === 0 && (
              <p>
                This page has no text to show: it is empty or a scanned image. Switch off Text view to see it.
              </p>
            )}
            {paragrafi.map((paragrafo) => (
              <p key={paragrafo[0]?.inizio}>
                {paragrafo.map((una) => {
                  const evidenziata = evidenziazioneDi(una, pagina, evidenziazioni)
                  let classe = 'frase'
                  if (evidenziata) {
                    classe += ' segno segno-' + evidenziata.tipo
                  }
                  if (una === frase && legge) {
                    classe += ' attuale'
                  }
                  const inMezzo = trovato !== null && una.inizio < trovato.fine && una.fine > trovato.inizio
                  if (inMezzo && trovato.pagina === pagina) {
                    classe += ' trovata'
                  }
                  return (
                    <span
                      key={una.inizio}
                      className={classe}
                      data-inizio={una.inizio}
                      onClick={() => setAttuale(frasi.indexOf(una))}
                    >
                      {una.testo}
                    </span>
                  )
                })}
              </p>
            ))}
          </div>
          {preferenze.righello && <Righello />}
        </div>
      </div>

      {errore && (
        <p role="alert" className="errore">
          {errore}
        </p>
      )}
      <div className="barra-voce" role="group" aria-label="Read aloud">
        <button
          className="bottone chiaro piccolo"
          onClick={() => setAttuale(attuale - 1)}
          disabled={attuale === 0}
          aria-label="Previous sentence"
        >
          Back
        </button>
        <button className="bottone piccolo" onClick={leggiOFerma}>
          {legge ? 'Pause' : 'Read aloud'}
        </button>
        <button
          className="bottone chiaro piccolo"
          onClick={() => setAttuale(attuale + 1)}
          disabled={attuale + 1 >= frasi.length}
          aria-label="Next sentence"
        >
          Next
        </button>
        <button
          className="bottone chiaro piccolo"
          disabled={frase === undefined}
          onClick={() => {
            setLegge(false)
            suBozza(creaBozza(contenuto!, frase.inizio, frase.fine))
          }}
        >
          Highlight sentence
        </button>
      </div>
    </section>
  )
}

// ---------- Pannelli laterali ----------

type VoceIndice = Awaited<ReturnType<PDFDocumentProxy['getOutline']>>[number]

function Indice({ documento, suVai }: { documento: PDFDocumentProxy; suVai: (numero: number) => void }) {
  const [voci, setVoci] = useState<VoceIndice[] | null>(null)
  const [errore, setErrore] = useState('')

  useEffect(() => {
    async function carica() {
      const trovate = await documento.getOutline()
      setVoci(trovate ?? []) // null se il PDF non ha un indice
    }
    carica()
  }, [documento])

  // Una voce punta a un nome o direttamente a una pagina
  async function apri(voce: VoceIndice) {
    try {
      let meta = voce.dest
      if (typeof meta === 'string') {
        meta = await documento.getDestination(meta)
      }
      suVai((await documento.getPageIndex(meta![0])) + 1)
    } catch {
      setErrore('This entry does not point to a page.')
    }
  }

  function disegna(elenco: VoceIndice[]) {
    return (
      <ul className="indice">
        {elenco.map((voce, posto) => (
          <li key={posto}>
            <button onClick={() => apri(voce)}>{voce.title}</button>
            {voce.items.length > 0 && disegna(voce.items)}
          </li>
        ))}
      </ul>
    )
  }

  return (
    <>
      <h2>Contents</h2>
      <p role="status">{errore}</p>
      {voci !== null && voci.length === 0 && <p>This PDF has no table of contents.</p>}
      {voci !== null && disegna(voci)}
    </>
  )
}

const MASSIMO_RISULTATI = 200

type Risultato = Trovato & { prima: string; parola: string; dopo: string } // la parola con quello che ha intorno

function Ricerca(dati: { documento: PDFDocumentProxy; suVai: (risultato: Risultato) => void }) {
  const { documento, suVai } = dati
  const [parola, setParola] = useState('')
  const [risultati, setRisultati] = useState<Risultato[]>([])
  const [stato, setStato] = useState('')
  const ultima = useRef(0) // numero dell'ultima ricerca: le precedenti si fermano

  useEffect(() => {
    return () => {
      ultima.current = -1 // pannello chiuso
    }
  }, [])

  async function cerca() {
    const cercata = parola.trim().toLowerCase()
    if (cercata === '') {
      return
    }
    const questa = Date.now()
    ultima.current = questa
    const trovati: Risultato[] = []
    for (let numero = 1; numero <= documento.numPages && trovati.length < MASSIMO_RISULTATI; numero++) {
      const letta = await leggiTesto(documento, numero)
      if (ultima.current !== questa) {
        return
      }
      const minuscolo = letta.testo.toLowerCase()
      let inizio = minuscolo.indexOf(cercata)
      while (inizio !== -1) {
        const fine = inizio + cercata.length
        trovati.push({
          pagina: numero,
          inizio,
          fine,
          prima: letta.testo.slice(Math.max(0, inizio - 40), inizio),
          parola: letta.testo.slice(inizio, fine),
          dopo: letta.testo.slice(fine, fine + 40),
          rettangoli: trovaRettangoli(letta, inizio, fine),
        })
        inizio = minuscolo.indexOf(cercata, fine)
      }
      if (numero % 10 === 0) {
        setStato('Searching page ' + numero + ' of ' + documento.numPages + '...')
        setRisultati([...trovati])
      }
    }
    setRisultati(trovati)
    if (trovati.length === 0) {
      setStato('No results. Scanned pages cannot be searched.')
    } else if (trovati.length >= MASSIMO_RISULTATI) {
      setStato('Showing the first results only. Try a longer phrase.')
    } else {
      setStato(trovati.length + ' found')
    }
  }

  return (
    <>
      <h2>Search</h2>
      <form
        className="riga-codice"
        role="search"
        onSubmit={(evento) => {
          evento.preventDefault()
          cerca()
        }}
      >
        <label className="campo">
          <span className="nascosto">Word or phrase</span>
          <input
            type="search"
            autoFocus
            value={parola}
            onChange={(evento) => setParola(evento.target.value)}
          />
        </label>
        <button className="bottone">Search</button>
      </form>
      <p role="status">{stato}</p>
      <ol className="trovati">
        {risultati.map((risultato, posto) => (
          <li key={posto}>
            <button onClick={() => suVai(risultato)}>
              <strong>Page {risultato.pagina}</strong> {risultato.prima}
              <mark>{risultato.parola}</mark>
              {risultato.dopo}
            </button>
          </li>
        ))}
      </ol>
    </>
  )
}

type DatiElenco = {
  evidenziazioni: Evidenziazione[]
  scelta: string
  suVai: (una: Evidenziazione) => void
  suModifica: (una: Evidenziazione) => void
  suCancella: (id: string) => void
}

function ElencoEvidenziazioni({ evidenziazioni, scelta, suVai, suModifica, suCancella }: DatiElenco) {
  // Chi tocca una linguetta sulla pagina arriva alla sua scheda
  useEffect(() => {
    document.getElementById('scheda-' + scelta)?.focus()
  }, [scelta])

  // In ordine di lettura: prima la pagina, poi l'altezza
  const ordinate = [...evidenziazioni]
  ordinate.sort((a, b) => a.pagina - b.pagina || a.rettangoli[0].y - b.rettangoli[0].y)

  return (
    <>
      <h2>Highlights</h2>
      {ordinate.length === 0 && <p>Select some text on a page to highlight it.</p>}
      <ul className="segnate">
        {ordinate.map((una) => (
          <li key={una.id} id={'scheda-' + una.id} tabIndex={-1} className="scheda">
            <label className="campo">
              <span className="nascosto">Type</span>
              <select
                className={'tipo segno-' + una.tipo}
                value={una.tipo}
                onChange={(evento) => suModifica({ ...una, tipo: evento.target.value as TipoEvidenziazione })}
              >
                {TIPI.map((tipo) => (
                  <option key={tipo.id} value={tipo.id}>
                    {tipo.nome}
                  </option>
                ))}
              </select>
            </label>
            <blockquote>{una.testo}</blockquote>
            <label className="campo">
              <span>Note</span>
              <textarea
                rows={2}
                defaultValue={una.nota}
                onBlur={(evento) => suModifica({ ...una, nota: evento.target.value })}
              />
            </label>
            <div className="fila">
              <button className="bottone chiaro piccolo" onClick={() => suVai(una)}>
                Page {una.pagina}
              </button>
              <button
                className="link"
                onClick={() => suCancella(una.id)}
                aria-label={'Delete highlight: ' + una.testo}
              >
                Delete
              </button>
            </div>
          </li>
        ))}
      </ul>
    </>
  )
}

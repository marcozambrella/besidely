// Schermata dei libri: libreria, lettore PDF, evidenziazioni e vista testo con lettura ad alta voce.
// Dall'alto in basso: Libri (libreria) > Lettore > VistaPagine e Pagina > VistaTesto > pannelli > STILE.
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { TextLayer } from 'pdfjs-dist'
import type { PDFDocumentProxy, RenderTask } from 'pdfjs-dist'
import {
  aggiungi_libro,
  apri_pdf,
  elenca_evidenziazioni,
  elenca_libri,
  elimina_evidenziazione,
  elimina_libro,
  leggi_file,
  leggi_testo,
  salva_evidenziazione,
  salva_libro,
  trova_rettangoli,
} from './archivio'
import type { Evidenziazione, Libro, Rettangolo, TestoPagina, TipoEvidenziazione } from './archivio'

// Ogni tipo ha un nome, un'etichetta corta e un motivo diverso: si distinguono anche senza colore
const TIPI: { id: TipoEvidenziazione; nome: string; etichetta: string }[] = [
  { id: 'idea', nome: 'Key idea', etichetta: 'Key' },
  { id: 'definizione', nome: 'Definition', etichetta: 'Def' },
  { id: 'domanda', nome: 'Question', etichetta: 'Que' },
  { id: 'esempio', nome: 'Example', etichetta: 'Ex' },
]

function trova_tipo(id: TipoEvidenziazione) {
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

type Risultato = { pagina: number; prima: string; parola: string; dopo: string; rettangoli: Rettangolo[] }

type NomePannello = 'indice' | 'evidenziazioni' | 'ricerca' | 'lettura'

// ---------- Preferenze di lettura ----------

type Preferenze = {
  carattere: 'sans' | 'serif' | 'mono' | 'dislessia'
  dimensione: number // punti
  lettere: number // spazio in più tra lettere, in parti della dimensione
  parole: number // spazio in più tra parole
  interlinea: number
  larghezza: number // lettere per riga
  sfondo: 'crema' | 'grigio' | 'azzurro' | 'scuro'
  righello: boolean
  velocita: number
  voce: string // vuota = la sceglie l'app
}

// Dalla ricerca: righe corte, interlinea almeno 1,5, spazio tra parole 3,5 volte quello tra lettere,
// niente bianco puro. Il carattere speciale è solo una preferenza: gli studi non trovano vantaggi.
const PREFERENZE_INIZIALI: Preferenze = {
  carattere: 'sans',
  dimensione: 20,
  lettere: 0.04,
  parole: 0.14,
  interlinea: 1.6,
  larghezza: 55,
  sfondo: 'crema',
  righello: false,
  velocita: 1,
  voce: '',
}

const CARATTERI = {
  sans: { nome: 'Sans serif', famiglia: 'system-ui, sans-serif' },
  serif: { nome: 'Serif', famiglia: 'Georgia, serif' },
  mono: { nome: 'Monospace', famiglia: 'ui-monospace, Consolas, monospace' },
  dislessia: { nome: 'OpenDyslexic', famiglia: 'OpenDyslexic, sans-serif' },
}

const SFONDI = {
  crema: { nome: 'Cream', fondo: '#fbf6e9', testo: '#24211c' },
  grigio: { nome: 'Gray', fondo: '#e9e9e6', testo: '#1f1f1f' },
  azzurro: { nome: 'Blue', fondo: '#e4eef5', testo: '#17232c' },
  scuro: { nome: 'Dark', fondo: '#1b1c20', testo: '#e4dfd3' },
}

function leggi_preferenze(): Preferenze {
  const salvate = localStorage.getItem('besidely-lettura')
  if (salvate === null) {
    return PREFERENZE_INIZIALI
  }
  return { ...PREFERENZE_INIZIALI, ...JSON.parse(salvate) }
}

function messaggio_di(errore: unknown): string {
  if (errore instanceof DOMException && errore.name === 'QuotaExceededError') {
    return 'There is not enough space left in this browser. Remove a book and try again.'
  }
  if (errore instanceof Error) {
    return errore.message
  }
  return 'Something went wrong. Try again.'
}

// ---------- Libreria ----------

export default function Libri() {
  const [libri, setLibri] = useState<Libro[] | null>(null) // null = li sto ancora leggendo
  const [aperto, setAperto] = useState<Libro | null>(null)
  const [da_eliminare, setDaEliminare] = useState<Libro | null>(null)
  const [stato, setStato] = useState('')
  const [errori, setErrori] = useState<string[]>([])
  const [trascina, setTrascina] = useState(false)
  const scelta_file = useRef<HTMLInputElement>(null)

  useEffect(() => {
    function archivio_chiuso() {
      setErrori(['This browser does not let us store books. A private window can cause this.'])
    }
    elenca_libri().then(setLibri, archivio_chiuso)
  }, [])

  async function ricarica() {
    setLibri(await elenca_libri())
  }

  async function aggiungi(file_scelti: File[]) {
    const problemi: string[] = []
    setErrori([])
    // Chiede al browser di non cancellare i libri quando lo spazio è poco
    navigator.storage?.persist?.()
    for (const file of file_scelti) {
      setStato('Adding ' + file.name + '...')
      const gia_presente = libri?.some(
        (libro) => libro.peso === file.size && file.name.startsWith(libro.titolo),
      )
      if (gia_presente) {
        problemi.push(file.name + ': this book is already in your library.')
        continue
      }
      try {
        await aggiungi_libro(file)
      } catch (errore) {
        problemi.push(file.name + ': ' + messaggio_di(errore))
      }
    }
    setStato('')
    setErrori(problemi)
    await ricarica()
  }

  async function elimina(libro: Libro) {
    setDaEliminare(null)
    await elimina_libro(libro.id)
    setStato(libro.titolo + ' was deleted.')
    await ricarica()
  }

  async function chiudi_lettore() {
    await ricarica()
    setAperto(null)
  }

  if (aperto) {
    return (
      <div className="libri">
        <style>{STILE}</style>
        <Lettore libro={aperto} suChiudi={chiudi_lettore} />
      </div>
    )
  }

  return (
    <div className="libri">
      <style>{STILE}</style>
      <main
        className={trascina ? 'libreria trascina' : 'libreria'}
        onDragOver={(evento) => {
          evento.preventDefault()
          setTrascina(true)
        }}
        onDragLeave={() => setTrascina(false)}
        onDrop={(evento) => {
          evento.preventDefault()
          setTrascina(false)
          aggiungi(Array.from(evento.dataTransfer.files))
        }}
      >
        <h1>Books</h1>
        <p>
          Your books live in this browser only: we never upload the files. If you clear your browsing data
          they are gone, so keep the originals. On a shared computer, delete them when you finish.
        </p>
        <div className="aggiungi">
          <button className="principale" onClick={() => scelta_file.current?.click()}>
            Add a PDF
          </button>
          <span>or drop it anywhere on this page</span>
          <input
            ref={scelta_file}
            type="file"
            accept="application/pdf,.pdf"
            multiple
            hidden
            onChange={(evento) => {
              aggiungi(Array.from(evento.target.files ?? []))
              evento.target.value = '' // così si può riscegliere lo stesso file
            }}
          />
        </div>
        <p role="status">{stato}</p>
        <div role="alert">
          {errori.map((errore) => (
            <p key={errore} className="errore">
              {errore}
            </p>
          ))}
        </div>

        {libri !== null && libri.length === 0 && (
          <p>No books yet. Add a textbook chapter, a handout or your notes.</p>
        )}
        <ul className="scaffale">
          {libri?.map((libro) => (
            <li key={libro.id}>
              <button className="libro" onClick={() => setAperto(libro)}>
                <img src={libro.copertina} alt="" />
                <strong>{libro.titolo}</strong>
                <span>
                  Page {libro.pagina} of {libro.pagine}
                </span>
                <progress value={libro.pagina} max={libro.pagine} aria-hidden="true" />
              </button>
              <button onClick={() => setDaEliminare(libro)} aria-label={'Delete ' + libro.titolo}>
                Delete
              </button>
            </li>
          ))}
        </ul>
      </main>

      {da_eliminare && (
        <dialog
          ref={(finestra) => {
            // showModal tiene il focus dentro la finestra e la chiude con Esc
            if (finestra && !finestra.open) {
              finestra.showModal()
            }
          }}
          onClose={() => setDaEliminare(null)}
          aria-labelledby="titolo-elimina"
        >
          <h2 id="titolo-elimina">Delete this book?</h2>
          <p>
            "{da_eliminare.titolo}" and its highlights will be removed from this browser. This cannot be
            undone.
          </p>
          <div className="scelte">
            <button onClick={() => setDaEliminare(null)}>Keep it</button>
            <button className="principale" onClick={() => elimina(da_eliminare)}>
              Delete
            </button>
          </div>
        </dialog>
      )}
    </div>
  )
}

// ---------- Lettore ----------

function Lettore({ libro, suChiudi }: { libro: Libro; suChiudi: () => void }) {
  const [documento, setDocumento] = useState<PDFDocumentProxy | null>(null)
  const [errore, setErrore] = useState('')
  const [pagina, setPagina] = useState(libro.pagina)
  const [punto, setPunto] = useState<Punto>({ pagina: libro.pagina, y: 0 }) // dove portare la vista
  const [zoom, setZoom] = useState(1)
  const [vista_testo, setVistaTesto] = useState(false)
  const [pannello, setPannello] = useState<NomePannello | null>(null)
  const [preferenze, setPreferenze] = useState(leggi_preferenze)
  const [evidenziazioni, setEvidenziazioni] = useState<Evidenziazione[]>([])
  const [bozza, setBozza] = useState<Bozza | null>(null)
  const [scelta, setScelta] = useState('') // evidenziazione aperta nell'elenco
  const [risultato, setRisultato] = useState<Risultato | null>(null)
  const [avviso, setAvviso] = useState('')

  // Apre il file e lo chiude quando si esce
  useEffect(() => {
    let uscito = false
    let da_chiudere: PDFDocumentProxy | null = null
    async function apri() {
      try {
        const aperto = await apri_pdf(await leggi_file(libro.id))
        if (uscito) {
          aperto.loadingTask.destroy()
          return
        }
        da_chiudere = aperto
        setDocumento(aperto)
        setEvidenziazioni(await elenca_evidenziazioni(libro.id))
      } catch (problema) {
        setErrore(messaggio_di(problema))
      }
    }
    apri()
    return () => {
      uscito = true
      da_chiudere?.loadingTask.destroy()
    }
  }, [libro.id])

  // Ricorda la pagina, ma non a ogni scatto mentre si scorre veloce
  useEffect(() => {
    const attesa = setTimeout(() => salva_libro({ ...libro, pagina, aperto: Date.now() }), 400)
    return () => clearTimeout(attesa)
  }, [libro, pagina])

  useEffect(() => {
    localStorage.setItem('besidely-lettura', JSON.stringify(preferenze))
  }, [preferenze])

  async function chiudi() {
    await salva_libro({ ...libro, pagina, aperto: Date.now() })
    suChiudi()
  }

  function vai_a(numero: number, y = 0) {
    const giusta = Math.min(Math.max(Math.round(numero), 1), libro.pagine)
    setPagina(giusta)
    setPunto({ pagina: giusta, y })
  }

  // L'altra vista si apre sulla pagina che si sta leggendo
  function cambia_vista() {
    setBozza(null)
    setPunto({ pagina, y: 0 })
    setVistaTesto(!vista_testo)
  }

  function cambia_zoom(passo: number) {
    const nuovo = Math.round((zoom + passo) * 100) / 100
    setZoom(Math.min(Math.max(nuovo, 0.5), 3))
  }

  function apri_pannello(nome: NomePannello) {
    if (pannello === nome) {
      setPannello(null)
    } else {
      setPannello(nome)
    }
  }

  function chiudi_pannello() {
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
      await salva_evidenziazione(nuova)
      setEvidenziazioni([...evidenziazioni, nuova])
      setAvviso('Saved as ' + trova_tipo(tipo).nome + '.')
    } catch (problema) {
      setAvviso(messaggio_di(problema))
    }
  }

  async function modifica(cambiata: Evidenziazione) {
    await salva_evidenziazione(cambiata)
    setEvidenziazioni(evidenziazioni.map((altra) => (altra.id === cambiata.id ? cambiata : altra)))
  }

  async function cancella(id: string) {
    await elimina_evidenziazione(id)
    setEvidenziazioni(evidenziazioni.filter((altra) => altra.id !== id))
    setAvviso('Highlight deleted.')
  }

  // Tasti: frecce per le pagine, + e - per lo zoom, 1-4 per evidenziare, Esc per chiudere
  function premi_tasto(evento: KeyboardEvent) {
    const bersaglio = evento.target as HTMLElement
    if (evento.key === 'Escape') {
      if (bozza) {
        setBozza(null)
      } else if (pannello) {
        chiudi_pannello()
      }
      return
    }
    const sta_scrivendo = bersaglio.closest('input, textarea, select') !== null
    if (sta_scrivendo || evento.ctrlKey || evento.altKey || evento.metaKey) {
      return
    }
    if (evento.shiftKey && evento.key.startsWith('Arrow')) {
      return // Shift e frecce selezionano il testo
    }
    // Pagina ingrandita più dello schermo: le frecce la spostano di lato, come fa già il browser
    const area = document.querySelector('.pagine')
    const da_spostare = area !== null && area.scrollWidth > area.clientWidth + 1

    if (evento.key === 'ArrowRight' && !da_spostare) {
      vai_a(pagina + 1)
    } else if (evento.key === 'ArrowLeft' && !da_spostare) {
      vai_a(pagina - 1)
    } else if (evento.key === '+' || evento.key === '=') {
      cambia_zoom(0.25)
    } else if (evento.key === '-') {
      cambia_zoom(-0.25)
    } else if (bozza && ['1', '2', '3', '4'].includes(evento.key)) {
      evidenzia(TIPI[Number(evento.key) - 1].id, '')
    }
  }

  // Senza elenco di dipendenze: a ogni disegno il tasto usa i valori più recenti
  useEffect(() => {
    window.addEventListener('keydown', premi_tasto)
    return () => window.removeEventListener('keydown', premi_tasto)
  })

  if (errore) {
    return (
      <main className="libreria">
        <p role="alert" className="errore">
          {errore}
        </p>
        <button onClick={suChiudi}>Back to books</button>
      </main>
    )
  }

  return (
    <div className="lettore">
      <header className="barra">
        <button onClick={chiudi}>Back</button>
        <h1>{libro.titolo}</h1>
        <VaiAPagina key={pagina} pagina={pagina} pagine={libro.pagine} suVai={vai_a} />
        {!vista_testo && (
          <div className="gruppo" role="group" aria-label="Zoom">
            <button onClick={() => cambia_zoom(-0.25)} disabled={zoom <= 0.5} aria-label="Zoom out">
              −
            </button>
            <output>{Math.round(zoom * 100)}%</output>
            <button onClick={() => cambia_zoom(0.25)} disabled={zoom >= 3} aria-label="Zoom in">
              +
            </button>
          </div>
        )}
        <div className="gruppo">
          <button aria-pressed={vista_testo} onClick={cambia_vista}>
            Text view
          </button>
          <button
            id="apri-lettura"
            aria-expanded={pannello === 'lettura'}
            onClick={() => apri_pannello('lettura')}
          >
            Reading
          </button>
          <button
            id="apri-indice"
            aria-expanded={pannello === 'indice'}
            onClick={() => apri_pannello('indice')}
          >
            Contents
          </button>
          <button
            id="apri-evidenziazioni"
            aria-expanded={pannello === 'evidenziazioni'}
            onClick={() => apri_pannello('evidenziazioni')}
          >
            Highlights
          </button>
          <button
            id="apri-ricerca"
            aria-expanded={pannello === 'ricerca'}
            onClick={() => apri_pannello('ricerca')}
          >
            Search
          </button>
        </div>
      </header>
      <p role="status" className="nascosto">
        {avviso}
      </p>

      {documento === null && <p className="attesa">Opening the book...</p>}
      {documento !== null && (
        <div className="corpo">
          {vista_testo ? (
            <VistaTesto
              documento={documento}
              pagina={pagina}
              preferenze={preferenze}
              evidenziazioni={evidenziazioni}
              suPagina={vai_a}
              suBozza={setBozza}
            />
          ) : (
            <VistaPagine
              documento={documento}
              pagina={pagina}
              punto={punto}
              zoom={zoom}
              evidenziazioni={evidenziazioni}
              bozza={bozza}
              risultato={risultato}
              suPagina={setPagina}
              suBozza={setBozza}
              suScelta={(id) => {
                setScelta(id)
                setPannello('evidenziazioni')
              }}
            />
          )}

          {pannello !== null && (
            <aside className="pannello" aria-label="Side panel">
              <button className="chiudi" onClick={chiudi_pannello}>
                Close
              </button>
              {pannello === 'indice' && <Indice documento={documento} suVai={vai_a} />}
              {pannello === 'ricerca' && (
                <Ricerca
                  documento={documento}
                  suVai={(trovato) => {
                    setRisultato(trovato)
                    vai_a(trovato.pagina, trovato.rettangoli[0]?.y)
                  }}
                />
              )}
              {pannello === 'evidenziazioni' && (
                <ElencoEvidenziazioni
                  evidenziazioni={evidenziazioni}
                  scelta={scelta}
                  suVai={(una) => vai_a(una.pagina, una.rettangoli[0]?.y)}
                  suModifica={modifica}
                  suCancella={cancella}
                />
              )}
              {pannello === 'lettura' && (
                <PannelloLettura
                  preferenze={preferenze}
                  suCambia={(nuove) => {
                    setPreferenze(nuove)
                    setVistaTesto(true) // si vede subito l'effetto
                  }}
                />
              )}
            </aside>
          )}
        </div>
      )}

      {bozza && <BarraEvidenzia bozza={bozza} suSalva={evidenzia} suChiudi={() => setBozza(null)} />}
    </div>
  )
}

// key={pagina} qui sopra: quando la pagina cambia, la casella riparte dal numero nuovo
type DatiVaiAPagina = { pagina: number; pagine: number; suVai: (numero: number) => void }

function VaiAPagina({ pagina, pagine, suVai }: DatiVaiAPagina) {
  const [scritto, setScritto] = useState(String(pagina))
  return (
    <form
      className="gruppo"
      onSubmit={(evento) => {
        evento.preventDefault()
        suVai(Number(scritto))
      }}
    >
      <button
        type="button"
        onClick={() => suVai(pagina - 1)}
        disabled={pagina <= 1}
        aria-label="Previous page"
      >
        ‹
      </button>
      <label>
        <span className="nascosto">Go to page</span>
        <input
          type="number"
          min={1}
          max={pagine}
          required
          value={scritto}
          onChange={(evento) => setScritto(evento.target.value)}
        />
      </label>
      <span>of {pagine}</span>
      <button
        type="button"
        onClick={() => suVai(pagina + 1)}
        disabled={pagina >= pagine}
        aria-label="Next page"
      >
        ›
      </button>
    </form>
  )
}

// ---------- Selezione del testo ----------

type Parte = { elemento: HTMLElement; nodo: Node; da: number; a: number }

// Le parti di testo selezionate dentro gli elementi che contengono un solo nodo di testo
function leggi_selezione(selettore: string): Parte[] {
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
function ascolta_selezione(crea_bozza: () => Bozza | null, suBozza: (bozza: Bozza | null) => void) {
  let attesa = 0
  function cambia() {
    clearTimeout(attesa)
    attesa = window.setTimeout(() => {
      const nuova = crea_bozza()
      const scrive_nota = document.activeElement?.closest('.barra-evidenzia')
      if (nuova !== null || !scrive_nota) {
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
function bozza_dalla_pagina(): Bozza | null {
  const parti = leggi_selezione('.testo-pdf span[role="presentation"]')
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
      <p className="citazione">“{bozza.testo}”</p>
      <div className="gruppo">
        {TIPI.map((tipo, posto) => (
          <button
            key={tipo.id}
            className={'tipo ' + tipo.id}
            onMouseDown={(evento) => evento.preventDefault()} // non perde la selezione
            onClick={() => suSalva(tipo.id, nota)}
            aria-keyshortcuts={String(posto + 1)}
          >
            {tipo.nome}
          </button>
        ))}
      </div>
      <div className="gruppo">
        <label className="nota">
          <span className="nascosto">Note, optional</span>
          <input
            value={nota}
            onChange={(evento) => setNota(evento.target.value)}
            placeholder="Add a note first (optional)"
          />
        </label>
        <button onClick={suChiudi}>Cancel</button>
      </div>
    </div>
  )
}

// ---------- Pagine del PDF ----------

const LARGHEZZA_PAGINA = 860 // al 100% la pagina riempie lo schermo, ma non oltre questi punti
const MASSIMO_PUNTI = 12_000_000 // per tela: oltre, telefoni e PC con poca memoria si bloccano

function in_percento(rettangolo: Rettangolo) {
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
  risultato: Risultato | null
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
  function ricorda_forma(numero: number, proporzione: number) {
    setProporzioni((prima) => ({ ...prima, [numero]: proporzione }))
  }

  useEffect(() => {
    async function misura_prima_pagina() {
      const prima = await documento.getPage(1)
      const vista = prima.getViewport({ scale: 1 })
      ricorda_forma(1, vista.height / vista.width)
    }
    misura_prima_pagina()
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

  function porta_a(dove: Punto, margine: number) {
    const foglio = area.current?.querySelector<HTMLElement>(`[data-numero="${dove.pagina}"]`)
    if (foglio) {
      area.current!.scrollTop = foglio.offsetTop + dove.y * foglio.offsetHeight - margine
    }
  }

  // Dopo zoom o cambio di larghezza si resta sullo stesso punto del libro
  useLayoutEffect(() => {
    porta_a(posizione.current, 0)
  }, [larghezza, pronto])

  // Salto a una pagina: con un margine sopra, così la riga cercata non è attaccata al bordo
  useLayoutEffect(() => {
    posizione.current = punto
    if (punto.y > 0) {
      porta_a(punto, 100)
    } else {
      porta_a(punto, 8)
    }
  }, [punto])

  function ricorda_posizione() {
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

  useEffect(() => ascolta_selezione(bozza_dalla_pagina, suBozza), [suBozza])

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
          <Pagina {...dati} numero={numero} larghezza={larghezza} suForma={ricorda_forma} />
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
      aria-label="Book pages"
      onScroll={ricorda_posizione}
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
  risultato,
  suScelta,
  suForma,
}: DatiPagina) {
  const posto_tela = useRef<HTMLDivElement>(null)
  const posto_testo = useRef<HTMLDivElement>(null)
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
      posto_tela.current!.replaceChildren(tela)

      // Testo trasparente sopra il disegno: serve per selezionare e per i lettori di schermo
      const contenuto = await pagina.getTextContent()
      if (uscito) {
        return
      }
      setScansione(contenuto.items.length === 0)
      posto_testo.current!.replaceChildren()
      testo = new TextLayer({
        textContentSource: contenuto,
        container: posto_testo.current!,
        viewport: vista,
      })
      await testo.render()
      // Tiene ferma la selezione quando il mouse passa sul bianco (vedi .fine in STILE)
      const fine = document.createElement('div')
      fine.className = 'fine'
      posto_testo.current?.append(fine)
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
      <div className="tela" ref={posto_tela} aria-hidden="true" />
      <div className="segni" aria-hidden="true">
        {mie.map((una) =>
          una.rettangoli.map((rettangolo, posto) => (
            <span key={una.id + posto} className={'segno ' + una.tipo} style={in_percento(rettangolo)} />
          )),
        )}
        {bozza?.pagina === numero &&
          bozza.rettangoli.map((rettangolo, posto) => (
            <span key={posto} className="segno bozza" style={in_percento(rettangolo)} />
          ))}
        {risultato?.pagina === numero &&
          risultato.rettangoli.map((rettangolo, posto) => (
            <span key={posto} className="segno trovato" style={in_percento(rettangolo)} />
          ))}
      </div>
      <div
        className="testo-pdf"
        ref={posto_testo}
        style={
          { '--total-scale-factor': scala, '--scale-round-x': '1px', '--scale-round-y': '1px' } as object
        }
      />
      {mie.map((una) => (
        <button
          key={una.id}
          className={'linguetta tipo ' + una.tipo}
          style={{ top: una.rettangoli[0].y * 100 + '%' }}
          onClick={() => suScelta(una.id)}
          aria-label={trova_tipo(una.tipo).nome + ': ' + una.testo}
        >
          {trova_tipo(una.tipo).etichetta}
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
function dividi_in_frasi(testo: string): Frase[][] {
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
function evidenziazione_di(frase: Frase, pagina: number, evidenziazioni: Evidenziazione[]) {
  const cercata = frase.testo.replace(/\s/g, '')
  for (const una of evidenziazioni) {
    const testo = una.testo.replace(/\s/g, '')
    if (una.pagina === pagina && cercata !== '' && (testo.includes(cercata) || cercata.includes(testo))) {
      return una
    }
  }
  return null
}

// Voce scelta dallo studente, altrimenti una inglese che funziona senza mandare il testo in rete
function trova_voce(nome: string): SpeechSynthesisVoice | null {
  let riserva: SpeechSynthesisVoice | null = null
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

type DatiVistaTesto = {
  documento: PDFDocumentProxy
  pagina: number
  preferenze: Preferenze
  evidenziazioni: Evidenziazione[]
  suPagina: (numero: number) => void
  suBozza: (bozza: Bozza | null) => void
}

function VistaTesto({ documento, pagina, preferenze, evidenziazioni, suPagina, suBozza }: DatiVistaTesto) {
  const [contenuto, setContenuto] = useState<(TestoPagina & { pagina: number }) | null>(null)
  const [attuale, setAttuale] = useState(0) // posto della frase da leggere
  const [legge, setLegge] = useState(false)
  const [errore, setErrore] = useState('')
  const [riga, setRiga] = useState(60) // altezza del righello nella vista
  const area = useRef<HTMLDivElement>(null)
  const foglio = useRef<HTMLDivElement>(null)

  useEffect(() => {
    let uscito = false
    async function carica() {
      const letto = await leggi_testo(documento, pagina)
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
    paragrafi = dividi_in_frasi(contenuto.testo)
  }
  const frasi = paragrafi.flat()
  const frase = frasi[attuale]

  // Legge una frase per volta. La pausa ferma la voce e "play" riparte dall'inizio della frase:
  // pause() e resume() del browser non funzionano su molti telefoni.
  useEffect(() => {
    if (!legge || !caricato) {
      return
    }
    function avanti() {
      if (attuale + 1 < frasi.length) {
        setAttuale(attuale + 1)
      } else if (pagina < documento.numPages) {
        suPagina(pagina + 1)
      } else {
        setLegge(false)
      }
    }
    if (frase === undefined) {
      avanti() // pagina senza testo: si passa alla prossima
      return
    }
    document.querySelector('.frase.attuale')?.scrollIntoView({ block: 'nearest' })
    const detta = new SpeechSynthesisUtterance(frase.testo)
    const voce = trova_voce(preferenze.voce)
    if (voce !== null) {
      detta.voice = voce
      detta.lang = voce.lang
    } else {
      detta.lang = 'en-US'
    }
    detta.rate = preferenze.velocita
    detta.onend = avanti
    detta.onerror = () => {
      setLegge(false)
      setErrore('Your browser could not read aloud. Try another voice in the Reading panel.')
    }
    // Un attimo di attesa: alcuni browser perdono la frase se arriva subito dopo cancel()
    const attesa = setTimeout(() => speechSynthesis.speak(detta), 60)
    return () => {
      clearTimeout(attesa)
      detta.onend = null
      detta.onerror = null
      speechSynthesis.cancel()
    }
    // frasi e frase dipendono da contenuto; suPagina fa sempre la stessa cosa
  }, [legge, attuale, contenuto, pagina, preferenze.voce, preferenze.velocita]) // oxlint-disable-line react/exhaustive-deps

  // Anche qui si evidenzia selezionando: dalle lettere si risale alla posizione sulla pagina
  useEffect(() => {
    if (contenuto === null) {
      return
    }
    function bozza_dal_testo(): Bozza | null {
      const parti = leggi_selezione('.frase')
      if (parti.length === 0) {
        return null
      }
      const prima = parti[0]
      const ultima = parti[parti.length - 1]
      const inizio = Number(prima.elemento.dataset.inizio) + prima.da
      const fine = Number(ultima.elemento.dataset.inizio) + ultima.a
      return crea_bozza(contenuto!, inizio, fine)
    }
    return ascolta_selezione(bozza_dal_testo, suBozza)
  }, [contenuto, suBozza])

  function crea_bozza(letto: TestoPagina & { pagina: number }, inizio: number, fine: number): Bozza | null {
    const testo = letto.testo.slice(inizio, fine).replace(/\s+/g, ' ').trim()
    const rettangoli = trova_rettangoli(letto, inizio, fine)
    if (testo === '' || rettangoli.length === 0) {
      return null
    }
    return { pagina: letto.pagina, testo, rettangoli }
  }

  function leggi_o_ferma() {
    setErrore('')
    if (!('speechSynthesis' in window) || speechSynthesis.getVoices().length === 0) {
      setErrore('This browser has no voices installed, so it cannot read aloud.')
      return
    }
    setLegge(!legge)
  }

  const altezza_riga = preferenze.dimensione * preferenze.interlinea
  const sfondo = SFONDI[preferenze.sfondo]

  function muovi_righello(evento: React.KeyboardEvent) {
    let passo = 0
    if (evento.key === 'ArrowDown') {
      passo = altezza_riga
    } else if (evento.key === 'ArrowUp') {
      passo = -altezza_riga
    }
    if (preferenze.righello && passo !== 0) {
      evento.preventDefault()
      const ultima_riga = foglio.current!.offsetHeight - altezza_riga
      setRiga(Math.min(Math.max(riga + passo, altezza_riga), ultima_riga))
      area.current!.scrollTop += passo
    }
  }

  return (
    <section className="vista-testo" style={{ background: sfondo.fondo, color: sfondo.testo }}>
      <div
        className="scorri"
        ref={area}
        tabIndex={0}
        role="region"
        aria-label={'Text of page ' + pagina}
        onKeyDown={muovi_righello}
      >
        <div
          className="testo-pagina"
          ref={foglio}
          onPointerMove={(evento) => setRiga(evento.clientY - foglio.current!.getBoundingClientRect().top)}
          onPointerDown={(evento) => setRiga(evento.clientY - foglio.current!.getBoundingClientRect().top)}
          style={{
            fontFamily: CARATTERI[preferenze.carattere].famiglia,
            fontSize: preferenze.dimensione,
            letterSpacing: preferenze.lettere + 'em',
            wordSpacing: preferenze.parole + 'em',
            lineHeight: preferenze.interlinea,
          }}
        >
          <div style={{ maxWidth: preferenze.larghezza + 'ch' }}>
            {caricato && paragrafi.length === 0 && (
              <p>
                This page has no text to show: it is empty or a scanned image. Switch off Text view to see it.
              </p>
            )}
            {paragrafi.map((paragrafo) => (
              <p key={paragrafo[0]?.inizio}>
                {paragrafo.map((una) => {
                  const evidenziata = evidenziazione_di(una, pagina, evidenziazioni)
                  let classe = 'frase'
                  if (evidenziata) {
                    classe += ' segno ' + evidenziata.tipo
                  }
                  if (una === frase && legge) {
                    classe += ' attuale'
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
          {preferenze.righello && (
            <div
              className="righello"
              style={{ top: riga - altezza_riga, height: altezza_riga * 2 }}
            />
          )}
        </div>
      </div>

      {errore && (
        <p role="alert" className="errore">
          {errore}
        </p>
      )}
      <div className="barra-voce" role="group" aria-label="Read aloud">
        <button onClick={() => setAttuale(attuale - 1)} disabled={attuale === 0}>
          Previous sentence
        </button>
        <button className="principale" onClick={leggi_o_ferma}>
          {legge ? 'Pause' : 'Read aloud'}
        </button>
        <button onClick={() => setAttuale(attuale + 1)} disabled={attuale + 1 >= frasi.length}>
          Next sentence
        </button>
        <button
          disabled={frase === undefined}
          onClick={() => {
            setLegge(false)
            suBozza(crea_bozza(contenuto!, frase.inizio, frase.fine))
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

function Ricerca({
  documento,
  suVai,
}: {
  documento: PDFDocumentProxy
  suVai: (risultato: Risultato) => void
}) {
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
      const letta = await leggi_testo(documento, numero)
      if (ultima.current !== questa) {
        return
      }
      const minuscolo = letta.testo.toLowerCase()
      let inizio = minuscolo.indexOf(cercata)
      while (inizio !== -1) {
        const fine = inizio + cercata.length
        trovati.push({
          pagina: numero,
          prima: letta.testo.slice(Math.max(0, inizio - 40), inizio),
          parola: letta.testo.slice(inizio, fine),
          dopo: letta.testo.slice(fine, fine + 40),
          rettangoli: trova_rettangoli(letta, inizio, fine),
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
        className="gruppo"
        role="search"
        onSubmit={(evento) => {
          evento.preventDefault()
          cerca()
        }}
      >
        <label>
          <span className="nascosto">Word or phrase</span>
          <input
            type="search"
            autoFocus
            value={parola}
            onChange={(evento) => setParola(evento.target.value)}
          />
        </label>
        <button>Search</button>
      </form>
      <p role="status">{stato}</p>
      <ol className="elenco">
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
      {ordinate.length === 0 && <p>Select some text in the book to highlight it.</p>}
      <ul className="elenco">
        {ordinate.map((una) => (
          <li key={una.id} id={'scheda-' + una.id} tabIndex={-1} className="scheda">
            <label>
              <span className="nascosto">Type</span>
              <select
                className={'tipo ' + una.tipo}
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
            <label>
              Note
              <textarea
                rows={2}
                defaultValue={una.nota}
                onBlur={(evento) => suModifica({ ...una, nota: evento.target.value })}
              />
            </label>
            <div className="gruppo">
              <button onClick={() => suVai(una)}>Go to page {una.pagina}</button>
              <button onClick={() => suCancella(una.id)} aria-label={'Delete highlight: ' + una.testo}>
                Delete
              </button>
            </div>
          </li>
        ))}
      </ul>
    </>
  )
}

// Un cursore con il nome e il valore scritti accanto
type DatiCursore = {
  nome: string
  valore: number
  minimo: number
  massimo: number
  passo: number
  unita: string
  suCambia: (valore: number) => void
}

function Cursore({ nome, valore, minimo, massimo, passo, unita, suCambia }: DatiCursore) {
  return (
    <label className="cursore">
      <span>{nome}</span>
      <output>
        {valore}
        {unita}
      </output>
      <input
        type="range"
        min={minimo}
        max={massimo}
        step={passo}
        value={valore}
        onChange={(evento) => suCambia(Number(evento.target.value))}
      />
    </label>
  )
}

type DatiPannelloLettura = { preferenze: Preferenze; suCambia: (nuove: Preferenze) => void }

function PannelloLettura({ preferenze, suCambia }: DatiPannelloLettura) {
  const [voci, setVoci] = useState<SpeechSynthesisVoice[]>([])

  // Alcuni browser caricano le voci in ritardo e avvisano con voiceschanged
  useEffect(() => {
    if (!('speechSynthesis' in window)) {
      return
    }
    function carica() {
      setVoci(speechSynthesis.getVoices())
    }
    carica()
    speechSynthesis.addEventListener('voiceschanged', carica)
    return () => speechSynthesis.removeEventListener('voiceschanged', carica)
  }, [])

  function cambia(nuove: Partial<Preferenze>) {
    suCambia({ ...preferenze, ...nuove })
  }

  return (
    <>
      <h2>Reading</h2>
      <p>These settings change the text view.</p>
      <Cursore
        nome="Text size"
        valore={preferenze.dimensione}
        minimo={14}
        massimo={40}
        passo={1}
        unita="px"
        suCambia={(dimensione) => cambia({ dimensione })}
      />
      <Cursore
        nome="Letter spacing"
        valore={preferenze.lettere}
        minimo={0}
        massimo={0.3}
        passo={0.01}
        unita="em"
        suCambia={(lettere) => cambia({ lettere })}
      />
      <Cursore
        nome="Word spacing"
        valore={preferenze.parole}
        minimo={0}
        massimo={1}
        passo={0.02}
        unita="em"
        suCambia={(parole) => cambia({ parole })}
      />
      <Cursore
        nome="Line height"
        valore={preferenze.interlinea}
        minimo={1.2}
        massimo={3}
        passo={0.1}
        unita=""
        suCambia={(interlinea) => cambia({ interlinea })}
      />
      <Cursore
        nome="Line length"
        valore={preferenze.larghezza}
        minimo={20}
        massimo={100}
        passo={5}
        unita=" characters"
        suCambia={(larghezza) => cambia({ larghezza })}
      />
      <fieldset>
        <legend>Background</legend>
        {Object.entries(SFONDI).map(([id, sfondo]) => (
          <label key={id} className="sfondo" style={{ background: sfondo.fondo, color: sfondo.testo }}>
            <input
              type="radio"
              name="sfondo"
              checked={preferenze.sfondo === id}
              onChange={() => cambia({ sfondo: id as Preferenze['sfondo'] })}
            />
            {sfondo.nome}
          </label>
        ))}
      </fieldset>
      <label>
        Font
        <select
          value={preferenze.carattere}
          onChange={(evento) => cambia({ carattere: evento.target.value as Preferenze['carattere'] })}
        >
          {Object.entries(CARATTERI).map(([id, carattere]) => (
            <option key={id} value={id}>
              {carattere.nome}
            </option>
          ))}
        </select>
      </label>
      <p>Pick the font you like best. Spacing and shorter lines usually matter more than the font.</p>
      <label className="spunta">
        <input
          type="checkbox"
          checked={preferenze.righello}
          onChange={(evento) => cambia({ righello: evento.target.checked })}
        />
        Reading ruler (follows the mouse, your finger or the up and down arrows)
      </label>

      <h3>Read aloud</h3>
      <Cursore
        nome="Speed"
        valore={preferenze.velocita}
        minimo={0.5}
        massimo={2}
        passo={0.1}
        unita="x"
        suCambia={(velocita) => cambia({ velocita })}
      />
      <label>
        Voice
        <select value={preferenze.voce} onChange={(evento) => cambia({ voce: evento.target.value })}>
          <option value="">Automatic, on this device</option>
          {voci.map((voce) => (
            <option key={voce.voiceURI} value={voce.voiceURI}>
              {voce.name} ({voce.lang}){voce.localService ? '' : ', online'}
            </option>
          ))}
        </select>
      </label>
      <p>Online voices send the text they read to the company that makes your browser.</p>
      <button onClick={() => suCambia(PREFERENZE_INIZIALI)}>Reset all</button>
    </>
  )
}

// ---------- Aspetto minimo ----------
// Solo struttura e colori neutri: lo stile vero arriva dopo. Niente animazioni, quindi nulla da ridurre.

const STILE = `
@font-face {
  font-family: OpenDyslexic;
  src: url('/font/OpenDyslexic-Regular.woff2') format('woff2');
  font-display: swap;
}
.libri {
  --l-testo: var(--testo, #1d1d1f);
  --l-fondo: var(--fondo, #ffffff);
  --l-tenue: var(--fondo-tenue, #f1f1ef);
  --l-bordo: var(--bordo, #8a8a86);
  --l-accento: var(--accento, #1d4ed8);
  color: var(--l-testo);
  background: var(--l-fondo);
  text-align: start;
  font-size: 1rem;
  line-height: 1.5;
}
.libri * { box-sizing: border-box; }
.libri :is(h1, h2, h3, p, ul, ol) { margin: 0; }
.libri button, .libri input, .libri select, .libri textarea {
  min-height: 40px;
  padding: 6px 12px;
  font: inherit;
  color: var(--l-testo);
  background: var(--l-fondo);
  border: 1px solid var(--l-bordo);
  border-radius: 6px;
}
.libri button { cursor: pointer; }
.libri button:disabled { opacity: 0.5; cursor: default; }
.libri button.principale, .libri button:is([aria-pressed='true'], [aria-expanded='true']) {
  color: var(--l-fondo);
  background: var(--l-accento);
  border-color: var(--l-accento);
}
.libri :focus-visible { outline: 3px solid var(--l-accento); outline-offset: 2px; }
.libri :is(.pagine, .scorri):focus-visible { outline-offset: -3px; }
.libri .nascosto { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
.libri .errore { padding: 8px 12px; border-inline-start: 4px solid #b3261e; background: var(--l-tenue); }
.libri .gruppo { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }

/* Libreria */
.libreria { min-height: 100dvh; max-width: 1100px; margin: 0 auto; padding: 24px 16px; display: grid; gap: 16px; align-content: start; }
.libreria.trascina { outline: 3px dashed var(--l-accento); outline-offset: -8px; }
.libreria > p { max-width: 65ch; }
.aggiungi { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }
.scaffale { list-style: none; padding: 0; display: grid; gap: 16px; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); }
.scaffale li { display: grid; gap: 6px; align-content: start; }
.libri .libro { display: grid; gap: 6px; padding: 8px; text-align: start; align-content: start; }
.libro img { width: 100%; aspect-ratio: 3 / 4; object-fit: cover; object-position: top; background: #fff; border: 1px solid var(--l-bordo); }
.libro strong { overflow-wrap: anywhere; }
.libro progress { width: 100%; accent-color: var(--l-accento); }
.libri dialog { max-width: min(420px, calc(100% - 32px)); padding: 20px; color: inherit; background: var(--l-fondo); border: 1px solid var(--l-bordo); border-radius: 8px; }
.libri dialog::backdrop { background: rgb(0 0 0 / 0.5); }
.scelte { display: flex; justify-content: flex-end; gap: 8px; margin-top: 16px; }

/* Lettore */
.lettore { height: 100dvh; display: flex; flex-direction: column; }
.barra { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 16px; padding: 8px; border-bottom: 1px solid var(--l-bordo); }
.barra h1 { flex: 1 1 120px; min-width: 0; font-size: 1rem; letter-spacing: normal; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.barra input { width: 72px; }
.attesa { padding: 24px; }
.corpo { flex: 1; min-height: 0; display: flex; }
.pannello { width: 340px; overflow: auto; padding: 16px; border-inline-start: 1px solid var(--l-bordo); display: grid; gap: 12px; align-content: start; }
.pannello .chiudi { justify-self: end; }
.pannello label { display: grid; gap: 4px; }
.pannello form label { flex: 1; }
.pannello form input { width: 100%; }
.pannello .cursore { grid-template-columns: 1fr auto; }
.pannello .cursore input { grid-column: 1 / -1; padding: 0; accent-color: var(--l-accento); }
.pannello fieldset { display: flex; flex-wrap: wrap; gap: 6px; border: 0; padding: 0; margin: 0; }
.pannello .sfondo { display: flex; align-items: center; gap: 6px; padding: 0 10px; border: 1px solid var(--l-bordo); border-radius: 6px; }
.pannello .spunta { display: flex; align-items: center; }
.pannello :is(input[type='checkbox'], input[type='radio']) { width: 20px; min-height: 40px; flex: none; accent-color: var(--l-accento); }
.pannello .elenco, .pannello .indice { list-style: none; padding: 0; display: grid; gap: 8px; }
.pannello .indice .indice { padding-inline-start: 16px; margin-top: 8px; }
.pannello :is(.elenco, .indice) button { text-align: start; }
.pannello .indice button, .pannello ol button { width: 100%; overflow-wrap: anywhere; }
.scheda { display: grid; gap: 8px; padding: 12px; border: 1px solid var(--l-bordo); border-radius: 6px; }
.scheda blockquote { margin: 0; overflow-wrap: anywhere; }
.scheda textarea { width: 100%; }

/* Pagine */
.pagine { position: relative; flex: 1; min-width: 0; min-height: 0; overflow: auto; padding: 8px 8px 40vh; background: var(--l-tenue); }
.foglio { position: relative; margin: 0 auto 12px; background: #fff; border: 1px solid var(--l-bordo); box-sizing: content-box; }
.libri .pagine .foglio { box-sizing: content-box; }
.tela canvas { position: absolute; inset: 0; width: 100%; height: 100%; }
.segni { position: absolute; inset: 0; }
.libri .segni .segno { position: absolute; box-sizing: content-box; mix-blend-mode: multiply; }

/* Tipi di evidenziazione: colore più motivo (riga piena, doppia, ondulata, tratteggiata) */
.idea { --tinta: #f7e463; --riga: solid; }
.definizione { --tinta: #a9d8f5; --riga: double; border-bottom-width: 4px; }
.domanda { --tinta: #efbfd9; --riga: dotted; }
.esempio { --tinta: #a5e3cb; --riga: dashed; }
.segno { background: var(--tinta); border-bottom: 2px var(--riga) #333; }
.segno.bozza { background: rgb(29 78 216 / 0.25); border: 0; }
.segno.trovato { background: #ffd08a; border: 2px solid #8a4b00; }
.libri .tipo { color: #1d1d1f; background: var(--tinta); border-color: #333; border-bottom: 4px var(--riga) #333; }
.libri .linguetta { position: absolute; z-index: 2; left: 0; min-height: 24px; min-width: 28px; padding: 0 4px; font-size: 12px; line-height: 1.4; border-radius: 0 4px 4px 0; }

/* Testo invisibile sopra la pagina: regole che TextLayer di PDF.js si aspetta */
.testo-pdf { position: absolute; inset: 0; z-index: 1; overflow: clip; line-height: 1; letter-spacing: normal; word-spacing: normal; transform-origin: 0 0; text-size-adjust: none; --min-font-size: 1; }
.testo-pdf :is(span, br) { position: absolute; color: transparent; white-space: pre; cursor: text; transform-origin: 0 0; }
.testo-pdf span {
  --font-height: 0;
  --scale-x: 1;
  --rotate: 0deg;
  z-index: 1;
  font-size: calc(var(--total-scale-factor) * var(--min-font-size) * var(--font-height));
  transform: rotate(var(--rotate)) scaleX(var(--scale-x)) scale(calc(1 / var(--min-font-size)));
}
.testo-pdf .markedContent { display: contents; }
.testo-pdf ::selection { color: transparent; background: rgb(29 78 216 / 0.35); }
.testo-pdf br::selection { background: transparent; }
.testo-pdf[data-main-rotation='90'] { transform: rotate(90deg) translateY(-100%); }
.testo-pdf[data-main-rotation='180'] { transform: rotate(180deg) translate(-100%, -100%); }
.testo-pdf[data-main-rotation='270'] { transform: rotate(270deg) translateX(-100%); }
/* Mentre si trascina copre il bianco: senza, la selezione salta a tutta la pagina */
.testo-pdf .fine { position: absolute; inset: 100% 0 0; user-select: none; }
.testo-pdf:active .fine { top: 0; }

.barra-evidenzia { position: fixed; z-index: 3; inset: auto 0 0; margin: 0 auto; max-width: 720px; padding: 12px; display: grid; gap: 8px; background: var(--l-fondo); border: 1px solid var(--l-bordo); border-radius: 8px 8px 0 0; }
.barra-evidenzia .citazione { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.barra-evidenzia .nota { flex: 1; }
.barra-evidenzia .nota input { width: 100%; }

/* Vista testo */
.vista-testo { flex: 1; min-width: 0; min-height: 0; display: flex; flex-direction: column; }
.scorri { flex: 1; min-height: 0; overflow: auto; }
.testo-pagina { position: relative; min-height: 100%; overflow: clip; padding: 24px 16px 40vh; }
.testo-pagina > div:first-child { margin: 0 auto; }
.testo-pagina p { margin-bottom: 1em; }
.frase.segno { color: #1d1d1f; box-decoration-break: clone; }
.frase.attuale { color: #1d1d1f; background: #ffd08a; outline: 2px solid #8a4b00; }
.righello { position: absolute; inset-inline: 0; pointer-events: none; box-shadow: 0 0 0 300vmax rgb(0 0 0 / 0.35); border-block: 2px solid currentColor; }
.barra-voce { display: flex; flex-wrap: wrap; justify-content: center; gap: 6px; padding: 8px; background: var(--l-fondo); border-top: 1px solid var(--l-bordo); }

@media (max-width: 760px) {
  .corpo { flex-direction: column; }
  .pannello { width: 100%; height: 50%; border-inline-start: 0; border-top: 2px solid var(--l-bordo); }
  .barra { gap: 6px; }
  .barra h1 { position: absolute; clip-path: inset(50%); } /* resta per i lettori di schermo */
  .libri .barra button { padding: 6px; font-size: 0.8rem; }
  .libri .barra input { width: 56px; padding: 6px; }
}
`

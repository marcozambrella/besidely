// Un documento di Notes aperto: le pagine da una parte, l'AI dall'altra. Una citazione toccata porta alla sua pagina.
// Le pagine sono quelle del PDF; dove il PDF non c'è (l'ha aggiunto un compagno, o è un altro computer) c'è il testo.
import { useCallback, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { useNavigate, useParams } from 'react-router'
import { leggiDocumenti, leggiGruppi, leggiPagina } from './api.ts'
import type { Documento, Gruppo } from './api.ts'
import {
  aggiungiLibro,
  apriPdf,
  elencaLibri,
  ErroreLibro,
  messaggioLibro,
  ritaglia,
  trovaFrase,
  trovaInizio,
} from './archivio.ts'
import type { Libro } from './archivio.ts'
import { Indietro, Lettore, VaiAPagina } from './Lettore.tsx'
import type { Meta } from './Lettore.tsx'
import { AreaLettura } from './Lettura.tsx'
import { NuovoDocumento } from './NuovoDocumento.tsx'
import { Icona } from './Pezzi.tsx'
import { useAffiancati } from './schermo.ts'
import { AiutoAI, SenzaAI } from './AiutoAI.tsx'

export default function DocumentoAperto() {
  const { id } = useParams()
  const vai = useNavigate()
  const affiancati = useAffiancati()
  const [libro, setLibro] = useState<Libro | null | undefined>(undefined) // undefined = lo sto cercando
  const [documento, setDocumento] = useState<Documento | null>(null)
  const [gruppi, setGruppi] = useState<Gruppo[]>([])
  const [errore, setErrore] = useState('')
  const [meta, setMeta] = useState<Meta | null>(null)
  const [conAI, setConAI] = useState<boolean | null>(null) // null = non ha ancora scelto
  const [accende, setAccende] = useState(false)

  const carica = useCallback(async () => {
    let mio: Libro | null = null
    try {
      const libri = await elencaLibri()
      mio = libri.find((altro) => altro.id === id || altro.documento === id) ?? null
    } catch {
      // archivio vietato dal browser: resta il testo sul server
    }
    if (mio !== null) {
      setLibro(mio) // si comincia a leggere senza aspettare il server
    }
    try {
      const [documenti, tutti] = await Promise.all([leggiDocumenti(), leggiGruppi()])
      setDocumento(documenti.find((altro) => altro.id === id || altro.id === mio?.documento) ?? null)
      setGruppi(tutti.filter((gruppo) => gruppo.mio_stato === 'membro'))
      setErrore('')
    } catch (guasto) {
      setErrore(messaggioLibro(guasto))
    }
    setLibro(mio)
  }, [id])

  useEffect(() => {
    const primo = setTimeout(carica, 0)
    return () => clearTimeout(primo)
  }, [carica])

  const titolo = documento?.titolo ?? libro?.titolo ?? 'Notes'
  useEffect(() => {
    document.title = titolo + ' · Besidely'
  }, [titolo])

  function chiudi() {
    const idGruppo = documento?.id_gruppo ?? null
    vai(idGruppo === null ? '/notes' : '/notes?group=' + idGruppo)
  }

  function apriCitazione(pagina: number, frase = '') {
    setMeta({ pagina, frase, volta: Date.now() })
    if (!affiancati) {
      setConAI(false) // sul telefono l'AI copre le pagine
    }
  }

  if (libro === undefined) {
    return <p className="risveglio">Opening your notes…</p>
  }
  if (libro === null && documento === null) {
    return (
      <main className="risveglio">
        <h1>We can't open this</h1>
        <p role="alert">
          {errore === '' ? 'It may have been removed, or shared with a group you left.' : errore}
        </p>
        <button className="bottone" onClick={errore === '' ? chiudi : carica}>
          {errore === '' ? 'Back to Notes' : 'Try again'}
        </button>
      </main>
    )
  }

  // l'AI c'è se il server ha il testo. Se il server non risponde ci si fida di quello che sa il libro
  let idDocumento = documento?.id
  if (errore !== '') {
    idDocumento = libro?.documento
  }
  const aperto = conAI ?? (affiancati && idDocumento !== undefined)

  const interruttore = (
    <button
      className="bottone sole piccolo"
      id="apri-ai"
      aria-expanded={aperto}
      onClick={() => setConAI(!aperto)}
    >
      {aperto ? 'Hide AI' : 'Ask AI'}
    </button>
  )
  const accanto = (
    <aside className="aiuto-ai" aria-label="AI helper" hidden={!aperto}>
      <button className="chiudi" aria-label="Back to the page" onClick={() => setConAI(false)}>
        <Icona disegno="M6 6l12 12M18 6L6 18" />
      </button>
      {idDocumento !== undefined && (
        <AiutoAI idDocumento={idDocumento} aperto={aperto} apri={apriCitazione} />
      )}
      {idDocumento === undefined && (
        <SenzaAI vietata={libro!.copiaVietata === true} accendi={() => setAccende(true)} />
      )}
    </aside>
  )

  return (
    <>
      {libro !== null && (
        <Lettore libro={libro} meta={meta} suChiudi={chiudi} attrezzi={interruttore}>
          {accanto}
        </Lettore>
      )}
      {libro === null && (
        <SoloTesto
          documento={documento!}
          meta={meta}
          suChiudi={chiudi}
          attrezzi={interruttore}
          suAggiunto={carica}
        >
          {accanto}
        </SoloTesto>
      )}
      {accende && (
        <NuovoDocumento
          inizio={{ libro: libro! }}
          gruppi={gruppi}
          idGruppo=""
          chiudi={() => {
            setAccende(false)
            carica()
          }}
          fatto={(nuovo) => {
            setAccende(false)
            vai('/notes/' + nuovo, { replace: true })
          }}
        />
      )}
    </>
  )
}

// ---------- Senza il PDF ----------

interface ProprietaSoloTesto {
  documento: Documento
  meta: Meta | null
  suChiudi: () => void
  suAggiunto: () => Promise<void>
  attrezzi: ReactNode
  children: ReactNode
}

function SoloTesto({ documento, meta, suChiudi, suAggiunto, attrezzi, children }: ProprietaSoloTesto) {
  const [pagina, setPagina] = useState(1)
  const [seguita, setSeguita] = useState<Meta | null>(null) // l'ultima citazione aperta
  const [testo, setTesto] = useState<{ pagina: number; testo: string } | null>(null)
  const [errore, setErrore] = useState('')
  const area = useRef<HTMLDivElement>(null)

  // una citazione nuova sposta la pagina; dopo, chi legge può andare dove vuole
  if (meta !== seguita) {
    setSeguita(meta)
    if (meta !== null) {
      setPagina(meta.pagina)
    }
  }

  useEffect(() => {
    let superato = false
    async function carica() {
      try {
        const letta = await leggiPagina(documento.id, pagina)
        if (!superato) {
          setTesto({ pagina, testo: letta.testo })
          setErrore('')
        }
      } catch (guasto) {
        if (!superato) {
          setErrore(messaggioLibro(guasto))
        }
      }
    }
    carica()
    return () => {
      superato = true
    }
  }, [documento.id, pagina])

  const pronta = testo !== null && testo.pagina === pagina
  let segnato = null
  if (pronta && meta !== null && meta.pagina === pagina) {
    segnato = trovaFrase(testo.testo, meta.frase)
  }

  // la frase in vista, altrimenti l'inizio della pagina
  useEffect(() => {
    const frase = area.current!.querySelector('mark')
    if (frase !== null) {
      frase.scrollIntoView({ block: 'center' })
    } else {
      area.current!.scrollTo(0, 0)
    }
  }, [testo, meta])

  return (
    <div className="lettore">
      <header className="cruscotto">
        <Indietro suChiudi={suChiudi} />
        <h1>{documento.titolo}</h1>
        <VaiAPagina
          pagina={pagina}
          pagine={documento.pagine}
          suVai={(numero) => setPagina(Math.min(Math.max(Math.round(numero), 1), documento.pagine))}
        />
        {attrezzi}
      </header>
      <div className="piano">
        <div
          className="solo-testo"
          ref={area}
          tabIndex={0}
          role="region"
          aria-label={'Text of page ' + pagina}
        >
          <SenzaPdf documento={documento} suAggiunto={suAggiunto} />
          {errore !== '' && (
            <p className="errore" role="alert">
              {errore}
            </p>
          )}
          {!pronta && errore === '' && <p role="status">Getting page {pagina}…</p>}
          {pronta && (
            <AreaLettura titolo={'Page ' + pagina} key={pagina}>
              {testo.testo === '' && <p>This page has no text.</p>}
              <Paragrafi testo={testo.testo} segnato={segnato} />
            </AreaLettura>
          )}
        </div>
        {children}
      </div>
    </div>
  )
}

/** Il testo a paragrafi, con la frase cercata su fondo giallo. */
function Paragrafi(dati: { testo: string; segnato: { inizio: number; fine: number } | null }) {
  const { testo, segnato } = dati
  const paragrafi = []
  let inizio = 0
  for (const paragrafo of testo.split('\n\n')) {
    let da = 0
    let a = 0
    if (segnato !== null) {
      da = Math.min(Math.max(segnato.inizio - inizio, 0), paragrafo.length)
      a = Math.min(Math.max(segnato.fine - inizio, 0), paragrafo.length)
    }
    paragrafi.push(
      <p key={inizio}>
        {paragrafo.slice(0, da)}
        {a > da && <mark>{paragrafo.slice(da, a)}</mark>}
        {paragrafo.slice(a)}
      </p>,
    )
    inizio += paragrafo.length + 2 // i due "a capo" tolti da split
  }
  return paragrafi
}

const PAGINE_DA_CONFRONTARE = 5 // le prime possono essere vuote: copertina, pagina bianca

/** Dice perché si vede solo il testo, e collega il PDF se la persona ce l'ha anche qui. */
function SenzaPdf({ documento, suAggiunto }: { documento: Documento; suAggiunto: () => Promise<void> }) {
  const [lavora, setLavora] = useState(false)
  const [errore, setErrore] = useState('')
  const sceltaFile = useRef<HTMLInputElement>(null)

  async function collega(file: File | undefined) {
    if (file === undefined) {
      return
    }
    setLavora(true)
    setErrore('')
    try {
      const pdf = await apriPdf(file)
      try {
        const salvate: string[] = []
        for (let numero = 1; numero <= Math.min(documento.pagine, PAGINE_DA_CONFRONTARE); numero++) {
          salvate.push((await leggiPagina(documento.id, numero)).testo)
        }
        // una scansione non ha testo da confrontare: lì basta che le pagine siano tante uguali
        let prima = await trovaInizio(pdf, salvate)
        if (prima === null && pdf.numPages === documento.pagine) {
          prima = 1
        }
        if (prima === null || prima + documento.pagine - 1 > pdf.numPages) {
          throw new ErroreLibro(
            'This looks like a different PDF. Pick the same file that was added to Notes.',
          )
        }
        if (prima === 1 && pdf.numPages === documento.pagine) {
          await aggiungiLibro(file, pdf, documento.titolo, documento.id)
        } else {
          // il documento è solo un capitolo di questo libro
          const capitolo = await ritaglia(pdf, prima, prima + documento.pagine - 1)
          const pdfCapitolo = await apriPdf(capitolo)
          await aggiungiLibro(capitolo, pdfCapitolo, documento.titolo, documento.id)
          pdfCapitolo.loadingTask.destroy()
        }
      } finally {
        pdf.loadingTask.destroy()
      }
      await suAggiunto()
    } catch (guasto) {
      setErrore(messaggioLibro(guasto))
      setLavora(false)
    }
  }

  return (
    <div className="senza-pdf">
      <p>
        This is the text of the document. The PDF itself stays in the browser where {documento.caricato_da}{' '}
        added it.
      </p>
      <button
        className="bottone chiaro piccolo"
        disabled={lavora}
        onClick={() => sceltaFile.current!.click()}
      >
        {lavora ? 'Checking the file…' : 'I have the PDF'}
      </button>
      <input
        ref={sceltaFile}
        type="file"
        accept="application/pdf,.pdf"
        hidden
        onChange={(evento) => {
          collega(evento.target.files?.[0])
          evento.target.value = ''
        }}
      />
      {errore !== '' && (
        <p className="errore" role="alert">
          {errore}
        </p>
      )}
    </div>
  )
}

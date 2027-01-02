// Un documento aperto: le pagine da una parte, l'AI dall'altra. Una citazione toccata porta alla sua pagina.
// Le pagine sono quelle del PDF; dove il PDF non c'è (l'ha aggiunto un compagno, o è un altro computer) c'è il testo.
// È lo stesso in due posti: nella sua pagina, qui sotto, e dentro la stanza dal vivo (NoteStanza.tsx).
import { useCallback, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router'
import { leggiAule, leggiDocumenti, leggiPagina } from './api.ts'
import type { Aula, Documento } from './api.ts'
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
import { indirizzoAula } from './aule.ts'
import { useUtente } from './contesto.ts'
import { Indietro, Lettore, VaiAPagina } from './Lettore.tsx'
import type { AllaLavagna, Meta } from './Lettore.tsx'
import { AreaLettura } from './Lettura.tsx'
import { NuovoDocumento } from './NuovoDocumento.tsx'
import type { DaAggiungere } from './NuovoDocumento.tsx'
import { Attesa, Icona } from './Pezzi.tsx'
import { useAffiancati } from './schermo.ts'
import { AiutoAI, SenzaAI } from './AiutoAI.tsx'
import type { ApriDocumento } from './AiutoAI.tsx'

/** La pagina /notes/:id. Chi arriva da una citazione, dagli attrezzi di studio, apre il documento a quella pagina. */
export default function DocumentoAperto() {
  const { id } = useParams()
  const { state } = useLocation()
  const vai = useNavigate()
  const affiancati = useAffiancati()
  return (
    <LeggiDocumento
      id={id!}
      inizio={state?.meta ?? null}
      affiancati={affiancati}
      torna="Back to the room"
      suTitolo={scriviTitolo}
      suChiudi={(idAula) => vai(indirizzoAula(idAula))}
      apriAltro={(altro, meta) => vai('/notes/' + altro, { state: { meta } })}
      suRifatto={(nuovo) => vai('/notes/' + nuovo, { replace: true })}
    />
  )
}

function scriviTitolo(titolo: string) {
  document.title = titolo + ' · Besidely'
}

interface ProprietaLeggi {
  id: string // del documento sul server, o del libro in questo browser
  inizio: Meta | null // la citazione da cui si arriva
  affiancati: boolean // c'è posto per le pagine e l'AI una accanto all'altra
  torna: string // dove porta la freccia
  suTitolo?: (titolo: string) => void
  suChiudi: (idAula: string | null) => void
  apriAltro: ApriDocumento // una citazione di un altro documento
  suRifatto: (nuovo: string) => void // adesso lo legge anche l'AI, e ha un altro id
  suLavagna?: AllaLavagna
}

export function LeggiDocumento(proprieta: ProprietaLeggi) {
  const { id, inizio, affiancati, torna, suTitolo, suChiudi, apriAltro, suRifatto, suLavagna } = proprieta
  const { utente } = useUtente()
  const [libro, setLibro] = useState<Libro | null | undefined>(undefined) // undefined = lo sto cercando
  const [documento, setDocumento] = useState<Documento | null>(null)
  const [aule, setAule] = useState<Aula[]>([])
  const [errore, setErrore] = useState('')
  const [meta, setMeta] = useState(inizio)
  const [conAI, setConAI] = useState<boolean | null>(null) // null = non ha ancora scelto
  // si tiene da parte: la finestra riapre il file se questo oggetto cambia, e in stanza si ridisegna di continuo
  const [accende, setAccende] = useState<DaAggiungere | null>(null)

  const carica = useCallback(async () => {
    let mio: Libro | null = null
    try {
      const libri = await elencaLibri(utente.id)
      mio = libri.find((altro) => altro.id === id || altro.documento === id) ?? null
    } catch {
      // archivio vietato dal browser: resta il testo sul server
    }
    if (mio !== null) {
      setLibro(mio) // si comincia a leggere senza aspettare il server
    }
    try {
      const [documenti, elenco] = await Promise.all([leggiDocumenti(), leggiAule()])
      setDocumento(documenti.find((altro) => altro.id === id || altro.id === mio?.documento) ?? null)
      setAule(elenco)
      setErrore('')
    } catch (guasto) {
      setErrore(messaggioLibro(guasto))
    }
    setLibro(mio)
  }, [id, utente.id])

  useEffect(() => {
    const primo = setTimeout(carica, 0)
    return () => clearTimeout(primo)
  }, [carica])

  const titolo = documento?.titolo ?? libro?.titolo ?? 'PDF'
  useEffect(() => suTitolo?.(titolo), [titolo, suTitolo])

  let idAula: string | null = null // dove sta: è lì che si torna
  if (documento !== null) {
    idAula = documento.id_aula
  } else if (libro) {
    idAula = libro.aula
  }
  const aula = aule.find((altra) => altra.id === idAula)

  function chiudi() {
    suChiudi(idAula)
  }

  function apriCitazione(pagina: number, frase = '') {
    setMeta({ pagina, frase, volta: Date.now() })
    if (!affiancati) {
      setConAI(false) // sul telefono l'AI copre le pagine
    }
  }

  if (libro === undefined) {
    return (
      <Attesa>
        <p role="status">Opening your notes…</p>
      </Attesa>
    )
  }
  if (libro === null && documento === null) {
    return (
      <Attesa titolo="We can't open this">
        <p role="alert">
          {errore === '' ? 'It may have been removed, or it belongs to a group you left.' : errore}
        </p>
        <button className="bottone sole" onClick={errore === '' ? chiudi : carica}>
          {errore === '' ? torna : 'Try again'}
        </button>
      </Attesa>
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
  const dove = affiancati ? 'aiuto-ai' : 'aiuto-ai sopra'
  const accanto = (
    <aside className={dove} aria-label="AI helper" hidden={!aperto}>
      <button className="chiudi" aria-label="Back to the page" onClick={() => setConAI(false)}>
        <Icona disegno="M6 6l12 12M18 6L6 18" />
      </button>
      {idDocumento !== undefined && (
        <AiutoAI idDocumento={idDocumento} aperto={aperto} apri={apriCitazione} apriAltro={apriAltro} />
      )}
      {idDocumento === undefined && (
        <SenzaAI vietata={libro!.copiaVietata === true} accendi={() => setAccende({ libro: libro! })} />
      )}
    </aside>
  )

  return (
    <>
      {libro !== null && (
        <Lettore
          libro={libro}
          meta={meta}
          torna={torna}
          suChiudi={chiudi}
          suLavagna={suLavagna}
          attrezzi={interruttore}
        >
          {accanto}
        </Lettore>
      )}
      {libro === null && (
        <SoloTesto
          documento={documento!}
          meta={meta}
          torna={torna}
          suChiudi={chiudi}
          attrezzi={interruttore}
          suAggiunto={carica}
        >
          {accanto}
        </SoloTesto>
      )}
      {accende !== null && aula !== undefined && (
        <NuovoDocumento
          inizio={accende}
          aula={aula}
          chiudi={() => {
            setAccende(null)
            carica()
          }}
          fatto={(nuovo) => {
            setAccende(null)
            suRifatto(nuovo)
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
  torna: string
  suChiudi: () => void
  suAggiunto: () => Promise<void>
  attrezzi: ReactNode
  children: ReactNode
}

function SoloTesto(proprieta: ProprietaSoloTesto) {
  const { documento, meta, torna, suChiudi, suAggiunto, attrezzi, children } = proprieta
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
        <Indietro torna={torna} suChiudi={suChiudi} />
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
  const { utente } = useUtente()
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
            'This looks like a different PDF. Pick the same file that was added to this room.',
          )
        }
        const nuovo = {
          di: utente.id,
          aula: documento.id_aula,
          titolo: documento.titolo,
          documento: documento.id,
        }
        if (prima === 1 && pdf.numPages === documento.pagine) {
          await aggiungiLibro(file, pdf, nuovo)
        } else {
          // il documento è solo un capitolo di questo libro
          const capitolo = await ritaglia(pdf, prima, prima + documento.pagine - 1)
          const pdfCapitolo = await apriPdf(capitolo)
          await aggiungiLibro(capitolo, pdfCapitolo, nuovo)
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

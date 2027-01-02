// La finestra che mette un PDF sul ripiano: per leggerlo e basta, o anche per farlo leggere all'AI.
import { useEffect, useRef, useState } from 'react'
import type { PDFDocumentProxy } from 'pdfjs-dist'
import { chiudiDocumento, creaDocumento, eliminaDocumento, ErroreServer, mandaPagina } from './api.ts'
import type { Aula } from './api.ts'
import {
  aggiungiLibro,
  apriPdf,
  eScansione,
  estraiPagina,
  leggiFile,
  messaggioLibro,
  ritaglia,
  salvaLibro,
  vietaCopia,
} from './archivio.ts'
import type { Libro } from './archivio.ts'
import { useUtente } from './contesto.ts'
import { LIMITI } from './documenti.ts'
import { Finestra, Scelta, SceltaPagine } from './Pezzi.tsx'
import { useStatoAI } from './statoAI.ts'

/** Da dove si parte: un file appena scelto, un libro già sul ripiano, o un invio rimasto a metà. */
export interface DaAggiungere {
  file?: File
  libro?: Libro
  mandate?: number // quante pagine sono già arrivate al server
}

interface Aperto {
  file: Blob
  pdf: PDFDocumentProxy
  vietata: boolean // la copia
}

interface ProprietaNuovo {
  inizio: DaAggiungere
  aula: Aula // dove va: lo vede chi ne fa parte
  chiudi: () => void
  fatto: (id: string) => void
}

export function NuovoDocumento({ inizio, aula, chiudi, fatto }: ProprietaNuovo) {
  const [aperto, setAperto] = useState<Aperto | null>(null)
  const [errore, setErrore] = useState('')
  const [invio, setInvio] = useState<DatiInvio | null>(null)
  const stato = useStatoAI(true)
  const daChiudere = useRef<PDFDocumentProxy[]>([])

  useEffect(() => {
    let uscito = false
    const aperti = daChiudere.current
    async function apri() {
      try {
        const file = inizio.file ?? (await leggiFile(inizio.libro!.id))
        const pdf = await apriPdf(file)
        aperti.push(pdf)
        const vietata = await vietaCopia(pdf)
        if (uscito) {
          pdf.loadingTask.destroy()
          return
        }
        setAperto({ file, pdf, vietata })
        if (inizio.mandate !== undefined) {
          setInvio({ libro: inizio.libro!, pdf, mandate: inizio.mandate, subito: false })
        }
      } catch (guasto) {
        if (!uscito) {
          setErrore(messaggioLibro(guasto))
        }
      }
    }
    apri()
    return () => {
      uscito = true
      for (const pdf of aperti) {
        pdf.loadingTask.destroy()
      }
    }
  }, [inizio])

  function manda(nuovo: DatiInvio) {
    daChiudere.current.push(nuovo.pdf) // può essere il PDF nuovo, con le sole pagine scelte
    setInvio(nuovo)
  }

  return (
    <Finestra
      titolo={inizio.file ? 'Add a PDF' : 'Let the AI read it'}
      chiudi={chiudi}
      salvati={invio === null ? 0 : 1}
    >
      {errore !== '' && (
        <p className="errore" role="alert">
          {errore}
        </p>
      )}
      {errore === '' && aperto === null && <p role="status">Opening the PDF…</p>}
      {aperto !== null && invio === null && (
        <Modulo
          aperto={aperto}
          inizio={inizio}
          aula={aula}
          spenta={stato !== null && !stato.accesa}
          manda={manda}
          fatto={fatto}
        />
      )}
      {invio !== null && <Invio dati={invio} chiudi={chiudi} fatto={fatto} />}
    </Finestra>
  )
}

// ---------- Le scelte ----------

const MODI = [
  { valore: 'ai', testo: 'Read it and ask the AI' },
  { valore: 'leggi', testo: 'Just read it' },
]

interface ProprietaModulo {
  aperto: Aperto
  inizio: DaAggiungere
  aula: Aula
  spenta: boolean // l'AI
  manda: (invio: DatiInvio) => void
  fatto: (id: string) => void
}

function Modulo({ aperto, inizio, aula, spenta, manda, fatto }: ProprietaModulo) {
  const { utente } = useUtente()
  const { pdf, file, vietata } = aperto
  const [titolo, setTitolo] = useState(inizio.libro?.titolo ?? inizio.file!.name.replace(/\.pdf$/i, ''))
  const [scelto, setScelto] = useState('') // vuoto finché la persona non sceglie
  const [da, setDa] = useState(1)
  const [a, setA] = useState(Math.min(pdf.numPages, LIMITI.pagine))
  const [lavora, setLavora] = useState(false)
  const [errore, setErrore] = useState('')

  let modo = scelto
  if (modo === '') {
    // con l'AI spenta si propone solo di leggere. Un libro già sul ripiano è qui apposta per l'AI
    const soloLeggere = vietata || (spenta && inizio.file !== undefined)
    modo = soloLeggere ? 'leggi' : 'ai'
  }

  const quante = a - da + 1
  const intero = quante === pdf.numPages
  const pagineGiuste = da >= 1 && a <= pdf.numPages && quante >= 1 && quante <= LIMITI.pagine
  const scansioni = useScansioni(pdf, da, a, modo === 'ai' && pagineGiuste)

  async function aggiungi() {
    setLavora(true)
    setErrore('')
    try {
      if (modo === 'leggi') {
        const libro = await aggiungiLibro(file, pdf, { di: utente.id, aula: aula.id, titolo: titolo.trim() })
        fatto(libro.id)
        return
      }
      let nome = titolo.trim()
      let suoFile = file
      let suoPdf = pdf
      if (!intero) {
        // le pagine scelte diventano un PDF a sé, che si apre con il suo nome
        nome = nome.slice(0, 95) + ', pages ' + da + '–' + a
        suoFile = await ritaglia(pdf, da, a)
        suoPdf = await apriPdf(suoFile)
      }
      const { id } = await creaDocumento(nome, aula.id)
      try {
        let libro = inizio.libro
        if (libro !== undefined && intero) {
          libro = { ...libro, documento: id }
          await salvaLibro(libro)
        } else {
          const nuovo = { di: utente.id, aula: aula.id, titolo: nome, documento: id }
          libro = await aggiungiLibro(suoFile, suoPdf, nuovo)
        }
        manda({ libro, pdf: suoPdf, mandate: 0, subito: true })
      } catch (guasto) {
        await eliminaDocumento(id) // sul server non resta niente a metà
        throw guasto
      }
    } catch (guasto) {
      setErrore(messaggioLibro(guasto))
      setLavora(false)
    }
  }

  return (
    <form
      className="nuovo-documento"
      onSubmit={(evento) => {
        evento.preventDefault()
        aggiungi()
      }}
    >
      <label className="campo">
        <span>Title</span>
        <input
          required
          maxLength={120}
          value={titolo}
          onChange={(evento) => setTitolo(evento.target.value)}
        />
      </label>

      {vietata && (
        <p className="fermata">
          The publisher of this PDF doesn't allow copying its text. You can read it and highlight it here, but
          the AI stays off for this one.
        </p>
      )}
      {!vietata && inizio.file !== undefined && (
        <Scelta
          titolo="What do you want to do with it?"
          nome="modo"
          voci={MODI}
          scelto={modo}
          cambia={setScelto}
        />
      )}
      {modo === 'leggi' && (
        <p className="aiuto">
          The file stays in this browser and its text isn't sent. If you clear your browsing data it's gone,
          so keep the original.
        </p>
      )}
      {!vietata && (
        <p className="aiuto">
          In a live session you can put a page on the board. That page goes to our server as a picture, and
          everyone in the room can see it.
        </p>
      )}

      {modo === 'ai' && (
        <>
          <p className="aiuto">
            {aula.tipo === 'solo'
              ? 'The file stays in this browser. Only its text goes to our server, for the AI, until you remove it.'
              : 'The file stays in this browser. Only its text goes to our server: everyone in this room can ' +
                'read it and ask about it.'}
          </p>
          {pdf.numPages > 1 && (
            <SceltaPagine da={da} a={a} totale={pdf.numPages} setDa={setDa} setA={setA}>
              {pdf.numPages > LIMITI.pagine && (
                <p className="aiuto">The AI reads up to {LIMITI.pagine} pages at a time. Pick a chapter.</p>
              )}
            </SceltaPagine>
          )}
          <Peso scansioni={scansioni} pagineGiuste={pagineGiuste} />
        </>
      )}

      {errore !== '' && (
        <div className="errore" role="alert">
          <p>{errore}</p>
          {modo === 'ai' && inizio.file !== undefined && (
            <p>You can also pick "Just read it" and turn on the AI later.</p>
          )}
        </div>
      )}
      <button className="bottone" disabled={lavora || (modo === 'ai' && !pagineGiuste)}>
        {lavora ? 'Adding…' : 'Add to the room'}
      </button>
    </form>
  )
}

/** Quante delle pagine scelte sono scansioni. null = le sto ancora guardando. */
function useScansioni(pdf: PDFDocumentProxy, da: number, a: number, serve: boolean): number | null {
  const [conto, setConto] = useState<{ da: number; a: number; quante: number } | null>(null)
  const viste = useRef(new Map<number, boolean>()) // le pagine già guardate, se uno cambia idea

  useEffect(() => {
    if (!serve) {
      return
    }
    let superato = false
    async function guarda() {
      let quante = 0
      for (let numero = da; numero <= a && !superato; numero++) {
        let scansione = viste.current.get(numero)
        if (scansione === undefined) {
          scansione = await eScansione(pdf, numero)
          viste.current.set(numero, scansione)
        }
        if (scansione) {
          quante += 1
        }
      }
      if (!superato) {
        setConto({ da, a, quante })
      }
    }
    // una pagina che non si riesce a guardare si scoprirà mandandola
    guarda().catch(() => setConto({ da, a, quante: 0 }))
    return () => {
      superato = true
    }
  }, [pdf, da, a, serve])

  if (conto === null || conto.da !== da || conto.a !== a) {
    return null
  }
  return conto.quante
}

/** Quanto pesa sui limiti della settimana, detto prima di cominciare. */
function Peso({ scansioni, pagineGiuste }: { scansioni: number | null; pagineGiuste: boolean }) {
  if (!pagineGiuste) {
    return <p className="aiuto">Pick between 1 and {LIMITI.pagine} pages.</p>
  }
  const troppe = scansioni !== null && scansioni > LIMITI.scansioni
  return (
    <div className="peso" role="status">
      {scansioni === null && <p>Checking the pages…</p>}
      {scansioni === 0 && <p>Adding it doesn't use any of your weekly limits.</p>}
      {scansioni !== null && scansioni > 0 && !troppe && (
        <p>
          {scansioni === 1 ? '1 page is a scan' : scansioni + ' pages are scans'}: the AI has to read them one
          by one, up to 20 seconds each. You get {LIMITI.scansioni} scanned pages a week.
        </p>
      )}
      {troppe && (
        <p>
          <strong>
            {scansioni} pages are scans, and you get {LIMITI.scansioni} a week.
          </strong>{' '}
          Pick fewer pages, or add them all and finish next week: the upload waits for you.
        </p>
      )}
      <p>
        This demo runs on free AI, so limits are tight: {LIMITI.domande} questions and {LIMITI.materiali}{' '}
        study tools a week.
      </p>
    </div>
  )
}

// ---------- L'invio, una pagina alla volta ----------

interface DatiInvio {
  libro: Libro // con il suo documento
  pdf: PDFDocumentProxy
  mandate: number
  subito: boolean // un invio ripreso parte quando lo dice la persona
}

// con questi codici insistere adesso non serve: si aspetta, o ci si accontenta delle pagine già mandate
const CODICI_DI_ATTESA = ['limite_raggiunto', 'quota_finita', 'ai_spenta']
// il documento non può andare: si toglie dal server e resta il libro da leggere
const CODICI_SENZA_RIMEDIO = ['documento_vuoto', 'documento_lungo']

function Invio(props: { dati: DatiInvio; chiudi: () => void; fatto: (id: string) => void }) {
  const { libro, pdf } = props.dati
  const id = libro.documento!
  const [mandate, setMandate] = useState(props.dati.mandate)
  const [vai, setVai] = useState(props.dati.subito)
  const [errore, setErrore] = useState<{ codice: string; messaggio: string } | null>(null)
  const finito = useRef(props.fatto)

  async function gestisci(guasto: unknown) {
    const codice = guasto instanceof ErroreServer ? guasto.codice : ''
    let messaggio = messaggioLibro(guasto)
    if (CODICI_SENZA_RIMEDIO.includes(codice)) {
      await eliminaDocumento(id)
      await salvaLibro({ ...libro, documento: undefined })
      messaggio += ' You can still read it here.'
    }
    setErrore({ codice, messaggio })
    setVai(false)
  }
  const inGuaio = useRef(gestisci)

  useEffect(() => {
    if (!vai) {
      return
    }
    let fermato = false
    async function manda() {
      try {
        for (let numero = mandate + 1; numero <= pdf.numPages; numero++) {
          const pagina = await estraiPagina(pdf, numero)
          if (fermato) {
            return
          }
          await mandaPagina(id, numero, pagina)
          if (fermato) {
            return
          }
          setMandate(numero)
        }
        await chiudiDocumento(id)
        finito.current(id)
      } catch (guasto) {
        if (!fermato) {
          await inGuaio.current(guasto)
        }
      }
    }
    manda()
    return () => {
      fermato = true
    }
    // `mandate` serve solo per sapere da dove partire: se cambia l'invio va avanti, non ricomincia
  }, [vai, id, pdf]) // oxlint-disable-line react/exhaustive-deps

  async function accontentati() {
    try {
      await chiudiDocumento(id)
      props.fatto(id)
    } catch (guasto) {
      await gestisci(guasto)
    }
  }

  const senzaRimedio = errore !== null && CODICI_SENZA_RIMEDIO.includes(errore.codice)
  const daAspettare = errore !== null && CODICI_DI_ATTESA.includes(errore.codice)
  return (
    <div className="invio">
      <p role="status">
        {vai && mandate < pdf.numPages && 'Sending page ' + (mandate + 1) + ' of ' + pdf.numPages + '…'}
        {vai && mandate === pdf.numPages && 'Almost ready…'}
        {!vai && !senzaRimedio && mandate + ' of ' + pdf.numPages + ' pages are in.'}
      </p>
      <progress value={mandate} max={pdf.numPages} aria-label="Upload" />
      {errore !== null && (
        <p className="errore" role="alert">
          {errore.messaggio}
        </p>
      )}
      {!vai && (
        <div className="fila">
          {!senzaRimedio && (
            <button
              className="bottone"
              onClick={() => {
                setErrore(null)
                setVai(true)
              }}
            >
              {daAspettare || errore === null ? 'Continue' : 'Try again'}
            </button>
          )}
          {!senzaRimedio && mandate > 0 && (
            <button className="bottone chiaro" onClick={accontentati}>
              Use just the first {mandate}
            </button>
          )}
          <button className="link" onClick={props.chiudi}>
            {senzaRimedio ? 'Close' : 'Finish later'}
          </button>
        </div>
      )}
      {vai && (
        <p className="aiuto">Keep this window open. If it closes, you can pick up from the same page.</p>
      )}
    </div>
  )
}
